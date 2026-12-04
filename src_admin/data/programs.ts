// ─────────────────────────────────────────────────────────────────────────
// 비교과 프로그램 로더 — 정본은 서버(dc.program · dc.program_apply)다.
//
// 읽기는 부팅 때 적재한 스토어에서 동기로 꺼낸다(SPEC.md §5). 쓰기는 async 이고
// 서버가 판정한다 — 정원·중복·마감·선발 없는 이수 결과는 여기서 막지 않고
// 서버가 거절한다(CLAUDE.md 규칙 5: 정합성은 한 곳에서만 판정한다).
//
// 노쇼·불참 벌점과 로드맵 칸 완료도 서버가 같은 트랜잭션에서 처리한다.
// 예전에는 이 파일이 penalties.ts 를 직접 불러 벌점을 매겼는데, 그러면
// 두 브라우저가 같은 학생을 동시에 처리할 때 벌점이 어긋난다.
// ─────────────────────────────────────────────────────────────────────────
import type {
  Program,
  ProgramStatus,
  ProgramApplicant,
  ProgramRound,
  AttendanceStatus,
  SelectionStatus,
  OutcomeStatus,
  SelectedAction,
} from './schema/program'
import { programStatusLabel } from './schema/program'
import { api, downloadApiFile, queryString } from '../../shared/api'
import { dropProgram, loadPrograms, programList, refreshProgram } from '../../shared/programStore'
import type { ListParams, Paginated } from './query'
import { uploadWorkbook } from './xlsxUpload'

export { PROGRAM_EVENT } from '../../shared/programStore'

/** 전체 프로그램(적재된 스토어). */
export function getPrograms(): Program[] {
  return programList()
}

/** id 로 1건 조회 */
export function getProgramById(id: string): Program | undefined {
  return getPrograms().find(p => p.id === id)
}

/**
 * 차수 목록 — 1차(공고 칸) + 2차부터(서버 rounds). 화면은 차수를 이 목록 하나로 읽는다.
 * 1차 신청 수는 서버 합계(applyCount)에서 다른 차수의 신청 수를 뺀 값이다.
 */
export function programRounds(program: Program): ProgramRound[] {
  const extra = program.rounds ?? []
  const others = extra.reduce((sum, r) => sum + (r.applyCount ?? 0), 0)
  return [{
    round: 1, startDate: program.startDate, startTime: program.startTime, endDate: program.endDate, endTime: program.endTime,
    runStartDate: program.runStartDate, runStartTime: program.runStartTime,
    runEndDate: program.runEndDate, runEndTime: program.runEndTime,
    location: program.location, capacity: program.capacity, selectionCapacity: program.selectionCapacity,
    selectionMethod: program.selectionMethod ?? 'REVIEW',
    applyCount: Math.max(0, program.applyCount - others), createdAt: program.createdAt,
  }, ...extra]
}

/** 전 차수 모집인원 합계. */
export function programCapacity(program: Program): number {
  return programRounds(program).reduce((sum, r) => sum + r.capacity, 0)
}

/** 신청현황 「신청 / 모집」 — 공고 상세의 값. */
export function programApplyStatus(program: Program): string {
  return `${program.applyCount}명 / ${programCapacity(program)}명`
}

/**
 * 「신청 / 선발」 — 공고 상세와 목록 카드가 같은 값을 쓴다.
 * 모집(신청 제한)을 선발보다 크게 잡아 초과분은 탈락·후보로 두므로 30명 / 22명은 정상이다.
 */
export function programSelectionStatus(program: Program): string {
  const selection = programRounds(program).reduce((sum, r) => sum + (r.selectionCapacity ?? r.capacity), 0)
  return `${program.applyCount}명 / ${selection}명`
}

export type ProgramAudience = 'STUDENT' | 'GRADUATE'

/** 목록의 대상 구분 — 공고의 참가대상(PROGRAM_TARGET_STATUS)을 묶어 읽는다. 휴학생은 재적 중이라 재학생 쪽이다. */
export const PROGRAM_AUDIENCES: { value: ProgramAudience; label: string; statuses: string[] }[] = [
  { value: 'STUDENT', label: '재학생', statuses: ['ENROLLED', 'LEAVE'] },
  { value: 'GRADUATE', label: '졸업생', statuses: ['GRADUATED_COMPLETED'] },
]

/** 이 공고의 대상 구분 — 참가대상을 안 고른 옛 공고는 빈 목록이다. */
export function programAudiences(program: Program) {
  return PROGRAM_AUDIENCES.filter(a => a.statuses.some(s => program.targetStatuses?.includes(s)))
}

/** 차수 정원이 찼는가 — 신청 API 가 같은 기준(취소 제외 유효 신청 ≥ 모집인원)으로 선발 방식과 무관하게 409 를 낸다. */
export function isRoundFull(round: ProgramRound): boolean {
  return (round.applyCount ?? 0) >= round.capacity
}

/** 상태나 마감일로 접수가 끝난 차수 — 정원은 보지 않는다. */
function isRoundExpired(program: Program, round: ProgramRound): boolean {
  if (program.status !== 'RECRUITING') return true
  return programDdayLabel({ status: program.status, endDate: round.endDate, endTime: round.endTime }) === '마감'
}

/** 이 차수가 신청을 받을 수 있는가 — 상태·마감일·정원을 모두 본다(상태만 믿으면 지난 공고가 열려 있다). */
export function isRoundClosed(program: Program, round: ProgramRound): boolean {
  return isRoundExpired(program, round) || isRoundFull(round)
}

export function isRoundUpcoming(round: Pick<ProgramRound, 'startDate' | 'startTime'>): boolean {
  return !!round.startDate && Date.now() < new Date(`${round.startDate}T${round.startTime || '00:00:00'}+09:00`).getTime()
}

/** 지금 신청할 수 있는 차수 → 없으면 곧 열릴 차수 → 없으면 마지막 차수. 목록 카드의 기간·D-day 가 이 차수를 따른다. */
export function activeRound(program: Program): ProgramRound {
  const rounds = programRounds(program)
  return rounds.find(r => !isRoundClosed(program, r) && !isRoundUpcoming(r))
    ?? rounds.find(r => !isRoundClosed(program, r)) ?? rounds[rounds.length - 1]
}

/** 신청을 받을 수 있는 차수가 하나도 없으면 마감이다. */
export function isProgramClosed(program: Program): boolean {
  return programRounds(program).every(round => isRoundClosed(program, round))
}

/** 열린 차수 없이 모든 차수가 접수 전이면 접수 예정이다. */
export function isProgramUpcoming(program: Program): boolean {
  return programRounds(program).every(isRoundUpcoming)
}

/** 학생에게 보이는 공고 상태 — 저장 상태에 「모집완료」(정원 참)를 더한 파생값이다. */
export type ProgramNoticeState = ProgramStatus | 'FULL'

/**
 * 학생에게 보이는 공고 상태 — 저장된 status 와 마감일이 어긋나면 마감일이 이긴다.
 * 담당자가 모집중인 채로 둔 지난 공고를 학생에게 열린 것처럼 보이면 안 된다.
 * 아직 접수 중인 차수가 모두 정원이 찼으면 「모집완료」다 — 취소가 생기면 다시 모집중이 되므로 저장하지 않고 신청 수에서 읽는다.
 * 관리 화면(ProgramManage)은 저장값을 그대로 쓴다 — 거기서는 담당자가 설정한 값이 사실이다.
 */
export function programNoticeState(program: Program): ProgramNoticeState {
  if (program.status !== 'RECRUITING') return program.status
  const open = programRounds(program).filter(round => !isRoundExpired(program, round))
  if (!open.length) return 'CLOSED'
  return open.every(isRoundFull) ? 'FULL' : 'RECRUITING'
}

/** 표시명 — 저장 상태는 code_item(PROGRAM_STATUS)이 정본이고, 파생값 「모집완료」만 여기서 붙인다. */
export function programNoticeStateLabel(state: ProgramNoticeState): string {
  return state === 'FULL' ? '모집완료' : programStatusLabel(state)
}

/** 모집 상태 필터 — 학생 목록의 버튼. 「마감」은 모집마감·종료를 함께 고른다. */
export const PROGRAM_STATE_FILTERS: { value: 'RECRUITING' | 'FULL' | 'CLOSED'; label: string; states: ProgramNoticeState[] }[] = [
  { value: 'RECRUITING', label: '모집중', states: ['RECRUITING'] },
  { value: 'FULL', label: '모집완료', states: ['FULL'] },
  { value: 'CLOSED', label: '마감', states: ['CLOSED', 'ENDED'] },
]

/**
 * 신청 마감까지 남은 날 — 'D-3' · 'D-day' · '마감'.
 * 마감일은 날짜만 있는 값이다. 'YYYY-MM-DD'를 그대로 Date 에 넣으면 UTC 자정으로
 * 읽혀 KST 에선 오늘 마감이 D-1 로 나온다 — 로컬 자정으로 고정해서 읽는다.
 * (채용공고의 jobDdayLabel 과 같은 규약 — 두 공고가 같은 날짜를 다르게 세면 안 된다)
 */
export function programDdayLabel(program: Pick<Program, 'status' | 'endDate' | 'endTime'>): string {
  if (program.status === 'ENDED') return '종료'
  if (program.endDate && program.endTime && Date.now() > new Date(`${program.endDate}T${program.endTime}+09:00`).getTime()) return '마감'
  if (!program.endDate) return '상시'
  const end = new Date(`${program.endDate.slice(0, 10)}T00:00:00`)
  if (Number.isNaN(end.getTime())) return program.endDate
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const diff = Math.ceil((end.getTime() - start.getTime()) / 86400000)
  if (diff < 0) return '마감'
  if (diff === 0) return 'D-day'
  return `D-${diff}`
}

/**
 * 프로그램 목록 조회(서버 페이징). 수천 건이 되면 화면은 스토어가 아니라 이쪽을 써야 한다.
 * 서버가 페이지를 잘라 주므로 필터·검색도 서버에서 끝난다.
 */
export async function queryPrograms(params: ListParams = {}): Promise<Paginated<Program>> {
  const query = queryString({
    page: params.page ?? 1, pageSize: params.pageSize ?? 20, q: params.q,
    category: params.filters?.category, status: params.filters?.status,
  })
  return api<Paginated<Program>>(`/programs?${query}`)
}

/** 상단고정(pinned) 우선 → 최신순 정렬. 목록 노출 시 이 순서를 사용한다. */
export function sortByPriority(list: Program[]): Program[] {
  return sortPrograms(list, 'recommended')
}

/** 목록 정렬 선택 — 추천순(상단고정 → 최신) · 최신순(등록일) · 마감임박순(신청 마감 가까운 순) · 인기순(유효 신청 많은 순). */
export type ProgramOrder = 'recommended' | 'latest' | 'deadline' | 'popular'

/** 학생·교직원 목록이 같은 정렬 선택지를 쓴다. */
export const PROGRAM_ORDERS: { value: ProgramOrder; label: string }[] = [
  { value: 'recommended', label: '추천순' },
  { value: 'latest', label: '최신순' },
  { value: 'deadline', label: '마감임박순' },
  { value: 'popular', label: '인기순' },
]

/**
 * 어느 정렬이든 마감·종료 공고는 신청을 받는 공고가 모두 나온 뒤에 둔다 — 상단고정 공고도 마감되면 내려간다.
 * 상단고정은 추천순에서만 먼저 둔다. 동률은 최신순.
 * 마감임박순은 신청 가능한 공고를 마감일 오름차순으로, 마감일 없는 상시 공고를 그 뒤에, 마감·종료 공고를 맨 뒤에 둔다.
 */
export function sortPrograms(list: Program[], order: ProgramOrder): Program[] {
  const deadline = (p: Program) => {
    const end = activeRound(p).endDate
    return isProgramClosed(p) ? '2' : end ? `0${end}` : '1'
  }
  const ended = (p: Program) => (['CLOSED', 'ENDED'].includes(programNoticeState(p)) ? 1 : 0)
  return [...list].sort((a, b) => {
    if (ended(a) !== ended(b)) return ended(a) - ended(b)
    if (order === 'recommended' && !!a.pinned !== !!b.pinned) return a.pinned ? -1 : 1
    if (order === 'deadline' && deadline(a) !== deadline(b)) return deadline(a).localeCompare(deadline(b))
    if (order === 'popular' && a.applyCount !== b.applyCount) return b.applyCount - a.applyCount
    return b.createdAt.localeCompare(a.createdAt)
  })
}

/** 상태별 카운트 (필터 배지용) */
export function countPrograms(): Record<ProgramStatus, number> & { total: number } {
  const list = getPrograms()
  return {
    total: list.length,
    RECRUITING: list.filter(p => p.status === 'RECRUITING').length,
    CLOSED: list.filter(p => p.status === 'CLOSED').length,
    ENDED: list.filter(p => p.status === 'ENDED').length,
  }
}

type ProgramInput = Omit<Program, 'id' | 'applicants' | 'applyCount' | 'createdAt' | 'version'>

/** 새 프로그램 등록 — id·createdAt 은 서버가 부여한다. */
export async function addProgram(input: ProgramInput): Promise<Program> {
  const program = await api<Program>('/programs', { method: 'POST', body: JSON.stringify(input) })
  await refreshProgram(program.id)
  return program
}

/** 프로그램 수정. 다른 담당자가 먼저 고쳤으면 서버가 409로 거절한다. */
export async function updateProgram(id: string, patch: Partial<ProgramInput>): Promise<void> {
  const current = getProgramById(id)
  if (!current) throw new Error('프로그램을 찾을 수 없습니다.')
  const rest = Object.fromEntries(Object.entries({ ...current, ...patch })
    .filter(([key]) => !['applicants', 'applyCount', 'createdAt', 'id', 'version'].includes(key)))
  await api(`/programs/${encodeURIComponent(id)}`, {
    method: 'PUT', body: JSON.stringify({ ...rest, expectedVersion: current.version }),
  })
  await refreshProgram(id)
}

/** 프로그램 삭제. 이수 결과가 남아 있으면 서버가 거절한다. */
export async function removeProgram(id: string): Promise<void> {
  await api(`/programs/${encodeURIComponent(id)}`, { method: 'DELETE' })
  dropProgram(id)
}

/** 신청자의 선발 상태 — 미지정이면 대기. 화면마다 다시 판단하지 않는다. */
export function selectionOf(applicant: ProgramApplicant): SelectionStatus {
  return applicant.selectionStatus ?? 'PENDING'
}

/** '선발자 관리' 목록 */
export function selectedApplicants(program: Program): ProgramApplicant[] {
  return program.applicants.filter(a => selectionOf(a) === 'SELECTED')
}

/** 신청자 다중 선발 상태변경 — '신청자 관리' 체크박스 다중선택의 일괄 상태변경. */
export async function setApplicantsStatus(
  programId: string,
  studentIds: string[],
  selectionStatus: SelectionStatus,
): Promise<void> {
  await api(`/programs/${encodeURIComponent(programId)}/applications/selection`, {
    method: 'POST', body: JSON.stringify({ studentIds, selection: selectionStatus }),
  })
  await refreshProgram(programId)
}

/**
 * 선발자 결과 일괄 변경 — '선발자 관리' 상태변경 select.
 * 삭제=행 제거, 불참=벌점 부여, 대기=선발 취소, 그 외=결과 설정.
 * 벌점 부여·회수는 서버가 같은 트랜잭션에서 한다.
 */
export async function setApplicantsOutcome(
  programId: string,
  studentIds: string[],
  action: SelectedAction,
): Promise<void> {
  const base = `/programs/${encodeURIComponent(programId)}/applications`
  if (action.remove) {
    await api(`${base}/remove`, { method: 'POST', body: JSON.stringify({ studentIds }) })
  } else if (action.selection) {
    await api(`${base}/selection`, {
      method: 'POST', body: JSON.stringify({ studentIds, selection: action.selection }),
    })
  } else {
    await api(`${base}/outcome`, {
      method: 'POST',
      body: JSON.stringify({ studentIds, outcome: action.outcome, absencePoints: action.points }),
    })
  }
  await refreshProgram(programId)
}

/**
 * 신청자 1명 추가 — 상담사가 신청자 관리에서 학생을 직접 넣는 경로.
 * 신청 시점 학적 스냅샷은 서버가 남긴다(CLAUDE.md 규칙 2).
 * 중복 신청은 서버가 409로 거절한다(규칙 5).
 */
export async function addApplicant(
  programId: string,
  student: { id: string; name: string; major: string },
  round = 1,
): Promise<void> {
  await api(`/programs/${encodeURIComponent(programId)}/applications`, {
    method: 'POST',
    headers: { 'Idempotency-Key': `add:${programId}:${student.id}:${round}` },
    body: JSON.stringify({ studentId: student.id, round }),
  })
  await refreshProgram(programId)
}

/** 엑셀(차수·학번)로 명단 등록 — 선발이면 이미 신청한 학생도 선발로 올린다. 행 오류는 UploadRejected 로 온다. */
export async function uploadApplicants(
  programId: string,
  file: File,
  selection: 'PENDING' | 'SELECTED',
): Promise<string> {
  const result = await uploadWorkbook<{ registered: number; skipped: number }>(
    `/programs/${encodeURIComponent(programId)}/applications/upload?selection=${selection}`, file)
  await refreshProgram(programId)
  return `${result.registered}명을 등록했습니다.${result.skipped ? ` 이미 등록된 ${result.skipped}명은 건너뛰었습니다.` : ''}`
}

/** 화면에 보이는 탭·차수의 신청 첨부파일을 zip 하나로 받는다. round 0 = 전체 차수. */
export function downloadApplicationFiles(program: Program, selected: boolean, round: number): Promise<void> {
  return downloadApiFile(
    `/programs/${encodeURIComponent(program.id)}/applications/files.zip?selected=${selected}&round=${round}`,
    `${program.title.replace(/[\\/:*?"<>|]/g, '_')}_첨부파일.zip`,
  )
}

/** 신청자 1명 삭제 (신청 취소). 노쇼 벌점이 있었다면 서버가 함께 회수한다. */
export async function removeApplicant(programId: string, studentId: string): Promise<void> {
  await api(`/programs/${encodeURIComponent(programId)}/applications/remove`, {
    method: 'POST', body: JSON.stringify({ studentIds: [studentId] }),
  })
  await refreshProgram(programId)
}

/** 학생 본인의 프로그램 신청 — 동의·지원동기를 함께 남긴다. */
export async function applyToProgram(
  programId: string,
    body: { routeCode: string; motive: string; consents: Record<string, string | boolean>; answers?: import('../../shared/programContent').ApplicationAnswers; round?: number },
): Promise<void> {
  await api(`/programs/${encodeURIComponent(programId)}/applications`, {
    method: 'POST',
    headers: { 'Idempotency-Key': `apply:${programId}:${Date.now()}` },
    body: JSON.stringify(body),
  })
  await refreshProgram(programId)
}

/** 학생 본인 신청 취소 — 선발된 신청은 서버가 409 로 거절한다(담당자에게 요청). 신청 행은 지우지 않고 취소로 남는다. */
export async function cancelMyProgramApplication(programId: string): Promise<void> {
  await api(`/programs/${encodeURIComponent(programId)}/applications/mine`, { method: 'DELETE' })
  await refreshProgram(programId)
}

/**
 * 신청자 출석 상태 변경. 노쇼로 바뀌면 벌점을 부여하고 해제하면 되돌린다 —
 * 판정과 기록은 서버가 한 트랜잭션에서 처리한다.
 */
export async function setAttendance(
  programId: string,
  studentId: string,
  attendance: AttendanceStatus,
): Promise<void> {
  await api(`/programs/${encodeURIComponent(programId)}/applications/${encodeURIComponent(studentId)}/attendance`, {
    method: 'PUT', body: JSON.stringify({ attendance }),
  })
  await refreshProgram(programId)
}

/** 프로그램 신청 통계 — 집계는 서버(SQL)가 한다(CLAUDE.md 규칙 10). */
export interface ProgramStat {
  id: string; title: string; category_code: string; status_code: string; capacity: number
  applied: number; selected: number; attended: number; completed: number; absent: number
}

export async function getProgramStatistics(): Promise<{
  summary: { programs: number; recruiting: number; capacity: number; applied: number; completed: number }
  programs: ProgramStat[]
}> {
  return api('/programs/statistics')
}

export { loadPrograms }
export type { Program, ProgramStatus, ProgramApplicant, AttendanceStatus, OutcomeStatus }

// ─────────────────────────────────────────────────────────────────────────
// 비교과 프로그램 스키마 (단일 소스) — Counsel_README §5-E
//
// 학생 화면 "비교과프로그램 신청"(src_v2/pages/growth/ProgramApply.tsx)의 공급 측.
// 상담사가 프로그램을 등록하고, 신청자·출석을 관리한다. 출석 '노쇼' 결과가
// 블랙리스트(벌점, §7 dc_penalty)와 연동된다.
// ─────────────────────────────────────────────────────────────────────────

import type { StudentType } from '../../../src_v2/data/careerProcess'
import type { RoadmapEntry } from '../../../src_v2/data/schema/roadmap'
import { codeItems, codeLabel, publishedSurveyForms } from '../../../shared/metadataStore'

/**
 * 프로그램 분류 — **DB 가 정본인 운영 코드**다(DB.md §8-5). 관리자 화면에서
 * 항목을 더할 수 있고, 표시명은 metadata 의 code_item 에서 온다.
 * 선택지는 활성 코드와 정렬 순서를 조회해 구성한다.
 */
export type ProgramCategory = string

export const programCategories = (): ProgramCategory[] => codeItems
  .filter(item => item.group_code === 'PROGRAM_CATEGORY' && item.is_active)
  .sort((a, b) => a.sort_order - b.sort_order)
  .map(item => item.code)

export const programMiddleCategories = (): string[] => codeItems
  .filter(item => item.group_code === 'PROGRAM_MIDDLE_CATEGORY' && item.is_active)
  .sort((a, b) => a.sort_order - b.sort_order)
  .map(item => item.code)

/** 프로그램 모집/운영 상태 — 앱이 값으로 분기하는 **구조 코드**다. */
export type ProgramStatus = 'RECRUITING' | 'CLOSED' | 'ENDED'

export const PROGRAM_STATUSES: ProgramStatus[] = ['RECRUITING', 'CLOSED', 'ENDED']

/** 신청자 선발 상태. 'SELECTED' 만 선발자 관리에 노출된다. */
export type SelectionStatus = 'PENDING' | 'SELECTED' | 'REJECTED' | 'CANCELLED'

/** 신청자 관리 상태변경 select box 순서 */
export const SELECTION_STATUSES: SelectionStatus[] = ['SELECTED', 'PENDING', 'REJECTED', 'CANCELLED']

/** 선발 후 이수 결과. 불참 벌점 tier 는 값이 아니라 별도 점수로 다룬다. */
export type OutcomeStatus = 'COMPLETED' | 'NOT_COMPLETED' | 'ATTENDED' | 'ABSENT'

/** 신청자별 출석 상태 — 'NO_SHOW' 가 블랙리스트 벌점 대상 */
export type AttendanceStatus = 'UNKNOWN' | 'PRESENT' | 'NO_SHOW'

// ── 표시명 ────────────────────────────────────────────────────────────────
// 라벨은 코드에 박지 않는다. DB 의 code_item 이 정본이고 metadata 로 실려 온다.
// 관리자가 분류 명칭을 고치면 배포 없이 화면이 따라간다.

export const categoryLabel = (code: string): string => codeLabel('PROGRAM_CATEGORY', code)
export const programStatusLabel = (code: string): string => codeLabel('PROGRAM_STATUS', code)
export const selectionLabel = (code: string): string => codeLabel('PROGRAM_SELECTION', code)
export const attendanceLabel = (code: string): string => codeLabel('PROGRAM_ATTENDANCE', code)
export const outcomeLabel = (code: string): string => codeLabel('PROGRAM_OUTCOME', code)

/**
 * 선발자 관리 상태변경 select 의 항목.
 * 'SELECTED'=결과만 해제(선발 유지), 'PENDING'=선발 취소(신청자 관리로 복귀),
 * 'REJECTED'=탈락(선착순 자동 선발자도 여기서 떨어뜨린다 — 신청자 관리에 탈락으로 남는다),
 * 'REMOVE'=신청 삭제. 불참은 벌점 tier 만큼 항목이 나뉜다
 * (2점은 현행에 없는 신설 tier다 — SPEC.md §7-8 `NOSHOW_2`).
 */
export interface SelectedAction {
  value: string
  label: string
  /** 남길 이수 결과. null 이면 결과를 지운다. */
  outcome: OutcomeStatus | null
  /** 불참 벌점 — 0 이면 벌점을 부과하지 않는다. */
  points: number
  /** 선발 상태를 함께 바꾸는 항목(결과 변경이 아니다). */
  selection: SelectionStatus | null
  remove: boolean
}

export function selectedActions(): SelectedAction[] {
  const absence = (points: number): SelectedAction => ({
    value: `ABSENT_${points}`, label: `${outcomeLabel('ABSENT')}(벌점${points}점)`,
    outcome: 'ABSENT', points, selection: null, remove: false,
  })
  return [
    { value: 'SELECTED', label: selectionLabel('SELECTED'), outcome: null, points: 0, selection: null, remove: false },
    { value: 'PENDING', label: selectionLabel('PENDING'), outcome: null, points: 0, selection: 'PENDING', remove: false },
    { value: 'REJECTED', label: selectionLabel('REJECTED'), outcome: null, points: 0, selection: 'REJECTED', remove: false },
    { value: 'COMPLETED', label: outcomeLabel('COMPLETED'), outcome: 'COMPLETED', points: 0, selection: null, remove: false },
    { value: 'NOT_COMPLETED', label: outcomeLabel('NOT_COMPLETED'), outcome: 'NOT_COMPLETED', points: 0, selection: null, remove: false },
    { value: 'ATTENDED', label: outcomeLabel('ATTENDED'), outcome: 'ATTENDED', points: 0, selection: null, remove: false },
    absence(1), absence(2), absence(3),
    { value: 'REMOVE', label: '삭제', outcome: null, points: 0, selection: null, remove: true },
  ]
}

// ── 조사 설정 (프로그램 개설 시 지정) ─────────────────────────────────────

/**
 * 이 프로그램이 붙잡은 설문지 — 프로그램은 개설 시점의 게시본을 평생 쓴다.
 * 그래서 수정 화면의 선택지는 최신 게시본이 아니라 이 버전을 따라야 한다.
 * 아직 개설 전(새 프로그램)이거나 붙잡은 버전을 못 찾으면 현재 게시본으로 돌아간다.
 */
export function pinnedSurveyForm(kind: 'COMPETENCY' | 'SATISFACTION', formId?: number | null) {
  const forms = publishedSurveyForms.filter(f => f.kind === kind)
  return forms.find(f => f.id === formId) ?? forms.find(f => f.isCurrent)
}

/**
 * 만족도 조사 문항 요약 — 그 프로그램이 붙잡은 만족도 설문지의 구성을 센다.
 * 문항 문장·척도의 정본은 코드관리(`SURVEY_ITEM`)이고, 어느 문항을 담을지는 설문지 관리가 정한다.
 */
export function satisfactionSurveySummary(formId?: number | null): { areas: number; scale: number; text: number } {
  const form = pinnedSurveyForm('SATISFACTION', formId)
  const codes = form?.areas.flatMap(area => area.items) ?? []
  const text = codes.filter(code => itemOf(code)?.payload.kind === 'TEXT').length
  return { areas: form?.areas.length ?? 0, scale: codes.length - text, text }
}

function itemOf(code: string) {
  return codeItems.find(i => i.group_code === 'SURVEY_ITEM' && i.code === code)
}

export interface CompetencySurveyGroup {
  code: 'CAREER' | 'JOB' | 'EMPLOY'
  label: string
  /** 이 중분류의 활성 문항 수 */
  itemCount: number
  areas: { key: string; label: string; itemCount: number }[]
}

const SURVEY_GROUP_LABEL: Record<CompetencySurveyGroup['code'], string> = { CAREER: '진로', JOB: '직무', EMPLOY: '취업' }

export function competencySurveyGroups(formId?: number | null): CompetencySurveyGroup[] {
  const form = pinnedSurveyForm('COMPETENCY', formId)
  return (Object.keys(SURVEY_GROUP_LABEL) as CompetencySurveyGroup['code'][]).map(code => {
    const mine = (form?.areas ?? [])
      .map(area => ({ area, meta: codeItems.find(i => i.group_code === 'SURVEY_AREA' && i.code === area.key) }))
      .filter(row => row.meta?.payload.group === code)
      .map(row => ({ key: row.area.key, label: row.meta?.label ?? row.area.key, itemCount: row.area.items.length }))
    return { code, label: SURVEY_GROUP_LABEL[code], itemCount: mine.reduce((n, a) => n + a.itemCount, 0), areas: mine }
  })
}

/** 프로그램 신청자 1명 */
export interface ProgramApplicant {
  applicationAnswers?: { question: import('../../../shared/programContent').ApplicationQuestion; value: string | string[]; files?: import('../../../shared/programContent').ProgramFile[] }[]
  studentNo?: string | null
  studentGrade?: number | null
  studentStatus?: import('../../../src_v2/data/students').EnrollmentStatus | null
  studentType?: StudentType | null
  /** 학생 id (StudentData.id) */
  studentId: string
  studentName: string
  studentMajor: string
  /** 신청 일시 (ISO 8601) */
  appliedAt: string
  /** 신청 취소 일시 (ISO 8601) — 아직 취소 전이면 없음.
   *  취소 처리 흐름은 미구현이고 신청자 관리 표에 칸만 노출한다. */
  canceledAt?: string
  /** 출석 상태 — 출석 체크 결과 */
  attendance: AttendanceStatus
  /** 차수 — 몇 차 모집/운영인지 (미지정이면 1차) */
  round?: number
  /** 선발 상태 — 미지정이면 '대기'. '선발'만 선발자 관리 페이지에 노출된다. */
  selectionStatus?: SelectionStatus
  /** 선발 확정 일시 (ISO 8601) — '선발'로 바뀐 시점. 학생 알림의 "언제"가 이 값이다.
   *  선발이 풀리면 함께 지운다(선발되지 않은 신청자에게 남아 있으면 안 된다). */
  selectedAt?: string
  /** 선발 후 결과 상태 — 선발자 관리에서 설정(수료/미수료/참석/불참). */
  outcomeStatus?: OutcomeStatus
  /** 불참 결과에 부과된 벌점 tier(0~3). */
  absencePoints?: number
  /** 이 학생의 누적 벌점 — 선발 판단용으로 서버가 함께 실어 준다. */
  penaltyTotal?: number
  /** 조사 제출 여부(O/X) — 목록 조회에서만 채워진다. */
  surveyPre?: boolean | null
  surveyPost?: boolean | null
  surveySatisfaction?: boolean | null
  /** 낙관적 잠금용 버전 */
  version?: number
}

/** 프로그램 담당자 1명 — 연락처는 프로그램마다 등록 화면에서 입력한다(전산원 교직원 뷰 연동 전). */
export interface ProgramManager {
  id: string
  name: string
  dept: string
  phone: string | null
}

/**
 * 차수 1건 — 같은 프로그램을 운영기간 안에 여러 번 연다(현행 EP_PRM_STEP).
 * 1차는 공고 자체의 칸이고, 서버의 `rounds` 에는 2차부터 온다(dc.program_round).
 * 학생은 차수 하나를 골라 신청하며 정원·선착순은 차수마다 따로다.
 */
export interface ProgramRound {
  round: number
  startDate: string
  startTime?: string | null
  endDate: string
  endTime?: string | null
  runStartDate?: string | null
  runStartTime?: string | null
  runEndDate?: string | null
  runEndTime?: string | null
  location: string
  capacity: number
  selectionCapacity?: number | null
  selectionMethod: 'FIRST_COME' | 'REVIEW'
  /** 서버 합계(읽기 전용) — 취소를 뺀 신청 수·선발 수 */
  applyCount?: number
  selectedCount?: number
  /** 등록자 이름·등록일(읽기 전용) */
  createdBy?: string | null
  createdAt?: string
}

/** 비교과 프로그램 1건 */
export interface Program {
  /** 2차부터의 차수. 총회차(sessions)는 1 + 이 길이로 서버가 맞춘다. */
  rounds?: ProgramRound[]
  noticeAt?: string | null
  startTime?: string | null
  endTime?: string | null
  runStartTime?: string | null
  runEndTime?: string | null
  applicationQuestions?: import('../../../shared/programContent').ApplicationQuestion[]
  attachments?: import('../../../shared/programContent').ProgramFile[]
  attachmentFileIds?: string[]
  id: string
  title: string
  /** 프로그램 내용 — 등록 화면의 평문 입력칸. 목록 카드·요약이 쓰는 짧은 소개다. */
  desc: string
  /**
   * 상세 내용 — 등록 화면의 리치에디터가 만든 **HTML**. 공고 하단에 그대로 펼친다.
   * desc 와 한 칸을 쓰면 둘 중 하나가 조용히 사라지므로 반드시 분리해서 둔다.
   * 붙여넣은 이미지는 이 HTML 안에 data URL 로 들어온다(파일 서버가 없다).
   */
  detail?: string
  category: ProgramCategory
  middleCategory?: string | null
  targetStatuses?: string[]
  targetGrades?: string[]
  /** CARE 7+ 분류 — 이 프로그램이 겨냥하는 6유형(T1~T6). 중복 선택 가능.
   *  유형 정의는 careerProcess(STUDENT_TYPE_MAP)가 단일 소스이므로 코드만 저장하고
   *  표시는 typeLabel()로 한다(한글 라벨을 값으로 쓰지 않는다). */
  careTypes?: StudentType[]
  /** 로드맵 편입 — NONE/RECOMMEND/REQUIRED. NONE 이 아니면 careTypes 유형 학생의
   *  IAP 실행 축에 칸이 1개 생긴다. 칸 완료는 이 프로그램 '수료' 시 자동. → PROCESS.md §6-4 */
  roadmapEntry?: RoadmapEntry
  /** 신청 시작일 (YYYY-MM-DD) */
  startDate: string
  /** 신청 마감일 (YYYY-MM-DD) */
  endDate: string
  /** 진행(운영) 기간 시작 (YYYY-MM-DD) */
  runStartDate?: string
  /** 진행(운영) 기간 종료 (YYYY-MM-DD) */
  runEndDate?: string
  /** 총 운영 회차 */
  sessions: number
  /** 담당자명 */
  manager: string
  managerIds?: string[]
  /** 담당자 이름·소속·연락처 — 서버가 실어 준다(학생은 교직원 명단이 없다). 연락처는 미입력이면 null. */
  managers?: ProgramManager[]
  /** 저장 요청 전용 — 담당자 id → 연락처. 생략하면 서버가 저장된 번호를 유지한다. */
  managerPhones?: Record<string, string>
  /** 회계년도 */
  fiscalYear: string
  /** 정원 */
  capacity: number
  /** 신청 순 자동 선발 / 심사 후 수동 선발. 기존 공고는 REVIEW로 보존된다. */
  selectionMethod?: 'FIRST_COME' | 'REVIEW'
  /** null은 기존 공고 호환: 모집 정원(capacity)을 선발 상한으로 사용한다. */
  selectionCapacity?: number | null
  /** 프로그램 썸네일 경로 */
  image?: string
  /** 진행 장소 */
  location: string
  status: ProgramStatus
  /** 상단 고정 — true면 등록일과 무관하게 목록 최상단에 우선 노출 */
  pinned?: boolean
  /** 만족도 조사 실시 여부 */
  satisfactionSurvey?: boolean
  /** 역량향상률 조사 실시 여부 */
  competencySurvey?: boolean
  /** 조사할 영역 키 목록 — 체크한 영역의 질문지만 활성화된다. 예: ['CAREER_1','JOB_3'] */
  competencyAreas?: string[]
  /** 선택한 게시 설문 버전. 해당 종류의 응답이 생기면 서버가 변경을 막는다. */
  competencyFormId?: number | null
  satisfactionFormId?: number | null
  /** 통계값 반영 — false면 통계 요청의 참가/수료 인원 집계에서 제외한다 */
  includeInStats?: boolean
  /** 참여 인증서 발급 여부 */
  certificateIssued?: boolean
  /** 수료시간(시간) — 참여인증서에 찍힌다. 205 전 공고는 null. */
  completionHours?: number | null
  /** 신청자 목록 (출석 포함) */
  applicants: ProgramApplicant[]
  /** 취소되지 않은 신청 수 — 서버 합계(학생은 신청자 명단 없이 인기순을 이 값으로 정렬한다) */
  applyCount: number
  /** 등록 일시 (ISO 8601) */
  createdAt: string
  /** 낙관적 잠금용 버전 — 저장 시 서버가 대조한다. */
  version?: number
}

/** 새 프로그램 폼 초기값 */
export function blankProgram(): Omit<Program, 'id' | 'applicants' | 'applyCount' | 'createdAt'> {
  return {
    title: '',
    desc: '',
    detail: '',
    category: 'CAREER',
    careTypes: [],
    roadmapEntry: 'NONE',
    startDate: '',
    endDate: '',
    runStartDate: '',
    runEndDate: '',
    sessions: 1,
    manager: '',
    fiscalYear: String(new Date().getFullYear()),
    capacity: 20,
    location: '',
    status: 'RECRUITING',
    pinned: false,
    satisfactionSurvey: true,
    competencySurvey: true,
    competencyAreas: [],
    includeInStats: true,
    certificateIssued: true,
  }
}

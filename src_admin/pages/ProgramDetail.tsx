import { studentDisplayName } from '../../shared/studentDisplayName'
import { downloadProgramCertificate } from '../../shared/programCertificate'
import {
  LuCheck, LuClipboardCheck, LuDownload,
  LuInfo, LuPaperclip, LuSend, LuTrash2, LuUpload,
  LuUser, LuUserCheck, LuUserPlus, LuUsers,
} from 'react-icons/lu'
import StudentDetailModal from '../components/StudentDetailModal'
import { getActiveUser } from '../data/staff'
import { useState } from 'react'
import type { CSSProperties } from 'react'
import { Link, useNavigate, useOutletContext } from 'react-router-dom'
import type { ProgramTabContext } from './ProgramShell'
import {
  updateProgram,
  removeProgram,
  setApplicantsStatus,
  setApplicantsOutcome,
  addApplicant,
  uploadApplicants,
  downloadApplicationFiles,
  selectionOf,
  selectedApplicants,
  programRounds,
} from '../data/programs'
import {
  PROGRAM_STATUSES, SELECTION_STATUSES, selectedActions,
  outcomeLabel, programStatusLabel, selectionLabel,
} from '../data/schema/program'
import { ROADMAP_ENTRY_LABEL } from '../../src_v2/data/schema/roadmap'
import type {
  ProgramStatus,
  SelectionStatus,
  SelectedAction,
} from '../data/schema/program'
import { collegeOf, enrollStatusClass, studentTypeClass } from '../data/studentRoster'
// 6유형 표시명은 단일소스에서 받는다 — 한글 리터럴을 화면에 박지 않는다.
import { typeLabel } from '../../src_v2/data/careerProcess'
import EmptyState from '../components/EmptyState'
import StudentPicker from '../components/StudentPicker'
import AdminModal from '../components/AdminModal'
import { StudentNoteButton, StudentNoteMark } from '../components/StudentNotes'
import { useStudentNoteCounts } from '../data/studentNotes'
import ProgramRosterUpload from '../components/ProgramRosterUpload'
import { downloadApiFile } from '../../shared/api'
import { downloadXlsx } from '../../shared/xlsx'
import { toRosterRows } from '../data/programExport'
import { applicantRates, programRates } from '../data/programRates'
import type { ProgramApplicant } from '../data/schema/program'
import { SURVEY_EXPORT_LABEL, downloadSurveyExport, type SurveyPhase } from '../../shared/surveyStore'

type Mode = 'applicants' | 'selected'

function fmtDateTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}.${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function selectionChipClass(status: SelectionStatus): string {
  switch (status) {
    case 'SELECTED': return 'admin-chip-ok'
    case 'REJECTED': return 'admin-chip-cancel'
    case 'CANCELLED': return 'admin-chip-done'
    default: return 'admin-chip-wait'
  }
}

/** 결과가 아직 없는 선발자는 '선발'로 읽는다(코드가 아니라 표시 상태다). */
function outcomeChipClass(outcome: string | undefined): string {
  if (outcome === 'COMPLETED' || outcome === 'ATTENDED' || outcome === undefined) return 'admin-chip-ok'
  if (outcome === 'NOT_COMPLETED') return 'admin-chip-done'
  if (outcome === 'ABSENT') return 'admin-chip-cancel'
  return 'admin-chip-wait'
}

/** 비율 한 개를 원형 그래프로 보이는 정사각형 카드. */
function RateCard({ label, rate, detail, tone }: { label: string; rate: number; detail: string; tone: 'info' | 'success' | 'danger' }) {
  return (
    <div className="admin-program-rate-card">
      <span className="admin-program-rate-label">{label}</span>
      <div className={`admin-program-rate-ring ${tone}`} style={{ '--rate': `${rate}%` } as CSSProperties}>
        <strong>{rate}%</strong>
      </div>
      <small>{detail}</small>
    </div>
  )
}

/**
 * 신청자·선발자 표의 줄바꿈(2026-12-15 사용자 지시) — 학과명은 10글자마다,
 * 대학명은 앞 5글자 뒤에서 한 번만 바꾼다(「글로컬첨단 / 과학기술대학」 — 끝 한 글자만 따로 떨어지지 않게).
 */
function wrapEvery(text: string | null | undefined, n: number, once = false) {
  if (!text) return text
  if (once) {
    const chars = Array.from(text)
    return chars.length > n ? <span className="admin-major-wrap">{chars.slice(0, n).join('') + '\n' + chars.slice(n).join('')}</span> : text
  }
  const parts = Array.from(text).reduce<string[]>((acc, ch, i) => {
    if (i % n === 0) acc.push('')
    acc[acc.length - 1] += ch
    return acc
  }, [])
  // 셀이 flex column 이라 조각마다 요소를 두면 줄 간격(gap)이 벌어진다 — 한 덩어리 안에서 줄을 바꾼다.
  return <span className="admin-major-wrap">{parts.join('\n')}</span>
}

export default function ProgramDetail({ mode }: { mode: Mode }) {
  const navigate = useNavigate()

  // localStorage 단일소스. 프로그램 1건은 셸이 소유한다 — 변경 후 refresh() 하면
  // 셸이 다시 읽어 이 목록과 탭 카운트가 같이 갱신된다.
  const { program, refresh } = useOutletContext<ProgramTabContext>()

  const [status, setStatus] = useState<ProgramStatus | ''>(program.status)
  const [checked, setChecked] = useState<Set<string>>(new Set())
  const [bulkValue, setBulkValue] = useState<string>('SELECTED')
  const [picking, setPicking] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [downloadingFiles, setDownloadingFiles] = useState(false)
  const [exporting, setExporting] = useState<SurveyPhase | null>(null)
  const [answerApplicant, setAnswerApplicant] = useState<ProgramApplicant | null>(null)
  const [answerError, setAnswerError] = useState('')
  // 특이사항 메모(206) — 메모가 있는 학생만 이름 아래 표시, 누르면 메모 내용 팝업.

  // 신청자/선발자 페이지 전환 시 선택 초기화
  const [checkedMode, setCheckedMode] = useState(mode)
  if (checkedMode !== mode) { setCheckedMode(mode); setChecked(new Set()) }

  // 차수가 여럿이면 차수별로 본다(0 = 전체). 학생 추가는 고른 차수로 들어간다.
  const rounds = programRounds(program)
  const [roundFilter, setRoundFilter] = useState(0)
  const inRound = (a: ProgramApplicant) => roundFilter === 0 || (a.round ?? 1) === roundFilter
  const applicants = program.applicants
  const selectedList = selectedApplicants(program)
  // 신청자 관리는 상태(대기·선발·탈락·취소)와 관계없이 전체 신청을 보여 준다 — 선발돼도 남는다(2026-11-26, 운영 화면과 같다).
  const currentList = (mode === 'applicants' ? applicants : selectedList).filter(inRound)
  const noteCounts = useStudentNoteCounts(applicants.map(a => a.studentId))
  // 이름을 누르면 학생 상세정보 모달(2026-12-15 사용자 지시).
  const [infoId, setInfoId] = useState<string | null>(null)
  const addRound = rounds.length === 1 ? 1 : roundFilter
  const listLabel = mode === 'applicants' ? '신청자' : '선발자'
  const rates = programRates(selectedList)
  const applyRates = applicantRates(applicants)
  const hasFiles = currentList.some(a => a.applicationAnswers?.some(answer => answer.files?.length))

  const waitingCount = applicants.filter(a => selectionOf(a) === 'PENDING').length
  const rejectedCount = applicants.filter(a => selectionOf(a) === 'REJECTED').length

  const allChecked = currentList.length > 0 && currentList.every(a => checked.has(a.studentId))
  // 표시명은 metadata 에서 온다 — 관리자가 라벨을 고치면 이 select 가 따라간다.
  const bulkOptions: { value: string; label: string }[] = mode === 'applicants'
    ? SELECTION_STATUSES.map(value => ({ value, label: selectionLabel(value) }))
    : selectedActions().map(a => ({ value: a.value, label: a.label }))

  const toggleCheck = (studentId: string) => {
    setChecked(prev => {
      const next = new Set(prev)
      if (next.has(studentId)) next.delete(studentId)
      else next.add(studentId)
      return next
    })
  }

  const toggleAll = () => {
    setChecked(allChecked ? new Set() : new Set(currentList.map(a => a.studentId)))
  }

  /** 서버가 거절하면 사유를 그대로 띄운다 — 저장된 척 넘어가면 화면과 DB 가 어긋난다. */
  const run = (work: Promise<unknown>, after?: () => void) => {
    work.then(() => { refresh(); after?.() })
      .catch((error: unknown) =>
        window.alert(error instanceof Error ? error.message : '처리하지 못했습니다.'))
  }

  const applyBulk = () => {
    if (checked.size === 0) return
    const ids = [...checked]
    const work = mode === 'applicants'
      ? setApplicantsStatus(program.id, ids, bulkValue as SelectionStatus)
      : setApplicantsOutcome(program.id, ids, selectedActions().find(a => a.value === bulkValue) as SelectedAction)
    setChecked(new Set())
    run(work)
  }

  const handleStatusSave = () => {
    if (!status || status === program.status) return
    run(updateProgram(program.id, { status }))
  }

  // 실시하는 조사만 내려받기 버튼을 둔다 — 만족도 | 사전 | 사후 (탭 순서와 같다)
  const exportPhases: SurveyPhase[] = [
    ...(program.satisfactionSurvey ? ['SATISFACTION' as const] : []),
    ...(program.competencySurvey ? ['PRE' as const, 'POST' as const] : []),
  ]

  /** 조사 결과 엑셀 — 파일은 서버가 만든다. 실패 사유는 alert 로 남긴다. */
  const handleExport = (phase: SurveyPhase) => {
    setExporting(phase)
    downloadSurveyExport(program.id, program.title, phase)
      .catch((error: unknown) =>
        window.alert(error instanceof Error ? error.message : '엑셀을 내려받지 못했습니다.'))
      .finally(() => setExporting(null))
  }

  /** 명단은 지금 보고 있는 탭·차수의 목록이다. */
  const downloadRoster = () => {
    const title = program.title.replace(/[\\/:*?"<>|]/g, '_')
    downloadXlsx(`${title}_${listLabel}명단.xlsx`, toRosterRows(program, currentList))
  }

  const handleDownloadFiles = () => {
    setDownloadingFiles(true)
    downloadApplicationFiles(program, mode === 'selected', roundFilter)
      .catch((error: unknown) =>
        window.alert(error instanceof Error ? error.message : '첨부파일을 내려받지 못했습니다.'))
      .finally(() => setDownloadingFiles(false))
  }

  const handleDeleteProgram = () => {
    if (!window.confirm(`'${program.title}' 프로그램을 삭제할까요? 신청자·출석 기록도 함께 사라집니다.`)) return
    removeProgram(program.id)
      .then(() => navigate('/programs/manage'))
      .catch((error: unknown) =>
        window.alert(error instanceof Error ? error.message : '삭제하지 못했습니다.'))
  }

  return (
    <>
      {/* 신청/선발 요약 + 모집상태 변경 */}
      <section className="admin-card">
        <div className="admin-card-head">
          <h2><LuClipboardCheck /> 신청 현황</h2>
        </div>
        <div className="admin-program-summary">
          {/* 두 탭 모두 원형 그래프 2개 + 인원 카드 4개 — 신청자 관리는 취소율·선발율, 선발자 관리는 참여율·이수율 */}
          <div className="admin-program-rates">
            {mode === 'selected' ? <>
              <RateCard label="참여율" rate={rates.participationRate} detail={`참여 ${rates.participants} / 선발 ${rates.selected}명`} tone="info" />
              <RateCard label="이수율" rate={rates.completionRate} detail={`수료 ${rates.completed} / 수료+미수료 ${rates.participants}명`} tone="success" />
            </> : <>
              <RateCard label="취소율" rate={applyRates.cancelRate} detail={`취소 ${applyRates.cancelled} / 신청 ${applyRates.total}명`} tone="danger" />
              <RateCard label="선발율" rate={applyRates.selectionRate} detail={`선발 ${applyRates.selected} / 신청 ${applyRates.total}명`} tone="success" />
            </>}
          </div>
          <div className="admin-program-summary-main">
            <div className="admin-stat-grid compact">
              <div className="admin-stat-card">
                <div className="admin-stat-body">
                  <span className="admin-stat-label">신청자</span>
                  <span className="admin-stat-value">{applicants.length}<em>명</em></span>
                </div>
              </div>
              <div className="admin-stat-card">
                <div className="admin-stat-body">
                  <span className="admin-stat-label">선발</span>
                  <span className="admin-stat-value">{selectedList.length}<em>명</em></span>
                </div>
              </div>
              <div className="admin-stat-card">
                <div className="admin-stat-body">
                  <span className="admin-stat-label">대기</span>
                  <span className="admin-stat-value">{waitingCount}<em>명</em></span>
                </div>
              </div>
              <div className="admin-stat-card">
                <div className="admin-stat-body">
                  <span className="admin-stat-label">탈락</span>
                  <span className="admin-stat-value">{rejectedCount}<em>명</em></span>
                </div>
              </div>
              {/* 특이사항 메모(206)가 있는 학생 수 — 신청자 관리는 신청자 전체, 선발자 관리는 선발된 학생만(2026-12-15).
                  목록의 「메모 N」 표시와 같은 집계(summary 1회)를 센다. */}
              <div className="admin-stat-card">
                <div className="admin-stat-body">
                  <span className="admin-stat-label">특이사항</span>
                  <span className="admin-stat-value">{(mode === 'selected' ? selectedList : applicants).filter(a => noteCounts[a.studentId]).length}<em>명</em></span>
                </div>
              </div>
            </div>

            <div className="admin-program-status-row">
              <label className="admin-select">
                <select aria-label="모집 상태" value={status} onChange={e => setStatus(e.target.value as ProgramStatus)}>
                  {PROGRAM_STATUSES.map(s => (
                    <option key={s} value={s}>{programStatusLabel(s)}</option>
                  ))}
                </select>
              </label>
              <button
                className="admin-btn admin-btn-ghost sm"
                disabled={!status || status === program.status}
                onClick={handleStatusSave}
              >
                <LuCheck /> 상태 저장
              </button>
            </div>

            <div className="admin-program-status-row">
              {/* SMS 발송 기능은 아직 없다 — 버튼 자리만 둔다. */}
              <button type="button" className="admin-btn admin-btn-ghost sm"><LuSend /> SMS전송</button>
              <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setUploading(true)}>
                <LuUpload /> 엑셀 업로드
              </button>
              <button type="button" className="admin-btn admin-btn-ghost sm" disabled={currentList.length === 0} onClick={downloadRoster}>
                <LuDownload /> 명단 다운로드
              </button>
              <button type="button" className="admin-btn admin-btn-ghost sm" disabled={addRound === 0}
                      title={addRound === 0 ? '학생을 넣을 차수를 먼저 고르세요.' : undefined} onClick={() => setPicking(true)}>
                <LuUserPlus /> {rounds.length > 1 && addRound ? `${addRound}차에 학생 추가` : '학생 추가'}
              </button>
              <button type="button" className="admin-btn admin-btn-ghost sm" disabled={!hasFiles || downloadingFiles}
                      title={hasFiles ? undefined : '내려받을 첨부파일이 없습니다.'} onClick={handleDownloadFiles}>
                <LuPaperclip /> {downloadingFiles ? '압축 중…' : '첨부파일 다운로드'}
              </button>
            </div>

            <div className="admin-program-status-row">
              {mode === 'selected' && exportPhases.map(phase => (
                <button key={phase} type="button" className="admin-btn admin-btn-ghost sm"
                        disabled={exporting !== null} onClick={() => handleExport(phase)}>
                  <LuDownload /> {exporting === phase ? '엑셀 생성 중…' : `${SURVEY_EXPORT_LABEL[phase]} 결과 엑셀`}
                </button>
              ))}
              <button className="admin-btn admin-btn-danger-ghost sm" onClick={handleDeleteProgram}>
                <LuTrash2 /> 프로그램 삭제
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* 신청자 관리 / 선발자 관리 표 */}
      <section className="admin-card">
        <div className="admin-card-head">
          <h2>
            {mode === 'applicants' ? <><LuUsers /> 신청자 관리</> : <><LuUserCheck /> 선발자 관리</>}
          </h2>
          <div className="admin-card-actions">
            {rounds.length > 1 && (
              <label className="admin-select">
                <span>차수</span>
                <select value={roundFilter} onChange={e => { setRoundFilter(Number(e.target.value)); setChecked(new Set()) }}>
                  <option value={0}>전체</option>
                  {rounds.map(r => <option key={r.round} value={r.round}>{r.round}차</option>)}
                </select>
              </label>
            )}
          </div>
        </div>

        {checked.size > 0 && (
          <div className="admin-bulkbar">
            <span className="admin-bulkbar-count"><strong>{checked.size}</strong>명 선택됨</span>
            <select
              className="admin-bulk-select"
              value={bulkValue}
              onChange={e => setBulkValue(e.target.value)}
              aria-label="변경할 상태"
            >
              {bulkOptions.map(o => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
            <button type="button" className="admin-btn admin-btn-primary sm" onClick={applyBulk}>
              <LuCheck /> 상태변경
            </button>
          </div>
        )}

        {currentList.length === 0 ? (
          <EmptyState
            icon={LuUser}
            message={
              mode !== 'applicants'
                ? '아직 선발된 학생이 없습니다. 신청자 관리에서 학생을 체크한 뒤 상태를 선발로 변경하세요.'
                : applicants.length === 0
                  ? '아직 신청자가 없습니다.'
                  : '선발을 기다리는 신청자가 없습니다. 선발한 학생은 선발자 관리 탭에 있습니다.'
            }
          />
        ) : (
          <div className={`admin-roster admin-participant-roster admin-applicant-mgmt-roster${mode === 'applicants' ? ' has-cancel-col' : ' has-survey-cols'}`}>
            <div className="admin-roster-head">
              <span className="admin-check-cell">
                <input type="checkbox" checked={allChecked} onChange={toggleAll} aria-label="전체 선택" />
              </span>
              <span>번호</span>
              <span>차수</span>
              <span>이름</span>
              <span>학번</span>
              <span>대학</span>
              <span>학과</span>
              <span>진단유형</span>
              <span>학년</span>
              <span>학적구분</span>
              <span>상태</span>
              <span>신청일</span>
              {mode === 'applicants' && <span>취소일</span>}
              <span>추가정보·첨부</span>
              <span>벌점</span>
              {mode === 'selected' && <><span>만족도조사</span><span>사전</span><span>사후</span></>}
              <span>메모</span>
            </div>
            {currentList.map((a, index) => {
              const name = a.studentName
              const studentNo = a.studentNo ?? a.studentId
              const major = a.studentMajor
              const grade = a.studentGrade
              const enroll = a.studentStatus
              const studentType = a.studentType
              // 누적 벌점 — 선발 판단에 쓰라고 서버가 신청자 행에 실어 준다.
              const penalty = a.penaltyTotal ?? 0
              const label = mode === 'applicants'
                ? selectionLabel(selectionOf(a))
                : (a.outcomeStatus ? outcomeLabel(a.outcomeStatus) : selectionLabel('SELECTED'))
              const chipCls = mode === 'applicants'
                ? selectionChipClass(selectionOf(a))
                : outcomeChipClass(a.outcomeStatus)
              return (
                <div key={a.studentId} className="admin-roster-row admin-participant-row">
                  <span className="admin-roster-cell admin-check-cell">
                    <input
                      type="checkbox"
                      checked={checked.has(a.studentId)}
                      onChange={() => toggleCheck(a.studentId)}
                      aria-label={`${studentDisplayName(name, a.studentId)} 선택`}
                    />
                  </span>
                  <span className="admin-roster-cell">{index + 1}</span>
                  <span className="admin-roster-cell">{a.round ?? 1}차</span>
                  <span className="admin-roster-cell admin-name-cell">
                    <button type="button" className="admin-name-fixed admin-name-link" onClick={() => setInfoId(a.studentId)}>
                      {studentDisplayName(name, a.studentId)}
                    </button>
                    <StudentNoteMark studentId={a.studentId} studentName={studentDisplayName(name, a.studentId)} count={noteCounts[a.studentId]} />
                  </span>
                  <span className="admin-roster-cell">{studentNo}</span>
                  <span className="admin-roster-cell">{wrapEvery(collegeOf(major), 5, true)}</span>
                  <span className="admin-roster-cell">{wrapEvery(major, 10)}</span>
                  <span className="admin-roster-cell">
                    {studentType
                      ? <span className={studentTypeClass(studentType)}>{typeLabel(studentType)}</span>
                      : <small>—</small>}
                  </span>
                  <span className="admin-roster-cell">{grade ? `${grade}학년` : '—'}</span>
                  <span className="admin-roster-cell">
                    {enroll ? <span className={enrollStatusClass(enroll)}>{enroll}</span> : <small>—</small>}
                  </span>
                  <span className="admin-roster-cell">
                    <span className={`admin-chip ${chipCls}`}>{label}</span>
                    {/* 수료자 참여인증서 — 처음 받을 때 서버가 번호를 매기고, 다시 받으면 같은 증서다. */}
                    {mode === 'selected' && a.outcomeStatus === 'COMPLETED' && program.certificateIssued !== false && (
                      <button type="button" className="admin-btn sm" aria-label={`${name} 참여인증서 내려받기`}
                        onClick={() => downloadProgramCertificate(program.id, a.studentId).catch((e: unknown) => window.alert(e instanceof Error ? e.message : '인증서를 내려받지 못했습니다.'))}>
                        인증서
                      </button>
                    )}
                  </span>
                  <span className="admin-roster-cell"><small>{fmtDateTime(a.appliedAt)}</small></span>
                  {mode === 'applicants' && (
                    <span className="admin-roster-cell">
                      {a.canceledAt ? <small>{fmtDateTime(a.canceledAt)}</small> : <small>—</small>}
                    </span>
                  )}
                  <span className="admin-roster-cell admin-attach-cell">{a.applicationAnswers?.length
                    ? <button type="button" className="admin-btn sm" onClick={() => { setAnswerError(''); setAnswerApplicant(a) }} aria-label={`${name} 추가정보 보기`}><LuPaperclip /> 보기</button>
                    : <span title="추가정보 없음">—</span>}</span>
                  <span className="admin-roster-cell">
                    {penalty > 0
                      ? <span className="admin-chip admin-chip-penalty">{penalty}점</span>
                      : <small>—</small>}
                  </span>
                  {/* 조사 제출 O/X — 실시하지 않는 조사는 '—' */}
                  {mode === 'selected' && ([
                    [program.satisfactionSurvey, a.surveySatisfaction],
                    [program.competencySurvey, a.surveyPre],
                    [program.competencySurvey, a.surveyPost],
                  ] as const).map(([enabled, done], k) => (
                    <span key={k} className="admin-roster-cell">
                      {enabled ? <em className={`admin-ox${done ? ' on' : ''}`}>{done ? 'O' : 'X'}</em> : <small>—</small>}
                    </span>
                  ))}
                  <span className="admin-roster-cell">
                    <StudentNoteButton studentId={a.studentId} studentName={studentDisplayName(name, a.studentId)}
                      context={{ sourceCode: mode === 'applicants' ? 'PROGRAM_APPLICANT' : 'PROGRAM_SELECTED', sourceRef: program.id, sourceLabel: program.title }} />
                  </span>
                </div>
              )
            })}
          </div>
        )}

        {mode === 'selected' && selectedList.length > 0 && (
          <div className="admin-editor-hint">
            <LuInfo />
            {/* 안내문은 한 덩어리로 감싼다 — 힌트가 flex row라 인라인 요소가 각각 flex item이 되면 문장이 조각난다. */}
            <span>
              상태를 <strong>불참(벌점1점/2점/3점)</strong>으로 변경하면 해당 학생에게 벌점이 부여되어 <Link to="/programs/blacklist" className="admin-inline-link">블랙리스트</Link>에 반영됩니다. 참석·수료 등으로 되돌리면 벌점이 회수됩니다.
              {program.roadmapEntry && program.roadmapEntry !== 'NONE' && (
                <>
                  {' '}이 프로그램은 <strong>로드맵 편입({ROADMAP_ENTRY_LABEL[program.roadmapEntry]})</strong> 상태입니다 —
                  <strong> 수료</strong>로 변경하면 해당 학생의 <strong>IAP 실행</strong> 칸이 완료 처리되어 이행률이 오릅니다. 선발·출석만으로는 완료되지 않습니다.
                </>
              )}
            </span>
          </div>
        )}
      </section>

      {/* 신청자 직접 추가 — 집단상담 참여자 추가와 같은 학생 검색 피커를 쓴다. */}
      {infoId && <StudentDetailModal studentId={infoId} role={getActiveUser().role} onClose={() => setInfoId(null)} />}
      {answerApplicant && <AdminModal title={`${answerApplicant.studentName} · 신청 시 추가정보`} onClose={() => setAnswerApplicant(null)}>
        {answerApplicant.applicationAnswers?.map(answer => <section key={answer.question.id}>
          <h3>{answer.question.question}</h3>
          {answer.question.type === 'FILE' ? answer.files?.map(file => <p key={file.id}><button type="button" className="admin-btn" onClick={() => {
            void downloadApiFile(`/program-files/${encodeURIComponent(file.id)}`, file.name).catch((error: unknown) => setAnswerError(error instanceof Error ? error.message : '다운로드 실패'))
          }}>{file.name}</button></p>) : <p>{Array.isArray(answer.value) ? answer.value.join(', ') : answer.question.type === 'CONSENT' ? (answer.value === 'yes' ? '동의' : '미동의') : answer.value}</p>}
        </section>)}
        {answerError && <p role="alert">{answerError}</p>}
      </AdminModal>}
      {picking && (
        <StudentPicker
          title={mode === 'applicants' ? '신청 학생 추가' : '선발 학생 추가'}
          excludeIds={applicants.map(a => a.studentId)}
          onClose={() => setPicking(false)}
          onPick={student => {
            const added = addApplicant(program.id, { id: student.id, name: student.name, major: student.major }, addRound)
            // 선발자 관리에서 넣은 학생은 신청자 탭으로 가지 않고 바로 선발로 올린다.
            run(mode === 'selected' ? added.then(() => setApplicantsStatus(program.id, [student.id], 'SELECTED')) : added)
          }}
        />
      )}
      {uploading && (
        <ProgramRosterUpload
          title={`비교과프로그램관리 ${listLabel} 엑셀업로드`}
          templateName={`비교과_${listLabel}_업로드_양식.xlsx`}
          upload={file => uploadApplicants(program.id, file, mode === 'selected' ? 'SELECTED' : 'PENDING')}
          onDone={refresh}
          onClose={() => setUploading(false)}
        />
      )}
    </>
  )
}

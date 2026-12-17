import { studentDisplayName } from '../../shared/studentDisplayName'
import { ApiError, api } from '../../shared/api'
import type { QuestDashboard, QuestPeriod } from '../../shared/quests'
import { loadStudentProfile } from '../../shared/profileStore'
import { loadPrograms } from '../../shared/programStore'
import type { CSSProperties, ReactNode } from 'react'
import { fetchAcademicStudentDetail, academicStudentStats, type AcademicStudentDetail } from '../data/academicStudents'
import type { IconType } from 'react-icons'
import {
  LuArrowRight, LuBoxes, LuBriefcase, LuChartColumn, LuChartLine,
  LuCircleDot, LuClipboardCheck, LuFolderOpen, LuFrown, LuGraduationCap, LuIdCard,
  LuMessagesSquare, LuPencilRuler, LuRoute, LuRotateCw, LuSprout,
  LuCheck, LuStar, LuX,
} from 'react-icons/lu'
import { StudentNoteToggle } from './StudentNotes'
import { useEffect, useMemo, useState } from 'react'
import { loadStudentDiagnoses } from '../../shared/diagnosisStore'
import type { StaffRole } from '../data/schema/staff'
import { attendanceLabel, categoryLabel, outcomeLabel, selectionLabel } from '../data/schema/program'
import { STUDENTS, getCounselOwnerById, getStudentType, getStudentTypeMeta } from '../../src_v2/data/students'
import type { StudentData } from '../../src_v2/data/students'
import { STUDENT_TYPE_MAP, areaOf, typeLabel } from '../../src_v2/data/careerProcess'
import GrowthLoadNotice from '../../shared/GrowthLoadNotice'
import { academicMajorText, growthEntries, growthSpecDetail, growthState, type GrowthAcademicMajor, type GrowthKind } from '../../shared/growthStore'
import { CATEGORY_LABEL, loadJournalEntries } from '../../src_v2/data/growthJournal'
import { loadRosterStudent, rosterStudentOf, enrollStatusClass, studentTypeClass } from '../data/studentRoster'
import type { RosterStudent } from '../data/studentRoster'
import {
  getCareerJourney, getCounselOverview, getStudentStatCards, getDiagnosisCards,
  getGoalPlan, getRoadmapProgress, getStudentPrograms,
  type DiagnosisCard,
} from '../data/studentDetail'
import { getStarTrack, STAR_TRACK_LABEL, STAR_TRACK_META } from '../../src_v2/data/starTrack'
import DiagnosisResultReport from '../../src_v2/components/DiagnosisResultReport'
import DiagnosisAttemptSelect from '../../shared/DiagnosisAttemptSelect'
import DiagnosisHistory from '../../shared/DiagnosisHistory'
import { useDiagnosisHistory } from '../../shared/useDiagnosisHistory'
import RoadmapAxisBoard from '../../src_v2/components/RoadmapAxisBoard'
import CareerJourneyCard from '../../src_v2/components/CareerJourneyCard'
import AttendanceWeek, { attendanceWeek } from '../../src_v2/components/AttendanceWeek'
// 5대 핵심역량은 학생 홈과 같은 공용 패널을 쓴다(2026-12-01) — 점수·목표·레이더가 한 벌이다.
import CoreCompetencyPanel from '../../src_v2/components/CoreCompetencyPanel'
// 포트폴리오 탭은 학생 이력서 화면을 그대로 쓴다 — 값도 같은 단일소스에서 읽는다.
import PortfolioSheet from '../../shared/PortfolioSheet'
import ProtectedImage from '../../shared/ProtectedImage'
import { loadRepresentativePortfolio } from '../../shared/portfolioStore'
import type { PortfolioDetail } from '../../shared/portfolioStore'
import { hasStudentCache, revalidateStudent } from '../../shared/studentCache'
import { useGrowth } from '../../shared/useRoadmapStore'
import StarRoadmapCard from '../../src_v2/components/StarRoadmapCard'
import QuestGrowthChart from '../../src_v2/components/QuestGrowthChart'
import StudentStatCards from '../../src_v2/components/StudentStatCards'
import EmptyState from './EmptyState'
import { PageTitle } from './PageCrumb'
// 로드맵 생성은 상담사 전용 작업 화면이라 학생 포털과 코드를 공유하지 않는다.
import RoadmapCreatePanel from './RoadmapCreatePanel'
import { useRoadmap, useStore } from '../../shared/useRoadmapStore'
import { roadmapEnvelope, undoGeneratedPlan } from '../../shared/roadmapStore'
import { useAsyncAction } from '../../shared/useAsyncAction'
import { confirmRoadmap } from '../data/roadmapOverrides'
// 편집은 편집 페이지와 같은 본문을 쓴다 — 상담 중에 상세를 열어 둔 채로 고친다.
import RoadmapEditorPanel from './RoadmapEditorPanel'
import { getActiveCounselor } from '../data/counselors'
import './StudentDetailView.css'
import AiCommentCard from '../../shared/AiCommentCard'

// ─────────────────────────────────────────────────────────────────────────
// 학생 상세 정보 공유 뷰 — 상담사 학생관리 페이지 / 조교·교수 '보기' 모달이 공유한다.
// (수정 시 이 파일만 고치면 세 화면 모두 반영 — 화면별 복붙 금지)
//   - studentId: 조회 대상    - role: 열람 권한(career=편집·전탭 / psych=제한 / professor·assistant=읽기 전용 전탭)
//   - headerAction: 헤더 우측 슬롯(페이지=목록 버튼, 모달=생략)
//
// 카드 마크업·클래스는 시안 stu_v1.html 을 그대로 따른다(스타일은 StudentDetailView.css).
// ⚠ 값은 전부 데이터층(../data/studentDetail)에서 온다 — 화면에서 집계·리터럴 금지.
// ─────────────────────────────────────────────────────────────────────────

// 로드맵 phase 아이콘: src_v2 학생 JSON은 fa- 문자열을 담으므로(스코프 밖),
// admin 레이어에서 Lucide 컴포넌트로 매핑한다 (dashboard STAT_ICONS 패턴 동일).
const PHASE_ICONS: Record<string, IconType> = {
  'fa-clipboard-check': LuClipboardCheck,
  'fa-comments': LuMessagesSquare,
  'fa-route': LuRoute,
  'fa-chart-line': LuChartLine,
  'fa-briefcase': LuBriefcase,
  'fa-rotate': LuRotateCw,
}

export type TabKey = 'basic' | 'diagnosis' | 'counsel' | 'roadmap' | 'program' | 'gap' | 'growth' | 'portfolio' | 'star'

interface TabDef {
  key: TabKey
  label: string
  icon: IconType
  /** 심리상담사(psych)에게도 노출되는 탭인지 (README §2 제한 열람) */
  psychAllowed: boolean
}

const TABS: TabDef[] = [
  // 학적 기본값(단과대학·학과·전공·학년·학적·졸업·평점) — 현행 포트폴리오 화면처럼 첫 탭에 둔다.
  { key: 'basic', label: '기본사항', icon: LuIdCard, psychAllowed: true },
  { key: 'diagnosis', label: '진단·유형', icon: LuClipboardCheck, psychAllowed: true },
  { key: 'counsel', label: '상담', icon: LuMessagesSquare, psychAllowed: true },
  { key: 'roadmap', label: '로드맵 진행', icon: LuRoute, psychAllowed: false },
  { key: 'program', label: '비교과 프로그램', icon: LuBoxes, psychAllowed: false },
  { key: 'gap', label: '역량 GAP', icon: LuChartColumn, psychAllowed: false },
  { key: 'growth', label: '성장·퀘스트', icon: LuSprout, psychAllowed: true },
  { key: 'portfolio', label: '포트폴리오', icon: LuFolderOpen, psychAllowed: false },
  // 선발 트랙이라 미참여가 정상이다 — 탭은 늘 두고 안쪽에서 참여 여부를 밝힌다.
  { key: 'star', label: 'STAR 트랙', icon: LuStar, psychAllowed: false },
]

/** 시안 --result-color/--plan-color 등 인라인 커스텀 프로퍼티용 헬퍼 */
function tintVars(tint: string, names: [string, string]): CSSProperties {
  return { [`--${names[0]}`]: `var(--${tint})`, [`--${names[1]}`]: `var(--${tint}-bg)` } as CSSProperties
}

// ── 공통 조각 ──────────────────────────────────────────────────────────────

function CardHead({ title, desc, action }: { title: string; desc?: string; action?: ReactNode }) {
  return (
    <div data-slot="card-header">
      <div>
        <h2 data-slot="card-title">{title}</h2>
        {desc && <p data-slot="card-description">{desc}</p>}
      </div>
      {action && <div data-slot="card-action">{action}</div>}
    </div>
  )
}

/** 라벨/값 표 한 칸 — 값이 없으면 「없음」(이 화면의 빈 값 표기).
 *  값 칸은 공용 정렬 정책(shared/tableAlignment.css)의 본문 칸 예외(dc-cell-long)로 왼쪽 정렬, 라벨은 가운데. */
function InfoCell({ label, value, span }: { label: string; value: ReactNode; span?: boolean }) {
  return <>
    <th scope="row">{label}</th>
    <td className="dc-cell-long" colSpan={span ? 3 : undefined}>{value === '' || value == null ? '없음' : value}</td>
  </>
}

// ── 탭 ⓪: 기본사항 ─────────────────────────────────────────────────────────

interface BasicInfo {
  college?: string | null
  department?: string | null
  level?: string | null
  majorName?: string | null
  grade?: number | null
  status?: string | null
  /** 졸업생은 졸업년월, 아니면 졸업예정년월 */
  graduation?: string | null
  gpa?: string | null
  foreigner?: boolean | null
  /** 「YYYY-MM-DD」 — 화면은 점 표기 */
  admissionDate?: string | null
  completedSemesters?: number | null
  majors?: GrowthAcademicMajor[]
}

function basicInfoOf(data: AcademicStudentDetail): BasicInfo {
  return {
    college: data.collegeName, department: data.major, level: data.academicLevel, majorName: data.majorName,
    grade: data.grade, status: data.status, graduation: data.graduationMonth ?? data.graduationExpectedMonth, gpa: data.gpa,
    foreigner: data.foreigner, admissionDate: data.admissionDate, completedSemesters: data.completedSemesters,
    majors: data.majors,
  }
}

function BasicInfoTab({ info }: { info: BasicInfo }) {
  const department = info.department ? `${info.department}${info.level ? ` (${info.level})` : ''}` : ''
  return (
    <section className="sdv-info-table" role="tabpanel" aria-label="기본사항">
      <table>
        <colgroup><col className="sdv-info-th" /><col /><col className="sdv-info-th" /><col /></colgroup>
        <tbody>
          <tr><InfoCell label="단과대학" value={info.college} /><InfoCell label="학부/학과" value={department} /></tr>
          <tr><InfoCell label="전공" value={info.majorName} /><InfoCell label="학년" value={info.grade} /></tr>
          <tr><InfoCell label="학적" value={info.status} /><InfoCell label="졸업(예정)년도" value={info.graduation} /></tr>
          <tr>
            <InfoCell label="평균평점" value={info.gpa ? `${info.gpa} / 4.5` : ''} />
            <InfoCell label="외국인" value={info.foreigner == null ? '' : info.foreigner ? '예' : '아니오'} />
          </tr>
          <tr>
            <InfoCell label="입학일" value={info.admissionDate?.replaceAll('-', '.')} />
            <InfoCell label="이수학기" value={info.completedSemesters == null ? '' : `${info.completedSemesters}학기`} />
          </tr>
          <tr>
            <InfoCell label="다전공" span
              value={info.majors?.length ? info.majors.map((major, index) => <div key={index}>{academicMajorText(major)}</div>) : ''} />
          </tr>
        </tbody>
      </table>
    </section>
  )
}

// ── 탭 ①: 진단·유형 ────────────────────────────────────────────────────────

function DiagnosisTab({ student }: { student: StudentData }) {
  const type = getStudentTypeMeta(student)
  const studentType = getStudentType(student)
  const cards = getDiagnosisCards(student.id, studentType)
  const [openCard, setOpenCard] = useState<DiagnosisCard | null>(null)

  return (
    <>
      {/* 두 카드는 높이를 맞춘다 — 진단 결과 카드가 진단 유형 카드 높이를 따라간다. */}
      <div className="dashboard-grid grid-stretch">
        <section data-slot="card" className="diagnosis-card col-7">
          <CardHead title="진단 결과" desc={`현재 대상 및 과거 진단 ${cards.length}종의 응시 현황입니다. 카드를 누르면 상세 결과가 열립니다.`} />
          <div data-slot="card-content">
            <div className="diagnosis-result-grid">
              {cards.map(c => (
                <button
                  key={c.module.id}
                  type="button"
                  className={`diagnosis-result-item${c.state === '미실시' ? ' not-taken' : ''}`}
                  style={tintVars(c.tint, ['result-color', 'result-soft'])}
                  onClick={() => c.state !== '미실시' && setOpenCard(c)}
                >
                  <span className="diagnosis-result-top">
                    <span className="diagnosis-result-name">
                      <small>{c.module.id}</small><b>{c.module.name}</b>
                    </span>
                    <span className="diagnosis-result-date">
                      {c.state === '완료' ? (c.completedAt ?? '완료') : c.state}
                    </span>
                  </span>
                  {c.state === '미실시' ? (
                    <>
                      <p className="diagnosis-notice">아직 응시 결과가 없습니다.<br />{c.module.decides}</p>
                      <span className="diagnosis-start-label">응시 권유 대상 <LuArrowRight className="icon" /></span>
                    </>
                  ) : (
                    <>
                      <strong className="diagnosis-primary-result">
                        {c.module.id === 'CCORE' ? typeLabel(studentType) : (c.tags[0] ?? areaOf(c.module))}
                      </strong>
                      <span className="diagnosis-result-tags">
                        {c.tags.slice(c.module.id === 'CCORE' ? 0 : 1).map((t, i) => <span key={i}>{t}</span>)}
                        {c.attemptNo != null && c.attemptNo > 1 && <span>{c.attemptNo}회차</span>}
                      </span>
                    </>
                  )}
                </button>
              ))}
            </div>
          </div>
        </section>

        <section data-slot="card" className="col-5">
          <CardHead
            title="진단 유형"
            desc="C-CORE 결과로 확정된 6유형과 그에 따른 후속 경로입니다."
            action={<span className={studentTypeClass(studentType)}>{studentType && <b>{studentType}</b>}{typeLabel(studentType)}</span>}
          />
          <div data-slot="card-content">
            {/* 유형이 없으면(진단 전) 점수·후속경로가 전부 빈칸이 된다 — 빈 표 대신 이유를 적는다. */}
            {!type ? (
              <EmptyState
                icon={LuClipboardCheck}
                message={`${studentDisplayName(student.name, student.id)} 학생은 아직 C-CORE 핵심진단을 보지 않았습니다.\n응시하면 6유형이 정해지고 후속진단·상담 주제가 결정됩니다.`}
              />
            ) : (
              <>
                <div className="axis-list">
                  {(Object.entries(student.typeScores) as [string, string][]).map(([k, v]) => (
                    <div key={k} className="axis-row kv">
                      {k}
                      <span className="badge">{v}</span>
                    </div>
                  ))}
                </div>
                <dl className="kv-list">
                  {[
                    ['후속진단', type.followUpTest ?? '없음(학생상담센터 연계)'],
                    ['목표', type.goal],
                    ['초점', type.focus],
                  ].map(([dt, dd]) => (
                    <div key={dt} className="kv-row"><dt>{dt}</dt><dd>{dd}</dd></div>
                  ))}
                </dl>
              </>
            )}
          </div>
        </section>
      </div>

      {openCard && <DiagnosisDetailModal card={openCard} studentId={student.id} onClose={() => setOpenCard(null)} />}
    </>
  )
}

/** 진단 상세 결과 모달 — 껍데기(헤더·닫기)만 admin 이 갖고,
 *  본문 결과표는 학생 포털과 공유하는 DiagnosisResultReport 가 그린다. */
function DiagnosisDetailModal({ card, studentId, onClose }: { card: DiagnosisCard; studentId: string; onClose: () => void }) {
  const { data, error, retry } = useDiagnosisHistory(studentId)
  const [attemptNo, setAttemptNo] = useState(card.attemptNo)
  const [showHistory, setShowHistory] = useState(false)
  const history = data?.results.filter(result => result.testId === card.module.testId) ?? []
  const result = history.find(item => item.attemptNo === attemptNo) ?? history.find(item => item.isCurrent) ?? history[0]
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="diagnosis-modal open">
      <button className="diagnosis-modal-backdrop" type="button" aria-label="진단 상세 닫기" onClick={onClose} />
      {/* 검사 색은 다이얼로그 전체가 상속한다 — 막대·수치·코멘트 테두리가 모두 --diagnosis-color 를 쓴다 */}
      <section
        className={`diagnosis-dialog${showHistory ? ' diagnosis-dialog-history' : ''}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="sdvDiagTitle"
        style={tintVars(card.tint, ['diagnosis-color', 'diagnosis-soft'])}
      >
        <header className="diagnosis-modal-header">
          <div>
            <small>{card.module.id}</small>
            <h2 id="sdvDiagTitle">{card.module.name} 상세 결과</h2>
          </div>
          <button className="diagnosis-modal-close" type="button" aria-label="닫기" onClick={onClose}><LuX /></button>
        </header>
        <div className="diagnosis-modal-content">
          {error ? <div role="alert"><p>{error}</p><button className="admin-btn admin-btn-ghost" onClick={retry}>다시 시도</button></div> : !data ? <p role="status">진단 이력을 불러오는 중입니다.</p> : <>
            <div className="diagnosis-result-toolbar">
              <label>응시 이력 <DiagnosisAttemptSelect attempts={history} value={result?.attemptNo} onChange={number => { setAttemptNo(number); setShowHistory(false) }} /></label>
              <button className="admin-btn admin-btn-ghost" onClick={() => setShowHistory(value => !value)} aria-pressed={showHistory}>
                {showHistory ? '회차별 결과로 돌아가기' : '전체 결과 이력'}
              </button>
            </div>
            {showHistory ? <DiagnosisHistory results={history} studentId={data.studentId} testId={card.module.testId} /> :
              <DiagnosisResultReport result={result} accent={`var(--${card.tint})`} accentSoft={`var(--${card.tint}-bg)`} showChart showFactorDesc />}
          </>}
        </div>
      </section>
    </div>
  )
}

// ── 탭 ②: 상담 ─────────────────────────────────────────────────────────────

function CounselTab({ studentId }: { studentId: string }) {
  const channels = useMemo(() => getCounselOverview(studentId), [studentId])
  const total = channels.reduce((n, c) => n + c.total, 0)

  return (
    <div className="dashboard-grid">
      <section data-slot="card" className="counseling-card">
        <CardHead
          title="상담 현황"
          desc="진로취업·심리·지도교수 3채널의 진행 상황과 최근 기록입니다."
          action={<span className="badge">누적 {total}건</span>}
        />
        <div data-slot="card-content">
          {total === 0 ? (
            <p className="sdv-empty">아직 상담 이력이 없습니다.<br />상담이 접수되면 채널별로 여기에 쌓입니다.</p>
          ) : (
            <div className="counseling-detail-grid">
              {channels.map(c => (
                <article key={c.channel} className="counseling-detail-column" style={tintVars(c.tint, ['counsel-color', 'counsel-soft'])}>
                  <div className="counseling-detail-head">
                    <span className="counseling-detail-icon">
                      {c.channel === '지도교수' ? <LuGraduationCap className="icon" /> : <LuMessagesSquare className="icon" />}
                    </span>
                    <span><b>{c.channel}</b><span>{c.desc}</span></span>
                  </div>
                  <div className="counseling-detail-count">
                    <strong>{c.total}건</strong>
                    <span>완료 {c.done}{c.upcoming > 0 && ` · 예정 ${c.upcoming}`}</span>
                  </div>
                  <div className="counseling-record-list">
                    {c.rows.map((r, i) => (
                      <div key={i} className="counseling-record">
                        <span><b>{r.title}</b><small>{r.date} · {r.by}</small></span>
                        <span className="badge">{r.status}</span>
                      </div>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  )
}

// ── 탭 ③: 로드맵 진행 ──────────────────────────────────────────────────────

function RoadmapTab({ student, canEdit, counselRequestId }: { student: StudentData; canEdit: boolean; counselRequestId?: string }) {
  useStore('dc:counsel-updated')
  useStore('dc:diagnosis-updated')
  // 상세 탭도 서버 로드맵을 적재·구독한다. 캐시가 없다는 이유로 미생성으로 판단하지 않는다.
  useRoadmap(student.id)
  const [, setReloadKey] = useState(0)
  // 카드 하나가 세 얼굴을 갖는다 — 보기 / 편집 / (재)생성. 상담 중에 화면을 옮기지
  // 않고 여기서 다 끝내야 한다.
  const [mode, setMode] = useState<'view' | 'edit' | 'create'>('view')
  const undoAction = useAsyncAction()
  const [undoPrompt, setUndoPrompt] = useState(false)
  const undoKind = roadmapEnvelope(student.id)?.capabilities.undoGeneration
  const plan = getGoalPlan(student)
  const journey = getCareerJourney(student)
  const refresh = () => { setReloadKey(n => n + 1); setMode('view') }
  // 확정은 생성 결과(3축 보드)를 보면서 이 자리에서 한다 — 학생의 비교과·취업 게이트가 이때 열린다.
  // 확정 뒤 편집은 확정을 유지한다(되돌리기는 별도 reopen).
  const canConfirm = canEdit && !plan?.confirmed && (roadmapEnvelope(student.id)?.capabilities.canConfirm ?? false)
  const confirmAction = useAsyncAction()
  const handleConfirm = () => confirmAction.run(() => confirmRoadmap(student.id, '생성 결과 검토 후 확정'))

  return (
    <div className="dashboard-grid">
      {/* 카드는 학생 화면과 같은 공용 컴포넌트 — 수정은 CareerJourneyCard 한 곳에서만 */}
      <CareerJourneyCard
        journey={journey}
        title="진로 여정"
        desc="진단 → 상담 → 로드맵 → 역량강화 → 취업지원 순서에서 지금 서 있는 위치입니다."
        pendingMarker={step => {
          const Icon = PHASE_ICONS[step.icon ?? ''] ?? LuCircleDot
          return <Icon />
        }}
      />

      {/* 로드맵이 없는 학생은 같은 카드 자리에서 바로 만든다 — 상담 중에 생성 화면을
          따로 찾아가지 않게 한다. 생성은 진로취업 상담사만 할 수 있다. */}
      {!plan && (
        <section data-slot="card" className="goal-card">
          <CardHead title="목표 달성 계획" desc="로드맵이 아직 생성되지 않았습니다." />
          <div data-slot="card-content">
            {canEdit ? (
              <RoadmapCreatePanel
                student={student}
                counselRequestId={counselRequestId}
                counselorName={getActiveCounselor().name}
                onGenerated={() => setReloadKey(n => n + 1)}
              />
            ) : (
              <p className="sdv-empty">로드맵 생성은 진로취업 상담사만 할 수 있습니다.</p>
            )}
          </div>
        </section>
      )}

      {plan && (
        <section data-slot="card" className="goal-card">
          {/* 「로드맵 편집」은 고칠 대상(3축·칸) 바로 옆에 둔다 — 여정 카드는 위치 표시일 뿐이다. */}
          <CardHead
            title="목표 달성 계획"
            desc={`${plan.role} 목표를 향한 로드맵 3축입니다.`}
            action={
              <div className="sdv-goal-actions">
                {plan.confirmed ? <span className="badge mint">확정 v{plan.version}</span> : <span className="badge">초안</span>}
                {canEdit && mode === 'view' && (
                  <>
                    {undoKind && <button type="button" className="admin-btn sm" disabled={undoAction.saving}
                      onClick={() => setUndoPrompt(true)}>{undoKind === 'restore' ? '이전 로드맵으로 되돌리기' : '로드맵 생성 취소'}</button>}
                    {canConfirm && (
                      <button type="button" className="admin-btn admin-btn-primary sm" disabled={confirmAction.saving} onClick={handleConfirm}>
                        <LuClipboardCheck /> {confirmAction.saving ? '확정 중…' : '로드맵 확정'}
                      </button>
                    )}
                    {/* 편집은 페이지로 나가지 않는다 — 같은 편집기를 이 자리에서 연다. */}
                    <button type="button" className={`admin-btn ${canConfirm ? '' : 'admin-btn-primary '}sm`} onClick={() => setMode('edit')}>
                      <LuPencilRuler /> 로드맵 편집
                    </button>
                    <button type="button" className="admin-btn sm" onClick={() => setMode('create')}>
                      <LuRotateCw /> 재생성
                    </button>
                  </>
                )}
                {canEdit && mode === 'edit' && (
                  <button type="button" className="admin-btn sm" onClick={() => setMode('view')}>편집 닫기</button>
                )}
              </div>
            }
          />
          <div data-slot="card-content">
            {confirmAction.error && <p className="sdv-goal-error" role="alert">{confirmAction.error}</p>}
            {undoAction.error && <p className="sdv-goal-error" role="alert">{undoAction.error}</p>}
            {undoPrompt && undoKind && <div className="sdv-goal-note" role="group" aria-label="로드맵 되돌리기 확인">
              <p>{undoKind === 'restore' ? '새 초안과 생성 후 수정 내용을 취소하고, 생성 직전 로드맵과 완료 상태를 복원합니다.' : '생성한 초안과 수정 내용을 취소하고 로드맵이 없는 상태로 돌아갑니다.'} 생성 이력은 보관됩니다.</p>
              <button type="button" className="admin-btn sm" disabled={undoAction.saving} onClick={() => {
                void undoAction.run(async () => { await undoGeneratedPlan(student.id); setUndoPrompt(false); refresh() })
              }}>{undoAction.saving ? '처리 중…' : '확인하고 되돌리기'}</button>
              <button type="button" className="admin-btn sm" disabled={undoAction.saving} onClick={() => setUndoPrompt(false)}>유지하기</button>
            </div>}
            {canConfirm && mode === 'view' && (
              <p className="sdv-goal-note">초안입니다. 내용을 확인한 뒤 「로드맵 확정」을 누르면 학생에게 공개되고 비교과·취업지원이 열립니다.</p>
            )}
            <article className="goal-core" style={{ marginBottom: 16 }}>
              <small>목표 직무</small>
              <h3>{plan.role}</h3>
              <p>희망 기업 · {plan.company ?? '미입력'}</p>
              <div className="goal-number">{plan.progress}<span>% 이행률 · {plan.done}/{plan.total}칸</span></div>
            </article>

            {mode === 'create' ? (
              <RoadmapCreatePanel
                student={student}
                counselRequestId={counselRequestId}
                counselorName={getActiveCounselor().name}
                regenerate
                onCancel={() => setMode('view')}
                onGenerated={refresh}
              />
            ) : mode === 'edit' ? (
              // 편집 페이지(/roadmap/:studentId)와 같은 본문이다 — 로직을 두 벌로 두지 않는다.
              <RoadmapEditorPanel studentId={student.id} showGoalSummary={false} onSaved={refresh} />
            ) : (
              /* 3축 렌더는 학생 화면과 같은 공용 컴포넌트 — 수정은 RoadmapAxisBoard 한 곳에서만 */
              <RoadmapAxisBoard axes={plan.axes} origin={plan.origin} />
            )}
          </div>
        </section>
      )}
    </div>
  )
}

// ── 탭 ④: 비교과 프로그램 ──────────────────────────────────────────────────

function ProgramTab({ studentId, academicRecords }: { studentId: string; academicRecords?: AcademicStudentDetail['programs'] }) {
  // 비교과 전체 목록은 부팅에서 받지 않는다 — 학사 기록이 없는 학생의 이 탭을 열 때만 받는다(2026-10-26).
  const [loaded, setLoaded] = useState<{ id: string; error: string } | null>(null)
  useEffect(() => {
    if (academicRecords) return
    let alive = true
    loadPrograms().then(
      () => { if (alive) setLoaded({ id: studentId, error: '' }) },
      (e: unknown) => { if (alive) setLoaded({ id: studentId, error: e instanceof Error ? e.message : '비교과 목록을 불러오지 못했습니다.' }) })
    return () => { alive = false }
  }, [studentId, academicRecords])
  const summary = useMemo(() => getStudentPrograms(studentId), [studentId, loaded])

  if (academicRecords) return <section data-slot="card">
    <CardHead title="비교과 활동" desc="현재 연결된 비교과 신청·이수 기록입니다." />
    <div data-slot="card-content">{academicRecords.length ? <div className="table-wrap"><table className="dc-list-table">
      <thead><tr><th>프로그램</th><th>신청일</th><th>이수</th></tr></thead>
      <tbody>{academicRecords.map(p => <tr key={p.id}><td className="dc-cell-long">{p.title}</td><td>{p.date}</td><td>{p.completed?'이수':'미이수'}</td></tr>)}</tbody>
    </table></div> : <p className="sdv-empty">비교과 활동 없음</p>}</div>
  </section>
  if (!loaded || loaded.id !== studentId) return <p className="sdv-empty" role="status">비교과 신청 내역을 불러오는 중입니다…</p>
  if (loaded.error) return <p className="sdv-empty" role="alert">{loaded.error}</p>

  return (
    <div className="dashboard-grid">
      <section data-slot="card">
        <CardHead
          title="비교과 프로그램"
          desc="이 학생이 신청한 프로그램과 선발·출석·수료 결과입니다."
          action={<span className="badge">신청 {summary.applied} · 수료 {summary.completed}</span>}
        />
        <div data-slot="card-content">
          {summary.rows.length === 0 ? (
            <p className="sdv-empty">신청한 비교과 프로그램이 없습니다.<br />학생이 신청하면 이곳에 표시됩니다.</p>
          ) : (
            <div className="table-wrap">
              <table className="dc-list-table">
                <thead>
                  <tr>
                    <th>프로그램</th><th>분류</th><th>운영 기간</th><th>신청일</th><th>선발</th><th>출석</th><th>결과</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.rows.map(r => (
                    <tr key={r.programId}>
                      <td className="wrap dc-cell-long"><b>{r.title}</b></td>
                      <td>{categoryLabel(r.category)}</td>
                      <td>{r.period}</td>
                      <td>{r.appliedAt}</td>
                      <td><span className="badge">{selectionLabel(r.selectionStatus ?? 'PENDING')}</span></td>
                      <td><span className={`badge${r.attendance === 'PRESENT' ? ' mint' : r.attendance === 'NO_SHOW' ? ' coral' : ''}`}>{attendanceLabel(r.attendance)}</span></td>
                      <td><span className={`badge${r.outcomeStatus === 'COMPLETED' ? ' mint' : ''}`}>{r.outcomeStatus ? outcomeLabel(r.outcomeStatus) : ''}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  )
}

// ── 탭 ⑤: 역량 GAP ─────────────────────────────────────────────────────────

function GapTab({ student }: { student: StudentData }) {
  return (
    <>
      <div className="dashboard-grid">
        <section data-slot="card" className="competency-card col-7">
          <CardHead title="5대 핵심역량" desc="교과는 학사 수강 이수, 비교과는 이뤄드림 이수 기록의 원점수입니다. 목표 수준과 비교합니다." />
          <div data-slot="card-content">
            {/* 학생 홈(/v2/main) 카드와 같은 공용 패널(2026-12-01 사용자 지시). 교과·비교과 탭 상태는 패널이 가진다. */}
            <CoreCompetencyPanel student={student} idPrefix="gap" />
          </div>
        </section>

        <section data-slot="card" className="col-5">
          <CardHead title="강점 · 약점" desc="학사·활동 데이터에서 도출된 상대 강약입니다." />
          <div data-slot="card-content">
            <div className="axis-list">
              {student.strengthWeakness.map(sw => (
                <div key={sw.label} className="axis-row">
                  {sw.label}
                  <span className="axis-track">
                    <i style={{ width: `${sw.value}%`, background: sw.type === 'weakness' ? 'var(--amber)' : undefined }} />
                  </span>
                  <span className="gap-value" style={sw.type === 'strength' ? { color: 'var(--mint)' } : undefined}>{sw.value}</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

    </>
  )
}

// ── 탭 ⑥: 성장·퀘스트 ──────────────────────────────────────────────────────
//
// 학생이 쌓은 실제 값만 보여 준다 — 퀘스트·성장 그래프는 학생 퀘스트 보드와 같은 서버 집계
// (GET /students/{id}/quest-summary), 스펙·일지는 성장 기록(dc.growth_entry)이다.
// 옛 시드 scoreInputs·목표 직무 GAP 은 실데이터가 아니어서 쓰지 않는다.

const QUEST_PERIODS: { id: QuestPeriod; label: string }[] = [
  { id: 'DAILY', label: '일일' }, { id: 'MONTHLY', label: '월간' }, { id: 'SEMESTER', label: '학기' },
]
const SPEC_KINDS: { kind: GrowthKind; label: string }[] = [
  { kind: 'CERTIFICATE', label: '자격증' }, { kind: 'LANGUAGE', label: '어학' }, { kind: 'AWARD', label: '수상·공모전' },
  { kind: 'PROJECT', label: '프로젝트' }, { kind: 'SKILL', label: '보유 기술' },
]
const specDetail = growthSpecDetail

function useQuestSummary(studentId: string) {
  const [state, setState] = useState<{ data: QuestDashboard | null; error: string }>({ data: null, error: '' })
  useEffect(() => {
    let alive = true
    setState({ data: null, error: '' })
    api<QuestDashboard>(`/students/${encodeURIComponent(studentId)}/quest-summary`)
      .then(data => { if (alive) setState({ data, error: '' }) })
      .catch(() => { if (alive) setState({ data: null, error: '퀘스트 기록을 불러오지 못했습니다.' }) })
    return () => { alive = false }
  }, [studentId])
  return state
}

/** 이번 주가 지난달에 걸칠 때만 그 달 출석일을 더 읽는다 — 학생 퀘스트 보드와 같은 방식. null = 모름 */
function usePreviousAttendance(studentId: string, today: string | undefined) {
  const previousMonth = today ? attendanceWeek(today).previousMonth : null
  const [dates, setDates] = useState<string[] | null>(null)
  useEffect(() => {
    let alive = true
    setDates(null)
    if (previousMonth) api<QuestDashboard>(`/students/${encodeURIComponent(studentId)}/quest-summary?month=${previousMonth}`)
      .then(data => { if (alive) setDates(data.attendance.dates) })
      .catch(() => { /* 모르는 날짜는 '·'로 남는다 */ })
    return () => { alive = false }
  }, [studentId, previousMonth])
  return dates
}

interface QuestRow { key: string; title: string; desc: string; done: boolean; current: number; target: number; xp: number | null; granted: number | null }

/** 학생 퀘스트 보드(QuestBoard)와 같은 구성 — 일일은 출석·TOEIC 고정 2개, 월간·학기는 편성된 퀘스트. */
function questRows(q: QuestDashboard, period: QuestPeriod): QuestRow[] {
  const dailyXp = q.rules.DAILY?.xp ?? null
  if (period === 'DAILY') return [
    { key: 'attendance', title: '오늘의 출석 남기기', desc: q.attendance.today ? '오늘 출석을 완료했습니다.' : '오늘은 아직 출석하지 않았습니다.',
      done: q.attendance.today, current: q.attendance.today ? 1 : 0, target: 1, xp: dailyXp, granted: null },
    { key: 'toeic', title: 'TOEIC 영단어 맞추기',
      desc: q.toeic.done ? '오늘의 영단어 퀘스트를 완료했습니다.' : q.toeic.threshold ? `${q.toeic.threshold}개 이상 정답이면 완료 · 오늘 최고 ${q.toeic.correct}개 정답` : '오늘의 TOEIC 미션이 아직 게시되지 않았습니다.',
      done: q.toeic.done, current: q.toeic.done ? 1 : 0, target: 1, xp: dailyXp, granted: null },
  ]
  return q.assigned.filter(item => item.period === period).map(item => ({
    key: `${item.assignment_id}-${item.quest_id}`, title: item.title, desc: item.description, done: item.done,
    current: Math.min(item.current, item.target_count), target: item.target_count, xp: item.xp, granted: item.granted_xp,
  }))
}

const pct = (value: number, total: number) => total > 0 ? Math.min(100, Math.round(value / total * 100)) : 0

function GrowthTab({ student }: { student: StudentData }) {
  useGrowth(student.id)
  const loaded = !!growthState(student.id)
  const journal = loadJournalEntries(student.id)
  const quest = useQuestSummary(student.id)
  const [period, setPeriod] = useState<QuestPeriod>('DAILY')
  const q = quest.data
  const previousDates = usePreviousAttendance(student.id, q?.today)
  const g = q?.growth
  const rows = q ? questRows(q, period) : []
  const specs = SPEC_KINDS.map(group => ({ ...group, rows: growthEntries(student.id, group.kind) }))
  const specTotal = specs.reduce((sum, group) => sum + group.rows.length, 0)
  const pending = quest.error || '불러오는 중'

  const stats: { key: string; label: string; value: string; unit: string; sub: string; meter: number | null; foot: string; tone: string }[] = [
    { key: 'level', label: '성장 레벨', tone: 'blue', value: q ? String(q.level) : '—', unit: q ? 'LV' : '',
      sub: q ? q.grade ? `${q.grade}학년 성장 목표 · 최대 LV ${q.levelCap ?? '—'}` : '학년 정보 확인 필요' : pending,
      meter: q ? pct(q.xpInLevel, q.xpPerLevel) : null,
      foot: q ? `${q.xpInLevel.toLocaleString()} / ${q.xpPerLevel.toLocaleString()} XP · ${q.atCap ? '학년 목표 달성' : '다음 레벨까지'}` : '' },
    { key: 'semester', label: '이번 학기', tone: 'green', value: g?.semester ? String(g.semester.level) : '—', unit: g?.semester ? `/ ${g.semester.maxLevel} LV` : '',
      sub: q ? g?.semester?.label ?? '학기 일정 미등록' : pending,
      meter: g?.semester ? pct(g.semester.xp, g.semester.maxXp) : null,
      foot: g?.semester ? g.semester.nextTier ? `「${g.semester.nextTier.label}」까지 ${(g.semester.nextTier.minXp - g.semester.xp).toLocaleString()} XP`
        : g.semester.tier ? `보상 단계 · ${g.semester.tier.label}` : '' : '' },
    // 자리만 잡는다 — 그리기는 아래에서 학생 화면과 같은 공용 카드(StudentStatCards)가 한다.
    { key: 'streak', label: '연속 출석', tone: 'amber', value: '', unit: '', sub: '', meter: null, foot: '' },
    { key: 'total', label: '누적 성장', tone: 'violet', value: g ? String(g.cumulative.level) : '—', unit: g ? `/ ${g.cumulative.maxLevel} LV` : '',
      sub: q ? `총 ${q.totalXp.toLocaleString()} XP` : pending, meter: g ? pct(g.cumulative.xp, g.cumulative.maxXp) : null,
      foot: '대학생활 전체 성장 기록' },
  ]

  return (
    <>
      <section className="stats sdv-growth-stats" aria-label="성장 지표">
        {stats.map(st => st.key === 'streak' ? (
          // 학생 퀘스트 보드의 연속 출석 카드와 같은 공용 카드 + 이번 주 출석 칸
          <StudentStatCards key={st.key} stats={[{ kind: 'counsel', label: st.label, channels: [],
            icon: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18m-13 5 3 3 5-5" /></>,
            total: q ? String(q.attendance.streak) : '—', unit: '일',
            foot: q ? q.attendance.today ? '오늘 출석 완료' : '오늘 미출석' : pending }]}
            renderFooter={() => q ? <AttendanceWeek today={q.today} dates={q.attendance.dates} previousDates={previousDates} /> : null} />
        ) : (
          <article key={st.key} data-slot="card" className={`stat-card sdv-growth-stat is-${st.tone}`}>
            <div data-slot="card-content">
              <span className="stat-label">{st.label}</span>
              <div className="stat-value">{st.value}{st.unit && <small> {st.unit}</small>}</div>
              <span className="sdv-growth-sub">{st.sub}</span>
              {st.meter !== null && <span className="sdv-growth-meter" aria-label={`${st.label} ${st.meter}%`}><i style={{ width: `${st.meter}%` }} /></span>}
              {st.foot && <span className="sdv-growth-foot">{st.foot}</span>}
            </div>
          </article>
        ))}
      </section>

      <div className="dashboard-grid">
        <section data-slot="card" className="col-7">
          <CardHead title="퀘스트 진행" desc="학생 퀘스트 보드와 같은 기준으로 집계합니다."
            action={q && <span className="badge blue">{q.semester?.label ?? '학기 일정 미설정'}</span>} />
          <div data-slot="card-content">
            <div className="admin-tabs sdv-quest-tabs" role="tablist" aria-label="퀘스트 기간">
              {QUEST_PERIODS.map(item => (
                <button key={item.id} type="button" role="tab" aria-selected={period === item.id}
                  className={`admin-tab${period === item.id ? ' active' : ''}`} onClick={() => setPeriod(item.id)}>
                  {item.label}
                  {q && <span className="admin-tab-count">{q.completed[item.id]} / {q.rules[item.id]?.quota ?? 0}</span>}
                </button>
              ))}
            </div>
            <div role="tabpanel">
              {quest.error ? <p className="sdv-empty">{quest.error}</p>
                : !q ? <p className="sdv-empty">불러오는 중입니다.</p>
                : rows.length === 0 ? (
                  <p className="sdv-empty">배정된 {QUEST_PERIODS.find(item => item.id === period)?.label} 퀘스트가 없습니다.<br />관리자가 기간과 대상에 맞춰 편성하면 표시됩니다.</p>
                ) : (
                  <ol className="sdv-quest-list">
                    {rows.map((row, index) => (
                      <li key={row.key} className={row.done ? 'is-done' : ''}>
                        <span className="sdv-quest-mark" aria-hidden="true">{row.done ? <LuCheck /> : index + 1}</span>
                        <div className="sdv-quest-copy">
                          <b>{row.title}</b>
                          {row.desc && <p>{row.desc}</p>}
                          <div className="sdv-quest-progress">
                            <span className="sdv-growth-meter"><i style={{ width: `${pct(row.current, row.target)}%` }} /></span>
                            <small>{row.current} / {row.target} 달성</small>
                          </div>
                        </div>
                        <div className="sdv-quest-side">
                          <span className={`badge${row.done ? ' mint' : ''}`}>{row.done ? '완료' : '진행 중'}</span>
                          {row.xp !== null && <small>{row.done && row.granted !== null ? `지급 ${row.granted.toLocaleString()}` : row.xp.toLocaleString()} XP</small>}
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
            </div>
          </div>
        </section>

        <section data-slot="card" className="col-5 sdv-quest-graph">
          <CardHead title="퀘스트 성장 그래프" desc="매일 쌓은 경험치로 성장을 확인합니다." />
          <div data-slot="card-content">
            {q ? <QuestGrowthChart days={q.graph} /> : <p className="sdv-empty">{quest.error || '성장 기록을 불러오는 중입니다.'}</p>}
          </div>
        </section>
      </div>

      <div className="dashboard-grid">
        <section data-slot="card" className="col-5">
          <CardHead title="보유 스펙" desc="학생이 「나의 성장 기록」에 등록한 항목입니다." action={loaded && <span className="badge">{specTotal}건</span>} />
          <div data-slot="card-content">
            <GrowthLoadNotice studentId={student.id} />
            {!loaded ? null : specTotal === 0 ? <p className="sdv-empty">등록된 스펙이 없습니다.</p> : (
              <dl className="sdv-spec-list">
                {specs.filter(group => group.rows.length > 0).map(group => (
                  <div key={group.kind}>
                    <dt>{group.label} <span className="badge">{group.rows.length}</span></dt>
                    {group.rows.map(entry => (
                      <dd key={entry.id}>
                        <b>{entry.title}</b>
                        {specDetail(entry) && <span>{specDetail(entry)}</span>}
                        {(entry.occurredOn ?? entry.dateText) && <small>{entry.occurredOn ?? entry.dateText}</small>}
                      </dd>
                    ))}
                  </div>
                ))}
              </dl>
            )}
          </div>
        </section>

        <section data-slot="card" className="col-7">
          <CardHead title="성장경험일지" desc="학생이 직접 기록한 경험입니다. 상담 시 자소서 소재로 활용합니다." action={loaded && <span className="badge">{journal.length}편</span>} />
          <div data-slot="card-content">
            {!loaded ? null : journal.length === 0 ? (
              <p className="sdv-empty">작성된 성장경험일지가 없습니다.</p>
            ) : (
              <div className="row-list">
                {journal.map(e => (
                  <div key={e.id} className="list-item noicon">
                    <span className="item-copy">
                      <b>{e.title}</b>
                      <span>{e.situation}</span>
                      <span>배운 점 · {e.learning}</span>
                      <details><summary>경험 상세 보기</summary>
                        <p>나의 역할 · {e.role || '미작성'}</p>
                        <p>행동 · {e.action || '미작성'}</p>
                        <p>결과 · {e.result || '미작성'}</p>
                        <p>자소서 활용 메모 · {e.resumeMemo || '미작성'}</p>
                        <p>키워드 · {e.tags.join(', ') || '없음'}</p>
                      </details>
                    </span>
                    <span className="item-action">
                      <span className="badge">{CATEGORY_LABEL[e.category] ?? e.category}</span>
                      {e.resumeUsed && <span className="badge mint">자소서 활용</span>}
                      <small>{e.date}</small>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>
    </>
  )
}

// ── 탭 ⑦: 포트폴리오 ──────────────────────────────────────────────────────
//
// 학생의 「마이페이지 > 포트폴리오」 대표 포트폴리오와 같은 시트(shared/PortfolioSheet)를 쓴다.
// 상담사가 보는 포트폴리오가 학생이 보는 것과 다르면 상담이 성립하지 않으므로
// 뷰를 다시 만들지 않는다(CLAUDE.md 12조). 읽기 전용이다.

function PortfolioTab({ student }: { student: StudentData }) {
  // 2026-11-09 사용자 확정 — 학생이 대표로 지정한 포트폴리오 한 벌을 그대로 본다(연락처 포함, 대표 지정이 공개 동의).
  // 대표가 아닌 초안은 서버가 주지 않는다. 열람마다 서버가 감사를 남기므로 캐시하지 않는다.
  const [state, setState] = useState<{ status: 'loading' | 'failed' | 'ready'; doc: PortfolioDetail | null }>(
    { status: 'loading', doc: null })
  useEffect(() => {
    let alive = true
    setState({ status: 'loading', doc: null })
    loadRepresentativePortfolio(student.id)
      .then(doc => { if (alive) setState({ status: 'ready', doc }) })
      .catch(() => { if (alive) setState({ status: 'failed', doc: null }) })
    return () => { alive = false }
  }, [student.id])
  if (state.status === 'failed') return <EmptyState title="포트폴리오를 불러오지 못했습니다" message="잠시 후 다시 시도해 주세요." />
  if (state.status === 'loading') return <EmptyState title="불러오는 중입니다" message="학생의 대표 포트폴리오를 읽고 있습니다." />
  if (!state.doc) return <EmptyState title="대표 포트폴리오가 없습니다" message="학생이 아직 대표 포트폴리오를 지정하지 않았습니다." />
  return <PortfolioSheet document={state.doc.document} files={state.doc.files} />
}

// ── 탭 ⑧: STAR 트랙 ────────────────────────────────────────────────────────
//
// 학생 대시보드(/v2/star)의 「성장 로드맵」 카드를 그대로 쓴다 — 같은 학생의 마일리지가
// 두 화면에서 다르게 보이면 안 되므로 카드를 다시 만들지 않는다(CLAUDE.md 12조).
// 축 아래 「더 보기」 링크는 v2 라우트라 넘기지 않는다(admin 에서는 죽은 링크가 된다).

function StarTab({ student }: { student: StudentData }) {
  const record = getStarTrack(student.id)

  // 선발되지 않은 학생이 정상이다(2·3학년 40명 선발) — 빈 카드를 그리지 않는다.
  if (!record) {
    return (
      <section className="admin-card">
        <EmptyState
          icon={LuStar}
          message={`${studentDisplayName(student.name, student.id)} 학생은 STAR 트랙 참여자가 아닙니다. 학부 2·3학년 40명을 서류심사로 선발합니다.`}
        />
      </section>
    )
  }

  const meta = STAR_TRACK_META[record.track]
  return (
    <div className="sdv-star">
      <p className="sdv-star-meta">
        <span className="badge amber">{record.cohort}기 {STAR_TRACK_LABEL[record.track]}</span>
        {meta.grade}학년 {meta.kind} · {record.selectedAt} 선발
      </p>
      <StarRoadmapCard
        record={record}
        title={`${STAR_TRACK_LABEL[record.track]} 성장 로드맵`}
        note={meta.goal}
      />
    </div>
  )
}

// ── 본체 ───────────────────────────────────────────────────────────────────

interface StudentDetailViewProps {
  studentId: string
  role: StaffRole
  /** 헤더 우측 액션 (예: 목록 버튼). 모달에서는 생략. */
  headerAction?: ReactNode
  /** 열 때 펼칠 탭. 로드맵 생성 목록처럼 목적이 정해진 진입점이 쓴다. */
  counselRequestId?: string
  initialTab?: TabKey
  /** 학생 상세 페이지 본문일 때만 true — 이름이 페이지 제목(+경로 표시)이 된다. 모달·상담 진행 좌측은 생략. */
  asPage?: boolean
}

/** 이름 제목 — 페이지면 PageTitle(경로 표시 포함), 모달·임베드면 경로 없이 h1 만 그린다. */
function DetailTitle({ asPage, children }: { asPage?: boolean; children: ReactNode }) {
  return asPage ? <PageTitle>{children}</PageTitle> : <h1 className="admin-page-title">{children}</h1>
}

/**
 * 상담 시드 학생(학번을 id 로 쓰는 데모 학생)을 로스터 플레이스홀더 모양으로 옮긴다.
 * 이 학생들은 STUDENTS·STUDENT_ROSTER 어디에도 없어서 폴백이 한 겹 더 필요하다.
 * 계층(tier)·진행률은 저장값이 아니라 파생값이다 — 유형 맵과 로드맵 로더에서 뽑는다.
 */
function counselOwnerAsRoster(studentId: string): RosterStudent | undefined {
  const owner = getCounselOwnerById(studentId)
  if (!owner) return undefined
  return {
    id: owner.id,
    studentNo: owner.studentNo,
    name: owner.name,
    // ⚠ 상담 시드는 major 에 학년을 붙여 둔다("경영학과 3학년") — grade 필드가 따로 있는데도.
    //   플레이스홀더가 학년을 따로 그리므로 여기서 떼어내지 않으면 "경영학과 3학년 · 3학년"이 된다.
    //   시드를 고치지 않는 이유: 접수함 행은 major 한 칸만 보여줘서 거기선 학년이 정보다.
    major: owner.major.replace(/\s*\d+학년\s*$/, ''),
    grade: owner.grade,
    studentType: owner.studentType,
    // 유형이 없으면 계층도 없다 — 진단 전 학생이다.
    tier: (owner.studentType ? STUDENT_TYPE_MAP[owner.studentType].tierLabel : null) as RosterStudent['tier'],
    progress: getRoadmapProgress(owner.id),
    status: owner.enrollmentStatus,
    gpa: owner.gpa,
    phone: owner.phone,
    language: owner.language,
    competencyScore: owner.competencyScore,
    targetCompanySummary: owner.targetCompanySummary,
    roadmapSummary: owner.roadmapSummary,
  }
}

export default function StudentDetailView(props: StudentDetailViewProps) {
  return <AcademicStudentContent key={`${props.studentId}:${props.role}`} {...props} />
}

/** The same public detail/modal entry point also accepts never-enrolled academic students. */
function AcademicStudentContent(props: StudentDetailViewProps) {
  const { studentId } = props
  const [data, setData] = useState<AcademicStudentDetail | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let cancelled = false
    setError('')
    fetchAcademicStudentDetail(studentId).then(value => { if (!cancelled) setData(value) })
      .catch(e => { if (!cancelled) setError(e.message) })
    return () => { cancelled = true }
  }, [studentId, retry])
  if (error) return <div role="alert">{error}<button type="button" className="admin-btn" onClick={() => setRetry(n => n+1)}>다시 시도</button></div>
  if (data === undefined) return <p role="status">학생정보를 불러오는 중입니다…</p>
  if (data === null) return <StudentDetailContent {...props} />
  // Enrolled, accessible students retain the full shared diagnosis/counsel/roadmap tabs.
  // Academic IDs are integration UIDs; service profiles use aliases. Match the
  // academic student number against authorized profiles, then use their API ID.
  const serviceStudent = STUDENTS.find(s => s.studentNo === data.studentNo)
  if (serviceStudent) return <StudentDetailContent {...props} studentId={serviceStudent.id} academicData={data} />
  return <AcademicServiceDetail {...props} academicData={data} />
}

/** Fetch the existing scoped profile even when bootstrap omitted an empty fixture. */
function AcademicServiceDetail(props: StudentDetailViewProps & { academicData: AcademicStudentDetail }) {
  const [profile, setProfile] = useState<StudentData | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [tab, setTab] = useState<TabKey>(props.initialTab ?? 'basic')
  useEffect(() => {
    let cancelled = false
    // 서비스 학생 행이 없는 학사 학생은 범위 프로필이 없다 — 404 왕복 없이 학사 요약만 그린다(0022).
    if (props.academicData.hasServiceProfile === false) {
      setProfile(null)
      return () => { cancelled = true }
    }
    loadStudentProfile(props.studentId)
      .then(value => { if (!cancelled) setProfile(value) })
      .catch(e => {
        if (cancelled) return
        if (e instanceof ApiError && e.status === 404) setProfile(null)
        else setError(e.message)
      })
    return () => { cancelled = true }
  }, [props.studentId])
  useEffect(() => { if (props.initialTab) setTab(props.initialTab) }, [props.initialTab])
  if (error) return <p role="alert">{error}</p>
  if (profile === undefined) return <p role="status">학생 상세정보를 불러오는 중입니다…</p>
  if (profile) return <StudentDetailContent {...props} studentId={profile.id} profile={profile} />
  // No accessible service profile: keep the same navigation without reading scoped activities.
  return <div className="sdv">
    <AcademicStudentHeader data={props.academicData} action={props.headerAction} asPage={props.asPage} />
    <StudentStatCards stats={academicStudentStats(props.academicData)} />
    <StudentDetailTabs activeTab={tab} onChange={setTab} />
    {tab === 'basic' ? <BasicInfoTab info={basicInfoOf(props.academicData)} />
      : tab === 'program' ? <ProgramTab studentId={props.studentId} academicRecords={props.academicData.programs} />
      : tab === 'counsel' && props.academicData.counsels.length ? <section className="admin-card" role="tabpanel">
        <ul>{props.academicData.counsels.map(c => <li key={c.id}>
          {c.date} · {c.type} · {{ REQ: '신청', CONFIRMED: '확정', DONE: '완료' }[c.status]}
        </li>)}</ul>
      </section>
      : <section className="admin-card" role="tabpanel">
        <EmptyState title={TABS.find(t => t.key === tab)?.label} message="연결된 기록이 없습니다." />
      </section>}
  </div>
}

function StudentDetailTabs({ activeTab, onChange }: { activeTab: TabKey; onChange: (tab: TabKey) => void }) {
  return <div className="admin-tabs" role="tablist" aria-label="학생 활동">
    {TABS.map(t => {
      const Icon = t.icon
      return <button key={t.key} type="button" role="tab" aria-selected={activeTab === t.key}
        className={`admin-tab${activeTab === t.key ? ' active' : ''}`} onClick={() => onChange(t.key)}>
        <Icon /> {t.label}
      </button>
    })}
  </div>
}

/** 학사 주소 — 「(우편번호) 주소」. 둘 다 없으면 빈 값. */
function academicAddress(data: AcademicStudentDetail): string {
  return [data.postCode ? `(${data.postCode})` : '', data.address ?? ''].filter(Boolean).join(' ')
}

function AcademicStudentHeader({ data, action, note, asPage }: {
  data: AcademicStudentDetail; action?: ReactNode; note?: ReactNode; asPage?: boolean
}) {
  const address = academicAddress(data)
  return <>
    <header className="admin-page-head">
      <div className="admin-detail-id">
        <DetailTitle asPage={asPage}>{studentDisplayName(data.name, data.id, data.star)}</DetailTitle>
        <span className={studentTypeClass(data.studentType)}>
          {data.studentType && <b>{data.studentType}</b>}{typeLabel(data.studentType)}
        </span>
        {note}
      </div>
      {action}
    </header>
    {/* 인적사항 — 현행 포트폴리오 화면 배치(증명사진 왼쪽(0025) / 성명·학번 / 주소 / 생년월일·성별 / 핸드폰·이메일).
        집전화는 현행 화면처럼 넣지 않는다(2026-11-27 사용자 지시). 학적 값·외국인 여부는 「기본사항」 탭. */}
    <div className="sdv-person">
      {/* 증명사진은 범위 검사를 거치는 프록시 경로로만 읽는다. 경로가 없으면 요청하지 않는다. */}
      <div className="sdv-id-photo">
        {data.photoUrl
          ? <ProtectedImage src={data.photoUrl} alt={`${data.name} 증명사진`} fallback={<span>사진 없음</span>} />
          : <span>사진 없음</span>}
      </div>
      <section className="sdv-info-table sdv-info-person" aria-label="인적사항">
        <table>
          <colgroup><col className="sdv-info-th" /><col /><col className="sdv-info-th" /><col /></colgroup>
          <tbody>
            <tr><InfoCell label="성명" value={data.name} /><InfoCell label="학번" value={data.studentNo} /></tr>
            <tr><InfoCell label="주소" value={address} span /></tr>
            <tr><InfoCell label="생년월일" value={data.birthDate?.replaceAll('-', '.')} /><InfoCell label="성별" value={data.sex} /></tr>
            <tr><InfoCell label="핸드폰" value={data.mobile} /><InfoCell label="이메일" value={data.email} /></tr>
          </tbody>
        </table>
      </section>
    </div>
  </>
}

function StudentDetailContent({ studentId, role, headerAction, initialTab, counselRequestId, academicData, profile, asPage }: StudentDetailViewProps & { academicData?: AcademicStudentDetail; profile?: StudentData }) {
  useStore('dc_roadmap_changed')
  useStore('dc:counsel-updated')
  useStore('dc:diagnosis-updated')
  // 같은 학생을 다시 열면 캐시로 즉시 그린다 — 오래됐으면 studentCache 가 뒤에서 다시 읽고 이벤트로 알린다.
  const [diagnosisLoading,setDiagnosisLoading] = useState(
    () => !(hasStudentCache('diagnosis', studentId) && hasStudentCache('roster', studentId)),
  )
  const [diagnosisError,setDiagnosisError] = useState('')
  useEffect(() => {
    let cancelled=false
    Promise.all([
      revalidateStudent('diagnosis', studentId, () => loadStudentDiagnoses(studentId)),
      revalidateStudent('roster', studentId, () => loadRosterStudent(studentId)),
    ]).catch(e => { if (!cancelled) setDiagnosisError(e.message) })
      .finally(() => { if (!cancelled) setDiagnosisLoading(false) })
    return () => { cancelled=true }
  },[studentId])
  const canEdit = role === 'career' || role === 'psych'

  const student = profile ?? STUDENTS.find(s => s.id === studentId)

  const visibleTabs = useMemo(
    () => TABS,
    [],
  )
  const [tab, setTab] = useState<TabKey>(initialTab ?? visibleTabs[0]?.key ?? 'diagnosis')
  // 부모가 진입 탭을 바꾸면 따라간다 — 상담 완료 직후 로드맵 진행 탭으로 옮기는 데 쓴다.
  useEffect(() => { if (initialTab) setTab(initialTab) }, [initialTab])
  if (diagnosisLoading) return <p role="status">DB에서 학생 진단 이력을 조회 중입니다…</p>
  if (diagnosisError) return <p role="alert">{diagnosisError}</p>

  if (!student) {
    // 상세 데이터가 없는 학생 → 경량 플레이스홀더 (graceful).
    // 학생 id 체계가 세 갈래다 — STUDENTS(상세) · STUDENT_ROSTER(stu-NNN) ·
    // 상담 시드(학번). 상담 신청은 studentId 에 학번을 쓰므로 세 번째까지 봐야
    // 접수함·홈에서 연 상세가 "찾을 수 없습니다"로 떨어지지 않는다.
    const roster = rosterStudentOf(studentId) ?? counselOwnerAsRoster(studentId)
    if (roster) {
      return (
        <div className="sdv">
          <header className="admin-page-head">
            <div className="admin-detail-id">
              <div>
                <DetailTitle asPage={asPage}>{studentDisplayName(roster.name, roster.id, roster.star)}</DetailTitle>
                <p className="admin-page-meta">
                  {roster.major} · {roster.grade}학년 · 학번 {roster.studentNo}
                  {roster.gpa && ` · GPA ${roster.gpa} · ${roster.language}`}
                </p>
                <div className="admin-detail-tags">
                  <span className={studentTypeClass(roster.studentType)}><b>{roster.studentType}</b>{typeLabel(roster.studentType)}</span>
                  <span className={enrollStatusClass(roster.status)}>{roster.status}</span>
                </div>
              </div>
            </div>
            {headerAction}
          </header>

          <div className="dashboard-grid">
            {/* 단계 데이터가 아직 없는 학생 — 같은 카드를 칸 없이 그린다(빈 화면 금지). */}
            <CareerJourneyCard
              journey={{
                kicker: 'CAREER ROADMAP',
                stage: '상세 데이터 수집 전',
                summary: roster.roadmapSummary ?? '진단을 완료하면 유형별 로드맵이 생성됩니다.',
                percent: roster.progress,
                barPercent: roster.progress,
                steps: [],
              }}
              title="로드맵 진행 현황"
              desc="진단·GAP·포트폴리오 등 상세 분석은 진단 완료 후 표시됩니다."
            />

            {roster.competencyScore != null && (
              <section data-slot="card">
                <CardHead title="기본 프로필" desc={`연락처 ${roster.phone} · 역량점수 ${roster.competencyScore} · 목표 ${roster.targetCompanySummary}`} />
                {roster.typeScores && (
                  <div data-slot="card-content">
                    <div className="axis-list">
                      {(Object.entries(roster.typeScores) as [string, string][]).map(([k, v]) => (
                        <div key={k} className="axis-row kv">{k}<span className="badge">{v}</span></div>
                      ))}
                    </div>
                  </div>
                )}
              </section>
            )}
          </div>
        </div>
      )
    }
    return (
      <section className="admin-card">
        <EmptyState icon={LuFrown} message="해당 학생을 찾을 수 없습니다." />
      </section>
    )
  }

  const activeTab = visibleTabs.some(t => t.key === tab) ? tab : visibleTabs[0].key
  // 유형은 시드가 아니라 실효값을 본다 — 학생이 방금 진단을 마쳤다면 그 결과가 여기 반영돼야 한다.
  const studentType = getStudentType(student)
  const stats = academicData ? academicStudentStats(academicData) : getStudentStatCards(student, studentType)
  // 특이사항 메모(206) — 이름·진단유형 오른쪽 버튼의 레이어 팝업, 메모가 있으면 처음부터 펼쳐 둔다(2026-12-15).
  const note = <StudentNoteToggle studentId={student.id} />

  return (
    <div className="sdv">
      {academicData ? <AcademicStudentHeader data={academicData} action={headerAction} note={note} asPage={asPage} /> : <>
      <header className="admin-page-head">
        <div className="admin-detail-id">
          <DetailTitle asPage={asPage}>{studentDisplayName(student.name, student.id)}</DetailTitle>
          {note}
        </div>
        {headerAction}
      </header>

      {/* 학적 기본값은 한 행 표로 읽는다 — 가운뎃점으로 이어 붙이면 항목 경계가 사라진다. */}
      <dl className="sdv-idbar">
        <div><dt>학과</dt><dd>{student.major}</dd></div>
        <div><dt>학년</dt><dd>{student.grade}학년</dd></div>
        <div><dt>학번</dt><dd>{student.studentNo}</dd></div>
        <div><dt>학점</dt><dd>{student.gpa ?? '없음'}</dd></div>
        <div><dt>어학</dt><dd>{student.language || '없음'}</dd></div>
        <div>
          <dt>진단 유형</dt>
          <dd><span className={studentTypeClass(studentType)}>{studentType && <b>{studentType}</b>}{typeLabel(studentType)}</span></dd>
        </div>
      </dl>
      </>}

      {/* 요약 지표 5장은 학생 라운지와 같은 공용 컴포넌트 — 수정은 StudentStatCards 한 곳에서만 */}
      <StudentStatCards stats={stats} />
      <AiCommentCard studentId={student.id} kind="comprehensive" clampLines={5} />

      <StudentDetailTabs activeTab={activeTab} onChange={setTab} />

      {/* 학사 행이 없는 서비스 전용 학생은 프로필의 학과·학년·학점만 있다. */}
      {activeTab === 'basic' && <BasicInfoTab info={academicData ? basicInfoOf(academicData)
        : { department: student.major, grade: student.grade, gpa: student.gpa == null ? null : String(student.gpa) }} />}
      {activeTab === 'diagnosis' && <DiagnosisTab student={student} />}
      {activeTab === 'counsel' && <CounselTab studentId={student.id} />}
      {activeTab === 'roadmap' && <RoadmapTab student={student} canEdit={canEdit} counselRequestId={counselRequestId} />}
      {activeTab === 'program' && <ProgramTab studentId={student.id} academicRecords={academicData?.programs} />}
      {activeTab === 'gap' && <GapTab student={student} />}
      {activeTab === 'growth' && <GrowthTab student={student} />}
      {activeTab === 'portfolio' && <PortfolioTab student={student} />}
      {activeTab === 'star' && <StarTab student={student} />}
    </div>
  )
}

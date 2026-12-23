import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { LuTarget } from 'react-icons/lu'
import { typeLabel } from '../../src_v2/data/careerProcess'
import { getHeadlineCompetency, getStudentCounselRequests } from '../../src_v2/data/students'
import type { StudentData } from '../../src_v2/data/students'
import { ensurePortfolio, growthSpecDetail, type GrowthEntry, type PortfolioDTO } from '../../shared/growthStore'
import { getActiveCounselorId } from '../data/counselors'
import { getRecordsByStudent } from '../data/counselRecords'
import { cachedJobRecommendations, generateRoadmap, getStudentRoadmap, recommendJobs, type JobRecommendations } from '../data/roadmap'
import { isCare7 } from '../../src_v2/data/counselTrack'
import { roadmapEnvelope } from '../../shared/roadmapStore'
import { useStore } from '../../shared/useRoadmapStore'
import { api, queryString } from '../../shared/api'
import AiProgressModal from '../../shared/AiProgressModal'
import '../../src_v2/components/RoadmapAxisBoard.css'
import './RoadmapCreatePanel.css'

// ─────────────────────────────────────────────────────────────────────────
// 로드맵 생성 패널 (상담사 전용) — /v2/roadmap/skill-tree 「01 AI 현재역량현황」 이식.
//
// ⚠ 공용 컴포넌트가 아니다. 학생 화면(AiRoadmap)과 코드를 공유하지 않는다(사용자 확정).
//   그쪽은 「내 로드맵을 본다」라 생성 후 잠금·변경요청 동선이 붙지만, 이쪽은
//   「상담 중에 담당 학생의 로드맵을 만든다」는 작업 화면이다. 마크업·CSS를 복사해 왔다.
//
// 데이터는 공유한다 — 재료를 뽑는 것은 UI 가 아니라 데이터층이다(academic 리포지토리).
// 학생 화면은 useSkillTree 훅(활성 학생 고정)을 쓰지만 여기는 담당 학생 id 로 직접 부른다.
//
// 흐름: 생성 재료 확인 → 목표 직무 직접 입력 → LLM 생성 → DB 초안 저장.
// ─────────────────────────────────────────────────────────────────────────

/** 학사 수강 이력 한 줄 — 생성기가 LLM 에 보내는 academic_courses 와 같은 행이다. */
interface EvidenceCourse { name: string | null; term: string; comdiv: string | null; state: 'PASSED' | 'ENROLLED' }

interface RoadmapEvidence { aiJournal: string; diagnosisComments: string[] }

/** 성장 기록 칸 — 3건까지 보이고 나머지는 건수로 줄인다. */
function SpecValues({ items, empty }: { items: { key: string; text: string }[] | null; empty: string }) {
  if (!items) return <span>불러오는 중입니다.</span>
  if (items.length === 0) return <span>{empty}</span>
  return (
    <>
      {items.slice(0, 3).map(item => <span key={item.key} className="rcp-spec-item">{item.text}</span>)}
      {items.length > 3 && <span>외 {items.length - 3}건</span>}
    </>
  )
}

const entryText = (entry: GrowthEntry) => [entry.title, growthSpecDetail(entry)].filter(Boolean).join(' · ')

const ICON_PATHS: Record<string, ReactNode> = {
  spark: <><path d="M11 3l1.7 4.3L17 9l-4.3 1.7L11 15l-1.7-4.3L5 9l4.3-1.7z" /><path d="M18.5 14l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z" /></>,
  users: <><path d="M15.5 20v-1.8a3.7 3.7 0 00-3.7-3.7H6.2A3.7 3.7 0 002.5 18.2V20" /><circle cx="9" cy="7.5" r="3.6" /><path d="M21.5 20v-1.8a3.7 3.7 0 00-2.8-3.6M16.5 4.2a3.7 3.7 0 010 6.7" /></>,
  book: <><path d="M4 4.5h6.2a1.8 1.8 0 011.8 1.8v13a1.8 1.8 0 00-1.8-1.8H4z" /><path d="M20 4.5h-6.2a1.8 1.8 0 00-1.8 1.8v13a1.8 1.8 0 011.8-1.8H20z" /></>,
  user: <><path d="M19.5 20.5v-2a4 4 0 00-4-4h-7a4 4 0 00-4 4v2" /><circle cx="12" cy="7.5" r="4" /></>,
  lang: <><path d="M20.5 14.5a2 2 0 01-2 2H7.5l-4 3.5v-15a2 2 0 012-2h13a2 2 0 012 2z" /><path d="M8 9.5h8M8 12.8h5" /></>,
  cert: <><path d="M12 2.8l7.5 2.8v5.6c0 4.8-3.2 7.6-7.5 8.8-4.3-1.2-7.5-4-7.5-8.8V5.6z" /><path d="M9 11.8l2.1 2.1 4.1-4.2" /></>,
  trophy: <><path d="M8 3.5h8v5.2a4 4 0 01-8 0z" /><path d="M8 4.8H5v1.9a3 3 0 003 3M16 4.8h3v1.9a3 3 0 01-3 3" /><path d="M12 12.8v4M9.5 20.5h5" /></>,
  file: <><path d="M14 3v5h5" /><path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z" /><path d="M8.5 13h7M8.5 16.5h4.5" /></>,
  brain: <><path d="M11 4.2a2.6 2.6 0 00-4.6 1.5 2.6 2.6 0 00-1.6 4.5 2.7 2.7 0 00.8 4.6 2.6 2.6 0 004.5 2.2h.9z" /><path d="M13 4.2a2.6 2.6 0 014.6 1.5 2.6 2.6 0 011.6 4.5 2.7 2.7 0 01-.8 4.6 2.6 2.6 0 01-4.5 2.2H13z" /><path d="M12 4v14.5" /></>,
  'check-circle': <><circle cx="12" cy="12" r="9.2" /><path d="M8.2 12.2l2.6 2.6 5-5.2" /></>,
  target: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" /></>,
  alert: <><path d="M12 5.5v8.5" /><path d="M12 18.4h.01" /></>,
  check: <path d="M20 6.5L9.4 17.2 4 11.8" />,
  chev: <path d="M9 5.5l6.5 6.5L9 18.5" />,
}

function AirIcon({ name, className = '' }: { name: keyof typeof ICON_PATHS; className?: string }) {
  return (
    <svg className={`air-icon ${className}`.trim()} viewBox="0 0 24 24" aria-hidden="true">
      {ICON_PATHS[name]}
    </svg>
  )
}

/** 로드맵 핵심역량 칸(RoadmapAxisBoard 의 rab-cell)과 같은 모양 — 추론 근거(why) 줄은 없다. 이수는 완료 칸처럼 체크된다. */
function CourseLine({ row }: { row: EvidenceCourse }) {
  const passed = row.state === 'PASSED'
  return (
    <div className={`rab-cell${passed ? ' is-done' : ''}`}>
      <span className="rab-cell-box" aria-hidden="true" />
      <span className="rab-cell-copy">
        <b title={row.name ?? ''}>{row.name ?? '과목명 없음'}</b>
        <span className="rab-cell-meta">
          <span className="rab-kind">강의</span>
          <span>{row.term.replace('-', '년 ')}학기</span>
          {row.comdiv && <span>{row.comdiv}</span>}
        </span>
      </span>
      <span className="rab-cell-side">
        <span className={`rab-cell-status${passed ? '' : ' is-planned'}`}>{passed ? '이수' : '수강 중'}</span>
      </span>
    </div>
  )
}

export interface RoadmapCreatePanelProps {
  student: StudentData
  /** 상담 진행 화면에서 선택한 신청. 생성과 완료가 같은 상담을 참조한다. */
  counselRequestId?: string
  /** 생성 상담사 이름 — 생성 이력에 남는다. */
  counselorName: string
  /** 생성이 끝났다. 부모가 로드맵을 다시 읽어 3축 보드를 그린다. */
  onGenerated: () => void
  /**
   * 이미 로드맵이 있는 학생을 다시 만드는 중인가(PROCESS.md §6-6).
   * 접힘 없이 바로 펼치고, 지금 로드맵이 어떻게 되는지 경고를 함께 띄운다.
   */
  regenerate?: boolean
  /** 재생성을 그만둘 때. regenerate 일 때만 쓴다. */
  onCancel?: () => void
}

type Phase = 'flow' | 'generating'

export default function RoadmapCreatePanel({
  student, counselorName, counselRequestId, onGenerated, regenerate = false, onCancel,
}: RoadmapCreatePanelProps) {
  const [open, setOpen] = useState(regenerate)
  const [phase, setPhase] = useState<Phase>('flow')
  const [portfolio, setPortfolio] = useState<PortfolioDTO | null>(null)
  const [portfolioError, setPortfolioError] = useState(false)
  const [courseMaterial, setCourseMaterial] = useState<{
    studentId: string; courses: EvidenceCourse[] | null; error: boolean
  }>({ studentId: student.id, courses: null, error: false })
  const rawCourses = courseMaterial.studentId === student.id ? courseMaterial.courses : null
  const coursesError = courseMaterial.studentId === student.id && courseMaterial.error
  const [targetRole, setTargetRole] = useState(roadmapEnvelope(student.id)?.roadmap?.targetRole ?? '')
  const [targetCompany, setTargetCompany] = useState(getStudentRoadmap(student.id)?.targetCompany ?? '')
  const generating = useRef(false)

  // 학생 성장 재료 — 학생상세·포트폴리오와 같은 projection(성장 기록 + 학사 확인 자격). 펼칠 때 읽는다.
  useEffect(() => {
    if (!open) return
    let alive = true
    setPortfolioError(false)
    ensurePortfolio(student.id)
      .then(next => { if (alive) setPortfolio(next) })
      .catch(() => { if (alive) setPortfolioError(true) })
    return () => { alive = false }
  }, [open, student.id])
  // 상담 근거가 없어도 수강 재료는 읽는다. 학생 전환·닫기 후의 늦은 응답은 반영하지 않는다.
  useEffect(() => {
    if (!open) return
    const abort = new AbortController()
    setCourseMaterial({ studentId: student.id, courses: null, error: false })
    void api<{ courses: EvidenceCourse[] }>(`/ai/roadmap-courses/${encodeURIComponent(student.id)}`, { signal: abort.signal })
      .then(result => {
        if (!abort.signal.aborted) setCourseMaterial({ studentId: student.id, courses: result.courses, error: false })
      })
      .catch(() => {
        if (!abort.signal.aborted) setCourseMaterial({ studentId: student.id, courses: null, error: true })
      })
    return () => abort.abort()
  }, [open, student.id])
  // 기록 저장은 상담 스토어를 다시 읽고 dc:counsel-updated 를 낸다. 그 신호에 묶지 않으면
  // 같은 화면에서 방금 저장한 코멘트가 생성 재료에 안 보인다(다른 화면을 다녀와야 보였다).
  const counselRevision = useStore('dc:counsel-updated')
  // 코멘트를 아직 안 쓴 회차가 섞이므로 '코멘트가 있는' 최신 1건을 고른다.
  const lastComment = useMemo(
    () => getRecordsByStudent(student.id).find(r => r.comment?.trim()),
    [student.id, counselRevision],
  )
  const capability = roadmapEnvelope(student.id)?.capabilities
  const canGenerate = regenerate ? capability?.canRegenerate : capability?.canGenerate
  // 로드맵은 CARE 7+ 진로·취업 상담 자리에서 난다(PROCESS.md §6-7). 서버는 그 상담을
  // 근거로 요구하므로 여기서 어느 상담인지 고른다 — 근거 없이는 생성할 수 없다.
  // 첫 로드맵은 **완료된** 상담에서만 난다(상담 완료 → 생성 → 확정). 재생성은 확정된
  // 재상담에서도 미리 만들 수 있고, 그 상담의 완료가 초안을 함께 확정한다.
  const basisRequest = useMemo(
    () => getStudentCounselRequests(student.id)
      .filter(request => (counselRequestId ? request.id === counselRequestId : request.assignedCounselorId === getActiveCounselorId())
        && request.type === '진로취업' && isCare7(request.careTrack)
        && (request.status === '완료' || (regenerate && request.status === '확정')))
      .sort((a, b) => Number(b.status === '확정') - Number(a.status === '확정') || b.requestedAt.localeCompare(a.requestedAt))[0],
    // counselRevision 은 스토어 갱신 신호다 — 완료 처리 직후 같은 화면에서 근거가 생긴다.
    [student.id, counselRequestId, regenerate, counselRevision],
  )
  const [generateError, setGenerateError] = useState('')
  const [aiEvidence, setAiEvidence] = useState<RoadmapEvidence | null>(null)
  const [evidenceError, setEvidenceError] = useState('')
  // AI 분석은 진단 코멘트 여러 건 + AI 상담일지라 길다 — 10줄만 보이고 펼쳐서 본다.
  const analysisText = !basisRequest
    ? '생성 근거가 되는 CARE 7+ 상담을 선택하면 AI 분석 자료를 확인할 수 있습니다.'
    : aiEvidence
      ? [...aiEvidence.diagnosisComments, aiEvidence.aiJournal].filter(Boolean).join('\n\n') || '저장된 진단 코멘트와 AI 상담일지가 없습니다.'
      : '저장된 AI 분석 자료를 확인하고 있습니다.'
  const analysisRef = useRef<HTMLParagraphElement>(null)
  const [analysisOpen, setAnalysisOpen] = useState(false)
  const [analysisLong, setAnalysisLong] = useState(false)
  useEffect(() => {
    const el = analysisRef.current
    if (!el || analysisOpen) return
    setAnalysisLong(el.scrollHeight > el.clientHeight + 1)
  }, [analysisText, analysisOpen, open])
  useEffect(() => {
    if (!open || !basisRequest) return
    const abort = new AbortController()
    setAiEvidence(null); setEvidenceError('')
    void api<RoadmapEvidence>(`/ai/roadmap-evidence/${encodeURIComponent(student.id)}?${queryString({ requestId: basisRequest.id, includeCourses: false })}`, { signal: abort.signal })
      .then(result => { if (!abort.signal.aborted) setAiEvidence(result) })
      .catch(e => { if (!abort.signal.aborted) setEvidenceError(e instanceof Error ? e.message : 'AI 근거를 불러오지 못했습니다.') })
    return () => abort.abort()
  }, [open, student.id, basisRequest?.id, counselRevision])
  const temporary = roadmapEnvelope(student.id)?.capabilities.providerSource === 'development-template'

  const handleGenerate = async () => {
    if (generating.current) return
    const role = targetRole.trim()
    if (!role) { setGenerateError('목표 직무를 입력해 주세요.'); return }
    if (!basisRequest) { setGenerateError('완료된 CARE 7+ 상담을 확인해 주세요.'); return }
    generating.current = true
    setGenerateError('')
    setPhase('generating')
    try {
      await generateRoadmap(student.id, basisRequest.id, role, `상담 ${counselorName}`, targetCompany.trim() || undefined)
      onGenerated()
    } catch (cause) {
      setGenerateError(cause instanceof Error ? cause.message : '로드맵을 만들지 못했습니다. 다시 시도해 주세요.')
    } finally {
      generating.current = false
      setPhase('flow')
    }
  }

  // AI 추천직무 — 같은 탭 세션에서는 메모리 캐시로 다시 보인다(생성 완료 시 비워진다).
  const [recommended, setRecommended] = useState<JobRecommendations | null>(() => cachedJobRecommendations(student.id))
  const [recommending, setRecommending] = useState(false)
  const [recommendError, setRecommendError] = useState('')
  const handleRecommend = async () => {
    if (generating.current || !basisRequest) return
    generating.current = true
    setRecommending(true); setRecommendError('')
    try {
      setRecommended(await recommendJobs(student.id, basisRequest.id))
    } catch (cause) {
      setRecommendError(cause instanceof Error ? cause.message : 'AI 추천직무를 받지 못했습니다. 다시 시도해 주세요.')
    } finally {
      generating.current = false
      setRecommending(false)
    }
  }

  // 재료 2 — 생성기가 보내는 학사 수강 이력(이수·이번 학기 수강 중). 수강 중을 먼저, 그다음 최근 학기 순.
  const courses = useMemo(() => [...(rawCourses ?? [])].sort((a, b) =>
    Number(b.state === 'ENROLLED') - Number(a.state === 'ENROLLED') || b.term.localeCompare(a.term)), [rawCourses])
  const enrolledCount = courses.filter(row => row.state === 'ENROLLED').length
  // 재료 3 — 성장 기록(자기 입력)과 학사·기관이 확인한 자격. 없으면 없다고 쓴다(0건을 지어내지 않는다).
  const specItems = (entries: GrowthEntry[] | undefined) => portfolio
    ? (entries ?? []).map(entry => ({ key: entry.id, text: entryText(entry) })) : portfolioError ? [] : null
  const certItems = portfolio
    ? [...portfolio.academicCerts.map(cert => ({ key: `a-${cert.certId}`, text: `${cert.label}${cert.acquiredAt ? ` (${cert.acquiredAt})` : ''}` })),
       ...portfolio.certs.map(entry => ({ key: entry.id, text: entryText(entry) }))]
    : portfolioError ? [] : null

  // ── 접힘 — 카드 가운데 생성 버튼 하나 ──────────────────────────────────
  if (!open) {
    return (
      <div className="rcp-empty">
        <span className="rcp-empty-ico"><LuTarget /></span>
        <strong>아직 로드맵이 없습니다</strong>
        <p>
          상담일지·수강 정보·학생 성장 데이터를 종합해 3축 15칸 로드맵 1개를 만듭니다.
          <br />{basisRequest
            ? '상담이 완료되었습니다. 이 자리에서 바로 생성하세요.'
            : '상담일지를 저장 후 완료 처리하면 여기서 생성할 수 있습니다.'}
        </p>
        {/* 잠긴 자리는 빈 화면이 아니다 — 비활성 버튼 + 위 안내(PROCESS.md §2 구현규칙 1). */}
        <button type="button" className="admin-btn admin-btn-primary" disabled={!basisRequest} onClick={() => setOpen(true)}>
          로드맵 생성
        </button>
      </div>
    )
  }

  return (
    <div className="rcp">
      <AiProgressModal open={phase === 'generating' || recommending}
        title={recommending ? 'AI가 추천직무를 분석하고 있습니다' : 'AI가 로드맵을 생성하고 있습니다'}
        progress={recommending
          ? '전공·수강 과목의 강의계획서·자격·활동을 직무별 요구 역량과 비교하고 있습니다.'
          : '진단·상담·수강 정보를 분석해 맞춤형 로드맵을 만들고 있습니다.'}
        description={recommending ? '추천이 완료되면 직무 목록을 표시합니다. 잠시 기다려 주세요.' : '로드맵 생성과 저장이 완료되면 결과를 표시합니다. 잠시 기다려 주세요.'} />
      {temporary && <p className="rcp-warn">현재는 <b>개발용 임시 로드맵</b>을 생성합니다. 선택한 직무의 예시이며 RAG·LLM 분석 결과가 아닙니다.</p>}
      {generateError && <p className="air-run-error" role="alert">{generateError}</p>}
      {/* 재생성은 지금 로드맵을 버리는 일이다 — 무엇이 어떻게 되는지 먼저 말한다. */}
      {regenerate && (
        <p className="rcp-warn">
          지금 로드맵은 <b>스냅샷으로 보관</b>되고 새 로드맵으로 바뀝니다.
          <b> 완료한 칸은 이월되지 않습니다</b> — 지난 이행 실적은 스냅샷에서 조회합니다.
        </p>
      )}

      <div className="air-sec-head">
        <span className="air-sec-no">01</span>
        <h2 className="air-sec-title">AI 현재역량현황</h2>
      </div>
      <p className="air-sec-desc">
        진단·상담 결과와 수강 정보, 학생 스펙을 종합하여 AI가 분석하고 목표 직무를 설정합니다.
      </p>

      <div className="air-sources">
        {/* 재료 1 — 진단유형 / 상담 */}
        <article className="air-src is-mint">
          <div className="air-src-head">
            <span className="air-src-ico"><AirIcon name="users" /></span>
            <h3 className="air-src-title">진단유형 / 상담</h3>
          </div>
          <div className="air-src-body">
            <dl className="air-kv">
              <div className="air-kv-row">
                <dt>확정 유형</dt>
                <dd>
                  <span className="air-badge is-mint">
                    {student.studentType ? `${student.studentType} ${typeLabel(student.studentType)}` : '유형 미정'}
                  </span>
                </dd>
              </div>
              <div className="air-kv-row">
                <dt>상담 코멘트</dt>
                <dd>
                  {lastComment
                    ? <p>{lastComment.comment}<em className="air-kv-by">{lastComment.counselorName} · {lastComment.date}</em></p>
                    : <p>아직 등록된 상담 코멘트가 없습니다.</p>}
                </dd>
              </div>
            </dl>
            <section className="air-analysis">
              <h4>AI 분석</h4>
              {evidenceError && <p role="alert">{evidenceError}</p>}
              <p ref={analysisRef} id="rcp-ai-analysis" className={`air-analysis-text${analysisOpen ? '' : ' is-clamped'}`}>{analysisText}</p>
              {(analysisLong || analysisOpen) && (
                <button type="button" className="air-analysis-more" aria-expanded={analysisOpen} aria-controls="rcp-ai-analysis"
                  onClick={() => setAnalysisOpen(value => !value)}>
                  {analysisOpen ? '접기' : '펼쳐 보기'}
                </button>
              )}
              {/* 대표 역량이 없으면(점수 0인 신입생) 줄을 긋지 않는다 — 빈 구분선만 남는다. */}
              {getHeadlineCompetency(student).length > 0 && (
              <ul className="air-checks">
                {getHeadlineCompetency(student).map(item => {
                  const strong = item.type === 'strength'
                  return (
                    <li key={item.label} className={strong ? 'is-strength' : 'is-weak'}>
                      <span className="air-check-mark">
                        <AirIcon name={strong ? 'check' : 'alert'} />
                      </span>
                      {item.label} {strong ? '강점' : '약점'} ({item.value}점)
                    </li>
                  )
                })}
              </ul>
              )}
            </section>
          </div>
        </article>

        {/* 재료 2 — 수강강의 / 학과 */}
        <article className="air-src is-blue">
          <div className="air-src-head">
            <span className="air-src-ico"><AirIcon name="book" /></span>
            <h3 className="air-src-title">수강강의 / 학과</h3>
          </div>
          <div className="air-src-body">
            <section className="air-courses">
              <h4>
                나의 수강 강의
                {courses.length > 0 && <span className="rcp-course-count">{courses.length}과목{enrolledCount > 0 ? ` · 수강 중 ${enrolledCount}` : ''}</span>}
              </h4>
              {courses.length > 0 && (
                <div className="rcp-course-list">
                  {courses.map((row, index) => <CourseLine key={`${row.term}-${row.name}-${index}`} row={row} />)}
                </div>
              )}
              {courses.length === 0 && (
                <p className="air-course-empty">
                  {coursesError ? '수강 이력을 불러오지 못했습니다.'
                    : rawCourses ? '이수했거나 이번 학기에 수강 중인 강의가 없습니다.' : '수강 이력을 불러오는 중입니다.'}
                </p>
              )}
            </section>
          </div>
        </article>

        {/* 재료 3 — 학생 성장 */}
        <article className="air-src is-violet">
          <div className="air-src-head">
            <span className="air-src-ico"><AirIcon name="user" /></span>
            <h3 className="air-src-title">학생 성장</h3>
          </div>
          <div className="air-src-body">
            <dl className="air-specs">
              <div className="air-spec">
                <span className="air-spec-ico"><AirIcon name="lang" className="sm" /></span>
                <dt>어학 성적</dt>
                <dd><SpecValues items={specItems(portfolio?.languages)} empty="등록된 어학 성적이 없습니다." /></dd>
              </div>
              <div className="air-spec">
                <span className="air-spec-ico"><AirIcon name="cert" className="sm" /></span>
                <dt>자격증</dt>
                <dd><SpecValues items={certItems} empty="보유한 자격증이 없습니다." /></dd>
              </div>
              <div className="air-spec">
                <span className="air-spec-ico"><AirIcon name="trophy" className="sm" /></span>
                <dt>수상·공모전</dt>
                <dd><SpecValues items={specItems(portfolio?.awards)} empty="등록된 수상·공모전이 없습니다." /></dd>
              </div>
              <div className="air-spec">
                <span className="air-spec-ico"><AirIcon name="file" className="sm" /></span>
                <dt>프로젝트</dt>
                <dd><SpecValues items={specItems(portfolio?.projects)} empty="등록된 프로젝트가 없습니다." /></dd>
              </div>
              {portfolioError && <p className="air-course-empty" role="alert">성장 기록을 불러오지 못했습니다.</p>}
            </dl>
          </div>
        </article>
      </div>

      {/* 재료 3종 → AI 오브 커넥터 */}
      <div className="air-connector" aria-hidden="true">
        <span className="air-drop" style={{ left: '16.3%' }} />
        <span className="air-drop" style={{ left: '50%' }} />
        <span className="air-drop" style={{ left: '83.7%' }} />
        <span className="air-bus" style={{ left: '16.3%', right: '16.3%' }} />
        <span className="air-tail" style={{ left: '36.8%' }} />
      </div>

      {phase === 'generating' ? (
        <div className="air-run" role="status" aria-live="polite" aria-busy="true">
          <h4>AI가 맞춤형 로드맵을 생성하고 있습니다</h4>
          <p>{[targetCompany.trim(), targetRole.trim()].filter(Boolean).join(' ')} 기준으로 진단·상담·수강 정보와 내부 근거를 검토하고 있습니다.</p>
          <p>생성이 끝나면 3축 15칸 초안을 DB에 저장합니다. 잠시 기다려 주세요.</p>
        </div>
      ) : (
        <div className="rcp-target-row">
          <div className="air-flow-card rcp-target-input">
            <h4><AirIcon name="target" />목표 직무 직접 입력</h4>
            <label htmlFor={`rcp-target-${student.id}`}>목표 직무</label>
            <input id={`rcp-target-${student.id}`} value={targetRole} maxLength={200}
              placeholder="예: 자동차 부품 품질관리 엔지니어"
              onChange={event => { setTargetRole(event.target.value); setGenerateError('') }} />
            <label htmlFor={`rcp-company-${student.id}`}>희망 기업 (선택)</label>
            <input id={`rcp-company-${student.id}`} value={targetCompany} maxLength={200}
              placeholder="예: LG CNS"
              onChange={event => { setTargetCompany(event.target.value); setGenerateError('') }} />
            <p>직무명과 희망 업무를 자유롭게 입력하세요. 희망 기업을 입력하면 그 기업의 직무 요건에 맞춰 로드맵 활동을 추천합니다.</p>
            <button type="button" className="admin-btn admin-btn-primary"
              disabled={!targetRole.trim() || !canGenerate || !basisRequest}
              onClick={() => { void handleGenerate() }}>AI 분석 · 로드맵 생성 및 저장</button>
            {!canGenerate && <p>로드맵 생성 서비스 설정을 확인해 주세요.</p>}
            {!basisRequest && <p>완료된 CARE 7+ 상담이 필요합니다.</p>}
          </div>

          <div className="air-flow-card rcp-job-rec">
            <div className="rcp-job-rec-head">
              <h4><AirIcon name="spark" />AI 추천직무</h4>
              {recommended && (
                <button type="button" className="admin-btn sm" disabled={recommending || !basisRequest}
                  onClick={() => { void handleRecommend() }}>재추천</button>
              )}
            </div>
            {recommending ? (
              <p className="rcp-job-rec-note" role="status" aria-live="polite">
                전공·수강 과목의 강의계획서·자격·활동을 직무별 요구 역량과 비교하고 있습니다.
              </p>
            ) : recommended ? (
              <>
              {recommended.draft && <p className="rcp-job-rec-note">● 확인된 역량 · ○ 근거 미확인. 검토 전 초안 직무 지식그래프 기준입니다. 적합도는 확인된 근거만으로 계산하므로 근거가 적으면 낮게 나옵니다.</p>}
              {recommended.jobs.length === 0 && <p className="rcp-job-rec-note">추천할 근거가 부족합니다. 목표 직무를 직접 입력해 주세요.</p>}
              <ol className="rcp-job-list">
                {recommended.jobs.map(job => (
                  <li key={job.title}>
                    {/* 고르면 왼쪽 목표 직무 칸에 채운다 — 상담사가 다듬어 생성한다. */}
                    <button type="button" className={`rcp-job${targetRole.trim() === job.title ? ' is-on' : ''}`}
                      aria-pressed={targetRole.trim() === job.title}
                      onClick={() => { setTargetRole(job.title); setGenerateError('') }}>
                      <span className="rcp-job-title">{job.title}<b className="rcp-job-fit">{job.fit === null ? '전공 기준' : `적합도 ${job.fit}%`}</b></span>
                      {job.reasons.map(reason => <span key={reason} className="rcp-job-reason">{reason}</span>)}
                      <span className="rcp-job-reason">요구 역량 {job.matched.length + job.gaps.length}개 중 {job.matched.length}개 확인</span>
                      {/* 역량 노드 — ● 확인(올리면 근거가 된 강의계획서 문장), ○ 근거 미확인 */}
                      <span className="rcp-job-nodes">
                        {job.matched.map(node => (
                          <span key={node.skill} className="rcp-job-node is-on"
                            title={node.excerpt ? `${node.source} 강의계획서: ${node.excerpt}` : node.source}>{node.skill}</span>
                        ))}
                        {job.gaps.map(skill => <span key={skill} className="rcp-job-node" title="근거 미확인">{skill}</span>)}
                      </span>
                      {[...new Set(job.matched.map(node => node.source))].map(source => (
                        <span key={source} className="rcp-job-reason">
                          {source} → {job.matched.filter(node => node.source === source).map(node => node.skill).join(', ')}
                        </span>
                      ))}
                    </button>
                  </li>
                ))}
              </ol>
              </>
            ) : (
              <>
                <p className="rcp-job-rec-note">
                  학생의 전공에 연결된 직무 가운데 수강 과목의 강의계획서·자격증·어학·수료 비교과·성장 기록이 요구 역량과 잘 맞는 순서로 최대 5개를 추천합니다.
                  이름·학번·연락처 등 개인정보는 보내지 않습니다.
                </p>
                <button type="button" className="admin-btn admin-btn-primary" disabled={!basisRequest}
                  onClick={() => { void handleRecommend() }}>AI 추천직무 받기</button>
              </>
            )}
            {recommendError && <p className="air-pick-error" role="alert">{recommendError}</p>}
          </div>
        </div>
      )}

      {phase === 'flow' && (
        <div className="rcp-actions">
          <button
            type="button"
            className="admin-btn sm"
            onClick={() => (regenerate ? onCancel?.() : setOpen(false))}
          >
            {regenerate ? '재생성 취소' : '접기'}
          </button>
        </div>
      )}
    </div>
  )
}

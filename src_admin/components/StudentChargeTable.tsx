import { studentDisplayName } from '../../shared/studentDisplayName'
import { useExportSelection } from '../../shared/useExportSelection'
import PageNumbers from '../../shared/components/PageNumbers'
import {
  LuChevronLeft, LuChevronRight, LuClipboardCheck, LuFrown, LuLoaderCircle, LuSearch, LuSparkles, LuStar, LuTriangleAlert,
} from 'react-icons/lu'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  queryStudentRoster,
  fetchRosterMetadata,


  enrollStatusClass,
  isFocusFilter,
  studentTypeClass,
} from '../data/studentRoster'
import type { FocusFilter } from '../data/studentRoster'
import { STUDENT_TYPES, typeLabel } from '../../src_v2/data/careerProcess'
import { totalPages } from '../data/query'
import { useListData } from '../hooks/useListData'
import EmptyState from './EmptyState'
import { PageTitle } from './PageCrumb'
import StudentDetailModal from './StudentDetailModal'
import { getActiveUser } from '../data/staff'
import { queryAcademicStudents, fetchAcademicStudentMetadata, downloadAcademicStudents } from '../data/academicStudents'
import type { RosterStudent } from '../data/studentRoster'
import { useMetadata } from '../../shared/useMetadata'
import CollegeDeptFilter from '../../shared/CollegeDeptFilter'
import type { CollegeDeptValue } from '../../shared/CollegeDeptFilter'
import './StudentChargeTable.css'
import DiagnosisManagementModal from './DiagnosisManagementModal'

// ─────────────────────────────────────────────────────────────────────────
// 상담사 학생 목록 표 (담당·전체 공유) — 번호·학생·학과·학년·진단 유형·학적·IAP 이행률.
// 이 값의 이름은 데이터층(roadmap.ts·counselorDashboard.ts)이 쓰는 '이행률'을 따른다.
// 행을 누르면 /students/:id 상세 페이지로 간다.
//
// 담당 목록(/students)과 전체 목록(/students/all)은 같은 표·같은 데이터 항목이고
// 조회 범위만 다르다 → 표를 두 벌 만들지 않는다(CLAUDE.md 규칙 12).
//   - departments: 조회 스코프. 빈 배열 = 전 학과(studentRoster.getFullRoster 규약).
//     데이터 층에서 거른다 — 화면에서 filter 하지 않는다.
//   - scopeLabel: 머리글 설명 앞부분. 총원·집중관리 집계는 이 컴포넌트가 붙인다.
// ─────────────────────────────────────────────────────────────────────────
const ALL = '전체'
/** 재검사 신청 시각(ISO) → KST 날짜 YYYY-MM-DD */
const requestDate = (iso: string) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(new Date(iso))

type RosterSummary = Awaited<ReturnType<typeof fetchRosterMetadata>>['summary']

/**
 * 목록 필터 버튼 — 라벨·색만 갖는다. 누가 고위험군인지는 데이터층(studentRoster)이
 * 판정한다. 홈 「집중관리 현황」 카드가 같은 focus 코드로 링크를 건다.
 *
 * STAR 트랙은 판정이 아니라 **선발 트랙 소속**이라 집중관리 두 개와 성격이 다르다 —
 * 같은 줄에 두되 구분선으로 갈라 놓는다(집중관리로 읽히면 안 된다).
 */
const FOCUS_BUTTONS: { focus: FocusFilter; label: string; tone: string; count: (s: RosterSummary) => number }[] = [
  { focus: 'care7', label: 'CARE 7+', tone: 'is-sky', count: s => s.care7Count },
  { focus: 'star', label: 'STAR 트랙', tone: 'is-star', count: s => s.starCount },
]

interface StudentChargeTableProps {
  academic?: boolean
  diagnosis?: boolean
  departments: string[]
  title: string
  /** 생략하면 머리글 설명(범위 · 총원 · 하위 계층)을 그리지 않는다. */
  scopeLabel?: string
  /**
   * 마지막 칸이 무엇인가.
   *   roster  — IAP 이행률 (기본). 행을 누르면 학생 상세 페이지로 간다.
   *   roadmap — 로드맵이 없으면 「생성」 버튼, 있으면 이행률. 행/버튼은 onPickStudent 로 나간다.
   * 표·필터·페이지네이션을 두 벌 만들지 않으려고 마지막 칸만 갈아 끼운다(CLAUDE.md 규칙 12).
   */
  mode?: 'roster' | 'roadmap'
  /** roadmap 모드에서 행 또는 「생성」을 눌렀을 때. 지정하면 상세 페이지 이동 대신 이걸 부른다. */
  onPickStudent?: (studentId: string) => void
  /** 값이 바뀌면 로드맵 보유 여부를 다시 읽는다(생성 직후 목록 갱신용). */
  refreshKey?: number
}

export default function StudentChargeTable({
  departments, title, scopeLabel, mode = 'roster', onPickStudent, refreshKey = 0, academic = false, diagnosis = false,
}: StudentChargeTableProps) {
  useMetadata()
  const navigate = useNavigate()
  const deptKey = departments.join(',')
  const isRoadmap = mode === 'roadmap'

  // 집중관리 필터는 주소에 남긴다 — 홈 카드가 ?focus= 로 열고, 뒤로가기가 그대로 동작한다.
  const [searchParams, setSearchParams] = useSearchParams()
  const focusParam = searchParams.get('focus')
  const focus = isFocusFilter(focusParam) ? focusParam : undefined

  // 검색어는 입력 즉시가 아니라 「검색하기」(또는 Enter)로 적용한다.
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [major, setMajor] = useState(ALL)
  const [grade, setGrade] = useState(ALL)
  const [type, setType] = useState(ALL)
  const [status, setStatus] = useState(ALL)
  const [academicLevel, setAcademicLevel] = useState(ALL)
  // 학사 목록(academic)의 단과대학·학과 — 코드(공용 CollegeDeptFilter). 담당 목록은 아래 학과명 select 를 쓴다.
  const [org, setOrg] = useState<CollegeDeptValue>({ college: '', dept: '' })
  const [sex, setSex] = useState('')
  const [graduationFrom, setGraduationFrom] = useState('')
  const [graduationTo, setGraduationTo] = useState('')
  const [pageSize, setPageSize] = useState(academic ? 100 : 20)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState('')
  const [selectedAcademic, setSelectedAcademic] = useState<RosterStudent | null>(null)
  const [diagnosisStudent, setDiagnosisStudent] = useState<RosterStudent | null>(null)
  const [retakePending, setRetakePending] = useState(false)
  const [page, setPage] = useState(1)

  // 필터 옵션·헤더 집계는 전체 집합에서(현재 페이지가 아니라). DB 전환 시 별도 집계 엔드포인트.
  const [metadata, setMetadata] = useState<Awaited<ReturnType<typeof fetchRosterMetadata>>>({
    options: { majors: [], grades: [], types: [], tiers: [], statuses: [] },
    summary: { total: 0, focusCount: 0, highRiskCount: 0, coreCareCount: 0, starCount: 0, care7Count: 0 },
  })
  const [metadataError, setMetadataError] = useState<Error | null>(null)
  const [metadataRetry, setMetadataRetry] = useState(0)
  useEffect(() => {
    let cancelled = false
    setMetadataError(null)
    const metadataRequest = academic ? fetchAcademicStudentMetadata(diagnosis) : fetchRosterMetadata(departments, undefined, undefined, isRoadmap)
    metadataRequest.then(value => {
      if (!cancelled) setMetadata(value)
    }).catch((error: Error) => { if (!cancelled) setMetadataError(error) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deptKey, refreshKey, metadataRetry, academic, diagnosis, isRoadmap])
  const { options, summary } = metadata

  // 서버(목업) 조회 — useListData가 useEffect+레이스 cleanup을 담당. DB 전환 시 훅 내부만 교체.
  const listParams = {
    page,
    pageSize,
    q: query,
    departments,
    filters: {
      roadmapReady: isRoadmap ? 'Y' : undefined,
      diagnosed: diagnosis ? 'Y' : undefined,
      retakePending: diagnosis && retakePending ? 'Y' : undefined,
      major: major === ALL ? undefined : major,
      grade: grade === ALL ? undefined : grade,
      studentType: type === ALL ? undefined : type,
      status: status === ALL ? undefined : status,
      academicLevel: academicLevel === ALL ? undefined : academicLevel,
      collegeCode: academic && org.college ? org.college : undefined,
      deptCode: academic && org.dept ? org.dept : undefined,
      sex: sex || undefined,
      graduationFrom: graduationFrom || undefined,
      graduationTo: graduationTo || undefined,
      focus,
      contact: academic ? searchParams.get('contact') || undefined : undefined,
    },
  }
  const { data: result, isLoading: loading, error, refetch } = useListData(academic ? queryAcademicStudents : queryStudentRoster, listParams)
  const selection = useExportSelection(JSON.stringify([query, listParams.filters, deptKey]), result.items, row => row.id, loading)
  const exportExcel = async () => {
    if (!selection.count) return
    setExporting(true); setExportError('')
    try { await downloadAcademicStudents(listParams, selection.ids) }
    catch (e) { setExportError(e instanceof Error ? e.message : '다운로드에 실패했습니다.') }
    finally { setExporting(false) }
  }

  // 필터 변경 시 항상 1페이지부터
  const onFilter = (setter: (v: string) => void) => (v: string) => {
    setter(v)
    setPage(1)
  }

  const submitSearch = () => {
    setQuery(draft.trim())
    setPage(1)
  }

  /** 같은 버튼을 다시 누르면 해제된다. 주소에서 focus 를 지워 '전체'로 돌아간다. */
  const toggleFocus = (next: FocusFilter) => {
    const params = new URLSearchParams(searchParams)
    if (focus === next) params.delete('focus')
    else params.set('focus', next)
    setSearchParams(params, { replace: true })
    setPage(1)
  }

  const items = result.items
  const totalCount = result.totalCount
  const pages = totalPages(result)

  // 「생성해야 할 학생」 판정은 데이터층이 한다 — 로스터 학생과 상세 학생의 규칙이 다르다.
  const pending = useMemo(
    () => new Set(isRoadmap ? items.filter(s => !s.hasRoadmap).map(s => s.id) : []),
    [items, isRoadmap, refreshKey],
  )
  const pick = (id: string) => {
    if (academic) { setSelectedAcademic(items.find(s => s.id === id) ?? null); return }
    if (onPickStudent) onPickStudent(id)
    else navigate(`/students/${id}`)
  }

  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div>
          <PageTitle>{title}</PageTitle>
          {scopeLabel && (
            <p className="admin-page-meta">
              {scopeLabel} · 총 {summary.total}명
              {summary.focusCount > 0 && (
                <>
                  {/* 계층(상·중·하) 집계다. 아래 버튼의 고위험군·핵심관리대상과는 다른 기준이라
                      이름을 겹치게 쓰지 않는다. */}
                  {' '}· <span className="admin-focus-inline"><LuTriangleAlert /> 하위 계층 {summary.focusCount}명</span>
                </>
              )}
            </p>
          )}
        </div>
      </header>

      {/* 집중관리 분류 — 인원과 판정은 데이터층이 준다(홈 카드와 같은 수치) */}
      <div className="admin-focus-filter">
        <span className="admin-focus-filter-label">학생 분류</span>
        <button
          type="button"
          className={`admin-focus-btn${focus || retakePending ? '' : ' is-on'}`}
          onClick={() => { setSearchParams(new URLSearchParams(), { replace: true }); setRetakePending(false); setPage(1) }}
        >
          전체 <em>{summary.total}</em>
        </button>
        {FOCUS_BUTTONS.map(b => (
          <span key={b.focus} className="admin-focus-slot">
            {/* STAR 트랙 앞에서 한 번 끊는다 — 앞 두 개만 집중관리 판정이다. */}
            {b.focus === 'star' && <i className="admin-focus-sep" aria-hidden="true" />}
            <button
              type="button"
              className={`admin-focus-btn ${b.tone}${focus === b.focus ? ' is-on' : ''}`}
              onClick={() => toggleFocus(b.focus)}
            >
              {b.focus === 'star' && <LuStar />}
              {b.label} <em>{b.count(summary)}</em>
            </button>
          </span>
        ))}
        {diagnosis && <span className="admin-focus-slot">
          <i className="admin-focus-sep" aria-hidden="true" />
          <button
            type="button"
            className={`admin-focus-btn is-sky${retakePending ? ' is-on' : ''}`}
            aria-pressed={retakePending}
            onClick={() => { setRetakePending(value => !value); setPage(1) }}
          >
            재검사 요청 대기 <em>{summary.retakePendingCount ?? 0}</em>
          </button>
        </span>}
      </div>

      {/* 필터/검색 — 옵션은 전체 조회 집합에서 파생 */}
      <form
        className={`admin-filterbar${academic ? ' academic-student-filters' : ''}`}
        onSubmit={e => { e.preventDefault(); submitSearch() }}
      >
        <div className="admin-search">
          <LuSearch />
          <input
            type="text"
            value={draft}
            onChange={e => setDraft(e.target.value)}
            placeholder="이름·학번·학과·유형 검색"
            aria-label="학생 검색"
          />
        </div>
        {academic && <label className="admin-select">
          <span>학부/대학원</span>
          <select value={academicLevel} onChange={e => onFilter(setAcademicLevel)(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            <option value="학부">학부</option>
            <option value="대학원">대학원</option>
          </select>
        </label>}
        {academic
          ? <CollegeDeptFilter labelClassName="admin-select" collegeLabel="대학" deptLabel="학과" allLabel={ALL}
              options={options.depts ?? []} college={org.college} dept={org.dept}
              onChange={next => { setOrg(next); setPage(1) }} />
          : <label className="admin-select">
              <span>학과</span>
              <select value={major} onChange={e => onFilter(setMajor)(e.target.value)}>
                <option value={ALL}>{ALL}</option>
                {options.majors.map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>}
        <label className="admin-select">
          <span>학년</span>
          <select value={grade} onChange={e => onFilter(setGrade)(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            {(academic ? [1, 2, 3, 4, 5] : options.grades).map(g => <option key={g} value={String(g)}>{g}학년</option>)}
          </select>
        </label>
        <label className="admin-select">
          <span>유형</span>
          <select value={type} onChange={e => onFilter(setType)(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            {(academic ? STUDENT_TYPES.map(t => t.code) : options.types).map(t => <option key={t} value={t}>{typeLabel(t)}</option>)}
          </select>
        </label>
        <label className="admin-select">
          <span>학적</span>
          <select value={status} onChange={e => onFilter(setStatus)(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            {options.statuses.map(st => <option key={st} value={st}>{st}</option>)}
          </select>
        </label>
        <button type="submit" className="admin-btn admin-btn-primary admin-filter-submit">
          <LuSearch /> 검색하기
        </button>
        {academic && <>
          <label className="admin-select"><span>조회인원</span>
            <select value={pageSize} onChange={e => { setPageSize(Number(e.target.value)); setPage(1) }}>
              {[100,200,300].map(n => <option key={n} value={n}>{n}명</option>)}
            </select>
          </label>
          <label className="admin-select"><span>졸업년월 시작</span>
            <input type="month" value={graduationFrom} max={graduationTo || undefined} onChange={e => onFilter(setGraduationFrom)(e.target.value)} />
          </label>
          <label className="admin-select"><span>졸업년월 종료</span>
            <input type="month" value={graduationTo} min={graduationFrom || undefined} onChange={e => onFilter(setGraduationTo)(e.target.value)} />
          </label>
          <fieldset className="academic-sex-filter"><legend>성별</legend>
            {/* 학사 성별 원값: '0' 남 · 그 외 여 — '1' 은 서버가 '0' 이 아닌 값으로 거른다 */}
            {[['','전체'],['0','남자'],['1','여자']].map(([value,label]) =>
              <label key={value}><input type="radio" name="academic-sex" value={value} checked={sex===value} onChange={() => onFilter(setSex)(value)} /> {label} </label>)}
          </fieldset>
        </>}
      </form>

      <div className="admin-toolbar">
        <span className="admin-toolbar-count">
          {/* 걸린 필터는 위 「학생 분류」 버튼의 선택 상태로 보인다 — 결과 줄에는 인원만 적는다(2026-12-17 사용자 요청). */}
          검색 결과 {totalCount}명
          {loading && <LuLoaderCircle className="admin-spin" />}
        </span>
        {academic && <div className="admin-toolbar-actions">
          <button type="button" className="admin-btn admin-btn-primary" disabled={exporting || loading || !!error || selection.count===0} onClick={exportExcel}>
            {exporting ? '엑셀 생성 중…' : `엑셀 다운로드 (${selection.count})`}
          </button>
        </div>}
      </div>
      {exportError && <p role="alert">{exportError}</p>}

      <section className="admin-card">
        {error || metadataError ? (
          <EmptyState icon={LuTriangleAlert} message={(error ?? metadataError)!.message}
            action={{ label: '다시 시도', onClick: () => { refetch(); setMetadataRetry(n => n + 1) } }} />
        ) : loading && items.length === 0 ? (
          <div className="admin-loading"><LuLoaderCircle className="admin-spin" /> 불러오는 중…</div>
        ) : items.length === 0 ? (
          <EmptyState icon={LuFrown} message="조건에 맞는 학생이 없습니다." />
        ) : (
          <>
            <div className={`admin-roster admin-charge-roster${academic ? " has-export-selection" : ""}${diagnosis ? ' diagnosis-management-roster' : ''}`}>
              <div className="admin-roster-head">
                {academic && <span>{selection.header}</span>}<span>번호</span>
                <span>학생</span>
                <span>학과</span>
                <span>학년</span>
                <span>진단 유형</span>
                {diagnosis && <><span>신청 날짜</span><span>진단 관리</span><span>학점</span></>}
                <span>학적</span>
                <span>{isRoadmap ? '로드맵' : 'IAP 이행률'}</span>
              </div>
              {items.map((s, i) => {
                const needs = pending.has(s.id)
                const cells = (
                  <>
                    {/* 페이지가 넘어가도 이어지는 통 번호 (1페이지 20명이면 2페이지는 21부터) */}
                    {academic && <span>{selection.checkbox(s, s.name)}</span>}<span className="admin-roster-no">{(page - 1) * pageSize + i + 1}</span>
                    <span className="admin-roster-student admin-name-cell">
                      <span><strong>{studentDisplayName(s.name, s.id, s.star)}</strong>
                        {academic && <small style={{ display: 'block' }}>{s.studentNo} · {s.academicLevel}</small>}
                      </span>
                      {s.hasDetail && <span className="admin-tag admin-tag-soft">상세</span>}
                    </span>
                    <span className="admin-roster-cell">{s.major}</span>
                    <span className="admin-roster-cell">{s.grade == null ? '미상' : `${s.grade}학년`}</span>
                    <span className="admin-roster-cell">
                      {/* 유형은 '코드 → 라벨' 순서로 읽는다 (T3 역량성장형) */}
                      <span className={studentTypeClass(s.studentType)}><b>{s.studentType}</b>{typeLabel(s.studentType)}</span>
                    </span>
                    {diagnosis && <>
                      <span className="admin-roster-cell">{s.retakeRequestedAt ? requestDate(s.retakeRequestedAt) : '—'}</span>
                      <span><button type="button" className="admin-btn sm admin-btn-ghost diagnosis-manage-btn" onClick={e => { e.stopPropagation(); setDiagnosisStudent(s) }}><LuClipboardCheck aria-hidden />진단 관리</button></span>
                      <span className="admin-roster-cell">{s.gpa ?? '—'}</span>
                    </>}
                    <span className="admin-roster-cell">
                      <span className={enrollStatusClass(s.status)}>{s.status}</span>
                    </span>
                    {needs ? (
                      <span className="admin-roster-cell">
                        <button
                          type="button"
                          className="admin-btn admin-btn-primary sm"
                          onClick={e => { e.stopPropagation(); pick(s.id) }}
                        >
                          <LuSparkles /> 생성
                        </button>
                      </span>
                    ) : (
                      <span className="admin-roster-progress">
                        <span className="admin-progress-track">
                          <span className="admin-progress-fill" style={{ width: `${s.progress}%` }} />
                        </span>
                        <em>{s.progress}%</em>
                      </span>
                    )}
                  </>
                )

                // roadmap 모드는 칸 안에 버튼이 들어가므로 행을 button 으로 둘 수 없다
                // (버튼 안의 버튼은 잘못된 마크업이다). 클래스가 같아 보이는 것은 그대로다.
                return isRoadmap || academic ? (
                  <div
                    key={s.id}
                    role="button"
                    tabIndex={0}
                    className="admin-roster-row"
                    onClick={() => pick(s.id)}
                    onKeyDown={e => {
                      if (e.target !== e.currentTarget) return
                      if (e.key !== 'Enter' && e.key !== ' ') return
                      e.preventDefault()
                      pick(s.id)
                    }}
                  >
                    {cells}
                  </div>
                ) : (
                  <button key={s.id} type="button" className="admin-roster-row" onClick={() => pick(s.id)}>
                    {cells}
                  </button>
                )
              })}
            </div>

            {pages > 1 && (
              <div className="admin-pagination">
                <button type="button" className="admin-page-btn" disabled={page === 1} onClick={() => setPage(p => Math.max(1, p - 1))}>
                  <LuChevronLeft />
                </button>
                <PageNumbers page={page} pages={pages} onChange={setPage} />
                <button type="button" className="admin-page-btn" disabled={page === pages} onClick={() => setPage(p => Math.min(pages, p + 1))}>
                  <LuChevronRight />
                </button>
              </div>
            )}
          </>
        )}
      </section>
      {selectedAcademic && <StudentDetailModal studentId={selectedAcademic.id} role={getActiveUser().role}
        onClose={() => setSelectedAcademic(null)} />}
      {diagnosisStudent && <DiagnosisManagementModal student={diagnosisStudent} onClose={() => { setDiagnosisStudent(null); refetch(); setMetadataRetry(n => n + 1) }} />}
    </div>
  )
}

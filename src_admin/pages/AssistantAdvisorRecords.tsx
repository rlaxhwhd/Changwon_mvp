import { studentDisplayName } from '../../shared/studentDisplayName'
import PageNumbers from '../../shared/components/PageNumbers'
import { useEffect, useState } from 'react'
import { downloadXlsx } from '../../shared/xlsx'
import { queryString } from '../../shared/api'
import { useNavigate } from 'react-router-dom'
import {
  LuChevronLeft,
  LuChevronRight,
  LuFrown,
  LuLoaderCircle,
  LuSearch,
} from 'react-icons/lu'
import EmptyState from '../components/EmptyState'
import { PageTitle } from '../components/PageCrumb'
import type { Assistant } from '../data/assistants'
import {
  getAdviseeTabCounts,
  queryAdviseeCounselStatus,
  queryProfessorCounselStats,
  sendNudge,
} from '../data/profCounselRecords'
import type { AdviseeTab, ProfessorCounselStats } from '../data/profCounselRecords'
import { totalPages } from '../data/query'
import { PROF_COUNSEL_CATEGORIES } from '../data/schema/profCounselRecord'
import { getActiveUser } from '../data/staff'
import { getRosterFilterOptions } from '../data/studentRoster'
import { useListData } from '../hooks/useListData'

const ALL = '전체'
const PAGE_SIZE = 10
const formatDate = (value?: string) => value ? value.replaceAll('-', '.') : '—'
const categoryLabels = new Map(
  PROF_COUNSEL_CATEGORIES.map(item => [item.code, item.label]),
)

export default function AssistantAdvisorRecords() {
  const user = getActiveUser()
  const departments = user.role === 'assistant'
    ? (user as Assistant).departments
    : []
  const [tab, setTab] = useState<AdviseeTab>('all')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('재학')
  const [page, setPage] = useState(1)
  // 학생별 현황(전담 배정 학생)은 조교 담당 학과 전체 범위로 본다.
  const scope = departments
  const options = getRosterFilterOptions(scope)
  const tabs = getAdviseeTabCounts(scope)
  const { data: result, isLoading, refetch } = useListData(
    queryAdviseeCounselStatus,
    {
      page,
      pageSize: PAGE_SIZE,
      q: query,
      departments: scope,
      tab,
      filters: { status: status === ALL ? undefined : status },
    },
  )
  const pages = totalPages(result)
  const start = (result.page - 1) * PAGE_SIZE

  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div><PageTitle>전담교수 상담실적</PageTitle></div>
      </header>

      <ProfessorStatsSection />

      <div className="admin-card-head"><h2>학생별 현황</h2></div>
      <div className="admin-tabs" role="tablist">
        {([
          ['all', '전체', tabs.all],
          ['none', '미상담', tabs.none],
        ] as const).map(([value, label, count]) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={tab === value}
            className={`admin-tab${tab === value ? ' active' : ''}`}
            onClick={() => {
              setTab(value)
              setPage(1)
            }}
          >
            {label}<span className="admin-tab-count">{count}</span>
          </button>
        ))}
      </div>
      <div className="admin-filterbar">
        <div className="admin-search">
          <LuSearch />
          <input
            value={query}
            onChange={event => {
              setQuery(event.target.value)
              setPage(1)
            }}
            placeholder="이름·학번 검색"
          />
        </div>
        <label className="admin-select">
          <span>학적</span>
          <select
            value={status}
            onChange={event => {
              setStatus(event.target.value)
              setPage(1)
            }}
          >
            <option value={ALL}>{ALL}</option>
            {options.statuses.map(item => <option key={item}>{item}</option>)}
          </select>
        </label>
      </div>
      <div className="admin-toolbar">
        <span className="admin-toolbar-count">
          검색 결과 {result.totalCount}명
          {isLoading && <LuLoaderCircle className="admin-spin" />}
        </span>
      </div>
      <section className="admin-card">
        {isLoading && result.items.length === 0 ? (
          <div className="admin-loading"><LuLoaderCircle className="admin-spin" /> 불러오는 중…</div>
        ) : result.items.length === 0 ? (
          <EmptyState
            icon={LuFrown}
            message={tab === 'none'
              ? '미상담 학생이 없습니다.'
              : '조건에 맞는 학생이 없습니다.'}
          />
        ) : (
          <>
            <div className="admin-roster admin-advisee-roster">
              <div className="admin-roster-head">
                <span>번호</span><span>학번</span><span>이름</span><span>학년</span>
                <span>지도교수</span><span>상담 횟수</span><span>최근 상담일</span>
                <span>최근 상담구분</span><span>독려</span>
              </div>
              {result.items.map((row, index) => (
                <div className="admin-roster-row" key={row.studentId}>
                  <span className="admin-roster-cell">{start + index + 1}</span>
                  <span className="admin-roster-cell">{row.studentNo}</span>
                  <span className="admin-roster-cell"><strong>{studentDisplayName(row.name, row.studentNo)}</strong></span>
                  <span className="admin-roster-cell">{row.grade}</span>
                  <span className="admin-roster-cell">
                    <span className="admin-advisor-name">{row.professorName}</span>
                  </span>
                  <span className="admin-roster-cell">{row.recordCount}회</span>
                  <span className="admin-roster-cell">{formatDate(row.lastDate)}</span>
                  <span className="admin-roster-cell">
                    {row.lastCategoryCode
                      ? categoryLabels.get(row.lastCategoryCode)
                      : '—'}
                  </span>
                  <span className="admin-roster-cell">
                    {row.recordCount > 0 ? (
                      '—'
                    ) : row.nudgedAt ? (
                      `발송 ${row.nudgedAt.slice(5, 10).replace('-', '.')}`
                    ) : (
                      <button
                        type="button"
                        className="admin-btn admin-btn-ghost sm"
                        onClick={() => {
                          sendNudge({ studentId: row.studentId, professorId: row.professorId, by: user.id })
                            .then(() => refetch())
                            .catch(e => window.alert(e instanceof Error ? e.message : '독려를 보내지 못했습니다.'))
                        }}
                      >
                        독려 발송
                      </button>
                    )}
                  </span>
                </div>
              ))}
            </div>
            {pages > 1 && (
              <div className="admin-pagination">
                <button
                  type="button"
                  className="admin-page-btn"
                  disabled={result.page === 1}
                  onClick={() => setPage(result.page - 1)}
                >
                  <LuChevronLeft />
                </button>
                <PageNumbers page={result.page} pages={pages} onChange={setPage} />
                <span className="admin-page-info">
                  {result.page} / {pages} 페이지 · 총 {result.totalCount}명
                </span>
                <button
                  type="button"
                  className="admin-page-btn"
                  disabled={result.page === pages}
                  onClick={() => setPage(result.page + 1)}
                >
                  <LuChevronRight />
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  )
}

const STAT_PAGE_SIZE = 10
const EMPTY_STATS: ProfessorCounselStats = { items: [], totalCount: 0, page: 1, pageSize: STAT_PAGE_SIZE, departments: [], professors: [] }
type StatFilter = { deptCode: string; professorId: string; dateFrom: string; dateTo: string }
const NO_FILTER: StatFilter = { deptCode: '', professorId: '', dateFrom: '', dateTo: '' }
const filterParams = (filter: StatFilter) => ({
  deptCode: filter.deptCode || undefined, professorId: filter.professorId || undefined,
  dateFrom: filter.dateFrom || undefined, dateTo: filter.dateTo || undefined,
})

/** 현행 「전담교수 상담실적」(CoAs020L) — 담당 학과 교수 전원의 교수상담 실적. 조건은 「검색」을 눌러야 적용된다. */
function ProfessorStatsSection() {
  const [draft, setDraft] = useState<StatFilter>(NO_FILTER)
  const [applied, setApplied] = useState<StatFilter>(NO_FILTER)
  const [page, setPage] = useState(1)
  const [data, setData] = useState<ProfessorCounselStats>(EMPTY_STATS)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)
  useEffect(() => {
    let alive = true
    setLoading(true); setError('')
    queryProfessorCounselStats({ ...filterParams(applied), page, pageSize: STAT_PAGE_SIZE })
      .then(result => { if (alive) setData(result) })
      .catch(reason => { if (alive) setError(reason instanceof Error ? reason.message : '상담실적을 불러오지 못했습니다.') })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [applied, page])
  const pages = Math.max(1, Math.ceil(data.totalCount / STAT_PAGE_SIZE))
  const search = () => { setApplied(draft); setPage(1) }
  const navigate = useNavigate()
  const openDetail = (professorId?: string) => {
    const { deptCode, dateFrom, dateTo } = filterParams(applied)
    navigate(`/assistant/advisor/records/detail?${queryString({ deptCode, dateFrom, dateTo, professorId })}`)
  }
  const download = async () => {
    setDownloading(true); setError('')
    try {
      const all = await queryProfessorCounselStats({ ...filterParams(applied), page: 1, pageSize: 2000 })
      downloadXlsx('전담교수_상담실적', [
        ['단과대학', '학과', '교수명', '온라인', '오프라인', '계', '미참여'],
        ...all.items.map(row => [row.college, row.dept, row.professorName, row.online, row.offline, row.total, row.absent]),
      ], '상담실적')
    } catch (reason) { setError(reason instanceof Error ? reason.message : '내려받지 못했습니다.') }
    finally { setDownloading(false) }
  }
  return <>
    <div className="admin-filterbar">
      <label className="admin-field-inline"><span>기간검색</span>
        <input type="date" value={draft.dateFrom} max={draft.dateTo || undefined} aria-label="시작일"
          onChange={event => setDraft(current => ({ ...current, dateFrom: event.target.value }))} />
        ~
        <input type="date" value={draft.dateTo} min={draft.dateFrom || undefined} aria-label="종료일"
          onChange={event => setDraft(current => ({ ...current, dateTo: event.target.value }))} />
      </label>
      <label className="admin-select">
        <span>학과</span>
        <select value={draft.deptCode} onChange={event => setDraft(current => ({ ...current, deptCode: event.target.value, professorId: '' }))}>
          <option value="">{ALL}</option>
          {data.departments.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
        </select>
      </label>
      <label className="admin-select">
        <span>교수</span>
        <select value={draft.professorId} onChange={event => setDraft(current => ({ ...current, professorId: event.target.value }))}>
          <option value="">{ALL}</option>
          {(draft.deptCode === applied.deptCode ? data.professors : []).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      <button type="button" className="admin-btn admin-btn-primary" onClick={search}><LuSearch /> 검색</button>
    </div>
    <div className="admin-toolbar">
      <span className="admin-toolbar-count">총 {data.totalCount}명{loading && <LuLoaderCircle className="admin-spin" />}</span>
      <button type="button" className="admin-btn admin-btn-ghost sm" disabled={downloading || !data.totalCount} onClick={() => { void download() }}>
        {downloading ? '내려받는 중…' : '현황 다운로드'}
      </button>
      <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => openDetail()}>상세내역</button>
    </div>
    {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
    <p className="admin-field-hint">온라인·오프라인은 완료된 상담, 미참여는 아직 대기·확정 상태로 남은 신청입니다(기간 = 상담일, 없으면 신청일).</p>
    <section className="admin-card">
      {!loading && data.items.length === 0 ? (
        <EmptyState icon={LuFrown} message="담당 학과에 조건에 맞는 교수가 없습니다." />
      ) : (
        <table className="dc-list-table">
          <thead>
            <tr><th rowSpan={2}>단과대학</th><th rowSpan={2}>학과</th><th rowSpan={2}>교수명</th><th colSpan={4}>상담실적</th></tr>
            <tr><th>온라인</th><th>오프라인</th><th>계</th><th>미참여</th></tr>
          </thead>
          <tbody>{data.items.map(row => <tr key={row.professorId} style={{ cursor: 'pointer' }} title="상세내역 보기" onClick={() => openDetail(row.professorId)}>
            <td>{row.college}</td><td>{row.dept}</td><td>{row.professorName}</td>
            <td>{row.online}</td><td>{row.offline}</td><td><strong>{row.total}</strong></td><td>{row.absent}</td>
          </tr>)}</tbody>
        </table>
      )}
      {pages > 1 && (
        <div className="admin-pagination">
          <button type="button" className="admin-page-btn" aria-label="이전 페이지" disabled={page === 1} onClick={() => setPage(page - 1)}><LuChevronLeft /></button>
          <PageNumbers page={page} pages={pages} onChange={setPage} />
          <button type="button" className="admin-page-btn" aria-label="다음 페이지" disabled={page === pages} onClick={() => setPage(page + 1)}><LuChevronRight /></button>
        </div>
      )}
    </section>
  </>
}

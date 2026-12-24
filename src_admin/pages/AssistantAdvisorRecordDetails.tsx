import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { LuChevronLeft, LuChevronRight, LuFrown, LuLoaderCircle, LuSearch } from 'react-icons/lu'
import PageNumbers from '../../shared/components/PageNumbers'
import { downloadXlsx } from '../../shared/xlsx'
import EmptyState from '../components/EmptyState'
import { PageTitle } from '../components/PageCrumb'
import { queryProfessorCounselDetails } from '../data/profCounselRecords'
import type { ProfessorCounselDetail, ProfessorCounselDetails } from '../data/profCounselRecords'
import { PROF_COUNSEL_CATEGORIES } from '../data/schema/profCounselRecord'

const PAGE_SIZE = 20
const EMPTY: ProfessorCounselDetails = { items: [], totalCount: 0, page: 1, pageSize: PAGE_SIZE, departments: [], professors: [] }
const categoryLabels = new Map<string, string>(PROF_COUNSEL_CATEGORIES.map(item => [item.code, item.label]))
type Filter = { professorId: string; dateFrom: string; dateTo: string; q: string }

const cells = (row: ProfessorCounselDetail) => [
  row.professorName, row.college, row.dept, row.grade, row.studentName, row.studentNo,
  row.categoryCode ? categoryLabels.get(row.categoryCode) ?? '' : '',
  row.method === 'ONLINE' ? '온라인' : row.method === 'OFFLINE' ? '오프라인' : '',
  row.advisee ? '예' : '아니오', row.date ?? '',
]

/** 현행 「전담교수 상담실적 (학생 참여자 리스트)」 — 완료된 교수상담 한 건이 한 행. 조건은 「검색」을 눌러야 적용된다. */
export default function AssistantAdvisorRecordDetails() {
  const [params] = useSearchParams()
  const initial: Filter = {
    professorId: params.get('professorId') ?? '', dateFrom: params.get('dateFrom') ?? '',
    dateTo: params.get('dateTo') ?? '', q: '',
  }
  const deptCode = params.get('deptCode') || undefined
  const [draft, setDraft] = useState<Filter>(initial)
  const [applied, setApplied] = useState<Filter>(initial)
  const [page, setPage] = useState(1)
  const [data, setData] = useState<ProfessorCounselDetails>(EMPTY)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const query = (filter: Filter) => ({
    deptCode, professorId: filter.professorId || undefined, dateFrom: filter.dateFrom || undefined,
    dateTo: filter.dateTo || undefined, q: filter.q.trim() || undefined,
  })
  useEffect(() => {
    let alive = true
    setLoading(true); setError('')
    queryProfessorCounselDetails({ ...query(applied), page, pageSize: PAGE_SIZE })
      .then(result => { if (alive) setData(result) })
      .catch(reason => { if (alive) setError(reason instanceof Error ? reason.message : '상세내역을 불러오지 못했습니다.') })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applied, page])
  const pages = Math.max(1, Math.ceil(data.totalCount / PAGE_SIZE))
  const search = () => { setApplied(draft); setPage(1) }
  const download = async () => {
    setDownloading(true); setError('')
    try {
      const all = await queryProfessorCounselDetails({ ...query(applied), page: 1, pageSize: 5000 })
      downloadXlsx('전담교수_상담실적_상세내역', [
        ['교수명', '단과대학', '학과', '학년', '성명', '학번', '상담구분', '상담유형', '전담여부', '상담일자'],
        ...all.items.map(cells),
      ], '상세내역')
    } catch (reason) { setError(reason instanceof Error ? reason.message : '내려받지 못했습니다.') }
    finally { setDownloading(false) }
  }
  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div><PageTitle>전담교수 상담실적 (학생 참여자 리스트)</PageTitle></div>
      </header>
      <div className="admin-filterbar">
        <label className="admin-select"><span>기간검색</span>
          <input type="date" value={draft.dateFrom} max={draft.dateTo || undefined} aria-label="시작일"
            onChange={event => setDraft(current => ({ ...current, dateFrom: event.target.value }))} />
        </label>
        <span>~</span>
        <label className="admin-select">
          <input type="date" value={draft.dateTo} min={draft.dateFrom || undefined} aria-label="종료일"
            onChange={event => setDraft(current => ({ ...current, dateTo: event.target.value }))} />
        </label>
        <label className="admin-select"><span>교수</span>
          <select value={draft.professorId} onChange={event => setDraft(current => ({ ...current, professorId: event.target.value }))}>
            <option value="">전체</option>
            {data.professors.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <div className="admin-search">
          <LuSearch />
          <input value={draft.q} placeholder="이름/학번" onChange={event => setDraft(current => ({ ...current, q: event.target.value }))}
            onKeyDown={event => { if (event.key === 'Enter') search() }} />
        </div>
        <button type="button" className="admin-btn admin-btn-primary" onClick={search}><LuSearch /> 검색</button>
      </div>
      <div className="admin-toolbar">
        <span className="admin-toolbar-count">총 {data.totalCount}개{loading && <LuLoaderCircle className="admin-spin" />}</span>
        <button type="button" className="admin-btn admin-btn-ghost sm" disabled={downloading || !data.totalCount} onClick={() => { void download() }}>
          {downloading ? '내려받는 중…' : '엑셀다운로드'}
        </button>
      </div>
      {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
      <section className="admin-card">
        {!loading && data.items.length === 0 ? (
          <EmptyState icon={LuFrown} message="조건에 맞는 완료된 교수상담이 없습니다." />
        ) : (
          <table className="dc-list-table">
            <thead><tr>
              <th>교수명</th><th>단과대학</th><th>학과</th><th>학년</th><th>성명</th>
              <th>학번</th><th>상담구분</th><th>상담유형</th><th>전담여부</th><th>상담일자</th>
            </tr></thead>
            <tbody>{data.items.map(row => <tr key={row.id}>{cells(row).map((value, index) => <td key={index}>{value}</td>)}</tr>)}</tbody>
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
    </div>
  )
}

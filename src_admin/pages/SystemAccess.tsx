// 시스템 관리 — 사용자 접속이력 · 업무접근 현황 · 접속통계 · 접근경로 · 권한변경이력 (2026-12-18, 213).
// 현행 관리자 「시스템 관리」 화면의 검색 조건·열 구성을 따른다. 모든 값은 서버 집계(access_control.py)다.
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { api, downloadApiFile, queryString } from '../../shared/api'
import PageNumbers from '../../shared/components/PageNumbers'
import { PageTitle } from '../components/PageCrumb'
import './SystemAccess.css'

type Page<T> = { items: T[]; totalCount: number; page: number; pageSize: number }
const EMPTY: Page<never> = { items: [], totalCount: 0, page: 1, pageSize: 20 }

export const GROUP_LABELS: Record<string, string> = {
  student: '학생', career: '진로·취업 상담사', psych: '심리 상담사', professor: '교수',
  assistant: '조교', admin: '시스템관리자', staff: '직원',
}
const STAFF_GROUPS = ['career', 'psych', 'professor', 'assistant', 'admin', 'staff']

export function todayKst() {
  return new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })
}
export function formatTime(value: string | null | undefined) {
  return value ? new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', hour12: false }) : '-'
}

/** 조회 요청 하나 — 조건이 바뀌면 다시 부르고, 늦게 온 옛 응답은 버린다. */
export function useQuery<T>(path: string, initial: T) {
  const [data, setData] = useState<T>(initial)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    let cancelled = false
    // 경로가 비면(검색 전) 부르지 않는다.
    if (!path) { setLoading(false); return }
    setLoading(true); setError('')
    api<T>(path)
      .then(result => { if (!cancelled) setData(result) })
      .catch(e => { if (!cancelled) setError(e instanceof Error ? e.message : '조회에 실패했습니다.') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [path, reload])
  return { data, loading, error, refetch: () => setReload(n => n + 1) }
}

type Filter = { start: string; end: string; group: string; q: string }

function FilterBar({ value, onSubmit, groups, searchLabel, dates = true }: {
  value: Filter; onSubmit: (next: Filter) => void; groups?: string[]; searchLabel?: string; dates?: boolean
}) {
  const [draft, setDraft] = useState(value)
  const submit = (e: FormEvent) => { e.preventDefault(); onSubmit(draft) }
  return <form className="sa-filter" onSubmit={submit}>
    {dates && <label className="sa-field"><span>기간</span>
      <input type="date" aria-label="시작일" value={draft.start} max={draft.end || undefined} onChange={e => setDraft({ ...draft, start: e.target.value })} />
      <span aria-hidden="true">~</span>
      <input type="date" aria-label="종료일" value={draft.end} min={draft.start || undefined} onChange={e => setDraft({ ...draft, end: e.target.value })} />
    </label>}
    {groups && <label className="sa-field"><span>구분</span>
      <select value={draft.group} onChange={e => setDraft({ ...draft, group: e.target.value })}>
        <option value="">사용자 전체</option>
        {groups.map(group => <option key={group} value={group}>{GROUP_LABELS[group]}</option>)}
      </select>
    </label>}
    {searchLabel && <label className="sa-field sa-grow"><span>검색</span>
      <input value={draft.q} maxLength={100} placeholder={searchLabel} onChange={e => setDraft({ ...draft, q: e.target.value })} />
    </label>}
    <button className="admin-btn admin-btn-primary" type="submit">검색</button>
  </form>
}

export function Pager({ page, total, onChange }: { page: number; total: number; onChange: (page: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / 20))
  return <div className="pagination">
    <PageNumbers page={page} pages={pages} onChange={onChange} />
    <button className="admin-btn admin-btn-ghost sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>이전</button>
    {' '}{page} / {pages}{' '}
    <button className="admin-btn admin-btn-ghost sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>다음</button>
  </div>
}

/** 엑셀다운로드 — 화면의 검색 조건 그대로 전 건. 내려받은 사실은 업무접근 현황에 남는다. */
function ExcelButton({ path, filename }: { path: string; filename: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function download() {
    if (busy) return
    setBusy(true); setError('')
    try { await downloadApiFile(path, filename) }
    catch (e) { setError(e instanceof Error ? e.message : '내보내기에 실패했습니다.') }
    finally { setBusy(false) }
  }
  return <>
    <button type="button" className="admin-btn admin-btn-ghost sm sa-excel" onClick={download} disabled={busy}>{busy ? '내려받는 중…' : '엑셀다운로드'}</button>
    {error && <span role="alert">{error}</span>}
  </>
}

export function Shell({ title, children }: { title: string; children: ReactNode }) {
  return <div className="admin-page system-access">
    <header className="admin-page-head"><div><PageTitle>{title}</PageTitle></div></header>
    {children}
  </div>
}

export function Status({ loading, error, refetch }: { loading: boolean; error: string; refetch: () => void }) {
  if (error) return <p role="alert">{error} <button className="admin-btn admin-btn-ghost sm" onClick={refetch}>다시 조회</button></p>
  return loading ? <p role="status">DB에서 조회 중입니다…</p> : null
}

function usePagedFilter(initial?: Partial<Filter>) {
  const today = todayKst()
  const [filter, setFilter] = useState<Filter>({ start: today, end: today, group: '', q: '', ...initial })
  const [page, setPage] = useState(1)
  return { filter, page, setPage, apply: (next: Filter) => { setFilter(next); setPage(1) } }
}

// ── 사용자 접속이력 ─────────────────────────────────────────────────────

type AccessRow = { id: number; user_group: string; portal: string; name: string; alias: string; college_name: string | null
  dept_name: string | null; grade: number | null; ip: string | null; device: string; referrer_host: string | null; accessed_at: string }

export function AccessLogs() {
  const { filter, page, setPage, apply } = usePagedFilter()
  const query = useQuery<Page<AccessRow>>(`/system/access-logs?${queryString({ ...filter, page })}`, EMPTY)
  return <Shell title="사용자 접속이력">
    <FilterBar value={filter} onSubmit={apply} groups={['student', ...STAFF_GROUPS]} searchLabel="이름·아이디" />
    <p className="sa-count">총 <strong>{query.data.totalCount.toLocaleString()}</strong>건 · 같은 사람이 30분 안에 다시 들어온 것은 한 번으로 셉니다. 기록은 1년간 보관합니다.
      <ExcelButton path={`/system/access-logs/export?${queryString(filter)}`} filename="사용자 접속이력.xlsx" /></p>
    <Status {...query} />
    <table className="dc-list-table data-table"><thead><tr>
      <th>구분</th><th>성명</th><th>아이디</th><th>소속</th><th>접근IP</th><th>기기</th><th>접속일시</th>
    </tr></thead><tbody>
      {query.data.items.map(row => <tr key={row.id}>
        <td>{GROUP_LABELS[row.user_group] ?? row.user_group}</td><td>{row.name}</td><td>{row.alias}</td>
        <td>{row.dept_name ?? row.college_name ?? '-'}{row.grade ? ` ${row.grade}학년` : ''}</td>
        <td>{row.ip ?? '-'}</td><td>{row.device === 'MOBILE' ? '모바일' : 'PC'}</td><td>{formatTime(row.accessed_at)}</td>
      </tr>)}
      {!query.loading && !query.data.items.length && <tr><td colSpan={7}>조건에 맞는 접속 기록이 없습니다.</td></tr>}
    </tbody></table>
    <Pager page={page} total={query.data.totalCount} onChange={setPage} />
  </Shell>
}

// ── 업무접근 현황 ───────────────────────────────────────────────────────

type WorkRow = { id: number; user_group: string; name: string; alias: string; menu_label: string | null; path: string
  target_name: string | null; target_alias: string | null; target_dept: string | null; target_views: number | null; ip: string | null; accessed_at: string }

export function WorkAccess() {
  const { filter, page, setPage, apply } = usePagedFilter()
  const query = useQuery<Page<WorkRow>>(`/system/work-access?${queryString({ ...filter, page })}`, EMPTY)
  return <Shell title="업무접근 현황">
    <FilterBar value={filter} onSubmit={apply} groups={STAFF_GROUPS} searchLabel="이름·아이디·메뉴명·조회대상" />
    <p className="sa-count">총 <strong>{query.data.totalCount.toLocaleString()}</strong>건 · 교직원이 연 화면과 엑셀 다운로드, 학생 상세를 연 기록(조회대상)을 남깁니다. 대상 열람횟수는 검색 기간에 그 교직원이 그 학생 상세를 연 횟수입니다. 기록은 1년간 보관합니다.
      <ExcelButton path={`/system/work-access/export?${queryString(filter)}`} filename="업무접근 현황.xlsx" /></p>
    <Status {...query} />
    <table className="dc-list-table data-table"><thead><tr>
      <th>구분</th><th>성명</th><th>아이디</th><th>메뉴명</th><th>조회대상</th><th>대상소속</th><th>대상 열람횟수</th><th>접근IP</th><th>접근일시</th>
    </tr></thead><tbody>
      {query.data.items.map(row => <tr key={row.id}>
        <td>{GROUP_LABELS[row.user_group] ?? row.user_group}</td><td>{row.name}</td><td>{row.alias}</td>
        <td>{row.menu_label ?? row.path}</td>
        <td>{row.target_name ? `${row.target_name} (${row.target_alias})` : '-'}</td><td>{row.target_dept ?? '-'}</td>
        <td>{row.target_views ?? '-'}</td><td>{row.ip ?? '-'}</td><td>{formatTime(row.accessed_at)}</td>
      </tr>)}
      {!query.loading && !query.data.items.length && <tr><td colSpan={9}>조건에 맞는 업무접근 기록이 없습니다.</td></tr>}
    </tbody></table>
    <Pager page={page} total={query.data.totalCount} onChange={setPage} />
  </Shell>
}

// ── 접속통계 ─────────────────────────────────────────────────────────────

type Stats = { start: string; end: string; students: { college: string; grade: number; n: number }[]; staff: { user_group: string; n: number }[] }
const GRADES = [1, 2, 3, 4, 5]
const sum = (rows: { n: number }[]) => rows.reduce((total, row) => total + row.n, 0)

export function AccessStats() {
  const { filter, apply } = usePagedFilter()
  const query = useQuery<Stats | null>(`/system/access-stats?${queryString({ start: filter.start, end: filter.end })}`, null)
  const rows = query.data?.students ?? []
  const colleges = [...new Set(rows.map(row => row.college))]
  const cell = (college: string, grade: number) => sum(rows.filter(row => row.college === college && row.grade === grade))
  const unknown = (college: string) => cell(college, 0)
  const total = sum(rows)
  const staffTotal = sum(query.data?.staff ?? [])
  return <Shell title="접속통계">
    <FilterBar value={filter} onSubmit={apply} />
    <Status loading={query.loading} error={query.error} refetch={query.refetch} />
    {query.data && <>
      <h2 className="sa-subtitle">학생 ({query.data.start} ~ {query.data.end})</h2>
      <table className="dc-list-table data-table sa-matrix"><thead><tr>
        <th>단과대학</th>{GRADES.map(grade => <th key={grade}>{grade === 5 ? '5학년 이상' : `${grade}학년`}</th>)}<th>학년 미상</th><th>계</th>
      </tr></thead><tbody>
        {colleges.map(college => <tr key={college}>
          <th scope="row">{college}</th>{GRADES.map(grade => <td key={grade}>{cell(college, grade)}</td>)}<td>{unknown(college)}</td>
          <td><strong>{sum(rows.filter(row => row.college === college))}</strong></td>
        </tr>)}
        {!colleges.length && <tr><td colSpan={8}>이 기간에 학생 접속이 없습니다.</td></tr>}
      </tbody>
      {colleges.length > 0 && <tfoot><tr><th scope="row">소계</th>{GRADES.map(grade => <td key={grade}>{sum(rows.filter(row => row.grade === grade))}</td>)}
        <td>{sum(rows.filter(row => row.grade === 0))}</td><td><strong>{total}</strong></td></tr></tfoot>}
      </table>
      <h2 className="sa-subtitle">교직원</h2>
      <table className="dc-list-table data-table sa-matrix"><thead><tr>
        {STAFF_GROUPS.map(group => <th key={group}>{GROUP_LABELS[group]}</th>)}<th>계</th>
      </tr></thead><tbody><tr>
        {STAFF_GROUPS.map(group => <td key={group}>{query.data!.staff.find(row => row.user_group === group)?.n ?? 0}</td>)}<td><strong>{staffTotal}</strong></td>
      </tr></tbody></table>
      <p className="sa-count">전체 접속 <strong>{(total + staffTotal).toLocaleString()}</strong>건 · 같은 사람이 30분 안에 다시 들어온 것은 한 번으로 셉니다.</p>
    </>}
  </Shell>
}

// ── 접근경로 ─────────────────────────────────────────────────────────────

type Paths = { start: string; end: string; sources: { source: string; user_group: string; n: number }[]; devices: { device: string; user_group: string; n: number }[] }
const PATH_GROUPS = ['student', ...STAFF_GROUPS]

export function AccessPaths() {
  const { filter, apply } = usePagedFilter()
  const query = useQuery<Paths | null>(`/system/access-paths?${queryString({ start: filter.start, end: filter.end })}`, null)
  const line = (rows: { user_group: string; n: number }[], label: string, key: string) => <tr key={key}>
    <th scope="row">{label}</th><td><strong>{sum(rows)}</strong></td>
    {PATH_GROUPS.map(group => <td key={group}>{sum(rows.filter(row => row.user_group === group))}</td>)}
  </tr>
  const sources = [...new Set((query.data?.sources ?? []).map(row => row.source))]
  return <Shell title="접근경로">
    <FilterBar value={filter} onSubmit={apply} />
    <Status loading={query.loading} error={query.error} refetch={query.refetch} />
    {query.data && <table className="dc-list-table data-table sa-matrix"><thead><tr>
      <th>접속경로</th><th>전체</th>{PATH_GROUPS.map(group => <th key={group}>{GROUP_LABELS[group]}</th>)}
    </tr></thead><tbody>
      {sources.map(source => line(query.data!.sources.filter(row => row.source === source), source || '직접 접속·북마크', `s-${source}`))}
      {line(query.data.devices.filter(row => row.device === 'PC'), 'PC', 'pc')}
      {line(query.data.devices.filter(row => row.device === 'MOBILE'), '모바일', 'mobile')}
    </tbody></table>}
    <p className="sa-count">접속경로는 드림캐치로 들어오기 직전 사이트의 주소입니다. 주소를 직접 입력하거나 즐겨찾기로 들어오면 「직접 접속·북마크」로 셉니다.</p>
  </Shell>
}

// ── 권한변경이력 ────────────────────────────────────────────────────────

type AuthEventRow = { id: string; action: 'GRANT' | 'REVOKE' | 'EXTEND'; reason: string; role_label: string; ip: string | null; changed_at: string
  changer_name: string; changer_alias: string; target_name: string; target_alias: string; after: { valid_to?: string | null } }
const ACTION_TEXT = { GRANT: '부여', REVOKE: '회수', EXTEND: '기간 변경' }

export function AuthEvents() {
  const { filter, page, setPage, apply } = usePagedFilter({ start: '', end: '' })
  const query = useQuery<Page<AuthEventRow>>(`/system/auth-events?${queryString({ start: filter.start || undefined, end: filter.end || undefined, q: filter.q, page })}`, EMPTY)
  return <Shell title="권한변경이력">
    <FilterBar value={filter} onSubmit={apply} searchLabel="변경자·대상자 이름, 아이디" />
    <p className="sa-count">총 <strong>{query.data.totalCount.toLocaleString()}</strong>건 · 기간을 비우면 전체 이력을 봅니다.
      <ExcelButton path={`/system/auth-events/export?${queryString({ start: filter.start || undefined, end: filter.end || undefined, q: filter.q })}`} filename="권한변경이력.xlsx" /></p>
    <Status {...query} />
    <table className="dc-list-table data-table"><thead><tr>
      <th>변경자</th><th>대상자</th><th>권한</th><th>내용</th><th>사유</th><th>IP</th><th>일시</th>
    </tr></thead><tbody>
      {query.data.items.map(row => <tr key={row.id}>
        <td>{row.changer_name} ({row.changer_alias})</td><td>{row.target_name} ({row.target_alias})</td><td>{row.role_label}</td>
        <td>{ACTION_TEXT[row.action]}{row.action !== 'REVOKE' ? ` · ${row.after?.valid_to ? `${formatTime(row.after.valid_to)} 전까지` : '종료일 없음'}` : ''}</td>
        <td>{row.reason}</td><td>{row.ip ?? '-'}</td><td>{formatTime(row.changed_at)}</td>
      </tr>)}
      {!query.loading && !query.data.items.length && <tr><td colSpan={7}>권한 변경 이력이 없습니다.</td></tr>}
    </tbody></table>
    <Pager page={page} total={query.data.totalCount} onChange={setPage} />
  </Shell>
}

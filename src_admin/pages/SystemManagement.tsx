import AdminPager from '../components/AdminPager'
import { useEffect, useState } from 'react'
import { api } from '../../shared/api'
import { codeItems, loadMetadata } from '../../shared/metadataStore'
import './SystemManagement.css'
import NoticeManagement from '../components/NoticeManagement'
import { PageTitle } from '../components/PageCrumb'
import MenuVisibility from './MenuVisibility'
import SemesterRangePicker from '../components/SemesterRangePicker'
import type { Notice } from '../../src_v2/data/notices'

type Page<T> = { items: T[]; totalCount: number; page: number; pageSize: number }
type Group = { group_code: string; label: string; managed_by: string; fixed_codes: boolean }
type Item = { group_code: string; code: string; label: string; sort_order: number; is_active: boolean; payload: Record<string, unknown>; version: number; up_code?: string | null }
/** 상위 코드를 고르는 계층 그룹 → 부모 그룹 (서버 administration.PARENT_GROUPS 와 같은 표) */
const PARENT_GROUPS: Record<string, string> = { JOB_REGION_DISTRICT: 'JOB_REGION' }
/** 코드 그룹의 중분류(쓰이는 업무) — 그룹 코드의 앞부분으로 정한다. 어디에도 안 맞는 새 그룹은 「기타」로 보인다. */
const CODE_CATEGORIES: [label: string, prefixes: string[]][] = [
  ['비교과 프로그램', ['PROGRAM_', 'SURVEY_']],
  ['상담', ['COUNSEL', 'PROF_COUNSEL', 'PSYCH_']],
  ['진단 · 학생 유형', ['DIAGNOSIS_', 'STUDENT_TYPE']],
  ['로드맵', ['ROADMAP_']],
  ['채용 · 취업', ['JOB_', 'EMPLOYMENT_']],
  ['성장 기록', ['GROWTH_']],
  ['퀘스트 · 미션', ['QUEST_', 'TOEIC_']],
  ['AI', ['AI_']],
]
const categoryOf = (group: string) => CODE_CATEGORIES.find(([, prefixes]) => prefixes.some(prefix => group.startsWith(prefix)))?.[0] ?? '기타'
type Assignment = { id: string; staff_uid: string; college_code: string; dept_code: string; role_code: string; valid_from: string; valid_to: string | null; is_active: boolean; version: number }
type Department = { college_code: string; dept_code: string; college_name: string; dept_name: string; course: string }
type Staff = { intg_uid: string; name: string; role_code: string }
const EMPTY_PAGE = { items: [], totalCount: 0, page: 1, pageSize: 20 }

export type SystemTab = 'codes' | 'assignments' | 'menus' | 'events' | 'issues' | 'notices'
/** 화면 제목 — 어느 탭이 어느 상단바 항목 밑에 있는지는 navConfig 가 정한다. */
const HEAD: Record<SystemTab, string> = {
  codes: '코드관리',
  menus: '메뉴관리',
  assignments: '학과 담당 배정',
  events: '변경 이력',
  issues: '이관 확인 사항',
  notices: '공지 관리',
}

/** 탭은 라우트가 정한다(App.tsx) — 상단바 하위 메뉴가 곧 탭이라 화면 안에 탭 버튼을 두지 않는다. */
/** 학기 운영 일정 코드 — 학년도·학기로 자동 생성한다(예: YEAR2026_1 · 2026학년도 1학기). */
function semesterIdentity(year: number, term: 1 | 2) {
  return { code: `YEAR${year}_${term}`, label: `${year}학년도 ${term}학기` }
}
function parseSemesterCode(code: string) {
  const match = /^YEAR(\d{4})_([12])$/.exec(code)
  return match ? { year: Number(match[1]), term: Number(match[2]) as 1 | 2 } : null
}

export default function SystemManagement({ tab }: { tab: SystemTab }) {
  const [groups, setGroups] = useState<Group[]>([])
  const [group, setGroup] = useState('STUDENT_TYPE')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page<Item | Assignment | Record<string, unknown>>>(EMPTY_PAGE)
  const [editing, setEditing] = useState<Item | null>(null)
  const [label, setLabel] = useState('')
  const [code, setCode] = useState('')
  const [order, setOrder] = useState(0)
  const [active, setActive] = useState(true)
  const [payload, setPayload] = useState('{}')
  const [upCode, setUpCode] = useState('')
  const [upFilter, setUpFilter] = useState('')
  const [reason, setReason] = useState('')
  const [history, setHistory] = useState<Record<string, unknown>[] | null>(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [reload, setReload] = useState(0)
  const definition = groups.find(x => x.group_code === group)
  const category = categoryOf(group)
  const selectGroup = (next: string) => { setGroup(next); setPage(1); setUpFilter('') }
  const semester = parseSemesterCode(code)
  const parentGroup = PARENT_GROUPS[group]
  const parentOptions = parentGroup ? codeItems.filter(item => item.group_code === parentGroup).sort((a, b) => a.sort_order - b.sort_order) : []
  const parentLabel = (value?: string | null) => parentOptions.find(item => item.code === value)?.label ?? value ?? ''

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError(''); setEditing(null); setHistory(null)
    // 메뉴 탭은 MenuVisibility 가 역할·메뉴를 직접 조회한다.
    if (tab === 'menus') { setLoading(false); return }
    const path = tab === 'notices' ? `/system/notices?page=${page}` : tab === 'codes'
      ? `/system/code-groups/${group}/items?page=${page}${PARENT_GROUPS[group] && upFilter ? `&upCode=${encodeURIComponent(upFilter)}` : ''}`
      : `/system/${tab === 'assignments' ? 'org-assignments' : tab === 'issues' ? 'import-issues' : 'events'}?page=${page}`
    Promise.all([api<Group[]>('/system/code-groups'), api<Page<Item | Assignment | Record<string, unknown>>>(path)])
      .then(([definitions, result]) => { if (!cancelled) { setGroups(definitions); setData(result) } })
      .catch(e => { if (!cancelled) setError(e.message) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tab, group, page, reload, upFilter])

  async function run(action: () => Promise<void>) {
    if (saving) return
    setSaving(true); setError(''); setMessage('')
    try { await action(); await loadMetadata(); setMessage('DB에 저장했습니다.'); setReload(x => x + 1) }
    catch (e) { setError(e instanceof Error ? e.message : '저장에 실패했습니다.') }
    finally { setSaving(false) }
  }
  function edit(item: Item) {
    setEditing(item); setCode(item.code); setLabel(item.label); setOrder(item.sort_order)
    setActive(item.is_active); setPayload(JSON.stringify(item.payload, null, 2)); setReason('')
    setUpCode(item.up_code ?? upFilter)
  }
  return <div className="admin-page system-management">
    <header className="admin-page-head"><div><PageTitle>{HEAD[tab]}</PageTitle></div></header>
    {error && <p role="alert">{error} <button className="btn btn-secondary" onClick={() => setReload(x => x + 1)}>다시 조회</button></p>}
    {message && <p role="status">{message}</p>}
    {loading ? <p role="status">DB에서 조회 중입니다…</p> : <>
      {tab === 'notices' && <NoticeManagement rows={data.items as unknown as (Notice & { version: number })[]} saved={() => setReload(n => n + 1)} />}
      {tab === 'codes' && <>
        <div className="sm-code-filter">
        <label>중분류 <select value={category} onChange={e => selectGroup(groups.find(g => categoryOf(g.group_code) === e.target.value)!.group_code)}>
          {[...CODE_CATEGORIES.map(([name]) => name), '기타'].filter(name => groups.some(g => categoryOf(g.group_code) === name)).map(name => <option key={name}>{name}</option>)}
        </select></label>
        <label>코드 그룹 <select value={group} onChange={e => selectGroup(e.target.value)}>{groups.filter(g => categoryOf(g.group_code) === category).map(g => <option key={g.group_code} value={g.group_code}>{g.label} ({g.group_code})</option>)}</select></label>
        {parentGroup && <label>상위 코드 <select value={upFilter} onChange={e => { setUpFilter(e.target.value); setPage(1) }}>
          <option value="">전체</option>{parentOptions.map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
        </select></label>}
        </div>
        {group === 'QUEST_SEMESTER' && <p>학년도별 1학기·2학기 운영 기간을 등록합니다. 퀘스트 관리 → 학기 편성에서 등록한 학기를 고르면 그 기간에 학생에게 표시되고 XP가 지급됩니다. 일일 퀘스트 XP도 방학을 포함해 학기 종료일까지 지급됩니다.</p>}
        <>
        <p>{group === 'ROADMAP_CELL_LIMIT' ? 'AI 로드맵 생성이 축·항목별로 추천하는 칸 수의 최소·최대입니다. IAP는 최대 5칸, 핵심역량은 최대 8칸을 넘을 수 없고, 세부 항목 최소의 합은 전체 최대 이하여야 합니다.' : group === 'QUEST_XP_REWARD' ? '일일·월간·학기 퀘스트의 지급 XP를 수정할 수 있습니다. 변경 전 지급 이력은 유지됩니다.' :definition?.managed_by === 'STRUCTURAL' ? '상태 전이에 사용하는 구조 코드입니다. 조회만 가능합니다.' : definition?.fixed_codes ? '코드값은 고정입니다. 명칭과 정렬을 수정할 수 있습니다.' : '항목을 추가하거나 수정할 수 있습니다. 폐지한 항목은 이력 보존을 위해 비활성 상태로 남습니다.'}</p>
        {definition?.managed_by === 'OPERATIONAL' && !definition.fixed_codes && <button className="btn btn-primary admin-row-end" onClick={() => edit(group === 'QUEST_SEMESTER'
          ? { group_code: group, ...semesterIdentity(new Date().getFullYear(), 1), sort_order: 0, is_active: true, payload: { startDate: '', endDate: '' }, version: 0 }
          : { group_code: group, code: '', label: '', sort_order: 0, is_active: true, payload: group === 'COUNSEL_TOPIC' ? {type:'T1',goal:''} : {}, version: 0 })}>항목 추가</button>}
        <table className="dc-list-table data-table"><thead><tr><th>코드</th>{parentGroup && <th>상위</th>}<th>명칭</th>{group === 'ROADMAP_CELL_LIMIT' && <th>최소~최대</th>}<th>정렬</th><th>사용</th><th>관리</th></tr></thead><tbody>
          {(data.items as Item[]).map(item => <tr key={item.code}><td>{item.code}</td>{parentGroup && <td>{parentLabel(item.up_code)}</td>}<td>{item.label}</td>{group === 'ROADMAP_CELL_LIMIT' && <td>{String(item.payload.min)}~{String(item.payload.max)}칸</td>}<td>{item.sort_order}</td><td>{item.is_active ? '사용' : '비활성'}</td><td>
            <button className="btn btn-secondary" disabled={definition?.managed_by === 'STRUCTURAL'} onClick={() => edit(item)}>수정</button>{' '}
            <button className="btn btn-secondary" onClick={() => { void api<Page<Record<string, unknown>>>(`/system/code-groups/${group}/items/${item.code}/events`).then(result => setHistory(result.items)).catch(e => setError(e.message)) }}>최근 변경 이력</button>
          </td></tr>)}
        </tbody></table>
        {editing && <form onSubmit={e => { e.preventDefault(); void run(async () => {
          await api(`/system/code-groups/${group}/items/${encodeURIComponent(code)}`, {method:'PUT',body:JSON.stringify({expectedVersion:editing.version,label,sortOrder:order,isActive:active,payload:JSON.parse(payload),reason,...(parentGroup ? {upCode} : {})})})
          await loadMetadata(); setEditing(null)
        }) }}>
          <fieldset disabled={saving}><legend>{editing.version ? '코드 항목 수정' : '코드 항목 추가'}</legend>
            {group === 'QUEST_SEMESTER' && !editing.version ? <>
              {/* 학기 코드는 학년도·학기로 자동 생성한다 — 수기 입력 없음 */}
              <label>학년도 <input type="number" required min={2000} max={2100} value={semester?.year ?? ''} onChange={e => { const next = semesterIdentity(Number(e.target.value), semester?.term ?? 1); setCode(next.code); setLabel(next.label) }} /></label>{' '}
              <label>학기 <select value={semester?.term ?? 1} onChange={e => { const next = semesterIdentity(semester?.year ?? new Date().getFullYear(), Number(e.target.value) as 1 | 2); setCode(next.code); setLabel(next.label) }}><option value={1}>1학기</option><option value={2}>2학기</option></select></label>{' '}
              <span>코드 <code>{code}</code> (자동)</span>{' '}
            </> : <><label>코드 <input required value={code} disabled={editing.version > 0} onChange={e => setCode(e.target.value)} pattern="[A-Z0-9_]+" maxLength={64} /></label>{' '}</>}
            {parentGroup && <><label>상위 코드 <select required value={upCode} onChange={e => setUpCode(e.target.value)}>
              <option value="">선택</option>{parentOptions.filter(item => item.is_active || item.code === upCode).map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
            </select></label>{' '}</>}
            <label>명칭 <input required value={label} maxLength={200} onChange={e => setLabel(e.target.value)} /></label>{' '}
            <label>정렬 <input type="number" min={0} max={100000} value={order} onChange={e => setOrder(Number(e.target.value))} /></label>{' '}
            <label><input type="checkbox" checked={active} disabled={definition?.fixed_codes} onChange={e => setActive(e.target.checked)} /> 사용</label>
              {['GROWTH_SKILL_OPTION', 'GROWTH_ACTIVITY_EXAMPLE'].includes(group) && <label>분류 <select required value={String(JSON.parse(payload).categoryCode ?? '')} onChange={e => setPayload(JSON.stringify({categoryCode:e.target.value}))}>
                <option value="">선택</option>{codeItems.filter(item => item.group_code === (group === 'GROWTH_SKILL_OPTION' ? 'GROWTH_SKILL_CATEGORY' : 'GROWTH_RECORD_CATEGORY') && item.is_active).map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
              </select></label>}
              {group === 'GROWTH_CERT_OPTION' && <label>분야 <input required maxLength={100} placeholder="예: IT·데이터, 사무·회계·금융" value={String(JSON.parse(payload).category ?? '')} onChange={e => setPayload(JSON.stringify({category:e.target.value}))} /></label>}
              {group === 'GROWTH_LANGUAGE_OPTION' && <label>언어 <input required maxLength={100} placeholder="예: 영어, 일본어" value={String(JSON.parse(payload).language ?? '')} onChange={e => setPayload(JSON.stringify({language:e.target.value}))} /></label>}
              {group === 'QUEST_XP_REWARD' && <label>완료 시 지급 XP <input type="number" required min={0} max={100000} step={1} value={Number(JSON.parse(payload).xp ?? 0)} onChange={e => setPayload(JSON.stringify({...JSON.parse(payload),xp:Number(e.target.value)}))} /><small>변경 후 완료한 활동에 적용됩니다. 기존 지급 XP는 유지됩니다.</small></label>}
              {group === 'ROADMAP_CELL_LIMIT' && <>
                <label>최소 <input type="number" required min={0} max={code.startsWith('IAP') ? 5 : 8} step={1} value={Number(JSON.parse(payload).min ?? 0)} onChange={e => setPayload(JSON.stringify({...JSON.parse(payload),min:Number(e.target.value)}))} /></label>{' '}
                <label>최대 <input type="number" required min={0} max={code.startsWith('IAP') ? 5 : 8} step={1} value={Number(JSON.parse(payload).max ?? 0)} onChange={e => setPayload(JSON.stringify({...JSON.parse(payload),max:Number(e.target.value)}))} /></label>
                <small>새 로드맵 생성·재생성부터 적용됩니다. 후보가 최소보다 적으면 있는 만큼만 추천합니다.</small>
              </>}
              {group === 'QUEST_SEMESTER' && <SemesterRangePicker key={semester?.year} startDate={String(JSON.parse(payload).startDate ?? '')} endDate={String(JSON.parse(payload).endDate ?? '')}
                year={semester?.year ?? new Date().getFullYear()} onChange={(startDate, endDate) => setPayload(JSON.stringify({ startDate, endDate }))} />}
              {group === 'COUNSEL_TOPIC' && <>
              <label>학생 유형 <select value={String(JSON.parse(payload).type ?? 'T1')} onChange={e => setPayload(JSON.stringify({...JSON.parse(payload),type:e.target.value}))}>{['T1','T2','T3','T4','T5','T6'].map(type => <option key={type}>{type}</option>)}</select></label>
              <label>상담 목표 <input value={String(JSON.parse(payload).goal ?? '')} onChange={e => setPayload(JSON.stringify({...JSON.parse(payload),goal:e.target.value}))} /></label>
            </>}
            <label>변경 사유 <input required maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>
            <button className="btn btn-primary" type="submit" disabled={group === 'QUEST_SEMESTER' && !(JSON.parse(payload).startDate && JSON.parse(payload).endDate)}>{saving ? '저장 중…' : '저장'}</button> <button className="btn btn-secondary" type="button" onClick={() => setEditing(null)}>닫기</button>
          </fieldset>
        </form>}
        {history && <section><h2>최근 변경 이력 (최대 20건)</h2>{history.length ? history.map(row => <details key={String(row.id)}><summary>{String(row.changed_at)} · {String(row.changed_by)} · {String(row.reason)}</summary><pre>{JSON.stringify({before:row.before,after:row.after},null,2)}</pre></details>) : <p>변경 이력이 없습니다.</p>}</section>}
        </>
      </>}
      {tab === 'assignments' && <><AssignmentForm saving={saving} run={run} />
        <table className="dc-list-table data-table"><thead><tr><th>교직원 ID</th><th>단대 / 학과 코드</th><th>역할</th><th>기간</th><th>상태</th><th>관리</th></tr></thead><tbody>{(data.items as Assignment[]).map(row => <tr key={row.id}><td>{row.staff_uid}</td><td>{row.college_code} / {row.dept_code}</td><td>{row.role_code}</td><td>{row.valid_from} ~ {row.valid_to ?? '종료일 없음'}</td><td>{row.is_active ? '활성' : '비활성'}</td><td><AssignmentEnd row={row} saving={saving} run={run} /></td></tr>)}</tbody></table>
      </>}
      {tab === 'menus' && <MenuVisibility />}
      {(tab === 'events' || tab === 'issues') && <div className="sm-log">{(data.items as Record<string, unknown>[]).map((row, i) => <details key={String(row.id ?? i)}><summary>{String(row.changed_at ?? row.code)} · {String(row.reason ?? row.detail)}</summary><pre>{JSON.stringify(row,null,2)}</pre></details>)}</div>}
      {tab !== 'menus' && <AdminPager page={page} total={data.totalCount} onChange={setPage} />}
    </>}
  </div>
}

type Runner = {saving: boolean; run: (action: () => Promise<void>) => Promise<void>}
function AssignmentForm({saving,run}: Runner) {
  const [staff, setStaff] = useState<Staff[]>([])
  const [departments, setDepartments] = useState<Department[]>([])
  const [staffQuery, setStaffQuery] = useState('')
  const [deptQuery, setDeptQuery] = useState('')
  const [staffUid, setStaffUid] = useState('')
  const [deptKey, setDeptKey] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  async function search() {
    setError('')
    try {
      const [people,orgs] = await Promise.all([api<Page<Staff>>(`/system/staff?q=${encodeURIComponent(staffQuery)}`),api<Page<Department>>(`/system/organizations?q=${encodeURIComponent(deptQuery)}`)])
      setStaff(people.items); setDepartments(orgs.items); setStaffUid(''); setDeptKey('')
    } catch(e) { setError(e instanceof Error ? e.message : '조회 실패') }
  }
  return <fieldset disabled={saving}><legend>학과 담당 배정 등록</legend>
    <p>학과명은 검색에만 사용합니다. 저장 시 단대·학과 코드 쌍을 확인하세요. 검색 결과는 최대 20건이며 검색어로 좁힐 수 있습니다.</p>
    <label>교직원 검색 <input value={staffQuery} onChange={e => setStaffQuery(e.target.value)} /></label>{' '}
    <label>학과 검색 <input value={deptQuery} onChange={e => setDeptQuery(e.target.value)} /></label>{' '}
    <button className="btn btn-secondary" onClick={() => void search()}>검색</button>
    {error && <p role="alert">{error}</p>}
    <form onSubmit={e => { e.preventDefault(); void run(async () => {
      const person = staff.find(x => x.intg_uid === staffUid)!
      const dept = departments.find(x => JSON.stringify([x.college_code,x.dept_code]) === deptKey)!
      await api(`/system/org-assignments/${crypto.randomUUID()}`,{method:'PUT',body:JSON.stringify({expectedVersion:0,staffUid,collegeCode:dept.college_code,deptCode:dept.dept_code,roleCode:['career','psych'].includes(person.role_code) ? 'counselor' : person.role_code,validFrom:start,validTo:end || null,reason,isActive:true})})
      setReason('')
    }) }}>
      <label>교직원 <select required value={staffUid} onChange={e => setStaffUid(e.target.value)}><option value="">선택</option>{staff.filter(x => x.role_code !== 'admin').map(x => <option key={x.intg_uid} value={x.intg_uid}>{x.name} · {x.intg_uid} · {x.role_code}</option>)}</select></label>{' '}
      <label>학과 <select required value={deptKey} onChange={e => setDeptKey(e.target.value)}><option value="">선택</option>{departments.map(x => <option key={JSON.stringify([x.college_code,x.dept_code])} value={JSON.stringify([x.college_code,x.dept_code])}>{x.college_name} / {x.dept_name} · {x.course} ({x.college_code}/{x.dept_code})</option>)}</select></label>{' '}
      <label>시작일 <input required type="date" value={start} onChange={e => setStart(e.target.value)} /></label>{' '}
      <label>종료일 <input type="date" min={start} value={end} onChange={e => setEnd(e.target.value)} /></label>{' '}
      <label>배정 사유 <input required maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>{' '}
      <button className="btn btn-primary" type="submit">배정 저장</button>
    </form>
  </fieldset>
}
function AssignmentEnd({row,saving,run}: Runner & {row: Assignment}) {
  const [reason,setReason] = useState('')
  const [end,setEnd] = useState(row.valid_to ?? '')
  return <form onSubmit={e => { e.preventDefault(); void run(async () => { await api(`/system/org-assignments/${row.id}`,{method:'PUT',body:JSON.stringify({expectedVersion:row.version,staffUid:row.staff_uid,collegeCode:row.college_code,deptCode:row.dept_code,roleCode:row.role_code,validFrom:row.valid_from,validTo:end || null,isActive:row.is_active,reason})}) }) }}>
    <label>종료일 <input type="date" required min={row.valid_from} value={end} onChange={e => setEnd(e.target.value)} /></label>{' '}
    <label>변경 사유 <input required value={reason} onChange={e => setReason(e.target.value)} /></label>{' '}
    <button className="btn btn-secondary" disabled={saving}>종료일 저장</button>
  </form>
}

// 시스템 관리 — 그룹관리 · 권한관리 · 관리자 IP관리 (2026-12-18, 현행 SY_AUTH 화면 계승, 213).
// 역할(그룹)은 두 갈래다: 신분으로 자동 부여되는 역할(상담사·교수·조교 — 교직원 정보가 정한다)과
// 여기서 사람에게 부여·회수하는 역할(시스템관리자 등). 부여·회수·기간 변경은 권한변경이력에 남는다.
import { useState, type FormEvent } from 'react'
import { api, queryString } from '../../shared/api'
import { loadMetadata } from '../../shared/metadataStore'
import MenuVisibility from './MenuVisibility'
import AdminPager from '../components/AdminPager'
import { formatTime, Shell, Status, todayKst, useQuery } from './SystemAccess'
import './SystemAccess.css'

type Page<T> = { items: T[]; totalCount: number; page: number; pageSize: number }
const EMPTY: Page<never> = { items: [], totalCount: 0, page: 1, pageSize: 20 }
type Group = { role_code: string; label: string; description: string | null; base_group: boolean; members: number }
type Member = { person_uid: string; name: string; alias: string; emp_no: string | null; valid_from: string | null; valid_to: string | null; active: boolean }
type Staff = { intg_uid: string | null;role_code: string; alias: string; name: string }
type PickedStaff = Staff & { intg_uid: string }
type Grant = { role_code: string; label: string; valid_from: string | null; valid_to: string | null; active: boolean }
type PersonRoles = { person: { intg_uid: string; name: string; alias: string; base_role: string; emp_no: string | null }; grants: Grant[] }

const BASE_ROLE_LABELS: Record<string, string> = { career: '진로·취업 상담사', psych: '심리 상담사', professor: '교수', assistant: '조교', admin: '시스템관리자 전용 계정', staff: '직원(권한 없음)' }

/** valid_to 는 「마지막 날 다음 0시」라 화면에는 하루 전 날짜(마지막 유효일)로 보인다. */
function lastDay(validTo: string | null) {
  if (!validTo) return '종료일 없음'
  const end = new Date(new Date(validTo).getTime() - 1)
  return `${end.toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })}까지`
}

/** 부여·기간 변경·회수 한 건 — 부여는 바로 저장되고, 회수만 사유를 받는다(2026-12-24 사용자 확정). */
function GrantForm({ personUid, personName, role, mode, onDone, onCancel }: {
  personUid: string; personName: string; role: { role_code: string; label: string }; mode: 'grant' | 'revoke'
  onDone: () => void; onCancel: () => void
}) {
  const [reason, setReason] = useState('')
  const [validTo, setValidTo] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (saving) return
    setSaving(true); setError('')
    try {
      const base = `/system/auth-users/${encodeURIComponent(personUid)}/roles/${encodeURIComponent(role.role_code)}`
      if (mode === 'grant') await api(base, { method: 'PUT', body: JSON.stringify({ validTo: validTo || null }) })
      else await api(`${base}/revoke`, { method: 'POST', body: JSON.stringify({ reason }) })
      await loadMetadata()
      onDone()
    } catch (err) { setError(err instanceof Error ? err.message : '저장에 실패했습니다.') }
    finally { setSaving(false) }
  }
  return <form className="sa-form sa-panel sa-grant" onSubmit={submit} aria-label={`${personName} ${role.label} ${mode === 'grant' ? '부여' : '회수'}`}>
    <strong>{personName} · {role.label} {mode === 'grant' ? '부여' : '회수'}</strong>
    {mode === 'grant' && <label className="sa-field"><span>마지막 유효일</span>
      <input type="date" min={todayKst()} value={validTo} onChange={e => setValidTo(e.target.value)} />
      <small>비우면 회수할 때까지</small>
    </label>}
    {mode === 'revoke' && <label className="sa-field sa-grow"><span>사유</span>
      <input required maxLength={1000} value={reason} placeholder="예: 담당 업무 종료" onChange={e => setReason(e.target.value)} />
    </label>}
    <button className="admin-btn admin-btn-primary" type="submit" disabled={saving || (mode === 'revoke' && !reason.trim())}>{saving ? '저장 중…' : mode === 'grant' ? '부여' : '회수'}</button>
    <button className="admin-btn admin-btn-ghost" type="button" onClick={onCancel} disabled={saving}>취소</button>
    {error && <p role="alert">{error}</p>}
  </form>
}

/** 교직원 검색 — 이름·아이디로 찾아 한 사람을 고른다. */
function StaffSearch({ onPick }: { onPick: (staff: PickedStaff) => void }) {
  const [draft, setDraft] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  // academic — 아직 로그인하지 않은 학사 재직 교직원도 찾는다(부여할 때 교직원 행이 생긴다, 228).
  const query = useQuery<Page<Staff>>(q ? `/system/staff?${queryString({ q, page, academic: 'true' })}` : '', EMPTY)
  return <div className="sa-panel">
    <h2>교직원 찾기</h2>
    <form className="sa-form" onSubmit={e => { e.preventDefault(); setQ(draft.trim()); setPage(1) }}>
      <label className="sa-field sa-grow"><span>이름·아이디</span><input value={draft} maxLength={100} onChange={e => setDraft(e.target.value)} /></label>
      <button className="admin-btn admin-btn-primary" disabled={!draft.trim()}>검색</button>
    </form>
    {q && <Status {...query} />}
    {q && <table className="dc-list-table data-table sa-staff"><thead><tr><th>성명</th><th>아이디</th><th>신분</th><th>관리</th></tr></thead><tbody>
      {/* 통합ID 가 비어 있는 학사 교직원이 있다 — 권한을 줄 수 없고, 행 키로도 쓸 수 없다. */}
      {query.data.items.map(staff => <tr key={staff.alias}>
        <td>{staff.name}</td><td>{staff.alias}</td><td>{BASE_ROLE_LABELS[staff.role_code] ?? staff.role_code}</td>
        <td>{staff.intg_uid
          ? <button className="admin-btn admin-btn-ghost sm" type="button" aria-label={`${staff.name} 선택`} onClick={() => onPick({ ...staff, intg_uid: staff.intg_uid! })}>선택</button>
          : '통합ID 없음'}</td>
      </tr>)}
      {!query.loading && !query.data.items.length && <tr><td colSpan={4}>검색 결과가 없습니다.</td></tr>}
    </tbody></table>}
    {q && query.data.totalCount > 20 && <AdminPager page={page} unit="명" total={query.data.totalCount} onChange={setPage} />}
  </div>
}

// ── 그룹관리 — 그룹 목록 + 그룹별 사용자 ────────────────────────────────

export function AuthGroups() {
  const groups = useQuery<Group[]>('/system/auth-groups', [])
  const [selected, setSelected] = useState('')
  const group = groups.data.find(g => g.role_code === selected) ?? groups.data[0]
  const [draft, setDraft] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const members = useQuery<Page<Member>>(group ? `/system/auth-groups/${encodeURIComponent(group.role_code)}/members?${queryString({ q, page })}` : '', EMPTY)
  const [action, setAction] = useState<{ person: { uid: string; name: string }; mode: 'grant' | 'revoke' } | null>(null)
  const [adding, setAdding] = useState(false)
  const done = () => { setAction(null); setAdding(false); members.refetch(); groups.refetch() }
  const pick = (code: string) => { setSelected(code); setQ(''); setDraft(''); setPage(1); setAction(null); setAdding(false) }

  return <Shell title="그룹관리">
    <Status loading={groups.loading} error={groups.error} refetch={groups.refetch} />
    <div className="sa-layout">
      <section className="sa-panel" aria-label="그룹 선택">
        <h2>그룹 선택</h2>
        <div className="sa-list">
          {groups.data.map(g => <button key={g.role_code} type="button" aria-pressed={g.role_code === group?.role_code} onClick={() => pick(g.role_code)}>
            <span>{g.label}</span><small>{g.members}명{g.base_group ? ' · 신분' : ''}</small>
          </button>)}
        </div>
      </section>
      {group && <section className="sa-stack" aria-label={`${group.label} 사용자`}>
        <div className="sa-panel">
          <h2>{group.label}</h2>
          {group.base_group && <p>교직원 정보(신분)로 자동 부여되는 그룹입니다. 여기서 사람을 넣거나 빼지 않습니다.</p>}
          {group.base_group && group.description && <p>{group.description}</p>}
          <form className="sa-form" onSubmit={e => { e.preventDefault(); setQ(draft.trim()); setPage(1) }}>
            <label className="sa-field sa-grow"><span>그룹 내 검색</span><input value={draft} maxLength={100} placeholder="이름·아이디·사번" onChange={e => setDraft(e.target.value)} /></label>
            <button className="admin-btn admin-btn-ghost">조회</button>
            {!group.base_group && <button className="admin-btn admin-btn-primary" type="button" onClick={() => { setAdding(true); setAction(null) }}>사용자 추가</button>}
          </form>
        </div>
        {adding && !action && <StaffSearch onPick={staff => setAction({ person: { uid: staff.intg_uid, name: staff.name }, mode: 'grant' })} />}
        {action && <GrantForm personUid={action.person.uid} personName={action.person.name} role={group} mode={action.mode} onDone={done} onCancel={() => setAction(null)} />}
        <Status {...members} />
        <table className="dc-list-table data-table"><thead><tr>
          <th>성명</th><th>아이디</th><th>사번</th>{!group.base_group && <><th>부여일</th><th>유효기간</th><th>상태</th><th>관리</th></>}
        </tr></thead><tbody>
          {members.data.items.map(m => <tr key={m.person_uid}>
            <td>{m.name}</td><td>{m.alias}</td><td>{m.emp_no ?? '-'}</td>
            {!group.base_group && <>
              <td>{formatTime(m.valid_from)}</td><td>{m.active ? lastDay(m.valid_to) : `${formatTime(m.valid_to)} 회수·만료`}</td>
              <td>{m.active ? '사용' : '사용안함'}</td>
              <td>
                <button className="admin-btn admin-btn-ghost sm" type="button" onClick={() => setAction({ person: { uid: m.person_uid, name: m.name }, mode: 'grant' })}>{m.active ? '기간 변경' : '다시 부여'}</button>{' '}
                {m.active && <button className="admin-btn admin-btn-ghost sm" type="button" onClick={() => setAction({ person: { uid: m.person_uid, name: m.name }, mode: 'revoke' })}>회수</button>}
              </td>
            </>}
          </tr>)}
          {!members.loading && !members.data.items.length && <tr><td colSpan={7}>이 그룹에 사용자가 없습니다.</td></tr>}
        </tbody></table>
        <AdminPager page={page} unit="명" total={members.data.totalCount} onChange={setPage} />
      </section>}
    </div>
  </Shell>
}

// ── 권한관리 — 사람에게 역할 지정 + 그룹별 메뉴 권한 ─────────────────────

function PersonRolesPanel({ staff }: { staff: PickedStaff }) {
  const query = useQuery<PersonRoles | null>(`/system/auth-users/${encodeURIComponent(staff.intg_uid)}`, null)
  const [action, setAction] = useState<{ role: Grant; mode: 'grant' | 'revoke' } | null>(null)
  if (!query.data) return <Status loading={query.loading} error={query.error} refetch={query.refetch} />
  const { person, grants } = query.data
  return <section className="sa-panel" aria-label={`${person.name} 권한`}>
    <h2>{person.name} <small>{person.alias}{person.emp_no ? ` · 사번 ${person.emp_no}` : ''}</small></h2>
    <p>신분 역할: <strong>{BASE_ROLE_LABELS[person.base_role] ?? person.base_role}</strong> — 교직원 정보로 정해지며 여기서 바꾸지 않습니다.</p>
    <table className="dc-list-table data-table"><thead><tr><th>부여 권한</th><th>상태</th><th>유효기간</th><th>관리</th></tr></thead><tbody>
      {grants.map(grant => <tr key={grant.role_code}>
        <td>{grant.label}</td><td>{grant.active ? '부여됨' : '없음'}</td>
        <td>{grant.active ? `${formatTime(grant.valid_from)} ~ ${lastDay(grant.valid_to)}` : '-'}</td>
        <td>
          <button className="admin-btn admin-btn-ghost sm" type="button" onClick={() => setAction({ role: grant, mode: 'grant' })}>{grant.active ? '기간 변경' : '부여'}</button>{' '}
          {grant.active && <button className="admin-btn admin-btn-ghost sm" type="button" onClick={() => setAction({ role: grant, mode: 'revoke' })}>회수</button>}
        </td>
      </tr>)}
    </tbody></table>
    {grants.some(g => g.role_code === 'AUTH0006' && g.active) && person.base_role !== 'admin' &&
      <p>이 사람은 상단바의 「관리자 페이지」 버튼으로 관리자 화면과 사용자 화면을 오갈 수 있습니다.</p>}
    {action && <GrantForm personUid={person.intg_uid} personName={person.name} role={action.role} mode={action.mode}
      onDone={() => { setAction(null); query.refetch() }} onCancel={() => setAction(null)} />}
  </section>
}

export function AuthManagement() {
  const [tab, setTab] = useState<'people' | 'menus'>('people')
  const [staff, setStaff] = useState<PickedStaff | null>(null)
  return <Shell title="권한관리">
    <div className="admin-tabs sa-tabs" role="tablist" aria-label="권한관리 구분">
      <button role="tab" aria-selected={tab === 'people'} className={`admin-tab${tab === 'people' ? ' active' : ''}`} onClick={() => setTab('people')}>사용자 권한 지정</button>
      <button role="tab" aria-selected={tab === 'menus'} className={`admin-tab${tab === 'menus' ? ' active' : ''}`} onClick={() => setTab('menus')}>그룹별 메뉴 권한</button>
    </div>
    {tab === 'people' ? <div className="sa-layout">
      <StaffSearch onPick={setStaff} />
      {staff ? <PersonRolesPanel key={staff.intg_uid} staff={staff} /> : <p className="sa-panel">왼쪽에서 교직원을 찾아 고르면 그 사람의 권한을 지정할 수 있습니다.</p>}
    </div> : <MenuVisibility />}
  </Shell>
}

// ── 관리자 IP관리 ─────────────────────────────────────────────────────────

type IpRow = { id: string; ip_range: string; memo: string; is_active: boolean; version: number; updated_at: string; updated_by_name: string }

export function AdminIps() {
  const query = useQuery<{ items: IpRow[]; currentIp: string | null }>('/system/admin-ips', { items: [], currentIp: null })
  const [editing, setEditing] = useState<IpRow | 'new' | null>(null)
  const [ipRange, setIpRange] = useState('')
  const [memo, setMemo] = useState('')
  const [active, setActive] = useState(true)
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  function open(row: IpRow | 'new') {
    setEditing(row); setError(''); setReason('')
    setIpRange(row === 'new' ? (query.data.currentIp ?? '') : row.ip_range)
    setMemo(row === 'new' ? '' : row.memo); setActive(row === 'new' ? true : row.is_active)
  }
  async function save(e: FormEvent) {
    e.preventDefault()
    if (!editing || saving) return
    setSaving(true); setError('')
    try {
      const id = editing === 'new' ? 'new' : editing.id
      await api(`/system/admin-ips/${id}`, { method: 'PUT', body: JSON.stringify({
        expectedVersion: editing === 'new' ? 0 : editing.version, reason, ipRange, memo, isActive: active }) })
      setEditing(null); query.refetch()
    } catch (err) { setError(err instanceof Error ? err.message : '저장에 실패했습니다.') }
    finally { setSaving(false) }
  }
  const activeCount = query.data.items.filter(row => row.is_active).length
  return <Shell title="관리자 IP관리">
    <p className="sa-count">
      {activeCount ? <>허용 IP <strong>{activeCount}</strong>건 — 이 목록 밖의 IP에서는 관리자 기능을 쓸 수 없습니다.</> : '등록된 허용 IP가 없어 모든 IP에서 관리자 기능을 쓸 수 있습니다.'}
      {' '}지금 접속한 IP: <strong>{query.data.currentIp ?? '확인 불가'}</strong>
    </p>
    <button className="admin-btn admin-btn-primary admin-row-end" type="button" onClick={() => open('new')}>신규등록</button>
    {editing && <form className="sa-form sa-panel" onSubmit={save} aria-label="허용 IP 저장">
      <label className="sa-field"><span>접근허가IP</span><input required maxLength={50} value={ipRange} placeholder="10.100.29.44 또는 10.100.0.0/16" onChange={e => setIpRange(e.target.value)} /></label>
      <label className="sa-field sa-grow"><span>메모</span><input maxLength={200} value={memo} onChange={e => setMemo(e.target.value)} /></label>
      <label className="sa-field"><input type="checkbox" checked={active} onChange={e => setActive(e.target.checked)} /> 사용</label>
      <label className="sa-field sa-grow"><span>변경 사유</span><input required maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>
      <button className="admin-btn admin-btn-primary" type="submit" disabled={saving || !reason.trim()}>{saving ? '저장 중…' : '저장'}</button>
      <button className="admin-btn admin-btn-ghost" type="button" onClick={() => setEditing(null)} disabled={saving}>취소</button>
      {error && <p role="alert">{error}</p>}
    </form>}
    <Status {...query} />
    <table className="dc-list-table data-table"><thead><tr><th>접근허가IP</th><th>메모</th><th>등록자</th><th>변경일</th><th>상태</th><th>관리</th></tr></thead><tbody>
      {query.data.items.map(row => <tr key={row.id}>
        <td>{row.ip_range}</td><td>{row.memo || '-'}</td><td>{row.updated_by_name}</td><td>{formatTime(row.updated_at)}</td>
        <td>{row.is_active ? '사용' : '사용안함'}</td><td><button className="admin-btn admin-btn-ghost sm" type="button" onClick={() => open(row)}>수정</button></td>
      </tr>)}
      {!query.loading && !query.data.items.length && <tr><td colSpan={6}>등록된 IP가 없습니다.</td></tr>}
    </tbody></table>
  </Shell>
}

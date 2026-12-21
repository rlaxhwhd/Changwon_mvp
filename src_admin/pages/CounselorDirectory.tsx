import { useState } from 'react'
import { counselorProfiles } from '../../shared/counselOperationsStore'
import { PageTitle } from '../components/PageCrumb'

export default function CounselorDirectory() {
  const [role, setRole] = useState('')
  const [query, setQuery] = useState('')
  const rows = counselorProfiles.filter(c => (!role || c.role === role) &&
    [c.name, c.dept, c.scope, c.email].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  return <div className="admin-page system-access">
    <header className="admin-page-head"><PageTitle>상담사 관리</PageTitle></header>
    <div className="sa-filter">
      <label className="sa-field">상담 분야<select value={role} onChange={e => setRole(e.target.value)}>
        <option value="">전체</option><option value="career">진로취업</option><option value="psych">심리</option>
      </select></label>
      <label className="sa-field">검색<input type="search" placeholder="이름, 부서, 담당 범위, 이메일" value={query} onChange={e => setQuery(e.target.value)} /></label>
      <button className="admin-btn admin-btn-ghost" onClick={() => { setRole(''); setQuery('') }}>초기화</button>
    </div>
    <p role="status">총 {rows.length}명 · 프로필은 상담사가 직접 수정합니다.</p>
    <table className="dc-list-table data-table">
      <thead><tr>{['이름','상담 분야','소속','담당 범위','이메일','상담 시간'].map(h => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(c => <tr key={c.id}><td>{c.name}</td><td>{c.role === 'career' ? '진로취업' : '심리'}</td>
        <td>{c.dept || '—'}</td><td>{c.scope || '—'}</td><td>{c.email || '—'}</td><td>{c.officeHours || '—'}</td></tr>)}
        {!rows.length && <tr><td colSpan={6}>조건에 맞는 상담사가 없습니다.</td></tr>}</tbody>
    </table>
  </div>
}

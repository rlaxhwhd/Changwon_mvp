import { useState, type FormEvent } from 'react'
import type { IconType } from 'react-icons'
import { LuArrowRight, LuBriefcase, LuHeart, LuGraduationCap, LuClipboardCheck } from 'react-icons/lu'
import { Navigate } from 'react-router-dom'
import { api } from '../../shared/api'
import type { StaffRole } from '../data/schema/staff'
import { getStaffByRole, setActiveUser, hasActiveSession } from '../data/staff'

const ROLE_CARDS: { role: StaffRole; icon: IconType; desc: string }[] = [
  { role: 'admin', icon: LuClipboardCheck, desc: '공통코드·메뉴·학과 담당 배정과 변경 이력을 관리합니다.' },
  {
    role: 'career',
    icon: LuBriefcase,
    desc: '진로·취업 상담, 진단 6유형 확정, 로드맵 편집, 채용공고를 관리합니다.',
  },
  {
    role: 'psych',
    icon: LuHeart,
    desc: '심리·정서 상담을 접수·진행하고 학생 성향 검사 결과를 열람합니다.',
  },
  {
    role: 'professor',
    icon: LuGraduationCap,
    desc: '지도학생을 조회하고 교수상담을 접수·기록하며 상담 노출을 설정합니다.',
  },
  {
    role: 'assistant',
    icon: LuClipboardCheck,
    desc: '담당 학과 학생 현황·전담교수 배정을 조회하고 포트폴리오를 관리합니다.',
  },
]

export default function Login() {
  // 이미 로그인된 세션이면 홈으로 포워딩. setActiveUser가 /login을 리로드하므로
  // 리로드 후 이 가드가 홈('/')으로 넘긴다. (RequireLogin은 미인증자만 막고 인증자는 못 내보냄)
  if (hasActiveSession()) return <Navigate to="/" replace />

  const handleSelect = (role: StaffRole) => {
    const user = getStaffByRole(role)
    if (!user) return
    // setActiveUser는 localStorage 저장 후 페이지를 리로드한다.
    // 리로드 후 App은 활성 사용자가 있으면 홈('/')으로 진입한다(App.tsx RequireLogin).
    setActiveUser(user.id)
  }

  return (
    <div className="admin-login">
      <div className="admin-login-card">
        <div className="admin-login-brand">
          <span className="admin-login-logo">DC</span>
          <div>
            <div className="admin-login-title">DREAMCATCH</div>
            <div className="admin-login-sub">교직원 포털</div>
          </div>
        </div>
        <EmployeeLogin />

        <p className="admin-login-lead">또는 역할을 선택해 로그인하세요.</p>

        <div className="admin-login-roles">
          {ROLE_CARDS.map(card => {
            const user = getStaffByRole(card.role)
            return (
              <button
                key={card.role}
                type="button"
                className="admin-role-card"
                onClick={() => handleSelect(card.role)}
                disabled={!user}
              >
                <span className="admin-role-icon">
                  {(() => { const Icon = card.icon; return <Icon /> })()}
                </span>
                <span className="admin-role-name">
                  {user ? user.roleLabel : card.role}
                </span>
                {user && (
                  <span className="admin-role-person">
                    {user.name} · {user.dept}
                  </span>
                )}
                <span className="admin-role-desc">{card.desc}</span>
                <span className="admin-role-cta">
                  로그인 <LuArrowRight />
                </span>
              </button>
            )
          })}
        </div>

        <p className="admin-login-note">국립창원대학교 역량개발관리시스템 교직원 전용 콘솔입니다.</p>
      </div>
    </div>
  )
}

interface StaffLoginResult { id: string; name: string; role: StaffRole; deep: { ok: boolean; message: string } }

/**
 * SSO 전 임시 사번 로그인(2026-12-02, 0030) — 사번 + 공통 비밀번호. 서버가 사번으로 DeepResume 상담사 계정에도
 * 로그인(처음이면 가입)한다. Deep 연결이 실패하면 이유를 보여 주고, 드림캐치에는 그대로 들어갈 수 있게 한다.
 */
function EmployeeLogin() {
  const [empNo, setEmpNo] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] = useState<StaffLoginResult | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true); setError(''); setPending(null)
    try {
      const result = await api<StaffLoginResult>('/auth/staff/login', { method: 'POST', body: JSON.stringify({ empNo: empNo.trim(), password }) })
      if (result.deep.ok) setActiveUser(result.id)
      else setPending(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : '로그인하지 못했습니다.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="admin-login-emp" onSubmit={submit}>
      <p className="admin-login-lead">사번으로 로그인</p>
      <div className="admin-login-emp-row">
        <label className="admin-field"><span>사번</span>
          <input value={empNo} onChange={e => setEmpNo(e.target.value)} inputMode="numeric" autoComplete="username" maxLength={20} required /></label>
        <label className="admin-field"><span>비밀번호</span>
          <input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        <button type="submit" className="admin-btn admin-btn-primary" disabled={busy}>{busy ? '확인 중…' : '로그인'}</button>
      </div>
      {error && <p role="alert" className="admin-login-emp-error">{error}</p>}
      {pending && (
        <div role="status" className="admin-login-emp-warn">
          <p>{pending.name}님, 드림캐치 로그인은 되었지만 DeepResume 연결에 실패했습니다. {pending.deep.message}</p>
          <button type="button" className="admin-btn" onClick={() => setActiveUser(pending.id)}>드림캐치로 들어가기</button>
        </div>)}
    </form>
  )
}

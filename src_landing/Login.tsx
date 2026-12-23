import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { LuUser, LuLock, LuEye, LuEyeOff } from 'react-icons/lu'
import { api } from '../shared/api'
import './Login.css'

type UserTab = 'internal' | 'external'

// 데모 로그인 — 비밀번호는 '!'. 아이디는 학생=학번, 교직원=사번.
// 교직원 사번은 하드코딩하지 않고 통합 레지스트리(STAFF_USERS)에서 조회한다.
const DEMO_PW = '!'

/** 로그인 시도 → 성공 시 목적지로 이동하고 true, 실패면 false. */
async function tryLogin(rawId: string, pw: string): Promise<boolean> {
  const id = rawId.trim()
  try {
    const student = await api<{id: string}>('/auth/student/login', {method:'POST', body:JSON.stringify({studentNo:id,password:pw})})
    localStorage.setItem('dc_active_student', student.id)
    localStorage.removeItem('dc_active_staff')
    // 학생 로그인 후 첫 화면은 AI커리어 라운지(2026-12-01 사용자 지시).
    window.location.href = '/v2/lounge'
    return true
  } catch (error) {
    if (!(error instanceof Error && 'status' in error && error.status === 401)) throw error
  }
  if (pw !== DEMO_PW) return false
  // 교직원 로그인 — 서버가 사번으로 데모 계정 또는 학사 재직 교직원을 찾아 역할을 정한다(228).
  // 교수·조교는 신분으로, 상담사·관리자는 부여 권한으로 정해지고 교직원 포털(/admin)이 역할별 화면을 연다.
  // 권한 없는 직원은 403 — 서버 안내 문구를 그대로 보인다.
  let staff: { id: string }
  try {
    staff = await api<{ id: string }>('/auth/staff/login', { method: 'POST', body: JSON.stringify({ empNo: id, password: pw }) })
  } catch (error) {
    if (error instanceof Error && 'status' in error && error.status === 401) return false
    throw error
  }
  await api('/auth/student/logout', {method:'POST'}).catch(() => undefined)
  try { localStorage.setItem('dc_active_staff', staff.id); localStorage.removeItem('dc_active_student') } catch { /* noop */ }
  window.location.href = '/admin'
  return true
}

export default function Login() {
  const [params] = useSearchParams()
  const [tab, setTab] = useState<UserTab>(params.get('type') === 'external' ? 'external' : 'internal')
  const [id, setId] = useState('')
  const [pw, setPw] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (pending) return
    if (!id || !pw) {
      setError('아이디와 비밀번호를 입력하세요.')
      return
    }
    setPending(true); setError('')
    try {
      if (tab === 'external') {
        await api('/auth/company/login', { method: 'POST', body: JSON.stringify({ businessNo: id, password: pw }) })
        window.location.href = '/company'
        return
      }
      if (await tryLogin(id, pw)) return
      setError('아이디 또는 비밀번호가 올바르지 않습니다.')
    } catch (error) {
      const denied = error instanceof Error && 'status' in error && error.status === 403
      setError((tab === 'external' || denied) && error instanceof Error ? error.message : '로그인 서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.')
    } finally { setPending(false) }
  }

  return (
    <div className="cwlogin">
      <div className="cwlogin-inner">
        <header className="cwlogin-brand">
          <img src="/initiallogo_vertical_kor.png" alt="창원대학교" className="cwlogin-logo" />
          <span className="cwlogin-brand-sep" />
          <span className="cwlogin-brand-text">커리어 플랫폼</span>
        </header>

        <h1 className="cwlogin-title">통합 로그인</h1>
        <p className="cwlogin-subtitle">학생/교직원 및 기업 사용자 로그인</p>

        <form className="cwlogin-card" onSubmit={handleSubmit}>
          <div className="cwlogin-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'internal'}
              className={`cwlogin-tab ${tab === 'internal' ? 'active' : ''}`}
              disabled={pending}
              onClick={() => { setTab('internal'); setError(''); setId(''); setPw('') }}
            >
              내부사용자
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'external'}
              className={`cwlogin-tab ${tab === 'external' ? 'active' : ''}`}
              disabled={pending}
              onClick={() => { setTab('external'); setError(''); setId(''); setPw('') }}
            >
              기업회원
            </button>
          </div>

          <label className="cwlogin-field cwlogin-field--first">
            <span className="cwlogin-label">{tab === 'external' ? '사업자등록번호 (아이디)' : '아이디'}</span>
            <span className="cwlogin-input">
              <LuUser className="cwlogin-input-icon" aria-hidden="true" />
              <input
                type="text"
                value={id}
                onChange={(e) => { setId(e.target.value); setError('') }}
                placeholder={tab === 'external' ? '사업자등록번호 10자리' : '아이디를 입력하세요'}
                autoComplete="username"
              />
            </span>
          </label>

          <label className="cwlogin-field">
            <span className="cwlogin-label">비밀번호</span>
            <span className="cwlogin-input">
              <LuLock className="cwlogin-input-icon" aria-hidden="true" />
              <input
                type={showPw ? 'text' : 'password'}
                value={pw}
                onChange={(e) => { setPw(e.target.value); setError('') }}
                placeholder="비밀번호를 입력하세요"
                autoComplete="current-password"
              />
              <button
                type="button"
                className="cwlogin-eye"
                onClick={() => setShowPw((v) => !v)}
                aria-label={showPw ? '비밀번호 숨기기' : '비밀번호 표시'}
              >
                {showPw ? <LuEyeOff /> : <LuEye />}
              </button>
            </span>
          </label>

          {error && <p role="alert" className="cwlogin-error">{error}</p>}

          <button type="submit" className="cwlogin-submit" disabled={pending}>{pending ? '로그인 중…' : '로그인'}</button>
          {tab === 'external' && <p style={{ textAlign: 'center', marginTop: 20 }}><Link to="/company/register">기업회원 가입 신청</Link></p>}
        </form>
      </div>
    </div>
  )
}

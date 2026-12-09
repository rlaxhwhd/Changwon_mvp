import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../../shared/api'
import { login } from '../auth'
import logo from '../assets/img/logo-reg.png'
import footerLogo from '../assets/img/logo-footer-02.png'
import { JOIN_TERMS, PRIVACY_TERMS } from './joinTerms'

/* 현행 regLogin.jsp · regJoin.do 마크업(.wrap.index.login)을 옮겼다(0037). 검증 문구·alert 흐름도 현행과 같다.
   이메일 인증번호·네이버 로그인·reCAPTCHA 는 아직 없다(네이버는 나중에 붙인다). */

const message = (error: unknown) => (error instanceof Error ? error.message : '요청에 실패했습니다.')

function AuthShell({ join, children }: { join?: boolean; children: ReactNode }) {
  return (
    <div className="wrap index login">
      <header>
        <div className="inner">
          <h1 className="logo"><Link to="/"><img src={logo} alt="고용노동부 국립창원대학교 대학일자리플러스센터" /></Link></h1>
          {!join && (
            <div className="-txt-box">
              <p className="-desc">지역청년 여러분의 내일을 같이해요.</p>
              <div className="-tit">국립창원대학교<br />대학일자리플러스센터</div>
            </div>
          )}
        </div>
      </header>
      <div id="container" className="container"><div className="inner">{children}</div></div>
      <footer>
        <div className="inner">
          <div>
            <img src={footerLogo} alt="국립창원대학교 logo" />
            <div className="-txt-box">
              <a href="mailto:cwjob@changwon.ac.kr" className="-email">E-MAIL : cwjob@changwon.ac.kr</a>
              <address>51140) 경상남도 창원시 의창구 창원대학로 20</address>
              <div>COPYRIGHT © CHANGWON NATIONAL UNIVERSITY. ALL RIGHTS RESERVED.</div>
            </div>
          </div>
        </div>
      </footer>
    </div>
  )
}

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const [loginId, setLoginId] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!loginId) return alert('아이디를 입력하여 주세요')
    if (!password) return alert('패스워드를 입력하여 주세요')
    setBusy(true)
    try {
      await login(loginId, password)
      // 로그인이 필요한 화면에서 보낸 경우(RequireLogin) 그 화면으로 돌아간다 — 내부 경로만 허용한다.
      const from = (location.state as { from?: unknown } | null)?.from
      navigate(typeof from === 'string' && /^\/(?!\/)/.test(from) ? from : '/')
    } catch (error) {
      setLoginId(''); setPassword('')
      alert(message(error))
    } finally { setBusy(false) }
  }

  return (
    <AuthShell>
      <form className="-login-box center" onSubmit={submit}>
        <div className="-login-wrap mt0">
          <label htmlFor="USRID" className="hide">아이디</label>
          <input type="text" className="-id" id="USRID" placeholder="아이디" value={loginId} maxLength={100}
            autoComplete="username" onChange={event => setLoginId(event.target.value)} />
          <label htmlFor="USRPWD" className="hide">비밀번호</label>
          <input type="password" className="-pw" id="USRPWD" placeholder="비밀번호" value={password} maxLength={100}
            autoComplete="current-password" onChange={event => setPassword(event.target.value)} />
        </div>
        <button type="submit" className="bttn -login" disabled={busy}><span>로그인</span></button>
        <Link to="/join" className="-join block">지역청년 회원가입</Link>
        <button type="button" className="-find-pw" onClick={() => alert('비밀번호 찾기는 준비 중입니다. cwjob@changwon.ac.kr 로 문의해 주세요.')}>비밀번호를 잊으셨나요?</button>
        <div className="-naver-login">
          <strong className="-tit">네이버 로그인</strong>
          <p className="-cont">네이버 로그인은 준비 중입니다.</p>
        </div>
      </form>
    </AuthShell>
  )
}

const EMAIL = /^([0-9a-zA-Z_.-]+[0-9a-zA-Z_-])@([0-9a-zA-Z_-]+)(\.[0-9a-zA-Z_-]+){1,2}$/
const onlyNumber = (value: string) => value.replace(/[^0-9]/g, '')

export function JoinPage() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ loginId: '', password: '', passwordConfirm: '', name: '', sex: '', birth: '', phone: '', affiliation: '' })
  const [checkedId, setCheckedId] = useState('')
  const [agreeTerms, setAgreeTerms] = useState(false)
  const [agreePrivacy, setAgreePrivacy] = useState(false)
  const [busy, setBusy] = useState(false)
  const field = (key: keyof typeof form, filter?: (value: string) => string) =>
    (event: { target: { value: string } }) => setForm(current => ({ ...current, [key]: filter ? filter(event.target.value) : event.target.value }))

  const checkDuplicate = async () => {
    if (!form.loginId) return alert('아이디(이메일 주소)를 입력하여 주세요')
    if (!EMAIL.test(form.loginId)) return alert('올바른 아이디(이메일 주소)가 아닙니다.')
    try {
      const { available } = await api<{ available: boolean }>(`/plus/auth/login-id?value=${encodeURIComponent(form.loginId)}`)
      setCheckedId(available ? form.loginId : '')
      alert(available ? '사용 가능한 아이디(이메일 주소)입니다.' : '이미 존재하는 아이디(이메일 주소)입니다.')
    } catch (error) { alert(message(error)) }
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const p = form.password
    if (!form.loginId || checkedId !== form.loginId) return alert('아이디(이메일 주소)를 중복확인하여 주세요')
    if (p.length < 6 || !/[0-9]/.test(p) || !/[a-z]/i.test(p) || !/[^0-9a-z]/i.test(p))
      return alert('비밀번호는 6자리 이상\n영문,숫자,특수문자 조합으로 입력해주세요.')
    if (p !== form.passwordConfirm) return alert('비밀번호를 확인해 주시기 바랍니다.')
    if (!form.name.trim()) return alert('이름을 입력해주세요.')
    if (!form.sex) return alert('성별을 선택해주세요.')
    if (!/^(19[0-9][0-9]|20\d{2})(0[0-9]|1[0-2])(0[1-9]|[1-2][0-9]|3[0-1])$/.test(form.birth)) return alert('정확한 생년월일 8자리를 입력해주세요.')
    if (!/^01([016789])([0-9]{3,4})([0-9]{4})$/.test(form.phone)) return alert('정확한 핸드폰번호를 입력해주세요.')
    if (!form.affiliation.trim()) return alert('소속기관을 입력해주세요.')
    if (!agreeTerms) return alert('회원가입 약관에 동의해주세요.')
    if (!agreePrivacy) return alert('개인정보 수집·이용에 동의해주세요.')
    if (!confirm('입력하신 정보로 가입신청을 하시겠습니까?')) return
    setBusy(true)
    try {
      await api('/plus/auth/register', { method: 'POST', body: JSON.stringify({
        loginId: form.loginId, password: p, name: form.name, sex: form.sex, birth: form.birth,
        phone: form.phone, affiliation: form.affiliation, agreeTerms, agreePrivacy,
      }) })
      alert('가입신청이 완료되었습니다.')
      navigate('/login')
    } catch (error) { alert(message(error)) } finally { setBusy(false) }
  }

  return (
    <AuthShell join>
      <form className="-login-box join" onSubmit={submit} noValidate>
        <label htmlFor="LOGIN_ID" className="-tit">아이디 (이메일 주소)</label>
        <div className="-combo">
          <input type="text" id="LOGIN_ID" className="inp h46" placeholder="아이디 (이메일 주소)를 입력해주세요" maxLength={100}
            autoComplete="email" value={form.loginId} onChange={field('loginId')} />
          <button type="button" className="bttn-secondary h46" onClick={checkDuplicate}><span>중복확인</span></button>
        </div>
        <label htmlFor="LOGIN_PWD" className="-tit">비밀번호</label>
        <input type="password" id="LOGIN_PWD" className="inp h46" placeholder="6자리 이상 입력해주세요" maxLength={20}
          autoComplete="new-password" value={form.password} onChange={field('password')} />
        <label htmlFor="LOGIN_PWD_CFM" className="-tit">비밀번호 확인</label>
        <input type="password" id="LOGIN_PWD_CFM" className="inp h46" placeholder="6자리 이상 입력해주세요" maxLength={20}
          autoComplete="new-password" value={form.passwordConfirm} onChange={field('passwordConfirm')} />
        <label htmlFor="USER_NM" className="-tit">이름</label>
        <input type="text" id="USER_NM" className="inp h46" placeholder="이름을 입력해주세요" maxLength={30}
          value={form.name} onChange={field('name')} />
        <span className="-tit">성별</span>
        <div>
          {[['M', '남'], ['F', '여']].map(([value, label]) => (
            <label key={value} className="rdo">
              <input type="radio" name="SEX_DC" value={value} checked={form.sex === value} onChange={field('sex')} />
              <span className="-ico" /><span className="-txt">{label}</span>
            </label>
          ))}
        </div>
        <label htmlFor="BIRD" className="-tit">생년월일</label>
        <input type="text" inputMode="numeric" id="BIRD" className="inp h46" placeholder="숫자만 입력해주세요. 예)19900510" maxLength={8}
          value={form.birth} onChange={field('birth', onlyNumber)} />
        <label htmlFor="HPNO" className="-tit">휴대폰 번호</label>
        <input type="text" inputMode="numeric" id="HPNO" className="inp h46" placeholder="숫자만 입력해주세요. 예)01012345678" maxLength={11}
          value={form.phone} onChange={field('phone', onlyNumber)} />
        <label htmlFor="CHRG_DPNM" className="-tit">소속기관(학교명, 직장명, 없음 등)</label>
        <input type="text" id="CHRG_DPNM" className="inp h46" placeholder="소속을 입력해주세요" maxLength={50}
          value={form.affiliation} onChange={field('affiliation')} />

        <span className="-tit"><span className="green">[필수]</span> 회원가입 약관</span>
        <div className="-pre">{JOIN_TERMS}</div>
        <label className="chk mt16">
          <input type="checkbox" checked={agreeTerms} onChange={event => setAgreeTerms(event.target.checked)} />
          <span className="-ico" /><span className="-txt">회원가입 약관에 동의합니다</span>
        </label>
        <span className="-tit"><span className="green">[필수]</span> 개인정보 수집·이용 안내</span>
        <div className="-pre">{PRIVACY_TERMS}</div>
        <label className="chk mt16">
          <input type="checkbox" checked={agreePrivacy} onChange={event => setAgreePrivacy(event.target.checked)} />
          <span className="-ico" /><span className="-txt">개인정보 수집·이용에 동의합니다</span>
        </label>
        <button type="submit" className="bttn -l w100p mt20" disabled={busy}><span>회원가입</span></button>
      </form>
    </AuthShell>
  )
}

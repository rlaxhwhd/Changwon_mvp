import { useEffect, useState, type MouseEvent } from 'react'
import { Link, Outlet, useBlocker, useLocation, useNavigate } from 'react-router-dom'
import { PLUS_NAV, findRoute, groupEntry, isExternal, type PlusLink } from '../nav'
import { logout, useMember } from '../auth'
import logo from '../assets/img/logo-reg.png'
import footerLogo from '../assets/img/logo-footer-02.png'

/* 현행 incRegHeader.jsp · incRegFooter.jsp · 하위 화면(lnb + content-wrap) 마크업을 그대로 옮겼다(2026-12-09).
   메인은 상단 아이콘 GNB + 비주얼, 하위 화면만 왼쪽 LNB 를 둔다. */

const MOBILE = '(max-width: 989px)'

function MenuLink({ link, className }: { link: PlusLink; className?: string }) {
  return isExternal(link.to)
    ? <a href={link.to} target="_blank" rel="noreferrer" className={className}>{link.label}</a>
    : <Link to={link.to} className={className}>{link.label}</Link>
}

export default function PlusLayout() {
  const { pathname } = useLocation()
  const isMain = pathname === '/'
  const route = findRoute(pathname)
  const member = useMember()
  const navigate = useNavigate()
  // 비로그인(member === null)은 메인(/)과 센터 소개(/center/*)만 볼 수 있다. 확인 중(undefined)에는 막지 않는다.
  const isOpen = (path: string) => path === '/' || path.startsWith('/center') || path === '/login' || path === '/join'
  // 화면을 옮기려 할 때는 이동을 막고 지금 화면 위에 팝업을 띄운다.
  const blocker = useBlocker(({ nextLocation }) => member === null && !isOpen(nextLocation.pathname))
  // 주소를 직접 열어 들어온 경우처럼 보여줄 이전 화면이 없을 때는 본문을 비우고 팝업만 띄운다.
  const locked = member === null && !isOpen(pathname)
  const gated = locked || blocker.state === 'blocked'
  const targetPath = blocker.state === 'blocked' ? blocker.location.pathname : pathname
  // 현행: 운영자(SESSION_REG_OPTR_AUTH_CD='Y')에게만 「마이페이지(관리자)」.
  const nav = PLUS_NAV.filter(group => group.key !== 'admin' || member?.isOperator)
  const signOut = () => { logout().catch((error: unknown) => alert(error instanceof Error ? error.message : '로그아웃에 실패했습니다.')) }
  const [menuOpen, setMenuOpen] = useState(false)
  const [showing, setShowing] = useState<string | null>(null)
  const [seenPath, setSeenPath] = useState(pathname)

  // 화면을 옮기면 모바일 메뉴를 닫는다(렌더 중 조정).
  if (seenPath !== pathname) {
    setSeenPath(pathname)
    setMenuOpen(false)
    setShowing(null)
  }
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  useEffect(() => {
    document.body.classList.toggle('on', menuOpen)
    return () => document.body.classList.remove('on')
  }, [menuOpen])

  // 모바일(≤989)에서는 1단 메뉴를 누르면 하위 메뉴를 펼친다(현행 ui.js gnbTog).
  const onGroupClick = (key: string, subNone?: boolean) => (event: MouseEvent) => {
    if (subNone || !window.matchMedia(MOBILE).matches) return
    event.preventDefault()
    setShowing(current => (current === key ? null : key))
  }

  const title = route?.item?.label ?? route?.group.label ?? ''

  return (
    <div className={`wrap${isMain ? ' main' : ''}`}>
      <header>
        <article className="header">
          <div className="inner">
            {/* 로고 이미지 한 장을 데스크톱에서는 둘로 잘라 쓴다 — 왼쪽(고용노동부)은 인스타그램 옆, 오른쪽(창원대)은 가운데. 모바일은 한 장 그대로. */}
            <div className="-left">
              <a href="https://www.instagram.com/cwnu_jobcenter/" className="insta" target="_blank" rel="noreferrer"><span className="hide">인스타그램</span></a>
              <span className="logo-gov"><img src={logo} alt="고용노동부" /></span>
            </div>
            <h1 className="logo"><Link to="/"><img src={logo} alt="고용노동부 국립창원대학교 대학일자리플러스센터" /></Link></h1>
            <div className="-right">
              {member
                ? <button type="button" className="bttn ico -login" onClick={signOut}><span>로그아웃</span></button>
                : <Link to="/login" className="bttn ico -login"><span>로그인</span></Link>}
              <button type="button" className={`ico -menu${menuOpen ? ' on' : ''}`} onClick={() => setMenuOpen(open => !open)}>
                <span className="hide">메뉴</span>
              </button>
            </div>
          </div>
        </article>

        {/* 메뉴를 누른 뒤에도 링크가 포커스를 쥐고 있으면 :focus-within 때문에 하위 메뉴가 계속 펼쳐진다 — 클릭하면 포커스를 놓는다. */}
        <nav className={menuOpen ? 'on' : undefined} onClick={event => (event.target as HTMLElement).closest('a')?.blur()}>
          <div className="inner">
            <ul className="gnb">
              {nav.map(group => {
                const to = groupEntry(group)
                const cls = showing === group.key ? 'is-showing' : undefined
                return (
                  <li key={group.key} className={group.subNone ? 'sub-none' : undefined}>
                    {isExternal(to)
                      ? <a href={to} target="_blank" rel="noreferrer">{group.label}</a>
                      : <Link to={to} className={cls} onClick={onGroupClick(group.key, group.subNone)}>{group.label}</Link>}
                    {group.items.length > 0 && (
                      <ul className="depth2">
                        {group.items.map(item => <li key={item.to}><MenuLink link={item} /></li>)}
                      </ul>
                    )}
                  </li>
                )
              })}
              <li className="-mo-ver sub-none">
                {member
                  ? <button type="button" className="bttn ico -login" onClick={signOut}><span>로그아웃</span></button>
                  : <Link to="/login" className="bttn ico -login"><span>로그인</span></Link>}
              </li>
            </ul>
          </div>
        </nav>

      </header>

      <div id="container" className={`container${!isMain && !route ? ' -full' : ''}`}>
        {locked ? null : isMain ? <Outlet /> : (
          <div className="inner">
            {route && (
              <article className="lnb">
                <div className="lnb-1depth">
                  <span>대학일자리플러스센터</span>
                  <strong>{route.group.label}</strong>
                </div>
                <ul className="lnb-2depth">
                  {route.group.items.map(item => (
                    <li key={item.to} className={item.to === route.item?.to ? 'is-selected' : undefined}><MenuLink link={item} /></li>
                  ))}
                </ul>
              </article>
            )}
            <section className="content-wrap">
              <div className="title-box">
                <h2 className="title">{title}</h2>
                <ul className="location">
                  <li className="-home"><span className="hide">home</span></li>
                  {route?.item && <li>{route.group.label}</li>}
                  <li>{title}</li>
                </ul>
              </div>
              <Outlet />
            </section>
          </div>
        )}
      </div>

      {gated && (
        <div className="login-gate" role="alertdialog" aria-modal="true" aria-labelledby="login-gate-title"
          onClick={event => { if (event.target === event.currentTarget && blocker.state === 'blocked') blocker.reset() }}>
          <div className="login-gate-box">
            <strong id="login-gate-title">로그인이 필요합니다</strong>
            <p>로그인 후 이용할 수 있는 페이지입니다.</p>
            <div className="login-gate-btns">
              <button type="button" className="-primary" onClick={() => {
                if (blocker.state === 'blocked') blocker.reset()
                navigate('/login', { state: { from: targetPath } })
              }}>로그인하러가기</button>
              <button type="button" className="-join" onClick={() => {
                if (blocker.state === 'blocked') blocker.reset()
                navigate('/join')
              }}>회원가입</button>
            </div>
          </div>
        </div>
      )}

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
          <ul className="-link-li">
            <li><a href="https://www.changwon.ac.kr/kor/cm/cntnts/cntntsView.do?mi=11445&cntntsId=4305" target="_blank" rel="noreferrer"><span>개인정보처리방침</span></a></li>
            <li><a href="http://w3.changwon.ac.kr/kor/html/00_main/email_rejection.html" target="_blank" rel="noreferrer"><span>이메일무단수집거부</span></a></li>
          </ul>
        </div>
      </footer>
    </div>
  )
}

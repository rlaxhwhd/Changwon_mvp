import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { LuChevronDown, LuExternalLink, LuInstagram, LuLogIn, LuMail, LuMenu, LuX } from 'react-icons/lu'
import { PLUS_NAV, findRoute, isExternal, type PlusGroup } from '../nav'

/* 상단 네비 대신 왼쪽 사이드 GNB — 현행 대플센터 아이콘 메뉴 7개를 아이콘 타일 + 펼침 하위 메뉴로 둔다. */

function GroupEntry({ group, active, open, onToggle }: {
  group: PlusGroup; active: boolean; open: boolean; onToggle: () => void
}) {
  const Icon = group.icon
  const head = (
    <>
      <span className="plus-icon-tile" aria-hidden><Icon /></span>
      <span>{group.label}</span>
    </>
  )
  const className = `plus-group${active ? ' is-active' : ''}${open ? ' is-open' : ''}`
  if (group.items.length === 0 && group.to) {
    return (
      <li className={className}>
        {isExternal(group.to)
          ? <a className="plus-group-btn" href={group.to} target="_blank" rel="noreferrer">
              {head}<LuExternalLink className="plus-ext" aria-label="새 창" />
            </a>
          : <Link className="plus-group-btn" to={group.to}>{head}</Link>}
      </li>
    )
  }
  return (
    <li className={className}>
      <button type="button" className="plus-group-btn" aria-expanded={open} onClick={onToggle}>
        {head}<LuChevronDown className="plus-chev" aria-hidden />
      </button>
      {open && (
        <ul className="plus-sub">
          {group.items.map(item => (
            <li key={item.to}>
              {isExternal(item.to)
                ? <a href={item.to} target="_blank" rel="noreferrer">
                    {item.label}<LuExternalLink className="plus-ext" aria-label="새 창" />
                  </a>
                : <NavLink to={item.to} end>{item.label}</NavLink>}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

export default function PlusLayout() {
  const { pathname } = useLocation()
  const activeKey = findRoute(pathname)?.group.key
  const [openKeys, setOpenKeys] = useState<Set<string>>(() => new Set(activeKey ? [activeKey] : []))
  const [drawer, setDrawer] = useState(false)
  const [seenPath, setSeenPath] = useState(pathname)

  // 다른 화면으로 옮기면 그 그룹을 펼치고 모바일 서랍을 닫는다(렌더 중 조정 — 이펙트로 두면 한 번 더 그린다).
  if (seenPath !== pathname) {
    setSeenPath(pathname)
    setDrawer(false)
    if (activeKey && !openKeys.has(activeKey)) setOpenKeys(new Set(openKeys).add(activeKey))
  }
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  const toggle = (key: string) => setOpenKeys(keys => {
    const next = new Set(keys)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    return next
  })

  return (
    <>
      <header className="plus-topbar">
        <Link to="/"><strong>대학일자리플러스센터</strong></Link>
        <button type="button" aria-label="메뉴 열기" onClick={() => setDrawer(true)}><LuMenu /></button>
      </header>
      <div className={`plus-scrim${drawer ? ' is-open' : ''}`} onClick={() => setDrawer(false)} aria-hidden />
      <aside className={`plus-side${drawer ? ' is-open' : ''}`} aria-label="주 메뉴">
        <Link to="/" className="plus-brand">
          <small>고용노동부 · 국립창원대학교</small>
          <strong>대학일자리플러스센터</strong>
        </Link>
        {drawer && (
          <button type="button" className="plus-btn" style={{ position: 'absolute', top: 16, right: 12, border: 0 }}
            aria-label="메뉴 닫기" onClick={() => setDrawer(false)}><LuX /></button>
        )}
        <nav className="plus-nav">
          <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
            {PLUS_NAV.map(group => (
              <GroupEntry key={group.key} group={group} active={group.key === activeKey}
                open={openKeys.has(group.key)} onToggle={() => toggle(group.key)} />
            ))}
          </ul>
        </nav>
        <div className="plus-side-foot">
          <Link to="/login" className="plus-login"><LuLogIn aria-hidden /> 로그인</Link>
          <a href="https://www.instagram.com/cwnu_jobcenter/" target="_blank" rel="noreferrer">
            <LuInstagram aria-hidden /> cwnu_jobcenter
          </a>
          <br />
          <a href="mailto:cwjob@changwon.ac.kr"><LuMail aria-hidden /> cwjob@changwon.ac.kr</a>
        </div>
      </aside>
      <div className="plus-main">
        <main className="plus-content"><Outlet /></main>
        <footer className="plus-footer">
          <strong>국립창원대학교 대학일자리플러스센터</strong> · 51140 경상남도 창원시 의창구 창원대학로 20<br />
          COPYRIGHT CHANGWON NATIONAL UNIVERSITY. ALL RIGHTS RESERVED.
        </footer>
      </div>
    </>
  )
}

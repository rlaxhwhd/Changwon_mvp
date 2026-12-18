import { LuChevronRight } from 'react-icons/lu'
import { Link, useLocation } from 'react-router-dom'
import { getNavSections, getSectionForPath, getActiveChildPath, type NavChild } from './navConfig'
import './SectionSidebar.css'

// 관리자 페이지 왼쪽 메뉴(LNB) — 2026-12-18 사용자 확정: 현행처럼 상단에서 고른 대메뉴의 하위 트리를 늘 펼쳐 둔다.
// 하위 그룹(멘토링·상담내역 관리·채용정보 …)은 머리글로 두고 그 아래 화면을 들여 쓴다. 항목·라벨은 상단바와 같은 navConfig 이다.

function SidebarItem({ item, activeChildPath, nested }: { item: NavChild; activeChildPath?: string; nested?: boolean }) {
  const active = item.path === activeChildPath
  const Icon = item.icon
  return (
    <Link
      to={item.path}
      className={`section-sidebar-item${nested ? ' is-nested' : ''}${active ? ' active' : ''}`}
      aria-current={active ? 'page' : undefined}
    >
      <span className="section-sidebar-icon"><Icon /></span>
      <span>{item.label}</span>
      {active && <LuChevronRight className="section-sidebar-arrow" />}
    </Link>
  )
}

export default function SectionSidebar() {
  const { pathname } = useLocation()
  const section = getSectionForPath(pathname, getNavSections())
  if (!section || section.children.length === 0) return null
  const activeChildPath = getActiveChildPath(pathname, section)
  const SectionIcon = section.icon

  return (
    <aside className="section-sidebar" aria-label={`${section.label} 하위 메뉴`}>
      <div className="section-sidebar-head">
        <span className="section-sidebar-mark"><SectionIcon /></span>
        <h2>{section.label}</h2>
      </div>
      <nav className="section-sidebar-nav">
        {section.children.map(item => item.children?.length ? (
          <div key={item.menuCode ?? item.label} className="section-sidebar-group" role="group" aria-label={item.label}>
            <span className="section-sidebar-grouplabel">{item.label}</span>
            {item.children.map(child => <SidebarItem key={child.menuCode ?? child.path} item={child} activeChildPath={activeChildPath} nested />)}
          </div>
        ) : (
          <SidebarItem key={item.menuCode ?? item.path} item={item} activeChildPath={activeChildPath} />
        ))}
      </nav>
    </aside>
  )
}

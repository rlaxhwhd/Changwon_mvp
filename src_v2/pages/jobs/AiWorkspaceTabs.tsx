import { Link, useLocation } from 'react-router-dom'
import { getNavSections, matchesPath, NAV_SECTIONS, type NavChild } from '../../components/navConfig'

// AI 자소서/면접 작업 공간 탭 — /jobs/home 하위 화면(자소서 생성·컨설팅·내 자소서·인터뷰·결과)을 한 줄로 오간다(2026-12-17).
// 전에는 화면마다 뒤로가기 화살표·하단 카드로만 옮겨 다녀야 했다.
// 항목·이름·순서는 상단바와 같은 DB 메뉴(stu-jobs.3.N)를 따른다 — 여기서 라벨을 다시 적지 않는다.
const HOME = '/jobs/home'

function workspaceItems(): NavChild[] {
  const find = (sections: { children: NavChild[] }[]) =>
    sections.flatMap(section => section.children).find(child => child.path === HOME)?.children ?? []
  const fromDb = find(getNavSections())
  return fromDb.length > 0 ? fromDb : find(NAV_SECTIONS)
}

export default function AiWorkspaceTabs() {
  const { pathname } = useLocation()
  const items = workspaceItems()
  if (items.length === 0) return null
  // 가장 구체적인 경로가 현재 탭이다(/jobs/home/interview/results 는 「인터뷰」가 아니라 「결과」).
  const active = items
    .filter(item => matchesPath(pathname, item.path))
    .reduce<NavChild | undefined>((best, item) => (!best || item.path.length > best.path.length ? item : best), undefined)

  return (
    <nav className="aiw-tabs" aria-label="AI 자소서·면접 메뉴">
      {items.map(item => (
        <Link key={item.path} to={item.path} className={item === active ? 'is-active' : undefined}
          aria-current={item === active ? 'page' : undefined}>
          <i className={`fa-solid ${item.icon}`} aria-hidden="true" />
          {item.label}
        </Link>
      ))}
    </nav>
  )
}

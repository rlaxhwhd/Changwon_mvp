import { useState, type MouseEvent } from 'react'
import { Link } from 'react-router-dom'
import './PageCrumbNav.css'

// ─────────────────────────────────────────────────────────────────────────
// 페이지 제목 아래 경로 표시 — 학생(v2)·교직원(admin) 공용(2026-12-17, /plus 머리글 배치).
//
//   ⌂ › 기업정보 플랫폼 › AI 자소서/면접
//
// 각 칸에 마우스를 올리면(키보드는 포커스) 그 칸의 하위 페이지가 펼쳐져 버튼 없이 바로 옮겨 간다.
// 메뉴 데이터는 각 SPA 의 상단바 구성(navConfig, 역할 권한 반영)에서 만든다 — 여기서는 그리기만 한다.
// 색은 SPA 마다 --crumb-* 변수로 준다(src_v2/index.css · src_admin/index.css).
// ─────────────────────────────────────────────────────────────────────────

export interface CrumbMenuItem {
  label: string
  path: string
  /** 미완성 화면 — 「준비중」 표식만 붙인다. */
  soon?: boolean
}

export interface CrumbNode {
  label: string
  /** 없으면 링크가 아니다(대표 화면이 없는 메뉴 묶음 또는 현재 위치). */
  path?: string
  menu?: CrumbMenuItem[]
}

// 메뉴 항목을 눌러 이동하면 포인터가 그 자리에 남아 새 화면에서도 메뉴가 계속 펼쳐져 있었다(GNB 와 같은 문제).
// 화면이 바뀌면 이 컴포넌트가 다시 마운트될 수 있어 상태를 모듈에 두고, 포인터가 칸을 벗어나면 푼다.
let suppressed = false

function Sep() {
  return (
    <svg className="pc-sep" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function HomeIcon() {
  return (
    <svg className="pc-home" viewBox="0 0 20 20" aria-hidden="true">
      <path d="M3.5 9 10 3.5 16.5 9v7a.5.5 0 0 1-.5.5h-3.5v-4.5h-5V16.5H4a.5.5 0 0 1-.5-.5Z" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  )
}

export default function PageCrumbNav({ homePath, homeMenu, items, currentPath }: {
  homePath: string
  homeMenu: CrumbMenuItem[]
  items: CrumbNode[]
  /** 펼친 목록에서 지금 있는 화면(또는 그 상위)을 표시하는 데 쓴다. */
  currentPath: string
}) {
  const [closed, setClosed] = useState(suppressed)
  const release = () => { suppressed = false; setClosed(false) }
  const close = (event: MouseEvent<HTMLAnchorElement>) => {
    suppressed = true
    setClosed(true)
    event.currentTarget.blur()
  }
  const nodes: CrumbNode[] = [{ label: '홈', path: homePath, menu: homeMenu }, ...items]
  const trailPaths = new Set(items.map(item => item.path).filter(Boolean))
  const isActive = (path: string) => {
    const base = path.split('#')[0]
    return trailPaths.has(base) || currentPath === base
  }

  return (
    <nav className={`pc-crumb${closed ? ' is-closed' : ''}`} aria-label="현재 위치">
      <ol>
        {nodes.map((node, index) => {
          const home = index === 0
          const last = index === nodes.length - 1
          // 고를 것이 하나뿐인 목록(그 칸 자신)은 펼치지 않는다.
          const menu = node.menu && node.menu.length > 1 ? node.menu : undefined
          const label = home ? <><HomeIcon /><span className="pc-sr">홈</span></> : node.label
          const triggerClass = `pc-trigger${last ? ' is-current' : ''}`
          return (
            <li key={`${node.label}-${index}`} className={`pc-node${menu ? ' has-menu' : ''}`} onMouseLeave={release}>
              {!home && <Sep />}
              {node.path && !last
                ? <Link to={node.path} className={triggerClass}>{label}</Link>
                : menu
                  ? <button type="button" className={triggerClass} aria-current={last ? 'page' : undefined}>{label}</button>
                  : <span className={triggerClass} aria-current={last ? 'page' : undefined}>{label}</span>}
              {menu && (
                <>
                  <svg className="pc-caret" viewBox="0 0 16 16" aria-hidden="true">
                    <path d="M4 6.5 8 10.5 12 6.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <ul className="pc-menu">
                    {menu.map(item => {
                      const active = isActive(item.path)
                      return (
                        <li key={item.path}>
                          <Link to={item.path} className={active ? 'is-active' : undefined}
                            aria-current={active ? 'true' : undefined} onClick={close}>
                            {item.label}
                            {item.soon && <small>준비중</small>}
                          </Link>
                        </li>
                      )
                    })}
                  </ul>
                </>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

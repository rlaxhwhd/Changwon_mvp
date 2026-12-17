import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import PageCrumbNav from '../../shared/PageCrumbNav'
import { getCrumbTrail, getNavSections, type CrumbItem } from './navConfig'

// ─────────────────────────────────────────────────────────────────────────
// 페이지 제목 + 경로 표시 — 교직원 포털 전 서브페이지 공통(2026-12-17 /plus 배치, 학생 포털과 같은 규격).
//
//   신청 접수함                         ← <PageTitle>
//   ⌂ › 상담 관리 › 신청 접수함          ← 칸에 마우스를 올리면 하위 화면이 펼쳐진다
//
// 상위 계층·펼침 메뉴는 상단바 구성(navConfig, 역할 권한 반영)에서 파생한다 — 화면에 라벨을 다시 적지 않는다.
// 마지막 칸(그 화면 고유의 이름)만 페이지가 usePageCrumbLeaf 로 알려 준다.
// 제목 아래 설명 문구는 두지 않는다(2026-12-17 사용자 지시).
// 제목(PageTitle)이 없는 화면은 Layout 이 본문 위에 경로 표시만 그린다.
// ─────────────────────────────────────────────────────────────────────────

const LeafContext = createContext<(leaf: string | undefined) => void>(() => {})
const CrumbContext = createContext<{ leaf?: string; register: () => () => void }>({ register: () => () => {} })

/** 이 화면 고유의 마지막 칸을 등록한다(상단바 항목 이름과 다를 때만 쓴다). */
export function usePageCrumbLeaf(leaf?: string): void {
  const setLeaf = useContext(LeafContext)
  useEffect(() => {
    setLeaf(leaf)
    return () => setLeaf(undefined)
  }, [setLeaf, leaf])
}

export function PageCrumbProvider({ children }: { children: ReactNode }) {
  const [leaf, setLeaf] = useState<string | undefined>(undefined)
  const [titles, setTitles] = useState(0)
  const register = useCallback(() => {
    setTitles(n => n + 1)
    return () => setTitles(n => n - 1)
  }, [])
  const value = useMemo(() => ({ leaf, register }), [leaf, register])
  return (
    <LeafContext.Provider value={setLeaf}>
      <CrumbContext.Provider value={value}>
        {titles === 0 && <div className="admin-crumb-bar"><AdminCrumb leaf={leaf} /></div>}
        {children}
      </CrumbContext.Provider>
    </LeafContext.Provider>
  )
}

/** 페이지 제목 — 바로 아래에 경로 표시가 붙는다. admin-page-head 안의 h1 자리에 쓴다. */
export function PageTitle({ children }: { children: ReactNode }) {
  const { leaf, register } = useContext(CrumbContext)
  // 그리기 전에 등록해 Layout 의 대체 경로 표시가 한 프레임도 보이지 않게 한다.
  useLayoutEffect(() => register(), [register])
  return (
    <div className="admin-title-block">
      <h1 className="admin-page-title">{children}</h1>
      <AdminCrumb leaf={leaf} />
    </div>
  )
}

function AdminCrumb({ leaf }: { leaf?: string }) {
  const { pathname } = useLocation()
  const sections = getNavSections()
  const trail = getCrumbTrail(pathname, sections)
  // 홈(/)은 서브페이지가 아니다 — 경로 표시를 두지 않는다.
  if (trail.length === 0 || pathname === '/') return null

  // 띄어쓰기만 다른 같은 이름은 한 번만 쓴다.
  const same = (a: string, b: string) => a.replace(/\s+/g, '') === b.replace(/\s+/g, '')
  const items: CrumbItem[] = leaf && !same(leaf, trail[trail.length - 1].label)
    ? [...trail, { label: leaf }]
    : trail
  const homeMenu = sections.map(section => ({ label: section.label, path: section.path ?? section.children[0]?.path ?? '/' }))

  return (
    <PageCrumbNav
      homePath="/"
      homeMenu={homeMenu}
      items={items.map(item => ({
        label: item.label,
        path: item.path,
        menu: item.menu?.map(child => ({ label: child.label, path: child.path })),
      }))}
      currentPath={pathname}
    />
  )
}

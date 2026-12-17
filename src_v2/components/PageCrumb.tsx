import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import PageCrumbNav, { type CrumbMenuItem } from '../../shared/PageCrumbNav'
import { getCrumbTrail, getNavSections, getVisibleNavChildren, type CrumbItem, type NavChild } from './navConfig'
import { getActiveStudent } from '../data/students'
import { getStageAccess } from '../data/careerProcess'
import { getPipelineState } from '../data/pipeline'

// ─────────────────────────────────────────────────────────────────────────
// 서브페이지 머리글 — 제목 + 경로 표시. 전 서브페이지 공통(2026-12-17 /plus 배치로 변경, 설명 문구 삭제).
//
//   상담 신청
//   ⌂ › 학생상담센터 › 진로취업 상담 › 상담 신청      ← 칸에 마우스를 올리면 하위 화면이 펼쳐진다
//
// 경로와 펼침 메뉴는 상단바와 같은 목록(DB 라벨 · 학년 · 단계 필터)에서 파생한다 — 라벨을 화면에 다시 적지 않는다.
// 제목은 화면마다 다르므로 usePageHead 로 등록한다. 등록하지 않으면 경로의 마지막 칸 이름을 쓴다.
// Layout 이 한 번만 그리므로 페이지는 머리글 마크업을 갖지 않는다.
// ─────────────────────────────────────────────────────────────────────────

const HeadContext = createContext<(title: string | undefined) => void>(() => {})

/** 이 화면의 제목을 등록한다. Layout 이 같은 규격으로 그린다(페이지가 자체 제목 마크업을 갖지 않게). */
export function usePageHead(title?: string): void {
  const setTitle = useContext(HeadContext)
  useEffect(() => {
    setTitle(title)
    return () => setTitle(undefined)
  }, [setTitle, title])
}

export function PageCrumbProvider({ children }: { children: ReactNode }) {
  const [title, setTitle] = useState<string | undefined>(undefined)
  return (
    <HeadContext.Provider value={setTitle}>
      <PageHead title={title} />
      {children}
    </HeadContext.Provider>
  )
}

const toMenu = (items: NavChild[] | undefined): CrumbMenuItem[] | undefined =>
  items?.map(item => ({ label: item.label, path: item.path, soon: item.comingSoon }))

function PageHead({ title }: { title?: string }) {
  const { pathname } = useLocation()
  const student = getActiveStudent()
  // 상단바(GNB)와 같은 목록 — 권한 없는 메뉴·열리지 않은 단계의 카드 앵커는 펼침 메뉴에도 나오지 않는다.
  const stageAccess = getStageAccess(getPipelineState(student))
  const sections = getNavSections().map(section => ({
    ...section,
    children: getVisibleNavChildren(section.children, student.grade, stageAccess),
  }))
  const trail = getCrumbTrail(pathname, sections)
  if (trail.length === 0) return null

  // 띄어쓰기만 다른 같은 이름은 한 번만 쓴다('퀘스트보드' vs '퀘스트 보드').
  const same = (a: string, b: string) => a.replace(/\s+/g, '') === b.replace(/\s+/g, '')
  const lastLabel = trail[trail.length - 1].label
  const items: CrumbItem[] = title && !same(title, lastLabel) ? [...trail, { label: title }] : trail
  const homeMenu = sections.map(section => ({
    label: section.label,
    path: section.path ?? section.children[0]?.path ?? '/main',
  }))

  return (
    <header className="v2-page-head v2-shell-head">
      <h1 className="v2-page-title">{title ?? lastLabel}</h1>
      <PageCrumbNav
        homePath="/main"
        homeMenu={homeMenu}
        items={items.map(item => ({ label: item.label, path: item.path, menu: toMenu(item.menu) }))}
        currentPath={pathname}
      />
    </header>
  )
}

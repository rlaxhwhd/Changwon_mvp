import type { IconName } from './Icon'
import type { Stage } from '../data/careerProcess'
import { menuItems } from '../../shared/metadataStore'

export interface NavChild {
  label: string
  path: string
  icon: string
  minGrade?: number
  /**
   * 이 항목이 가리키는 카드가 열려 있어야 하는 단계.
   * 라운지 하위메뉴는 화면이 아니라 **그 페이지의 카드**로 가는 앵커라, 카드가 감춰지면
   * 메뉴도 같이 사라져야 한다 — 안 그러면 눌러도 아무 데도 안 가는 링크가 된다.
   */
  requiresStage?: Stage
  /** 미완성 화면 — 메뉴에 자물쇠·「준비중」을 붙이고, 라우트는 ComingSoon 을 그린다(App.tsx). */
  comingSoon?: boolean
  children?: NavChild[]
}

export interface NavSection {
  id: string
  label: string
  basePaths: string[]
  path?: string
  /** 상단바 아이콘 — SVG 스프라이트 심볼 이름 (components/Icon.tsx) */
  icon: IconName
  children: NavChild[]
}

// ★ 어느 항목이 학생에게 보이는지는 DB `dc.menu_auth`(역할 student)가 정본이다 — 관리자가 /admin/system/menus 에서 켜고 끈다.
//   menu_code = 'stu-' + 섹션 id (+ '.' + child 인덱스, 089 마이그레이션). 배열 순서를 바꾸면 라벨이 어긋난다.
//   여기 배열은 경로·아이콘·단계 조건만 들고, 라벨·순서·노출은 getNavSections() 가 DB 메뉴로 덮는다.
export const NAV_SECTIONS: NavSection[] = [
  {
    id: 'lounge',
    label: 'AI 커리어 라운지',
    basePaths: ['/lounge'],
    path: '/lounge',
    icon: 'layout',
    // 라운지는 한 페이지짜리 대시보드다 — 하위메뉴는 다른 화면이 아니라 이 페이지의 카드로 가는
    // 앵커다. 라벨은 카드 제목과 같게 두고(다르면 눌러서 도착한 곳이 딴 이름이 된다),
    // 순서도 화면에 보이는 순서를 따른다. 스크롤은 ScrollToTop 이 hash 를 보고 처리한다.
    // requiresStage 는 AiLounge 의 카드 노출 조건과 1:1 이다 — 한쪽만 고치면 어긋난다.
    children: [
      { label: '나의 진로 여정', path: '/lounge#journey', icon: 'fa-route' },
      { label: '목표 달성 계획', path: '/lounge#goal', icon: 'fa-bullseye', requiresStage: 'roadmap' },
      { label: '이번 주 할 일', path: '/lounge#todo', icon: 'fa-list-check', requiresStage: 'growth' },
      { label: '성장 활동 기록', path: '/lounge#recommend', icon: 'fa-timeline', requiresStage: 'growth' },
      { label: '5대 핵심역량', path: '/lounge#competency', icon: 'fa-chart-bar', requiresStage: 'roadmap' },
      { label: '진단 결과', path: '/lounge#diagnosis', icon: 'fa-chart-pie' },
      { label: '상담 현황', path: '/lounge#counseling-status', icon: 'fa-comments', requiresStage: 'roadmap' },
    ],
  },
  {
    id: 'diagnosis',
    label: '진단센터',
    basePaths: ['/diagnosis'],
    icon: 'scan',
    children: [
      { label: '진단검사 결과', path: '/diagnosis/employment', icon: 'fa-chart-simple' },
    ],
  },
  {
    id: 'counsel',
    // 상단바 이름은 DB(stu-counsel, 144)가, 경로 표시는 이 라벨이 쓴다 — 둘을 같이 바꾼다.
    label: '학생상담센터',
    basePaths: ['/counsel'],
    icon: 'message',
    children: [
      // ★ 배열 순서 = DB 메뉴 코드(stu-counsel.N). 심리 두 칸(.1·.4)은 학생 권한이 없어(207) 안 보이지만 자리는 남긴다 —
      //   빼면 교수 상담이 「상담 현황」 경로로 가는 식으로 한 칸씩 밀린다(2026-12-17).
      { label: '진로취업 상담', path: '/counsel/career', icon: 'fa-briefcase' },
      { label: '심리상담', path: '/counsel/psych', icon: 'fa-heart' },
      { label: '교수 상담', path: '/counsel/professor', icon: 'fa-user-tie' },
      { label: '상담현황', path: '/counsel/record', icon: 'fa-clipboard-list' },
      { label: '심리검사 신청', path: '/counsel/psych-test', icon: 'fa-clipboard-check' },
      // 월별 조사(stu-counsel.5, 236) — 상담사가 등록한 달만 카드로 나온다.
      { label: '상담 만족도 조사', path: '/counsel/satisfaction', icon: 'fa-face-smile' },
    ],
  },
  {
    id: 'roadmap',
    label: '진로취업 로드맵',
    basePaths: ['/roadmap'],
    // 로드맵 보기 화면은 /roadmap/status(로드맵 진행 현황) 하나다(옛 /roadmap/skill-tree 삭제).
    path: '/roadmap/status',
    icon: 'route',
    children: [
      { label: 'AI 진로로드맵', path: '/roadmap/ai', icon: 'fa-route' },
      // stu-roadmap.1 — 삭제된 AI 직무 로드맵 자리를 로드맵 진행 현황이 이어받았다(127 마이그레이션이 라벨을 바꾼다).
      { label: '로드맵 진행 현황', path: '/roadmap/status', icon: 'fa-route' },
      { label: '로드맵 수정요청', path: '/roadmap/request', icon: 'fa-pen-to-square' },
      { label: '최종 로드맵', path: '/roadmap/final', icon: 'fa-bullseye' },
    ],
  },
  {
    id: 'program-apply',
    label: '비교과 프로그램',
    basePaths: ['/program'],
    path: '/program',
    icon: 'calendar',
    children: [
      { label: '비교과 프로그램', path: '/program', icon: 'fa-clipboard-list' },
      // stu-program-apply.1 — 마이페이지에서 옮겨 왔다(142 마이그레이션).
      { label: '비교과프로그램 현황', path: '/program/status', icon: 'fa-list-check' },
    ],
  },
  {
    id: 'growth',
    label: '내 성장',
    basePaths: ['/growth'],
    icon: 'target',
    children: [
      { label: '홈대시보드', path: '/growth', icon: 'fa-house' },
      // stu-growth.1 — 로드맵 진행 현황은 진로취업 로드맵으로 옮겼다. 127 마이그레이션이 메뉴를 끈다(인덱스 자리만 유지).
      { label: '로드맵 진행 현황', path: '/growth/roadmap-status', icon: 'fa-route' },
      { label: '퀘스트보드', path: '/growth/quest', icon: 'fa-list-check' },
      { label: '오늘의 성장퀘스트', path: '/growth/mission', icon: 'fa-bullseye' },
      { label: '일일퀘스트 기록노트', path: '/growth/mission-log', icon: 'fa-calendar-check' },
      { label: '성장경험일지', path: '/growth/journal', icon: 'fa-book-open' },
    ],
  },
  {
    id: 'jobs',
    label: '기업정보 플랫폼',
    basePaths: ['/jobs'],
    path: '/jobs',
    icon: 'briefcase',
    children: [
      { label: '교내 채용공고', path: '/jobs', icon: 'fa-building-user' },
      { label: '외부 채용공고', path: '/jobs/external', icon: 'fa-globe' },
      { label: 'AI 맞춤채용', path: '/jobs/joblist', icon: 'fa-briefcase' },
      {
        label: 'AI 자소서/면접',
        path: '/jobs/home',
        icon: 'fa-file-lines',
        // ★ 배열 순서 = DB 메뉴 코드(stu-jobs.3.N). 보이는 순서는 DB sort_order 가 정한다(171).
        //   중간에 끼워 넣으면 이름과 이동 경로가 한 칸씩 밀린다(2026-11-20 「AI 컨설팅」이 자소서 생성으로 가던 원인).
        children: [
          { label: 'AI 자소서 생성', path: '/jobs/home/resume', icon: 'fa-wand-magic-sparkles' },
          { label: 'AI 컨설팅', path: '/jobs/home/consulting', icon: 'fa-magnifying-glass-chart' },
          { label: 'AI 자소서', path: '/jobs/home/cover', icon: 'fa-folder-open' },
          { label: 'AI 인터뷰', path: '/jobs/home/interview', icon: 'fa-video' },
          { label: 'AI 인터뷰 결과', path: '/jobs/home/interview/results', icon: 'fa-clipboard-check' },
        ],
      },
      { label: '공지사항', path: '/jobs/notices', icon: 'fa-bullhorn' },
    ],
  },
  {
    id: 'mypage',
    label: '마이페이지',
    basePaths: ['/mypage', '/records'],
    icon: 'user',
    children: [
      { label: '포트폴리오', path: '/mypage/portfolio', icon: 'fa-folder-open' },
      // stu-mypage.1 — 비교과 프로그램 하위로 옮겼다. 142 마이그레이션이 메뉴를 끈다(인덱스 자리만 유지).
      { label: '비교과프로그램 현황', path: '/mypage/programs', icon: 'fa-clipboard-list' },
      { label: '추천채용 지원 내역', path: '/mypage/applications', icon: 'fa-file-signature' },
      // stu-mypage.3 — 출석 기록 화면은 삭제했다. 211 마이그레이션이 메뉴를 끈다(인덱스 자리만 유지).
      { label: '출석 기록', path: '/mypage/attendance', icon: 'fa-calendar-check' },
      { label: '나의 활동 기록', path: '/records', icon: 'fa-clock-rotate-left' },
    ],
  },
]

/** 학생 역할에 허용된(`/metadata` 메뉴에 있고 is_active 인) 섹션 + 하위 항목. 라벨·순서도 DB 를 따른다. */
export function getNavSections(): NavSection[] {
  function children(items: NavChild[], parent: string): NavChild[] {
    return items.map((item, index) => ({ item, meta: menuItems.find(row => row.menu_code === `${parent}.${index}`), key: `${parent}.${index}` }))
      .filter(({ meta }) => meta?.is_active)
      .sort((a, b) => a.meta!.sort_order - b.meta!.sort_order)
      .map(({ item, meta, key }) => ({ ...item, label: meta!.label, children: item.children ? children(item.children, key) : undefined }))
  }
  return NAV_SECTIONS
    .map(section => ({ section, meta: menuItems.find(row => row.menu_code === `stu-${section.id}`) }))
    .filter(({ meta }) => meta?.is_active)
    .sort((a, b) => a.meta!.sort_order - b.meta!.sort_order)
    .map(({ section, meta }) => ({ ...section, label: meta!.label, children: children(section.children, `stu-${section.id}`) }))
}

/**
 * @param access 단계별 개방 여부(careerProcess.getStageAccess). 넘기지 않으면 단계 필터를 걸지 않는다.
 */
export function getVisibleNavChildren(
  children: NavChild[],
  grade: number,
  access?: Record<Stage, 'open' | 'locked'>,
): NavChild[] {
  return children
    .filter(child => child.path !== '/roadmap/ai' && child.path !== '/roadmap/final')
    .filter(child => child.minGrade === undefined || grade >= child.minGrade)
    .filter(child => !access || !child.requiresStage || access[child.requiresStage] === 'open')
    .map(child => ({
      ...child,
      children: child.children ? getVisibleNavChildren(child.children, grade, access) : undefined,
    }))
}

export function matchesPath(pathname: string, targetPath: string) {
  if (targetPath === '/') return pathname === '/'
  const base = targetPath.split('#')[0]
  return pathname === base || pathname.startsWith(`${base}/`)
}

export function getSectionForPath(pathname: string) {
  return NAV_SECTIONS.find(section =>
    section.basePaths.some(basePath => matchesPath(pathname, basePath)),
  )
}

function flattenChildren(children: NavChild[]): NavChild[] {
  return children.flatMap(child => [child, ...(child.children ? flattenChildren(child.children) : [])])
}

/**
 * 섹션의 children(중첩 포함) 중 현재 경로에 가장 구체적으로 매칭되는 항목의 path를 반환.
 * 여러 children이 prefix로 매칭될 때(예: '/jobs/home'과 '/jobs/home/resume') 가장 긴 path를 택해
 * 상위 경로 항목이 항상 활성화되는 문제를 방지한다.
 * hash 기반 sub-tab(예: '/lounge#report')도 지원: 현재 hash가 있으면 hash 일치 항목 우선.
 */
export function getActiveChildPath(pathname: string, section: NavSection, hash = ''): string | undefined {
  const flat = flattenChildren(section.children)
  const currentFull = pathname + hash

  const exact = flat.find(child => child.path === currentFull)
  if (exact) return exact.path

  const matches = flat.filter(child => matchesPath(pathname, child.path))
  if (matches.length === 0) return undefined

  if (!hash) {
    const firstHashChild = matches.find(child => child.path.includes('#'))
    if (firstHashChild) return firstHashChild.path
  }

  return matches.reduce((best, child) => (child.path.length > best.path.length ? child : best)).path
}

/** 경로 표시(빵부스러기) 한 칸. path 가 없으면 링크가 아니라 현재 위치다. menu = 마우스를 올리면 펼칠 하위 화면. */
export interface CrumbItem {
  label: string
  path?: string
  menu?: NavChild[]
}

/**
 * 현재 경로의 상위 계층을 상단바 구성에서 파생한다.
 * 예: '/counsel/career' → [학생상담센터, 진로취업상담]
 *
 * ★ 라벨을 화면에 다시 적지 않는다 — 상단바 이름이 바뀌면 경로 표시도 같이 바뀌어야 한다.
 *   중첩 children(예: 취업지원 > AI 자소서/면접 > AI 자소서 생성)도 조상까지 모두 담는다.
 * @param sections 상단바와 같은 목록(권한·단계 필터 후, DB 라벨) — 경로 표시의 하위 메뉴가 상단바와 같아야 한다.
 */
export function getCrumbTrail(pathname: string, sections: NavSection[] = NAV_SECTIONS): CrumbItem[] {
  const section = sections.find(item => item.basePaths.some(basePath => matchesPath(pathname, basePath)))
  if (!section) return []

  const trail: CrumbItem[] = [{ label: section.label, path: section.path, menu: section.children }]

  // 활성 child 를 찾은 뒤, 그 조상 체인을 되짚어 담는다.
  const activePath = getActiveChildPath(pathname, section)
  if (!activePath) return trail

  const chain: NavChild[] = []
  const walk = (items: NavChild[], ancestors: NavChild[]): boolean =>
    items.some(child => {
      if (child.path === activePath) {
        chain.push(...ancestors, child)
        return true
      }
      return child.children ? walk(child.children, [...ancestors, child]) : false
    })
  walk(section.children, [])

  // 섹션과 첫 child 의 이름이 같으면(예: 비교과 프로그램) 같은 말을 두 번 쓰지 않는다.
  for (const child of chain) {
    if (trail.some(item => item.label === child.label)) continue
    trail.push({ label: child.label, path: child.path.split('#')[0], menu: child.children })
  }
  return trail
}

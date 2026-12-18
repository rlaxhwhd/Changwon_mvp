import type { IconType } from 'react-icons'
import { LuBrain, LuBuilding2, LuCalendarDays, LuChartNoAxesColumn, LuClipboardCheck, LuClock, LuContact, LuFileText, LuGlobe, LuGraduationCap, LuHeadset, LuHouse, LuIdCard, LuInbox, LuList, LuPlay, LuPlus, LuRoute, LuSearch, LuSettings, LuSparkles, LuTable, LuUsers, LuUsersRound, LuUserX } from 'react-icons/lu'
// ─────────────────────────────────────────────────────────────────────────
// 교직원(백오피스) 포털 네비 단일 소스 — 상담사·교수·조교·시스템관리자 공용.
// ★ 어느 역할에 보이는지는 여기서 정하지 않는다 — DB `dc.menu_auth`(현행 SY_MENU_AUTH 계승)가 정본이고
//   `/metadata` 가 로그인 사용자의 역할에 허용된 메뉴만 내려준다. 관리자는 /admin/system/menus 에서 역할별로 켜고 끈다.
//   여기 배열은 경로·아이콘·계층(menu_code = 섹션 id + '.' + child 인덱스)만 든다.
//   상담사(career/psych): 홈 → 진단 관리 → 상담 관리 → 학생 관리 → 로드맵/채용/비교과 → 설정
//   교수(professor): SPEC §3-5   조교(assistant): SPEC §3-2
// ─────────────────────────────────────────────────────────────────────────
import { menuItems } from '../../shared/metadataStore'
import { inAdminArea } from '../data/adminMode'

export interface NavChild {
  menuCode?: string
  label: string
  path: string
  icon: IconType
  children?: NavChild[]
}

export interface NavSection {
  id: string
  label: string
  basePaths: string[]
  /** 섹션 대표 경로 (없으면 첫 child) */
  path?: string
  icon: IconType
  children: NavChild[]
  /** 'admin' = 관리자 페이지 메뉴. 겸직자는 상단바 전환 버튼으로 관리자/사용자 메뉴를 바꿔 본다(adminMode.ts). */
  area?: 'admin'
}

const ALL_SECTIONS: NavSection[] = [
  // ── 시스템관리자 (관리자 페이지) ───────────────────────────────────────
  // 현행 관리자 메뉴 트리(adnMain.do, 2026-12-18 수집 — 213)를 그대로 옮겼다. 순서·라벨은 DB 가 정한다.
  // 상담관리의 집단심리검사현황·심리검사현황·워크넷검사결과는 사용자 지시로 뺐다.
  // ★ menuCode 가 없는 child 는 인덱스 코드(system.0 …)다 — 그 배열 순서를 바꾸면 041·087 마이그레이션과 어긋난다.
  {
    id: 'adm-forecast', area: 'admin', label: '취업예측분석시스템', basePaths: ['/forecast'], path: '/forecast', icon: LuChartNoAxesColumn,
    children: [{ label: '졸업자 취업현황', path: '/forecast', icon: LuChartNoAxesColumn }],
  },
  {
    id: 'adm-members', area: 'admin', label: '회원관리', basePaths: ['/members'], icon: LuUsers,
    children: [
      { label: '조교학과배정', path: '/members/assistants', icon: LuContact },
      { label: '교수학과배정', path: '/members/professors', icon: LuGraduationCap },
      { label: '기업회원관리', path: '/members/companies', icon: LuBuilding2 },
      { menuCode: 'adm-members.portfolio', label: '학생 포트폴리오', path: '/members/portfolios', icon: LuIdCard },
    ],
  },
  {
    id: 'adm-programs', area: 'admin', label: '진로취업프로그램', basePaths: ['/extracurricular'], icon: LuGraduationCap,
    children: [
      { menuCode: 'adm-programs.opened', label: '프로그램 개설현황', path: '/extracurricular/programs', icon: LuList },
      { menuCode: 'adm-programs.blacklist', label: '블랙리스트 관리', path: '/extracurricular/blacklist', icon: LuUserX },
      { menuCode: 'adm-programs.satisfaction', label: '만족도조사', path: '/extracurricular/satisfaction', icon: LuClipboardCheck },
      { menuCode: 'adm-programs.point-criteria', label: '포인트 지급기준', path: '/extracurricular/point-criteria', icon: LuTable },
      { menuCode: 'adm-programs.point-approvals', label: '포인트 승인관리', path: '/extracurricular/point-approvals', icon: LuClipboardCheck },
      { menuCode: 'adm-programs.student-points', label: '학생별 포인트 현황', path: '/extracurricular/student-points', icon: LuUsers },
      { menuCode: 'adm-programs.licenses', label: '자격증 관리', path: '/extracurricular/licenses', icon: LuIdCard },
      {
        menuCode: 'adm-programs.mentoring', label: '멘토링', path: '/extracurricular/mentors', icon: LuUsersRound,
        children: [
          { menuCode: 'adm-programs.mentoring.mentors', label: '멘토 현황', path: '/extracurricular/mentors', icon: LuUsersRound },
          { menuCode: 'adm-programs.mentoring.mentees', label: '멘티 현황', path: '/extracurricular/mentees', icon: LuUsers },
        ],
      },
      {
        menuCode: 'adm-programs.online-mentoring', label: '온라인 멘토링', path: '/extracurricular/online-mentors', icon: LuGlobe,
        children: [{ menuCode: 'adm-programs.online-mentoring.mentors', label: '멘토 현황', path: '/extracurricular/online-mentors', icon: LuUsersRound }],
      },
      { menuCode: 'adm-programs.reviews', label: '프로그램 참여후기 관리', path: '/extracurricular/reviews', icon: LuFileText },
    ],
  },
  {
    id: 'adm-counsel', area: 'admin', label: '상담관리', basePaths: ['/counsel-mgmt'], icon: LuHeadset,
    children: [
      { menuCode: 'adm-counsel.counselors', label: '상담사 관리', path: '/counsel-mgmt/counselors', icon: LuContact },
      {
        menuCode: 'adm-counsel.history', label: '상담내역 관리', path: '/counsel-mgmt/records', icon: LuClipboardCheck,
        children: [
          { menuCode: 'adm-counsel.history.records', label: '상담현황', path: '/counsel-mgmt/records', icon: LuClipboardCheck },
          { menuCode: 'adm-counsel.history.groups', label: '집단상담현황', path: '/counsel-mgmt/groups', icon: LuUsersRound },
          { menuCode: 'adm-counsel.history.schedules', label: '상담스케줄', path: '/counsel-mgmt/schedules', icon: LuCalendarDays },
        ],
      },
      {
        menuCode: 'adm-counsel.advisor', label: '전담교수상담', path: '/counsel-mgmt/advisor-records', icon: LuGraduationCap,
        children: [
          { menuCode: 'adm-counsel.advisor.records', label: '전담교수 상담현황', path: '/counsel-mgmt/advisor-records', icon: LuClipboardCheck },
          { menuCode: 'adm-counsel.advisor.assign', label: '전담교수 배정관리', path: '/counsel-mgmt/advisor-assign', icon: LuContact },
          { menuCode: 'adm-counsel.advisor.limits', label: '상담 제한일정 관리', path: '/counsel-mgmt/advisor-limits', icon: LuCalendarDays },
        ],
      },
      { menuCode: 'adm-counsel.stats', label: '상담통계', path: '/counsel-mgmt/stats', icon: LuChartNoAxesColumn },
    ],
  },
  {
    id: 'adm-companies', area: 'admin', label: '기업정보플랫폼', basePaths: ['/companies'], icon: LuBuilding2,
    children: [
      {
        menuCode: 'adm-companies.jobs', label: '채용정보', path: '/companies/postings', icon: LuList,
        children: [
          { menuCode: 'adm-companies.jobs.postings', label: '채용공고 관리', path: '/companies/postings', icon: LuList },
          { menuCode: 'adm-companies.jobs.company-postings', label: '기업신청공고관리', path: '/companies/company-postings', icon: LuInbox },
          { menuCode: 'adm-companies.jobs.youth-policy', label: '청년고용정책관리', path: '/companies/youth-policy', icon: LuFileText },
          { menuCode: 'adm-companies.jobs.worknet', label: '워크넷 채용정보', path: '/companies/worknet', icon: LuGlobe },
          { menuCode: 'adm-companies.jobs.companies', label: '기업관리', path: '/companies/list', icon: LuBuilding2 },
        ],
      },
      { menuCode: 'adm-companies.recommend', label: '추천채용 지원현황', path: '/companies/recommend', icon: LuUsers },
      { menuCode: 'adm-companies.stats', label: '채용통계', path: '/companies/stats', icon: LuChartNoAxesColumn },
      { menuCode: 'adm-companies.overseas', label: '해외취업정보', path: '/companies/overseas', icon: LuGlobe },
    ],
  },
  {
    id: 'adm-notices', area: 'admin', label: '공지사항', basePaths: ['/notices'], icon: LuFileText,
    children: [
      { menuCode: 'adm-notices.notice', label: '공지사항', path: '/notices', icon: LuFileText },
      { menuCode: 'adm-notices.promotion', label: '홍보게시판', path: '/notices/promotion', icon: LuFileText },
    ],
  },
  { id: 'adm-diagnosis', area: 'admin', label: '진단관리', basePaths: ['/diagnosis'], path: '/diagnosis', icon: LuClipboardCheck, children: [] },
  {
    id: 'adm-quests', area: 'admin', label: '퀘스트 관리', basePaths: ['/quests'], path: '/quests/missions', icon: LuClipboardCheck,
    children: [{ label: '일일퀘스트관리', path: '/quests/missions', icon: LuList }, { label: '퀘스트 관리', path: '/quests/manage', icon: LuClipboardCheck }],
  },
  {
    id: 'system', area: 'admin', label: '시스템 관리', basePaths: ['/system'], icon: LuSettings,
    // 현행 시스템관리 좌측 메뉴 15개 그대로 + 우리가 더한 2개(변경 이력·이관 확인 사항).
    children: [
      { label: '메뉴관리', path: '/system/menus', icon: LuList },
      { label: '그룹관리', path: '/system/groups', icon: LuUsersRound },
      { label: '권한관리', path: '/system/auth', icon: LuIdCard },
      { label: '코드관리', path: '/system/codes', icon: LuTable },
      { label: '게시판관리', path: '/system/boards', icon: LuFileText },
      { label: '배너관리', path: '/system/banners', icon: LuFileText },
      { label: '팝업관리', path: '/system/popups', icon: LuFileText },
      { label: '설문조사 관리', path: '/system/surveys', icon: LuClipboardCheck },
      { label: '사용자 접속이력', path: '/system/access-log', icon: LuClock },
      { label: '업무접근 현황', path: '/system/work-access', icon: LuChartNoAxesColumn },
      { label: '접속통계', path: '/system/access-stats', icon: LuChartNoAxesColumn },
      { label: '접근경로', path: '/system/access-path', icon: LuRoute },
      { label: '관리자 IP관리', path: '/system/admin-ip', icon: LuGlobe },
      { label: '권한변경이력', path: '/system/auth-events', icon: LuFileText },
      { label: 'SMS 관리', path: '/system/sms', icon: LuInbox },
      { label: '변경 이력', path: '/system/events', icon: LuFileText },
      { label: '이관 확인 사항', path: '/system/issues', icon: LuSearch },
    ],
  },
  {
    id: 'adm-blacklists', area: 'admin', label: '블랙리스트 관리', basePaths: ['/blacklists'], icon: LuUserX,
    children: [
      // adm-blacklists.0 은 213 에서 내렸다(진로취업프로그램 > 블랙리스트 관리로 옮김). 인덱스를 지키려고 자리만 남긴다.
      { label: '비교과 블랙리스트', path: '/blacklists/programs', icon: LuUserX },
      { label: 'SMS 블랙리스트', path: '/blacklists/sms', icon: LuInbox },
    ],
  },
  // ── 상담사 (진로 + 심리) ────────────────────────────────────────────
  {
    id: 'home',
    label: '홈',
    basePaths: ['/'],
    path: '/',
    icon: LuHouse,
    children: [],
  },
  {
    id: 'diagnosis',
    label: '진단 관리',
    // Shared diagnosis workspace for both counselor roles (099, 123).
    basePaths: ['/diagnosis'],
    icon: LuClipboardCheck,
    children: [
      { label: '검사 현황', path: '/diagnosis/status', icon: LuClipboardCheck },
      { menuCode: 'diagnosis.manage', label: '진단 관리', path: '/diagnosis/manage', icon: LuClipboardCheck },
    ],
  },
  {
    id: 'counsel',
    label: '상담 관리',
    basePaths: ['/counsel'],
    icon: LuHeadset,
    children: [
      { label: '신청 접수함', path: '/counsel/requests', icon: LuInbox },
      // Retired counsel.1 slot: preserve array indices used by DB menu codes. Hidden by migration 096.
      { label: '일정·예약', path: '/counsel/schedule', icon: LuCalendarDays },
      { label: '상담일지', path: '/counsel/journals', icon: LuFileText },
      { label: '집단상담', path: '/counsel/groups', icon: LuUsersRound },
      { label: '심리검사 결과', path: '/counsel/psych-tests', icon: LuBrain },
      { label: '상담 통계', path: '/counsel/stats', icon: LuChartNoAxesColumn },
      // 학생이 남긴 추가 심리상담신청 게시판(counsel.6, 140) — 심리상담사 전용.
      { label: '추가 심리상담신청', path: '/counsel/psych-board', icon: LuPlus },
      { label: '심리상담센터 연계', path: '/counsel/psych-referrals', icon: LuBrain },
      { label: '상담기록', path: '/counsel/records', icon: LuClipboardCheck },
      // 확정된 상담을 모아 상담 진행 화면으로 보내는 대장(counsel.9, 129).
      { label: '상담 진행', path: '/counsel/sessions', icon: LuPlay },
      // 심리상담사 메뉴의 「상담현황」 — 상담기록 화면을 쓴다(counsel.10, 140).
      { label: '상담현황', path: '/counsel/records', icon: LuClipboardCheck },
      // 학생이 나를 지정한 자소서 컨설턴트 컨설팅 신청(counsel.11, 0031) — 진로취업상담사 전용.
      { label: '자소서 컨설팅', path: '/counsel/resume-consults', icon: LuFileText },
    ],
  },
  // 심리상담사 검사관리 — 오프라인 심리검사 신청·결과(psy-tests, 140). 진단 관리(CARE 7+)와 다르다.
  { id: 'psy-tests', label: '검사관리', basePaths: ['/psych'], path: '/psych/tests', icon: LuBrain, children: [] },
  {
    id: 'students',
    label: '학생 관리',
    basePaths: ['/students'],
    path: '/students/all',
    icon: LuUsers,
    children: [
      { menuCode: 'students.1', label: '전체 학생 목록', path: '/students/all', icon: LuTable },
    ],
  },
  {
    id: 'roadmap',
    label: '로드맵 관리',
    basePaths: ['/roadmap'],
    icon: LuRoute,
    children: [
      // 생성이 먼저다 — 로드맵이 없으면 요청도 이행률도 있을 수 없다.
      { label: '로드맵 생성', path: '/roadmap/create', icon: LuSparkles },
      { label: '변경 요청함', path: '/roadmap/requests', icon: LuInbox },
      { label: '로드맵 이행률 현황', path: '/roadmap/progress', icon: LuChartNoAxesColumn },
    ],
  },
  {
    id: 'programs',
    label: '비교과 운영',
    basePaths: ['/programs'],
    icon: LuGraduationCap,
    children: [
      { label: '프로그램 목록', path: '/programs', icon: LuList },
      { label: '프로그램 관리', path: '/programs/manage', icon: LuTable },
      { label: '프로그램 등록', path: '/programs/new', icon: LuPlus },
    ],
  },
  {
    id: 'jobs',
    label: '채용공고',
    basePaths: ['/jobs'],
    path: '/jobs',
    icon: LuBuilding2,
    children: [
      // 등록·수정은 목록·관리 화면의 버튼으로 간다(jobs.2 메뉴는 156 에서 내렸다). 관리 표(jobs.1)는 208 에서 다시 켰다.
      { label: '교내 공고 목록', path: '/jobs', icon: LuList },
      { menuCode: 'jobs.1', label: '교내공고 관리', path: '/jobs/manage', icon: LuTable },
      { menuCode: 'jobs.3', label: '외부 공고 목록', path: '/jobs/external', icon: LuGlobe },
      { menuCode: 'jobs.4', label: '추천채용 지원자관리', path: '/jobs/applicants', icon: LuUsers },
    ],
  },

  // 통계 현황(148) — 개인통계·전체통계는 같은 대시보드의 범위 프리셋(2026-11-23).
  {
    id: 'stats',
    label: '통계 현황',
    basePaths: ['/stats'],
    path: '/stats/personal',
    icon: LuChartNoAxesColumn,
    children: [
      { label: '개인통계', path: '/stats/personal', icon: LuChartNoAxesColumn },
      { label: '전체통계', path: '/stats/overall', icon: LuChartNoAxesColumn },
      { label: 'KPI통계', path: '/stats/kpi', icon: LuChartNoAxesColumn },
    ],
  },

  // ── 교수 (SPEC §3-5) ────────────────────────────────────────────────
  {
    id: 'prof-advisees',
    label: '지도학생',
    basePaths: ['/professor/advisees'],
    path: '/professor/advisees',
    icon: LuUsers,
    children: [],
  },
  {
    id: 'prof-students',
    label: '학생 검색',
    basePaths: ['/professor/students'],
    path: '/professor/students',
    icon: LuSearch,
    children: [],
  },
  {
    id: 'prof-counsel',
    label: '상담 관리',
    basePaths: ['/professor/counsel'],
    icon: LuHeadset,
    children: [
      { label: '신청접수', path: '/professor/counsel/requests', icon: LuInbox },
      { label: '오프라인 상담현황', path: '/professor/counsel/offline', icon: LuClipboardCheck },
      { label: '온라인 상담현황', path: '/professor/counsel/online', icon: LuGlobe },
      { label: '상담실적', path: '/professor/counsel/stats', icon: LuChartNoAxesColumn },
      { label: '상담 설정', path: '/professor/counsel/settings', icon: LuSettings },
    ],
  },

  {
    id: 'prof-home',
    label: '마이페이지',
    basePaths: ['/professor/home'],
    path: '/professor/home',
    icon: LuHouse,
    children: [],
  },

  // ── 조교 (SPEC §3-2) ────────────────────────────────────────────────
  {
    id: 'asst-students',
    label: '학생 현황',
    basePaths: ['/assistant/students'],
    path: '/assistant/students',
    icon: LuUsers,
    children: [],
  },
  {
    id: 'asst-advisor',
    label: '전담교수',
    basePaths: ['/assistant/advisor'],
    icon: LuContact,
    children: [
      { label: '배정 현황', path: '/assistant/advisor', icon: LuTable },
      { label: '상담 실적', path: '/assistant/advisor/records', icon: LuClipboardCheck },
    ],
  },
  {
    id: 'asst-companies',
    label: '학과추천기업관리',
    basePaths: ['/assistant/companies'],
    path: '/assistant/companies',
    icon: LuBuilding2,
    children: [],
  },

  // ── 설정 (전 역할 공통) ─────────────────────────────────────────────
  {
    id: 'settings',
    label: '설정',
    basePaths: ['/settings'],
    path: '/settings',
    icon: LuSettings,
    children: [
      { label: '내 프로필', path: '/settings', icon: LuIdCard },
      { label: '가능 시간대', path: '/settings/availability', icon: LuClock },
    ],
  },
]

/** 로그인 사용자에게 허용된(=`/metadata` 메뉴에 있고 is_active 인) 섹션 + 하위 항목만 반환. 라벨·순서도 DB 를 따른다. */
export function getNavSections(): NavSection[] {
  function children(items: NavChild[], parent: string): NavChild[] {
    return items.map((item,index) => {
      const key = item.menuCode ?? `${parent}.${index}`
      return { item, meta: menuItems.find(row => row.menu_code === key), key }
    })
      .filter(({meta}) => meta?.is_active)
      .sort((a,b) => a.meta!.sort_order - b.meta!.sort_order)
      .map(({item,meta,key}) => ({...item,label:meta!.label,children:item.children ? children(item.children,key) : undefined}))
  }
  // 관리자 페이지면 관리자 메뉴만, 사용자 페이지면 그 밖의 메뉴만 — 겸직자는 두 메뉴를 다 허용받아도 한쪽씩 본다.
  const admin = inAdminArea()
  return ALL_SECTIONS
    .filter(s => (s.area === 'admin') === admin)
    .map(s => ({section:s,meta:menuItems.find(row => row.menu_code === s.id)}))
    .filter(({meta}) => meta?.is_active)
    .sort((a,b) => a.meta!.sort_order - b.meta!.sort_order)
    .map(({section:s,meta}) => ({ ...s, label:meta!.label, children:children(s.children,s.id) }))
}

export function matchesPath(pathname: string, targetPath: string) {
  if (targetPath === '/') return pathname === '/'
  const base = targetPath.split('#')[0]
  return pathname === base || pathname.startsWith(`${base}/`)
}

export function getSectionForPath(pathname: string, sections: NavSection[]) {
  // '/' 는 정확 매칭만 (다른 섹션의 prefix가 아니므로 안전)
  return sections.find(section =>
    section.basePaths.some(basePath => matchesPath(pathname, basePath)),
  )
}

function flattenChildren(children: NavChild[]): NavChild[] {
  return children.flatMap(child => [child, ...(child.children ? flattenChildren(child.children) : [])])
}

/** 현재 경로에 가장 구체적으로 매칭되는 child path 반환 (가장 긴 path 우선) */
export function getActiveChildPath(pathname: string, section: NavSection): string | undefined {
  const flat = flattenChildren(section.children)
  const exact = flat.find(child => child.path === pathname)
  if (exact) return exact.path
  const matches = flat.filter(child => matchesPath(pathname, child.path))
  if (matches.length === 0) return undefined
  return matches.reduce((best, child) => (child.path.length > best.path.length ? child : best)).path
}

/** 경로 표시(빵부스러기) 한 칸. path 가 없으면 링크가 아니라 현재 위치다. */
export interface CrumbItem {
  label: string
  path?: string
  /** 마우스를 올리면 펼칠 하위 화면(역할 권한이 반영된 상단바와 같은 목록). */
  menu?: NavChild[]
}

/**
 * 현재 경로의 상위 계층을 상단바 구성에서 파생한다.
 * 예: '/counsel/requests' → [상담 관리, 신청 접수함]
 *
 * ★ 라벨을 화면에 다시 적지 않는다 — 상단바 이름이 바뀌면 경로 표시도 같이 바뀌어야 한다.
 *   역할별로 보이는 메뉴가 다르므로 sections 를 인자로 받는다(getNavSections(role) 결과).
 */
export function getCrumbTrail(pathname: string, sections: NavSection[]): CrumbItem[] {
  const section = getSectionForPath(pathname, sections)
  if (!section) return []

  const trail: CrumbItem[] = [{ label: section.label, path: section.path, menu: section.children }]
  const activePath = getActiveChildPath(pathname, section)
  if (!activePath) return trail

  const chain: NavChild[] = []
  const walk = (items: NavChild[], ancestors: NavChild[]): boolean =>
    items.some(child => {
      // 하위 그룹은 첫 화면과 경로가 같다 → 하위부터 찾아 「그룹 > 화면」으로 잇는다.
      if (child.children && walk(child.children, [...ancestors, child])) return true
      if (child.path !== activePath) return false
      chain.push(...ancestors, child)
      return true
    })
  walk(section.children, [])

  // 섹션과 첫 child 의 이름이 같으면 같은 말을 두 번 쓰지 않는다.
  for (const child of chain) {
    if (trail.some(item => item.label === child.label)) continue
    trail.push({ label: child.label, path: child.path, menu: child.children })
  }
  return trail
}

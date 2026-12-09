/* 대학일자리플러스센터 메뉴 — 현행 incRegHeader.jsp 의 GNB 7개와 하위 메뉴를 그대로 옮겼다(2026-12-09).
   아이콘은 순서대로 ico-gnb01~07(index.css .gnb >li:nth-child). CARE 7+·진단·로드맵은 이 시스템에 없다.
   외부 링크는 to 가 http 로 시작한다. */

export interface PlusLink {
  label: string
  /** 내부 경로(/plus 기준) 또는 외부 URL */
  to: string
}

export interface PlusGroup {
  key: string
  label: string
  /** 하위 메뉴 없이 곧바로 이동하는 그룹(현행 class="sub-none"). */
  to?: string
  /** 현행 sub-none — 모바일 메뉴에서 펼침 화살표를 그리지 않는다. */
  subNone?: boolean
  items: PlusLink[]
}

export const WORK24_CONSULT_URL =
  'https://www.work24.go.kr/cm/z/b/0210/openLginPage.do?forwardUrl=/wk/a/i/1120/weSchEmpConsltRoomSvcInvite.do'

export const PLUS_NAV: PlusGroup[] = [
  {
    key: 'center', label: '센터소개', items: [
      { label: '대학일자리플러스센터 소개', to: '/center/intro' },
      { label: '졸업생 특화 프로그램', to: '/center/graduate' },
      { label: '재학생 맞춤형 고용서비스', to: '/center/enrolled' },
      { label: '찾아오시는 길', to: '/center/location' },
      { label: '조직도', to: '/center/org' },
    ],
  },
  {
    key: 'program', label: '진로·취업프로그램', items: [
      { label: '프로그램 신청', to: '/program/apply' },
      { label: '홍보게시판', to: '/program/promo' },
      { label: 'AI 자기소개서', to: '/program/ai-resume' },
      { label: 'AI 면접', to: '/program/ai-interview' },
    ],
  },
  { key: 'consult', label: '통합상담 신청', to: WORK24_CONSULT_URL, subNone: true, items: [] },
  {
    key: 'jobs', label: '채용정보', items: [
      { label: '공채속보', to: '/jobs/flash' },
      { label: '채용행사', to: '/jobs/events' },
      { label: '직업정보', to: '/jobs/occupations' },
      { label: '채용정보', to: '/jobs/board' },
    ],
  },
  {
    key: 'policy', label: '청년정책', items: [
      { label: '청년정책 소개', to: 'https://www.youthcenter.go.kr/youthPolicy/ythPlcyTotalSearch' },
      { label: '프로그램 참여후기', to: '/policy/reviews' },
      { label: '고용24', to: 'https://www.work24.go.kr/cm/main.do' },
      { label: '온통청년', to: 'https://www.youthcenter.go.kr/' },
      { label: '월드잡플러스', to: 'https://www.worldjob.or.kr/new_index.do' },
    ],
  },
  { key: 'notice', label: '공지사항', subNone: true, items: [{ label: '공지사항', to: '/notice' }] },
  // 현행은 운영자(SESSION_REG_OPTR_AUTH_CD='Y')에게만 보인다 — 로그인을 붙이면 같은 조건으로 가린다.
  {
    key: 'admin', label: '마이페이지(관리자)', items: [
      { label: '진로·취업프로그램', to: '/admin/programs' },
      { label: '프로그램 참여후기 관리', to: '/admin/reviews' },
      { label: '채용정보', to: '/admin/jobs' },
      { label: '홍보게시판', to: '/admin/promo' },
      { label: '공지사항', to: '/admin/notice' },
      { label: '배너관리', to: '/admin/banners' },
      { label: '팝업관리', to: '/admin/popups' },
      { label: '회원관리', to: '/admin/members' },
    ],
  },
]

export const isExternal = (to: string) => /^https?:\/\//.test(to)

/** 그룹의 대표 경로 — 하위 메뉴가 있으면 첫 내부 메뉴. */
export function groupEntry(group: PlusGroup): string {
  return group.to ?? group.items.find(item => !isExternal(item.to))?.to ?? group.items[0].to
}

/** 현재 경로가 속한 그룹·메뉴. */
export function findRoute(pathname: string): { group: PlusGroup; item?: PlusLink } | undefined {
  for (const group of PLUS_NAV) {
    if (group.to === pathname) return { group }
    const item = group.items.find(link => link.to === pathname)
    if (item) return { group, item }
  }
  // 상세·등록·수정 화면(/notice/12, /admin/programs/new …)은 그 목록 메뉴에 속한다 — 가장 긴 접두 경로를 고른다.
  let best: { group: PlusGroup; item: PlusLink } | undefined
  for (const group of PLUS_NAV) {
    for (const item of group.items) {
      if (isExternal(item.to) || !pathname.startsWith(item.to + '/')) continue
      if (!best || item.to.length > best.item.to.length) best = { group, item }
    }
  }
  return best
}

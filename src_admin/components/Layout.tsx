import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import './SystemLayout.css'
import GNB from './GNB'
import SectionSidebar from './SectionSidebar'
import { useAdminArea } from '../data/adminMode'
import { recordWorkAccess } from '../../shared/accessLog'
import ScrollToTop from './ScrollToTop'
import SiteFooter from '../../src_v2/components/SiteFooter'
import { PageCrumbProvider } from './PageCrumb'
import SourceSyncAlert from './SourceSyncAlert'

// 교직원 포털 공통 셸 — 상단바 + 가운데 정렬 본문 + 푸터.
// 사용자 페이지는 1단 레이아웃이고 하위 메뉴는 GNB 드롭다운이 갖는다.
// 관리자 페이지만 왼쪽 메뉴(LNB, SectionSidebar)를 더한다 — 하위 화면이 많아서다(2026-12-18 사용자 확정).
// 본문 폭·여백은 .admin-page 가 GNB(.gnb-in)와 같은 축에 맞춘다 → index.css 참조.
// 푸터는 학생 포털과 같은 컴포넌트다(src_v2/components/SiteFooter) — 두 포털이 갈리면 안 된다.
export default function Layout() {
  const adminArea = useAdminArea()
  const { pathname } = useLocation()
  // 업무접근 현황(213) — 교직원이 연 화면을 남긴다. 같은 화면 60초 안 재방문은 서버가 거른다.
  useEffect(() => { recordWorkAccess(pathname) }, [pathname])
  return (
    <div className={adminArea && pathname.startsWith('/system/') ? 'admin-layout system-layout' : 'admin-layout'}>
      <ScrollToTop />
      <GNB />
      {/* 시스템 관리자만: 원천 자동 복제 실패·정체 팝업(0028). 다른 역할은 아무 요청도 하지 않는다. */}
      <SourceSyncAlert />
      <main className="admin-main">
        <div className={`admin-main-shell${adminArea ? ' has-lnb' : ''}`}>
          {/* 관리자 페이지만: 왼쪽 메뉴(LNB) — 상단에서 고른 대메뉴의 하위 트리(2026-12-18). */}
          {adminArea && <SectionSidebar />}
          <div className="admin-content">
            {/* 경로 표시는 서브페이지 맨 위에 한 번만 그린다(홈 '/' 은 제외).
                페이지 헤더 안에 각자 만들지 말 것 — 규격이 갈린다. */}
            <PageCrumbProvider>
              <Outlet />
            </PageCrumbProvider>
            <SiteFooter />
          </div>
        </div>
      </main>
    </div>
  )
}

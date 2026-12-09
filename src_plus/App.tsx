import { Navigate, RouterProvider, createBrowserRouter } from 'react-router-dom'
import PlusLayout from './layout/PlusLayout'
import Home from './pages/Home'
import Work24Jobs from './pages/Work24Jobs'
import { CenterIntro, CenterLocation } from './pages/Center'
import { CenterEnrolled, CenterGraduate, CenterOrg } from './pages/CenterInfo'
import { Embed, Pending } from './pages/Page'
import { JoinPage, LoginPage } from './pages/Auth'

/* 대학일자리플러스센터 SPA(/plus). 드림캐치(CARE 7+)와 별개 시스템이다 — 진단·로드맵·상담 게이트를 쓰지 않는다.
   Pending 의 기능 목록은 현행 dreamcatch.changwon.ac.kr 대플센터 메뉴에서 확인한 것이다(2026-12-09). */

const pending = (path: string, features: string[]) =>
  ({ path, element: <Pending features={features} /> })

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/join', element: <JoinPage /> },
  {
    path: '/',
    element: <PlusLayout />,
    children: [
      { index: true, element: <Home /> },
      { path: 'center', element: <Navigate to="/center/intro" replace /> },
      { path: 'center/intro', element: <CenterIntro /> },
      { path: 'center/graduate', element: <CenterGraduate /> },
      { path: 'center/enrolled', element: <CenterEnrolled /> },
      { path: 'center/location', element: <CenterLocation /> },
      { path: 'center/org', element: <CenterOrg /> },

      pending('program/apply', ['모집 중인 진로·취업프로그램 목록·신청', '모집기간·진행기간·모집인원 표시', '프로그램 일정 달력']),
      pending('program/promo', ['홍보게시판 목록·상세']),
      pending('program/ai-resume', ['DeepResume AI 자기소개서 — 로그인 후 이용']),
      pending('program/ai-interview', ['DeepInterview AI 면접 — 로그인 후 이용']),

      { path: 'jobs/flash', element: <Work24Jobs /> },
      { path: 'jobs/events', element: <Embed title="채용행사" src="https://work24.njob.net/worknetapi/empEventApi/do.asp" /> },
      { path: 'jobs/occupations', element: <Embed title="직업정보" src="https://work24.njob.net/worknetapi/jobSrch/do.asp" /> },
      pending('jobs/board', ['센터가 등록한 채용정보 게시판 — 상세는 고용24 공고로 연결']),

      pending('policy/reviews', ['프로그램 참여후기 목록·작성']),
      pending('notice', ['공지사항 목록·상세']),

      pending('admin/programs', ['진로·취업프로그램 등록·수정', '신청자 관리']),
      pending('admin/reviews', ['참여후기 공개·숨김 관리']),
      pending('admin/jobs', ['채용정보 게시글 등록·수정(고용24 공고 URL 연결)']),
      pending('admin/promo', ['홍보게시판 글 등록·수정']),
      pending('admin/notice', ['공지사항 등록·수정']),
      pending('admin/banners', ['메인 배너 등록·순서']),
      pending('admin/popups', ['메인 팝업 등록·게시 기간']),
      pending('admin/members', ['지역청년 회원 조회·관리']),

      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
], { basename: '/plus' })

export default function App() {
  return <RouterProvider router={router} />
}

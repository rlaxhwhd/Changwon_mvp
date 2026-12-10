import { Navigate, RouterProvider, createBrowserRouter } from 'react-router-dom'
import PlusLayout from './layout/PlusLayout'
import Home from './pages/Home'
import { OpenJobList, OpenJobView } from './pages/Work24Jobs'
import { JobEventList, JobEventView } from './pages/JobEvents'
import { CenterIntro, CenterLocation } from './pages/Center'
import { CenterEnrolled, CenterGraduate, CenterOrg } from './pages/CenterInfo'
import { Embed, Pending } from './pages/Page'
import { JoinPage, LoginPage } from './pages/Auth'
import { BoardDetailPage, BoardFormPage, BoardListPage } from './pages/Board'
import { ProgramDetailPage, ProgramListPage } from './pages/Program'
import {
  AdminApplicantsPage, AdminBannersPage, AdminMembersPage, AdminPopupFormPage, AdminPopupsPage,
  AdminProgramFormPage, AdminProgramsPage, AdminReviewsPage,
} from './pages/AdminPages'
import type { BoardCode } from './plusApi'

/** 게시판 한 종류의 목록·상세·등록·수정 라우트. 관리자 화면은 같은 컴포넌트를 mode='admin' 으로 쓴다. */
const boardRoutes = (path: string, code: BoardCode, mode: 'public' | 'admin' = 'public') => [
  { path, element: <BoardListPage code={code} mode={mode} /> },
  { path: `${path}/new`, element: <BoardFormPage code={code} mode={mode} /> },
  { path: `${path}/:id`, element: <BoardDetailPage code={code} mode={mode} /> },
  { path: `${path}/:id/edit`, element: <BoardFormPage code={code} mode={mode} /> },
]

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

      { path: 'program/apply', element: <ProgramListPage /> },
      { path: 'program/apply/:id', element: <ProgramDetailPage /> },
      ...boardRoutes('program/promo', 'PROMO'),
      pending('program/ai-resume', ['DeepResume AI 자기소개서 — 로그인 후 이용']),
      pending('program/ai-interview', ['DeepInterview AI 면접 — 로그인 후 이용']),

      { path: 'jobs/flash', element: <OpenJobList /> },
      { path: 'jobs/flash/:id', element: <OpenJobView /> },
      { path: 'jobs/events', element: <JobEventList /> },
      { path: 'jobs/events/:area/:id', element: <JobEventView /> },
      { path: 'jobs/occupations', element: <Embed title="직업정보" src="https://work24.njob.net/worknetapi/jobSrch/do.asp" /> },
      ...boardRoutes('jobs/board', 'JOBS'),

      ...boardRoutes('policy/reviews', 'REVIEW'),
      ...boardRoutes('notice', 'NOTICE'),

      { path: 'admin/programs', element: <AdminProgramsPage /> },
      { path: 'admin/programs/new', element: <AdminProgramFormPage /> },
      { path: 'admin/programs/:id/edit', element: <AdminProgramFormPage /> },
      { path: 'admin/programs/:id/applicants', element: <AdminApplicantsPage /> },
      { path: 'admin/reviews', element: <AdminReviewsPage /> },
      { path: 'admin/reviews/:id', element: <BoardDetailPage code="REVIEW" mode="admin" /> },
      { path: 'admin/reviews/:id/edit', element: <BoardFormPage code="REVIEW" mode="admin" /> },
      ...boardRoutes('admin/jobs', 'JOBS', 'admin'),
      ...boardRoutes('admin/promo', 'PROMO', 'admin'),
      ...boardRoutes('admin/notice', 'NOTICE', 'admin'),
      { path: 'admin/banners', element: <AdminBannersPage /> },
      { path: 'admin/popups', element: <AdminPopupsPage /> },
      { path: 'admin/popups/new', element: <AdminPopupFormPage /> },
      { path: 'admin/popups/:id/edit', element: <AdminPopupFormPage /> },
      { path: 'admin/members', element: <AdminMembersPage /> },

      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
], { basename: '/plus' })

export default function App() {
  return <RouterProvider router={router} />
}

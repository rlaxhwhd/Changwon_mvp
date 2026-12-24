import { createBrowserRouter, RouterProvider, Navigate, useLocation, useParams } from 'react-router-dom'
import Layout from './components/Layout'
import PageDataError from './components/PageDataError'
import { studentPageLoader } from '../shared/studentPageData'
import Chatbot from '../shared/Chatbot'
import Landing from './pages/Landing'
// 순차 게이팅은 라우트 한 곳에서 건다 — 화면은 자기가 잠겼는지 알 필요가 없다(CLAUDE.md 13조).
import StageGate from './components/StageGate'
import Main from './pages/Main'

// AI 커리어 라운지
import AiLounge from './pages/AiLounge'

// 역량 강화
import GrowthHome from './pages/growth/GrowthHome'
import ProgramApply from './pages/growth/ProgramApply'
import ProgramDetail from './pages/growth/ProgramDetail'
import MyPrograms from './pages/growth/MyPrograms'
import ProgramSurvey from './pages/growth/ProgramSurvey'
import RoadmapRequest from './pages/roadmap/RoadmapRequest'
import QuestBoard from './pages/growth/QuestBoard'
import GrowthJournal from './pages/growth/GrowthJournal'
import GrowthJournalForm from './pages/growth/GrowthJournalForm'
import TodayGrowthMission from './pages/growth/TodayGrowthMission'
import GrowthMissionLog from './pages/growth/GrowthMissionLog'
import RoadmapStatus from './pages/growth/RoadmapStatus'

// 진단 센터
// 진단센터: /diagnosis/employment 한 화면만 — 콘텐츠는 기존 DiagnosisResult 사용
import DiagnosisResult from './pages/diagnosis/DiagnosisResult'
import DiagnosisResultDetail from './pages/diagnosis/DiagnosisResultDetail'
import DiagnosisResultHistory from './pages/diagnosis/DiagnosisResultHistory'

// 전문상담
import CareerCounsel from './pages/counsel/CareerCounsel'
import ProfessorCounsel from './pages/counsel/ProfessorCounsel'
import CounselSatisfaction, { CounselSatisfactionForm } from './pages/counsel/CounselSatisfaction'

// 취업지원
import JobSupport from './pages/jobs/JobSupport'
import JobsHome from './pages/jobs/JobsHome'
import AiResume from './pages/roadmap/AiResume'
import AiConsulting from './pages/jobs/AiConsulting'
import ResumeConsultRequest from './pages/jobs/ResumeConsultRequest'
import JobsHub from './pages/jobs/JobsHub'
import AiInterview from './pages/jobs/AiInterview'
import AiInterviewResults from './pages/jobs/AiInterviewResults'
import AiInterviewResultList from './pages/jobs/AiInterviewResultList'
import AiInterviewResult from './pages/jobs/AiInterviewResult'
import DeepConsentGate from './pages/jobs/DeepConsent'
import JobDetail from './pages/jobs/JobDetail'
import AiJobMatch from './pages/jobs/AiJobMatch'
import Notices from './pages/jobs/Notices'

// STAR 트랙 — 선발된 학생만 들어오는 별도 트랙. GNB 우측 STAR 표식이 진입점이다.
import StarTrack from './pages/star/StarTrack'

// 마이페이지
import Portfolio from './pages/mypage/Portfolio'
import MyApplications from './pages/mypage/MyApplications'
import SubmittedPortfolio from './pages/mypage/SubmittedPortfolio'
import CounselStatus from './pages/mypage/CounselStatus'
import CareerRecords from './pages/CareerRecords'

/** 옛 비교과 주소(/growth/program/*, /mypage/programs/*)의 나머지 경로를 /program 아래로 그대로 옮긴다. */
function LegacyProgramRedirect() {
  const { '*': rest = '' } = useParams()
  const { search, hash } = useLocation()
  return <Navigate to={`/program/${rest}${search}${hash}`} replace />
}

const router = createBrowserRouter(
  [
    {
      path: '/',
      element: <Landing />,
    },
    {
      element: <Layout />,
      errorElement: <PageDataError />,
      hydrateFallbackElement: <div role="status">화면을 불러오는 중…</div>,
      children: [
        // 메인
        { path: '/main', loader: studentPageLoader('popups'), element: <Main /> },

        // AI 커리어 라운지
        { path: '/lounge', loader: studentPageLoader('programs', 'growth', 'popups'), element: <AiLounge /> },
        { path: '/records', element: <CareerRecords /> },

        // STAR 트랙 (선발형) — 주 메뉴가 아니라 상단바 STAR 표식으로 들어온다
        { path: '/star', loader: studentPageLoader('growth'), element: <StarTrack /> },

        // 비교과 프로그램 — 옛 「내 성장」 하위(/growth/program)에서 독립했다(2026-10-26). 게이트는 그대로 역량 강화 단계다.
        { path: '/program',      loader: studentPageLoader('programs', 'programWishlist'), element: <StageGate stage="growth" title="비교과 프로그램"><ProgramApply /></StageGate> },
        // 비교과 신청 현황·조사 — 마이페이지에서 비교과 프로그램 하위로 옮겼다(2026-10-22). 정적 세그먼트라 :id 보다 먼저 읽힌다.
        { path: '/program/status', element: <MyPrograms /> },
        { path: '/program/:id/survey/:phase', element: <StageGate stage="growth" title="비교과 조사"><ProgramSurvey /></StageGate> },
        { path: '/program/:id',  loader: studentPageLoader('departments', 'programWishlist'), element: <StageGate stage="growth" title="비교과 프로그램"><ProgramDetail /></StageGate> },
        // 옛 주소 — 이미 발송된 알림·팝업·즐겨찾기가 가리킨다.
        { path: '/growth/program',   element: <Navigate to="/program" replace /> },
        { path: '/growth/program/*', element: <LegacyProgramRedirect /> },

        // 역량 강화 — 로드맵이 정한 것을 실행하는 단계라 로드맵 확정 후 열린다.
        //   ⚠ 성장일지·미션은 게이팅 밖이다. 진단 전에도 기록은 남길 수 있어야 한다.
        { path: '/growth',              element: <StageGate stage="growth" title="내 성장"><GrowthHome /></StageGate> },
        { path: '/growth/quest',        element: <StageGate stage="growth" title="퀘스트 보드"><QuestBoard /></StageGate> },
        // 로드맵 진행 현황은 「진로취업 로드맵」 하위로 옮겼다(/roadmap/status) — 옛 주소는 리다이렉트.
        { path: '/growth/roadmap-status', element: <Navigate to="/roadmap/status" replace /> },
        { path: '/growth/mission',      element: <TodayGrowthMission /> },
        { path: '/growth/mission-log',  element: <GrowthMissionLog /> },
        { path: '/growth/journal',      element: <GrowthJournal /> },
        { path: '/growth/journal/new',  element: <GrowthJournalForm /> },
        { path: '/growth/journal/:entryId/edit', element: <GrowthJournalForm /> },
        { path: '/growth/skill-tree',   element: <Navigate to="/roadmap/status" replace /> },

        // 진단 센터
        { path: '/diagnosis',            element: <Navigate to="/diagnosis/employment" replace /> },
        { path: '/diagnosis/employment',           element: <DiagnosisResult /> },
        { path: '/diagnosis/employment/:testId',   element: <DiagnosisResultDetail /> },
        { path: '/diagnosis/employment/:testId/history', element: <DiagnosisResultHistory /> },
        // C-5 검사는 폐지됐다(2026-12-15) — 옛 알림·즐겨찾기는 진단 목록으로 보낸다.
        { path: '/diagnosis/c5',                   element: <Navigate to="/diagnosis/employment" replace /> },
        // 옛 경로는 employment로 리다이렉트해 외부 링크·즐겨찾기 유지
        { path: '/diagnosis/result',               element: <Navigate to="/diagnosis/employment" replace /> },
        { path: '/diagnosis/result/:testId',       element: <Navigate to="/diagnosis/employment" replace /> },

        // 전문상담 — 라우트에 게이트를 두지 않는다. 심리·교수 상담은 CARE 7+ 파이프라인
        // 밖이다. 진로취업 두 카드(CARE 7+ = 진단 2종, 일반 = 로드맵 확정)의 잠금은
        // CareerCounsel 안에서 판정한다(2026-10-27).
        { path: '/counsel',           element: <Navigate to="/counsel/career" replace /> },
        { path: '/counsel/career',    loader: studentPageLoader('counselors', 'slots'), element: <CareerCounsel /> },
        // 심리상담·심리검사 신청은 학생상담센터(외부 사이트)로 옮겼다(2026-12-15) — 옛 경로는 상담 첫 화면으로.
        { path: '/counsel/psych',      element: <Navigate to="/counsel/career" replace /> },
        { path: '/counsel/psych-test', element: <Navigate to="/counsel/career" replace /> },
        { path: '/counsel/professor', loader: studentPageLoader('professors', 'slots'), element: <ProfessorCounsel /> },
        // 월별 상담 만족도 조사(236) — 게이트 없음. 대상 여부는 서버가 판정한다.
        { path: '/counsel/satisfaction',     element: <CounselSatisfaction /> },
        { path: '/counsel/satisfaction/:id', element: <CounselSatisfactionForm /> },

        // 경력개발 로드맵 — 상담에서 만들어진다. 상담 전에는 볼 것이 없다.
        //   로드맵 보기는 /roadmap/status(로드맵 진행 현황, 3축 보드) 하나다 — 옛 /roadmap/skill-tree 는 삭제됐다.
        { path: '/roadmap',             element: <Navigate to="/roadmap/status" replace /> },
        { path: '/roadmap/ai',          element: <Navigate to="/roadmap/status" replace /> },
        { path: '/roadmap/status',      element: <StageGate stage="roadmap" title="로드맵 진행 현황"><RoadmapStatus /></StageGate> },
        { path: '/roadmap/request',     element: <StageGate stage="roadmap" title="로드맵 변경 요청"><RoadmapRequest /></StageGate> },
        { path: '/roadmap/final',       element: <Navigate to="/roadmap/status" replace /> },
        // 구 경로 → 신 경로 (취업지원 하위로 이동)
        { path: '/roadmap/jobs',        element: <Navigate to="/jobs/joblist" replace /> },
        { path: '/roadmap/resume',      element: <Navigate to="/jobs/home" replace /> },

        // 취업지원 — 로드맵이 확정돼야 열린다(PROCESS.md §2).
        { path: '/jobs',                 loader: studentPageLoader('jobs', 'jobWishlist'), element: <StageGate stage="employment" title="취업지원"><JobSupport scope="internal" /></StageGate> },
        { path: '/jobs/external',        loader: studentPageLoader('jobs', 'jobWishlist'), element: <StageGate stage="employment" title="취업지원"><JobSupport scope="external" /></StageGate> },
        // AI 맞춤채용 — 외부 추천 API(서버 중계). 다른 취업지원 화면과 같은 게이트, 서버도 같은 게이트로 거른다.
        { path: '/jobs/joblist',         element: <StageGate stage="employment" title="AI 맞춤채용"><AiJobMatch /></StageGate> },
        // 앞단은 자소서/인터뷰 선택(2026-11-16). 옛 자소서 홈은 /jobs/home/cover 로 내려갔다.
        // /jobs/home 하위(AI 자소서·AI 인터뷰)는 외부 서비스(DeepResume)에 정보가 저장되므로 들어올 때 한 번 동의를 받는다(2026-11-18).
        { path: '/jobs/home',            element: <DeepConsentGate><JobsHub /></DeepConsentGate> },
        { path: '/jobs/home/cover',      loader: studentPageLoader('resumes'), element: <DeepConsentGate><JobsHome /></DeepConsentGate> },
        // 컨설턴트 컨설팅 신청(0031) — 자소서 1건으로 진로취업상담사 1명에게 신청한다.
        { path: '/jobs/home/cover/consultant', loader: studentPageLoader('resumes', 'counselors'), element: <DeepConsentGate><ResumeConsultRequest /></DeepConsentGate> },
        { path: '/jobs/home/interview',  loader: studentPageLoader('resumes'), element: <DeepConsentGate><AiInterview /></DeepConsentGate> },
        { path: '/jobs/home/interview/results',           element: <DeepConsentGate><AiInterviewResultList /></DeepConsentGate> },
        { path: '/jobs/home/interview/results/deep',      element: <DeepConsentGate><AiInterviewResults /></DeepConsentGate> },
        { path: '/jobs/home/interview/results/:resultId', element: <DeepConsentGate><AiInterviewResult /></DeepConsentGate> },
        { path: '/jobs/home/resume',     loader: studentPageLoader('resumes'), element: <DeepConsentGate><AiResume /></DeepConsentGate> },
        { path: '/jobs/home/consulting', loader: studentPageLoader('resumes'), element: <DeepConsentGate><AiConsulting /></DeepConsentGate> },
        { path: '/jobs/resume',          element: <Navigate to="/jobs/home" replace /> },
        // 공지사항: /mypage/notices 에서 취업지원 하위로 옮겼다(기존 경로는 하위 호환용 리다이렉트).
        // ⚠ '/jobs/:id' 보다 위에 둔다 — 정적 세그먼트가 먼저 읽히게 해 공고 상세로 새지 않게 한다.
        { path: '/jobs/notices',         loader: studentPageLoader('notices'), element: <Notices /> },
        // 목록과 같은 게이트를 건다 — 상세 직접 URL 로 순서를 우회할 수 없어야 한다(CLAUDE.md 13조).
        { path: '/jobs/:id',             loader: studentPageLoader('jobs', 'jobWishlist', 'jobCapability', 'applications', 'counselors'), element: <StageGate stage="employment" title="채용공고 상세"><JobDetail /></StageGate> },

        // 마이페이지
        { path: '/mypage',           element: <Navigate to="/mypage/portfolio" replace /> },
        { path: '/mypage/portfolio',  element: <Portfolio /> },
        // 옛 경로 — 이미 발송된 알림·즐겨찾기가 가리킨다.
        { path: '/mypage/programs',   element: <Navigate to="/program/status" replace /> },
        { path: '/mypage/programs/*', element: <LegacyProgramRedirect /> },
        { path: '/mypage/applications', loader: studentPageLoader('jobs', 'applications'), element: <MyApplications /> },
        { path: '/mypage/applications/:id/portfolio', element: <SubmittedPortfolio /> },
        { path: '/mypage/notices',    element: <Navigate to="/jobs/notices" replace /> },
        // 상담 현황: 라우팅을 /counsel/record로 이동 (기존 /mypage/counsel은 하위 호환용 리다이렉트)
        // 신청이 가능하면 그 조회도 가능해야 한다 — 일반 상담을 낸 신입생이 자기
        // 신청 결과를 못 보면 신청 완료 안내가 잠긴 화면을 가리키게 된다.
        { path: '/counsel/record',    loader: studentPageLoader('counselRecords', 'counselors', 'professors'), element: <CounselStatus /> },
        { path: '/mypage/counsel',    element: <Navigate to="/counsel/record" replace /> },
        { path: '/mypage/mission',    element: <Navigate to="/growth/mission-log" replace /> },
      ],
    },
    {
      path: '*',
      element: <Navigate to="/" replace />,
    },
  ],
  { basename: '/v2' },
)

export default function App() {
  return <><RouterProvider router={router} /><Chatbot /></>
}

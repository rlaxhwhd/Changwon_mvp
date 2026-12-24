import ProfessorProfile from './ProfessorProfile'
import SettingsAvailability from './SettingsAvailability'
import { PageTitle } from '../components/PageCrumb'

// 상담 시간은 진로상담사 「가능 시간대」와 같은 화면·API(/counsel-schedules)를 쓴다(2026-12-24 사용자 지시).
export default function ProfessorCounselSettings() {
  return <div className="admin-page professor-counsel-settings">
    <header className="admin-page-head"><PageTitle>상담 설정</PageTitle></header>
    <ProfessorProfile embedded />
    <SettingsAvailability embedded />
  </div>
}

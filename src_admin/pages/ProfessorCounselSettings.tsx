import ProfessorProfile from './ProfessorProfile'
import ProfessorSchedule from './ProfessorSchedule'
import { PageTitle } from '../components/PageCrumb'

export default function ProfessorCounselSettings() {
  return <div className="admin-page professor-counsel-settings">
    <header className="admin-page-head"><PageTitle>상담 설정</PageTitle></header>
    <ProfessorProfile embedded />
    <ProfessorSchedule embedded />
  </div>
}

import { LuWrench } from 'react-icons/lu'
import EmptyState from '../components/EmptyState'
import { PageTitle } from '../components/PageCrumb'

/** 이번 슬라이스에서 미구현인 nav 항목용 플레이스홀더. */
export default function NotReady({ title }: { title: string }) {
  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div>
          <PageTitle>{title}</PageTitle>
        </div>
      </header>
      <section className="admin-card">
        <EmptyState
          icon={LuWrench}
          title="준비 중"
          message="이 화면은 다음 업데이트에서 제공됩니다."
        />
      </section>
    </div>
  )
}

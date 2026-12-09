import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { LuChevronRight, LuConstruction, LuHouse } from 'react-icons/lu'
import { findRoute } from '../nav'

/** 화면 제목 + 경로(홈 > 그룹 > 메뉴). 제목은 메뉴 이름을 그대로 쓴다. */
export function PageHead({ title }: { title?: string }) {
  const { pathname } = useLocation()
  const route = findRoute(pathname)
  const label = title ?? route?.item?.label ?? route?.group.label ?? ''
  return (
    <div className="plus-page-head">
      <h1>{label}</h1>
      <div className="plus-crumb">
        <LuHouse aria-label="홈" />
        {route && route.item && <><LuChevronRight aria-hidden /><span>{route.group.label}</span></>}
        <LuChevronRight aria-hidden /><b>{label}</b>
      </div>
    </div>
  )
}

/** 아직 DB·API 가 없는 메뉴 — 현행 대플센터에 있는 기능을 적어 두고 다음 단계에서 연결한다. */
export function Pending({ title, features }: { title?: string; features: ReactNode[] }) {
  return (
    <>
      <PageHead title={title} />
      <section className="plus-card plus-pending">
        <span className="plus-icon-tile" aria-hidden><LuConstruction /></span>
        <div>
          <h2>준비 중인 메뉴입니다</h2>
          <p>현행 대학일자리플러스센터 기능을 그대로 옮겨 연결할 예정입니다.</p>
          <ul>{features.map((feature, index) => <li key={index}>{feature}</li>)}</ul>
        </div>
      </section>
    </>
  )
}

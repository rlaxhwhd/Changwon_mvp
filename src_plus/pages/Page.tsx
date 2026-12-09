import type { ReactNode } from 'react'

/** 아직 DB·API 가 없는 메뉴 — 현행 대플센터에 있는 기능을 적어 두고 다음 단계에서 연결한다.
    제목·경로는 PlusLayout 이 그린다. */
/** 현행 ReJob020L·030L — 고용24 연계 화면을 iframe 으로 그대로 보여 준다(work24.njob.net). */
export function Embed({ src, title }: { src: string; title: string }) {
  return (
    <div className="content iframe-scroll">
      <iframe src={src} title={title} width="100%" frameBorder={0} scrolling="yes" style={{ overflow: 'auto', minHeight: 500, height: 1200 }} />
    </div>
  )
}

export function Pending({ features }: { features: ReactNode[] }) {
  return (
    <div className="content">
      <div className="cont-no-data">
        <p className="-pending-tit">준비 중인 메뉴입니다</p>
        <ul className="-pending-li">{features.map((feature, index) => <li key={index}>{feature}</li>)}</ul>
      </div>
    </div>
  )
}

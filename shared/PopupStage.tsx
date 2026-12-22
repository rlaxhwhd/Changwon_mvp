import { useRef, type PointerEvent } from 'react'
import './PopupStage.css'

export type Position = { posX: number; posY: number; widthPx: number }
export const center = { posX: 5000, posY: 5000, widthPx: 340 }

export function PopupCard({ item, move, close, visit, dismiss }: {
  item: Partial<Position> & { image: string; title: string }
  move?: (position: Position) => void
  visit?: () => void
  dismiss?: () => void
  close?: () => void
}) {
  const drag = useRef<{ x: number; y: number } | null>(null)
  const { posX, posY, widthPx } = { ...center, ...item }
  const x = posX / 100 + '%', y = posY / 100 + '%'
  function update(e: PointerEvent<HTMLDivElement>) {
    if (!move || !drag.current || !e.currentTarget.hasPointerCapture(e.pointerId)) return
    const card = e.currentTarget
    const area = card.parentElement!.getBoundingClientRect()
    const ratio = (value: number, space: number) =>
      Math.round(10000 * Math.min(1, Math.max(0, value / Math.max(1, space))))
    move({ widthPx,
      posX: ratio(e.clientX - area.left - drag.current.x, area.width - card.offsetWidth),
      posY: ratio(e.clientY - area.top - drag.current.y, area.height - card.offsetHeight),
    })
  }
  return <div className={'dc-popup-card' + (move ? ' editing' : '')}
    style={{ left: x, top: y, width: widthPx, transform: 'translate(' + '-' + x + ', -' + y + ')' }}
    onPointerDown={e => {
      if (!move || e.button !== 0) return
      const rect = e.currentTarget.getBoundingClientRect()
      drag.current = { x: e.clientX - rect.left, y: e.clientY - rect.top }
      e.currentTarget.setPointerCapture(e.pointerId)
    }} onPointerMove={update} onLostPointerCapture={() => { drag.current = null }}>
    {visit ? <button className="dc-popup-link" type="button" onClick={visit}>
      <img draggable={false} src={item.image} alt={item.title} />
    </button> : <img draggable={false} src={item.image} alt={item.title} />}
    <div className="dc-popup-foot">
      <button type="button" disabled={!dismiss} onClick={dismiss}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" /><path d="M6 10.2l2.7 2.6L14 7.6" /></svg>
        오늘 하루 보지 않기
      </button>
      <button type="button" disabled={!close} onClick={close}>닫기</button>
    </div>
  </div>
}

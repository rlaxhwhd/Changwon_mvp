import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Icon } from './Icon'
import { getMainPopups, dismissed, dismissPopupToday } from '../data/popups'
import { PopupCard } from '../../shared/PopupStage'
import './CareerPopup.css'

let shown = false
export default function CareerPopup({ automatic = false }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const navigate = useNavigate()
  const rows = getMainPopups()
  const [hidden, hide] = useState(() => rows.filter(row => dismissed(row.id)).map(row => row.id))
  const [open, toggle] = useState(() => automatic && !shown && !dismissed() && hidden.length < rows.length)
  useEffect(() => {
    if (open && dialog.current) {
      shown = true
      dialog.current.showModal()
    } else dialog.current?.close()
  }, [open])
  if (!rows.length) return null
  const visible = rows.filter(row => !hidden.includes(row.id))
  function closeCard(id: string) {
    if (visible.length === 1) toggle(false)
    else hide([...hidden, id])
  }
  return <>
    <dialog ref={dialog} className="dc-popup-stage" aria-label="학생 공지" onCancel={() => toggle(false)}>
      {open && <div className="dc-popup-area">
        {visible.map(row => <PopupCard key={row.id} item={{ ...row, title: row.alt }}
          visit={() => { toggle(false); navigate(row.href) }}
          dismiss={() => { dismissPopupToday(row.id); closeCard(row.id) }}
          close={() => closeCard(row.id)} />)}
      </div>}
      <div className="dc-popup-tools">
        <button onClick={() => { dismissPopupToday(); toggle(false) }}>오늘 하루 열지 않기</button>
        <button onClick={() => toggle(false)}>모두 닫기</button>
      </div>
    </dialog>
    <div className="floating-control-stack">
      <button className="button popup-float-button" type="button" onClick={() => { hide([]); toggle(true) }}>
        <Icon name="layout" />팝업 보기
      </button>
    </div>
  </>
}

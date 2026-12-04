import { LuX } from 'react-icons/lu'
import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import type { ReactNode } from 'react'

type AdminModalProps = {
  children: ReactNode
  title: string
  onClose: () => void
  size?: 'md' | 'lg' | 'xl'
  className?: string
}

export default function AdminModal({ children, title, onClose, size = 'lg', className = '' }: AdminModalProps) {
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  // body 로 띄운다 — 부모에 container-type·transform 이 있으면 fixed 가 그 상자 기준이 되어 모달 머리가 잘린다
  return createPortal(
    <div className="admin-modal-overlay" role="presentation" onMouseDown={onClose}>
      <section
        className={`admin-modal admin-modal-${size} ${className}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onMouseDown={event => event.stopPropagation()}
      >
        <header className="admin-modal-head">
          <h2>{title}</h2>
          <button type="button" className="admin-modal-close" aria-label="닫기" onClick={onClose}>
            <LuX aria-hidden="true" />
          </button>
        </header>
        <div className="admin-modal-body">{children}</div>
      </section>
    </div>,
    document.body,
  )
}

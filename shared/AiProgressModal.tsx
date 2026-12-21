import { useEffect, useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import './AiProgressModal.css'

export default function AiProgressModal({ open, title, progress, draft = '', description = '작성이 완료되고 저장될 때까지 잠시 기다려 주세요.' }: {
  /** draft — 모델이 작성 중인 글. 있으면 챗봇처럼 이어지는 대로 보여 준다. */
  open: boolean; title: string; progress: string; draft?: string; description?: string
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const draftRef = useRef<HTMLDivElement>(null)
  const id = useId()
  useEffect(() => { draftRef.current?.scrollTo({ top: draftRef.current.scrollHeight }) }, [draft])
  useEffect(() => {
    const element = dialog.current!
    if (open && !element.open) { element.showModal(); element.focus() }
    else if (!open && element.open) element.close()
    const keepFocus = (event: KeyboardEvent) => {
      if (event.key === 'Escape' || event.key === 'Tab') {
        event.preventDefault(); event.stopPropagation(); element.focus()
      }
    }
    if (open) document.addEventListener('keydown', keepFocus, true)
    return () => {
      document.removeEventListener('keydown', keepFocus, true)
      if (element.open) element.close()
    }
  }, [open])

  // 네이티브 모달은 학생 상세 팝업 위에도 표시되고 배경 조작을 차단한다.
  // ESC가 부모 팝업까지 전달되어 진행 중인 패널이 사라지지 않도록 막는다.
  return createPortal(<dialog ref={dialog} className="dc-ai-progress" tabIndex={-1}
    aria-labelledby={`${id}-title`} aria-describedby={`${id}-description`} aria-modal="true"
    onCancel={event => event.preventDefault()}
    onMouseDown={event => { event.preventDefault(); event.stopPropagation(); dialog.current?.focus() }}
    onClick={event => event.stopPropagation()}>
    <h2 id={`${id}-title`}>{title}</h2>
    <div className="dc-ai-progress-status" role="status" aria-live="polite">
      <span className="dc-ai-progress-spinner" aria-hidden="true" /><span>{progress || title}</span>
    </div>
    {draft && <div ref={draftRef} className="dc-ai-progress-draft" aria-busy="true">{draft.replace(/\*\*/g, '')}<span className="dc-ai-progress-caret" aria-hidden="true" /></div>}
    <p id={`${id}-description`}>{description}</p>
  </dialog>, document.body)
}

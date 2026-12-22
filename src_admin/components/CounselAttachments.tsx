import { useEffect, useRef, useState } from 'react'
import { LuPaperclip, LuX } from 'react-icons/lu'
import { downloadApiFile } from '../../shared/api'
import { fetchCounselAttachments, removeCounselAttachment, uploadCounselAttachment } from '../data/counselRecords'
import type { CounselJournalAttachment } from '../data/counselRecords'

const LIMIT = 10
const ACCEPT = '.pdf,.doc,.docx,.hwp,.hwpx,.xls,.xlsx,.ppt,.pptx,.zip,.png,.jpg,.jpeg'

const sizeLabel = (bytes: number) => bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)}MB` : `${Math.max(1, Math.round(bytes / 1024))}KB`

/**
 * 상담일지 첨부파일 — 상담 진행 화면과 상담일지 대장이 같이 쓴다.
 * 올리면 바로 상담 신청에 붙고 삭제도 바로 반영된다(일지 임시저장·제출과 무관). 학생에게는 보이지 않는다.
 */
export default function CounselAttachments({ requestId, disabled = false }: { requestId: string; disabled?: boolean }) {
  const [items, setItems] = useState<CounselJournalAttachment[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let live = true
    setLoading(true)
    fetchCounselAttachments(requestId)
      .then(rows => { if (live) setItems(rows) })
      .catch(e => { if (live) setError(e instanceof Error ? e.message : '첨부파일을 불러오지 못했습니다.') })
      .finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [requestId])

  const upload = async (selected: File[]) => {
    if (!selected.length) return
    if (items.length + selected.length > LIMIT) { setError(`첨부파일은 최대 ${LIMIT}개입니다.`); return }
    setBusy(true); setError('')
    try {
      for (const file of selected) {
        const saved = await uploadCounselAttachment(requestId, file)
        setItems(old => [...old, saved])
      }
    } catch (e) { setError(e instanceof Error ? e.message : '첨부파일을 올리지 못했습니다.') }
    finally { setBusy(false) }
  }

  const remove = async (file: CounselJournalAttachment) => {
    if (!window.confirm(`「${file.name}」 첨부파일을 삭제할까요?`)) return
    setBusy(true); setError('')
    try {
      await removeCounselAttachment(requestId, file.id)
      setItems(old => old.filter(f => f.id !== file.id))
    } catch (e) { setError(e instanceof Error ? e.message : '첨부파일을 삭제하지 못했습니다.') }
    finally { setBusy(false) }
  }

  const download = async (file: CounselJournalAttachment) => {
    try { await downloadApiFile(file.downloadUrl.replace('/api/v1', ''), file.name) }
    catch (e) { setError(e instanceof Error ? e.message : '다운로드하지 못했습니다.') }
  }

  return (
    <div className="admin-field">
      <span>첨부파일</span>
      <div className="admin-journal-attach">
        <LuPaperclip />
        <span>진단 결과지·이력서 등 상담 근거 자료를 첨부합니다. 파일당 최대 10MB · 최대 {LIMIT}개</span>
        <input ref={input} type="file" multiple accept={ACCEPT} hidden
          onChange={event => { const selected = [...(event.target.files ?? [])]; event.target.value = ''; void upload(selected) }} />
        <button type="button" className="admin-btn admin-btn-ghost sm" disabled={disabled || busy || loading || items.length >= LIMIT}
          onClick={() => input.current?.click()}>{busy ? '처리 중…' : '파일 선택'}</button>
      </div>
      {items.length > 0 && (
        <ul className="admin-journal-files">
          {items.map(file => (
            <li key={file.id}>
              <button type="button" className="admin-inline-link" onClick={() => void download(file)}>{file.name}</button>
              <small>{sizeLabel(file.size)}</small>
              <button type="button" className="admin-btn admin-btn-ghost sm" disabled={disabled || busy}
                aria-label={`${file.name} 삭제`} onClick={() => void remove(file)}><LuX /> 삭제</button>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
    </div>
  )
}

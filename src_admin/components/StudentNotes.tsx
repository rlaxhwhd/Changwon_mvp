import { useEffect, useState } from 'react'
import { LuChevronDown, LuChevronUp, LuNotebookPen, LuX } from 'react-icons/lu'
import AdminModal from './AdminModal'
import { useAsyncAction } from '../../shared/useAsyncAction'
import { useStore } from '../../shared/useRoadmapStore'
import {
  createStudentNote, deleteStudentNote, fetchStudentNotes, NOTE_SOURCE_LABEL, STUDENT_NOTES_EVENT, updateStudentNote,
} from '../data/studentNotes'
import type { StudentNote, StudentNoteContext } from '../data/studentNotes'

// ─────────────────────────────────────────────────────────────────────────
// 학생 특이사항 메모 UI — 상세 모달 탭 · 4개 화면의 작성 모달 · 목록 표시가 함께 쓴다.
// ─────────────────────────────────────────────────────────────────────────

const LIMIT = 2000
const when = (iso: string) => new Date(iso).toLocaleString('ko-KR', { dateStyle: 'short', timeStyle: 'short' })

function NoteItem({ note, canEdit }: { note: StudentNote; canEdit: boolean }) {
  const action = useAsyncAction()
  const [draft, setDraft] = useState<string | null>(null)
  const source = note.sourceLabel ? `${NOTE_SOURCE_LABEL[note.sourceCode]} · ${note.sourceLabel}` : NOTE_SOURCE_LABEL[note.sourceCode]
  const save = () => action.run(async () => {
    if (!draft?.trim()) return
    await updateStudentNote(note, draft.trim())
    setDraft(null)
  })
  const remove = () => action.run(async () => {
    if (!window.confirm('이 메모를 삭제할까요?')) return
    await deleteStudentNote(note)
  })
  return (
    <li className="student-note-item">
      {draft === null
        ? <p className="student-note-body">{note.body}</p>
        : <textarea rows={3} maxLength={LIMIT} value={draft} onChange={e => setDraft(e.target.value)} aria-label="메모 수정" />}
      <div className="student-note-meta">
        <span>{source}</span>
        <span>{note.createdByName} · {when(note.createdAt)}</span>
        {note.version > 1 && <span>수정 {note.updatedByName} · {when(note.updatedAt)}</span>}
        {canEdit && (draft === null
          ? <span className="student-note-actions">
              <button type="button" className="admin-btn sm" onClick={() => setDraft(note.body)}>수정</button>
              <button type="button" className="admin-btn admin-btn-danger-ghost sm" disabled={action.saving} onClick={remove}>삭제</button>
            </span>
          : <span className="student-note-actions">
              <button type="button" className="admin-btn sm" onClick={() => setDraft(null)}>취소</button>
              <button type="button" className="admin-btn admin-btn-primary sm" disabled={!draft.trim() || action.saving} onClick={save}>저장</button>
            </span>)}
      </div>
      {action.error && <p role="alert" className="admin-form-hint-warn">{action.error}</p>}
    </li>
  )
}

/**
 * 한 학생의 메모 목록. context 를 주면 그 화면을 출처로 새 메모를 쓰는 칸이 위에 붙는다.
 * 목록의 「메모 N」 팝업은 context 없이 읽기·수정·삭제만 한다.
 */
export function StudentNotePanel({ studentId, context }: { studentId: string; context?: StudentNoteContext }) {
  return <NotePanelBody studentId={studentId} context={context} state={useStudentNotes(studentId)} />
}

type NotesState = { data: { items: StudentNote[]; canEdit: boolean } | null; loadError: string }

/** 한 학생의 메모를 읽는다 — 같은 브라우저에서 쓰거나 고치면 STUDENT_NOTES_EVENT 로 다시 읽는다. */
function useStudentNotes(studentId: string): NotesState {
  const revision = useStore(STUDENT_NOTES_EVENT)
  const [data, setData] = useState<NotesState['data']>(null)
  const [loadError, setLoadError] = useState('')
  useEffect(() => {
    let live = true
    setLoadError('')
    fetchStudentNotes(studentId)
      .then(value => { if (live) setData(value) })
      .catch(e => { if (live) setLoadError(e instanceof Error ? e.message : '메모를 불러오지 못했습니다.') })
    return () => { live = false }
  }, [studentId, revision])
  return { data, loadError }
}

function NotePanelBody({ studentId, context, state: { data, loadError } }: { studentId: string; context?: StudentNoteContext; state: NotesState }) {
  const [body, setBody] = useState('')
  const action = useAsyncAction()
  const submit = () => action.run(async () => {
    if (!context || !body.trim()) return
    await createStudentNote(studentId, body.trim(), context)
    setBody('')
  })
  return (
    <div className="student-note-panel">
      <p className="student-note-hint">벌점과 별개로 남기는 교직원 전용 메모입니다. 학생에게는 보이지 않습니다.</p>
      {context && (
        <div className="student-note-form">
          <textarea rows={3} maxLength={LIMIT} value={body} onChange={e => setBody(e.target.value)}
            placeholder="특이사항이나 블랙리스트 판단 사유를 적어 주세요." aria-label="새 메모" />
          <div className="student-note-form-foot">
            <small>{body.length}/{LIMIT}</small>
            <button type="button" className="admin-btn admin-btn-primary sm" disabled={!body.trim() || action.saving} onClick={submit}>메모 저장</button>
          </div>
          {action.error && <p role="alert" className="admin-form-hint-warn">{action.error}</p>}
        </div>
      )}
      {loadError ? <p role="alert" className="admin-form-hint-warn">{loadError}</p>
        : !data ? <p role="status" className="student-note-empty">메모를 불러오는 중입니다…</p>
        : data.items.length === 0 ? <p className="student-note-empty">남긴 메모가 없습니다.</p>
        : <ul className="student-note-list">{data.items.map(note => <NoteItem key={`${note.id}:${note.version}`} note={note} canEdit={data.canEdit} />)}</ul>}
    </div>
  )
}

/** 4개 작성 위치의 「메모」 버튼 — 그 화면을 출처로 작성 모달을 연다. */
export function StudentNoteButton({ studentId, studentName, context, label = '메모' }: {
  studentId: string; studentName: string; context: StudentNoteContext; label?: string
}) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className="admin-btn sm" onClick={() => setOpen(true)}><LuNotebookPen /> {label}</button>
      {open && (
        <AdminModal title={`${studentName} · 특이사항 메모`} size="md" onClose={() => setOpen(false)}>
          <StudentNotePanel studentId={studentId} context={context} />
        </AdminModal>
      )}
    </>
  )
}

/** 목록 표시 — 메모가 있는 학생에게만 붙는다. 누르면 메모 내용만 팝업으로 띄운다(2026-12-15). */
export function StudentNoteMark({ studentId, studentName, count }: { studentId: string; studentName: string; count?: number }) {
  const [open, setOpen] = useState(false)
  if (!count) return null
  return (
    <>
      <button type="button" className="admin-chip admin-chip-danger student-note-mark" onClick={() => setOpen(true)} title="특이사항 메모 보기">
        메모 {count}
      </button>
      {open && (
        <AdminModal title={`${studentName} · 특이사항 메모`} size="md" onClose={() => setOpen(false)}>
          <StudentNotePanel studentId={studentId} />
        </AdminModal>
      )}
    </>
  )
}

/**
 * 학생 상세 머리의 「메모 보기」 — 이름·진단유형 오른쪽 버튼 아래로 레이어 팝업이 펼쳐진다(본문을 밀지 않는다).
 * 메모가 있는 학생은 처음 열 때 펼쳐져 있고, 누르면 접힌다. 이후 메모를 쓰거나 지워도 사용자가 고른 상태를 유지한다.
 */
export function StudentNoteToggle({ studentId }: { studentId: string }) {
  const state = useStudentNotes(studentId)
  const [open, setOpen] = useState<boolean | null>(null)
  const count = state.data?.items.length ?? 0
  const expanded = open ?? (state.data ? count > 0 : false)
  return (
    <span className="student-note-anchor">
      <button type="button" className={`admin-btn sm student-note-toggle${count ? ' has-notes' : ''}`}
        aria-expanded={expanded} aria-controls="student-note-layer" onClick={() => setOpen(!expanded)}>
        <LuNotebookPen /> {expanded ? '메모 접기' : '메모 보기'}{count > 0 && <b>{count}</b>}
        {expanded ? <LuChevronUp /> : <LuChevronDown />}
      </button>
      {expanded && (
        <section id="student-note-layer" className="student-note-layer" aria-label="특이사항 메모">
          <header className="student-note-layer-head">
            <strong>특이사항 메모</strong>
            <button type="button" className="student-note-layer-close" aria-label="메모 닫기" onClick={() => setOpen(false)}><LuX /></button>
          </header>
          <NotePanelBody studentId={studentId} state={state} />
        </section>
      )}
    </span>
  )
}

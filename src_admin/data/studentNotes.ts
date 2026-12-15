import { useEffect, useState } from 'react'
import { api } from '../../shared/api'
import { useStore } from '../../shared/useRoadmapStore'

// ─────────────────────────────────────────────────────────────────────────
// 학생 특이사항 메모(206) — 벌점과 별개인 교직원 전용 메모. 정본은 dc.student_note.
// 열람·작성은 그 학생을 볼 수 있는 교직원, 수정·삭제는 상담사(서버가 판정 · canEdit 으로 내려 준다).
// ─────────────────────────────────────────────────────────────────────────

export const STUDENT_NOTES_EVENT = 'dc:student-notes-updated'

export type StudentNoteSource = 'COUNSEL_SESSION' | 'COUNSEL_JOURNAL' | 'PROGRAM_APPLICANT' | 'PROGRAM_SELECTED'

export const NOTE_SOURCE_LABEL: Record<StudentNoteSource, string> = {
  COUNSEL_SESSION: '상담 진행',
  COUNSEL_JOURNAL: '상담일지',
  PROGRAM_APPLICANT: '비교과 신청자 관리',
  PROGRAM_SELECTED: '비교과 선발자 관리',
}

/** 메모를 쓴 화면 — 출처 표시용(상담 신청 id·프로그램 id 와 작성 시점 이름). */
export interface StudentNoteContext {
  sourceCode: StudentNoteSource
  sourceRef?: string
  sourceLabel?: string
}

export interface StudentNote {
  id: number
  studentId: string
  body: string
  sourceCode: StudentNoteSource
  sourceRef: string | null
  sourceLabel: string | null
  version: number
  createdAt: string
  createdByName: string
  updatedAt: string
  updatedByName: string
}

const changed = () => window.dispatchEvent(new Event(STUDENT_NOTES_EVENT))

export function fetchStudentNotes(studentId: string) {
  return api<{ items: StudentNote[]; canEdit: boolean }>(`/student-notes?studentId=${encodeURIComponent(studentId)}`)
}

export async function createStudentNote(studentId: string, body: string, context: StudentNoteContext): Promise<void> {
  await api('/student-notes', { method: 'POST', body: JSON.stringify({ studentId, body, ...context }) })
  changed()
}

export async function updateStudentNote(note: StudentNote, body: string): Promise<void> {
  await api(`/student-notes/${note.id}`, { method: 'PATCH', body: JSON.stringify({ body, expectedVersion: note.version }) })
  changed()
}

export async function deleteStudentNote(note: StudentNote): Promise<void> {
  await api(`/student-notes/${note.id}?expectedVersion=${note.version}`, { method: 'DELETE' })
  changed()
}

/**
 * 목록 화면의 메모 표시 — 화면의 학생 묶음을 한 번에 물어 메모가 있는 학생만 {studentId: 건수} 로 받는다.
 * 메모를 쓰거나 지우면 이벤트로 다시 읽는다. 실패하면 표시만 빠진다(목록 자체는 막지 않는다).
 */
export function useStudentNoteCounts(studentIds: string[]): Record<string, number> {
  const revision = useStore(STUDENT_NOTES_EVENT)
  const key = [...new Set(studentIds)].sort().join('\n')
  const [counts, setCounts] = useState<Record<string, number>>({})
  useEffect(() => {
    if (!key) { setCounts({}); return }
    let live = true
    api<{ counts: Record<string, number> }>('/student-notes/summary', { method: 'POST', body: JSON.stringify({ studentIds: key.split('\n') }) })
      .then(result => { if (live) setCounts(result.counts) })
      .catch(() => { if (live) setCounts({}) })
    return () => { live = false }
  }, [key, revision])
  return counts
}

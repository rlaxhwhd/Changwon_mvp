// ─────────────────────────────────────────────────────────────────────────
// 상담 기록지 로더 (localStorage 공유 스토어)
// Counsel_README §7: 상담 완료·코멘트는 'dc_counsel_records' 키로 저장되어
// 학생 화면 '상담 현황'(/counsel/record)과 공유된다.
// localStorage가 비어있으면 데모용 seed JSON으로 폴백한다.
// 화면은 이 로더만 통해 읽고 쓴다(컴포넌트 하드코딩 금지).
// ─────────────────────────────────────────────────────────────────────────
import type { CounselRecord, RecordStatus } from './schema/counselRecord'
import type { CounselMethod, CounselRequestType } from './schema/counselRequest'
import { api, queryString } from '../../shared/api'
import { counselRecords, storeCounselRecord } from '../../shared/counselStore'
import type { CounselTemplate } from './schema/counselTemplate'
import type { PsychJournal } from './schema/psychJournal'

export function getCounselRecords(): CounselRecord[] {
  return [...counselRecords()]
}

/** 상담 유형(진로취업/심리)으로 필터 — 상담사 역할별 완료 내역에 사용 */
export function getRecordsByType(type: CounselRequestType): CounselRecord[] {
  return getCounselRecords().filter(r => r.type === type)
}

/** 특정 학생의 상담 기록 (상담 진행 화면의 이전 이력 표시에 사용) */
export function getRecordsByStudent(studentId: string): CounselRecord[] {
  return getCounselRecords()
    .filter(r => r.studentId === studentId)
    .sort((a, b) => b.date.localeCompare(a.date))
}

/** 심리상담 일지 회기 기본값 — 이 신청을 뺀 같은 학생의 심리상담 기록 수 + 1. 상담사가 고칠 수 있다. */
export function nextPsychSession(studentId: string, requestId: string): number {
  return getCounselRecords().filter(r => r.studentId === studentId && r.type === '심리' && r.requestId !== requestId).length + 1
}

/** 특정 상담 신청(requestId)에 연결된 기록 1건 */
export function getRecordByRequest(requestId: string): CounselRecord | undefined {
  return getCounselRecords().find(r => r.requestId === requestId)
}

export async function upsertRecord(record: CounselRecord): Promise<CounselRecord> {
  const saved = await api<CounselRecord & { version: number }>(
    `/counsel-requests/${encodeURIComponent(record.requestId)}/record`,
    { method: 'PUT', body: JSON.stringify({
      expectedVersion: record.version ?? 0, summary: record.summary, comment: record.comment,
      followUp: record.followUp ?? '', status: record.status,
      template: record.template, psychJournal: record.psychJournal,
    }) },
  )
  storeCounselRecord(saved)
  return saved
}

/** 기록에 통째로 복사되는 스냅샷 — 상담 신청·담당자에서 온다(작성 화면이 만들지 않는다). */
export interface RecordSource {
  requestId: string
  studentId: string
  studentName: string
  studentMajor: string
  type: CounselRequestType
  method: CounselMethod
  topic: string
  /** 상담 진행 일자 YYYY-MM-DD */
  date: string
  counselorId: string
  counselorName: string
}

/**
 * 기록 1건을 조립한다 — 신규는 새 id, 기존 기록이 있으면 id·createdAt 을 잇는다.
 * 상담 진행 화면(CounselSession)과 상담일지 대장(CounselJournals) 둘이 같은
 * `dc_counsel_records` 에 쓰므로 조립도 한 곳이다 — 화면마다 다른 모양을 만들면
 * 같은 상담이 두 벌로 갈린다. (CLAUDE.md 규칙 10·12)
 */
export function buildRecord(
  source: RecordSource,
  fields: { summary: string; comment: string; followUp: string; template?: CounselTemplate | null; psychJournal?: PsychJournal | null },
  status: RecordStatus,
  existing?: CounselRecord,
): CounselRecord {
  const now = new Date().toISOString()
  return {
    ...source,
    version: existing?.version,
    template: fields.template ?? existing?.template,
    psychJournal: fields.psychJournal ?? existing?.psychJournal,
    id: existing?.id ?? `rec_${source.requestId}_${Date.now().toString(36)}`,
    summary: fields.summary.trim(),
    comment: fields.comment.trim(),
    followUp: fields.followUp.trim() || undefined,
    status,
    createdAt: existing?.createdAt ?? now,
    updatedAt: now,
  }
}

export type { CounselRecord }

// ── 상담일지 첨부파일 ──────────────────────────────────────────────────────
// 올리는 즉시 상담 신청에 붙고, 지우면 서버가 논리삭제한다 — 일지 저장과 따로 움직인다.
// 학생 화면에는 경로가 없다(교직원 전용 API).
export interface CounselJournalAttachment { id: string; name: string; size: number; downloadUrl: string }

export async function fetchCounselAttachments(requestId: string): Promise<CounselJournalAttachment[]> {
  return (await api<{ items: CounselJournalAttachment[] }>(`/counsel-requests/${encodeURIComponent(requestId)}/attachments`)).items
}

export function uploadCounselAttachment(requestId: string, file: File): Promise<CounselJournalAttachment> {
  return api<CounselJournalAttachment>(`/counsel-files?${queryString({ requestId, name: file.name })}`,
    { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file })
}

export async function removeCounselAttachment(requestId: string, fileId: string): Promise<void> {
  await api(`/counsel-requests/${encodeURIComponent(requestId)}/attachments/${encodeURIComponent(fileId)}`, { method: 'DELETE' })
}

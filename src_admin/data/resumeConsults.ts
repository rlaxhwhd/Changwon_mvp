// ─────────────────────────────────────────────────────────────────────────
// 자소서 컨설턴트 컨설팅(0031) — 진로취업상담사가 자기에게 온 신청만 본다. 정본은 서버.
// 본문은 신청 시점 사본이다. 컨설팅 의견은 우리 DB에 저장하지 않는다(DeepResume).
// ─────────────────────────────────────────────────────────────────────────
import { api, queryString } from '../../shared/api'

// REJECTED = DeepResume 이 신청 후 7일 안에 컨설팅되지 않은 신청을 자동 반려한 것(195).
export type ResumeConsultStatus = 'REQUESTED' | 'DONE' | 'CANCELLED' | 'REJECTED'

export const RESUME_CONSULT_STATUS_LABEL: Record<ResumeConsultStatus, string> = {
  REQUESTED: '신청됨',
  DONE: '컨설팅 완료',
  CANCELLED: '학생 취소',
  REJECTED: '반려',
}

export interface ResumeConsultRow {
  id: string
  status: ResumeConsultStatus
  requestedAt: string
  closedAt: string | null
  student: { name: string; studentNo: string; major: string; grade: number | null }
  resume: { title: string; company: string; position: string }
  message: string
}

export interface ResumeConsultPage { items: ResumeConsultRow[]; totalCount: number; page: number }

export interface ResumeConsultDetail extends Omit<ResumeConsultRow, 'resume'> {
  resume: ResumeConsultRow['resume'] & { jobType: string; categoryLabel: string }
  version: number
  resumeVersion: number
  /** 신청 뒤 학생이 자소서를 고쳤는지·지웠는지 — 보이는 본문은 신청 시점 사본이다. */
  currentResume: { changed: boolean; deleted: boolean }
  /** 학생이 취소한 신청은 본문을 다시 보여 주지 않는다(null). */
  content: string | null
  events: { action: 'REQUEST' | 'COMPLETE' | 'CANCEL' | 'REJECT'; at: string }[]
}

export const loadResumeConsults = (status: ResumeConsultStatus | '', page: number, signal?: AbortSignal) =>
  api<ResumeConsultPage>(`/resume-consults?${queryString({ status: status || undefined, page })}`, { signal })

export const loadResumeConsult = (id: string, signal?: AbortSignal) =>
  api<ResumeConsultDetail>(`/resume-consults/${encodeURIComponent(id)}`, { signal })

/** DeepResume 컨설턴트 작업 화면 iframe 주소 — 60초·1회용이라 열 때마다 새로 받는다. */
export const openResumeConsultSession = (id: string) =>
  api<{ iframeUrl: string }>(`/resume-consults/${encodeURIComponent(id)}/deep-session`, { method: 'POST' })

/** Deep 상태를 읽어 「컨설팅 완료」면 서버가 신청을 닫는다(수동 완료 버튼 없음 — amendment 192). */
export const syncResumeConsult = (id: string) =>
  api<ResumeConsultDetail>(`/resume-consults/${encodeURIComponent(id)}/sync`, { method: 'POST' })

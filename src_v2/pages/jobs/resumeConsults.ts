// ─────────────────────────────────────────────────────────────────────────
// 자소서 컨설턴트 컨설팅 신청(0031) — 정본은 서버(dc.resume_consult_request)다.
// 학생은 자기 자소서로 진로취업상담사 1명에게 신청하고, 상담사는 알림으로 받는다.
// 서버가 DeepResume 에도 컨설팅 신청을 만든다. 의견은 상담사가 Deep 에서 쓰고 Deep 에만 있다.
// Deep 에 취소 API 가 없어 신청 취소는 없다(0031 amendment 192).
// ─────────────────────────────────────────────────────────────────────────
import { api } from '../../../shared/api'

// REJECTED = DeepResume 이 신청 후 7일 안에 컨설팅되지 않은 신청을 자동 반려한 것(195). 반려 뒤에는 다시 신청할 수 있다.
export type ResumeConsultStatus = 'REQUESTED' | 'DONE' | 'CANCELLED' | 'REJECTED'

export const RESUME_CONSULT_STATUS_LABEL: Record<ResumeConsultStatus, string> = {
  REQUESTED: '신청됨',
  DONE: '컨설팅 완료',
  CANCELLED: '취소됨',
  REJECTED: '반려',
}

export interface ResumeConsult {
  id: string
  resumeId: string
  counselor: { id: string; name: string }
  status: ResumeConsultStatus
  requestedAt: string
  closedAt: string | null
  version: number
  resume: { title: string }
}

export const loadMyResumeConsults = () => api<ResumeConsult[]>('/resume-consults/mine')

export const requestResumeConsult = (resumeId: string, counselorId: string, message: string) =>
  api<ResumeConsult>('/resume-consults', { method: 'POST', body: JSON.stringify({ resumeId, counselorId, message }) })

/** 완료된 컨설팅의 DeepResume 결과 화면(읽기 전용·PDF) iframe 주소 — 60초·1회용. 결과는 Deep 에만 있다. */
export const openResumeConsultResult = (id: string) =>
  api<{ iframeUrl: string }>(`/resume-consults/${encodeURIComponent(id)}/result-session`, { method: 'POST' })

/** 자소서별 진행 중(REQUESTED) 신청 — 카드 버튼 문구와 신청 화면이 같은 판정을 쓴다. */
export function openConsultByResume(rows: ResumeConsult[]): Map<string, ResumeConsult> {
  return new Map(rows.filter(row => row.status === 'REQUESTED').map(row => [row.resumeId, row]))
}

/** 컨설턴트 컨설팅을 받은(DONE) 자소서 id — 카드 버튼을 「컨설턴트 컨설팅 보기」로 바꾼다. */
export function doneConsultResumeIds(rows: ResumeConsult[]): Set<string> {
  return new Set(rows.filter(row => row.status === 'DONE').map(row => row.resumeId))
}

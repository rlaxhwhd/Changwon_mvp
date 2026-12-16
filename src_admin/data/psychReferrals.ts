import { api } from '../../shared/api'

export type ReferralStatus = 'PENDING' | 'IN_PROGRESS' | 'DONE' | 'CANCELLED'
export const REFERRAL_STATUS: Record<ReferralStatus, string> = {
  PENDING: '접수 대기', IN_PROGRESS: '처리 중', DONE: '처리 완료', CANCELLED: '취소',
}
export interface Referral {
  id: string; studentId: string; studentName: string; studentNo: string; major: string
  senderName: string; recipientName: string; reason: string; status: ReferralStatus; version: number
  createdAt: string; acceptedAt: string | null; completedAt: string | null; cancelledAt: string | null
  /** 상담의뢰서(0039)가 있는 연계 — 의뢰서 이전의 옛 연계는 false */
  hasForm: boolean
}

// 학생상담센터 상담의뢰서(0039) — 학생이 서명·동의해야 연계 요청이 만들어진다. 작성 후 고칠 수 없다.
export type ManagerKind = 'ADVISOR' | 'HEAD' | 'ASSISTANT' | 'STAFF' | 'OTHER'
export const MANAGER_KINDS: { value: ManagerKind; label: string }[] = [
  { value: 'ADVISOR', label: '지도교수' }, { value: 'HEAD', label: '학과장' }, { value: 'ASSISTANT', label: '조교' },
  { value: 'STAFF', label: '직원' }, { value: 'OTHER', label: '기타' },
]
/** 의뢰서에 찍히는 작성 시점 학생 정보 — 서버가 학사 사본에서 채운다 */
export interface ReferralStudentSnapshot {
  name: string; studentNo: string; sex: '남' | '여' | null; college: string | null; dept: string | null; grade: number | null
}
export interface ReferralFormInput {
  emergencyPhone: string; background: string; notes: string
  manager: { kind: ManagerKind; name: string; phone: string } | null
  studentSignature: string; consent: true
}
export interface ReferralFormRecord extends Omit<ReferralFormInput, 'consent'> {
  student: ReferralStudentSnapshot; senderName: string
}
export const loadReferralPrefill = (studentId: string) =>
  api<ReferralStudentSnapshot>(`/psych-referrals/form-prefill?studentId=${encodeURIComponent(studentId)}`)
export const loadReferralForm = (id: string) =>
  api<{ form: ReferralFormRecord; consentedAt: string }>(`/psych-referrals/${id}/form`)

export interface ReferralOptions {
  role: 'career' | 'psych'; reasons: { code: string; label: string }[]; counselors: { id: string; name: string }[]
}
export interface ReferralList { items: Referral[]; totalCount: number; counts: Partial<Record<ReferralStatus, number>> }
export interface ReferralStudent { id: string; name: string; studentNo: string; major: string }
export const loadReferralOptions = (signal: AbortSignal) => api<ReferralOptions>('/psych-referrals/options', { signal })
export const loadReferrals = (page: number, status: string, signal: AbortSignal) =>
  api<ReferralList>(`/psych-referrals?page=${page}${status ? `&status=${status}` : ''}`, { signal })
export const sendReferral = (body: { studentId: string; counselorId: string; reasonCode: string; form: ReferralFormInput }) =>
  api<Referral>('/psych-referrals', { method: 'POST', body: JSON.stringify(body) })
export const updateReferral = (row: Referral, action: 'ACCEPT' | 'COMPLETE' | 'CANCEL') =>
  api<Referral>(`/psych-referrals/${row.id}/transition`, { method: 'POST', body: JSON.stringify({ action, version: row.version }) })

// C-5 진단 자동 연계(160) — 심리상담사 전원 공유. 사유·받는 사람이 없고 취소가 없다.
export type ScreeningStatus = 'PENDING' | 'IN_PROGRESS' | 'DONE'
export interface ScreeningReferral {
  id: string; studentId: string; studentName: string; studentNo: string; major: string
  phq9: number; gad7: number; average: number | string; status: ScreeningStatus; version: number
  createdAt: string; acceptedAt: string | null; completedAt: string | null
  acceptedByName: string | null; completedByName: string | null
}
export interface ScreeningList { items: ScreeningReferral[]; totalCount: number; counts: Partial<Record<ScreeningStatus, number>> }
export const loadScreeningReferrals = (page: number, signal: AbortSignal) =>
  api<ScreeningList>(`/psych-referrals/screening?page=${page}`, { signal })
export const updateScreeningReferral = (row: ScreeningReferral, action: 'ACCEPT' | 'COMPLETE') =>
  api<ScreeningReferral>(`/psych-referrals/screening/${row.id}/transition`, { method: 'POST', body: JSON.stringify({ action, version: row.version }) })

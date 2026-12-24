// 월별 상담 만족도 조사 — 정본은 서버(dc.counsel_survey*). 상태·대상 여부·집계·공개 여부는 서버가 판정한다.
// 익명 조사다: 서버는 누가 냈는지와 무엇을 답했는지를 따로 저장하고, 제출한 답은 다시 내려주지 않는다.
import { api } from './api'
import type { SatisfactionStats, SurveyArea } from './surveyStore'

export type CounselSurveyStatus = 'SCHEDULED' | 'OPEN' | 'CLOSED'
export const COUNSEL_SURVEY_STATUS_LABEL: Record<CounselSurveyStatus, string> = { SCHEDULED: '예정', OPEN: '진행중', CLOSED: '마감완료' }

interface CounselSurveyBase {
  id: number
  /** YYYY-MM */
  month: string
  title: string
  opensOn: string
  closesOn: string
  status: CounselSurveyStatus
}
export interface MyCounselSurvey extends CounselSurveyBase {
  /** 그 달에 진로취업상담을 완료했는가 */
  eligible: boolean
  submittedOn: string | null
}
export interface MyCounselSurveyForm extends MyCounselSurvey { areas: SurveyArea[] }
export interface ManagedCounselSurvey extends CounselSurveyBase { version: number; targets: number; responses: number }
export interface CounselSurveyStats extends ManagedCounselSurvey, Pick<SatisfactionStats, 'total' | 'areas' | 'comments'> {
  /** 마감했고 응답이 minResponses 명 이상 — 아니면 점수·의견 없이 참여 수만 온다 */
  published: boolean
  minResponses: number
  /** 100점 환산(KPI 「상담 만족도」와 같은 식) */
  score: number | null
}

export const dotDate = (iso: string) => iso.replaceAll('-', '.')

export const loadMyCounselSurveys = () => api<{ items: MyCounselSurvey[] }>('/my/counsel-surveys').then(r => r.items)
export const loadMyCounselSurvey = (id: string) => api<MyCounselSurveyForm>(`/my/counsel-surveys/${encodeURIComponent(id)}`)
export const submitCounselSurvey = (id: number, answers: Record<string, number | string>) =>
  api(`/my/counsel-surveys/${id}`, { method: 'POST', body: JSON.stringify({ answers }) })
    .then(() => { window.dispatchEvent(new Event('dc:survey-submitted')) })

export const loadCounselSurveys = () => api<{ items: ManagedCounselSurvey[] }>('/counsel-surveys').then(r => r.items)
export const loadCounselSurveyStats = (id: number) => api<CounselSurveyStats>(`/counsel-surveys/${id}/stats`)
export const createCounselSurvey = (body: { month: string; opensOn: string; closesOn: string }) =>
  api<ManagedCounselSurvey>('/counsel-surveys', { method: 'POST', body: JSON.stringify(body) })
export const updateCounselSurvey = (id: number, body: { opensOn: string; closesOn: string; expectedVersion: number }) =>
  api<ManagedCounselSurvey>(`/counsel-surveys/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
export const deleteCounselSurvey = (row: ManagedCounselSurvey) =>
  api(`/counsel-surveys/${row.id}?expectedVersion=${row.version}`, { method: 'DELETE' })

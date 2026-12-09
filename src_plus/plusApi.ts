import { api, queryString } from '../shared/api'

/* /plus 게시판·프로그램·관리자 API 클라이언트 — 계약 정본은 .ai/handoff-db/0038-plus-boards-programs-admin/work-order.md.
   날짜는 서버가 'YYYY-MM-DD'(date) 또는 ISO8601 로 준다. 표시는 fmtDate/fmtShort 로만 한다. */

export type BoardCode = 'NOTICE' | 'PROMO' | 'JOBS' | 'REVIEW'
export type ReviewState = 'REQUESTED' | 'APPROVED' | 'REJECTED'
export const REVIEW_STATE_LABEL: Record<ReviewState, string> = { REQUESTED: '신청', APPROVED: '승인', REJECTED: '미승인' }

export interface Paged<T> { total: number; page: number; size: number; rows: T[] }
export interface PostRow { id: number; no: number; title: string; writer: string; createdAt: string; hits: number; reviewState?: ReviewState }
export interface FileDto { id: string; name: string; size: number; contentType: string; downloadUrl: string }
export interface PostDetail {
  id: number; board: BoardCode; title: string; bodyHtml: string; writer: string; createdAt: string; hits: number
  programName: string | null; reviewState: ReviewState | null; externalUrl: string | null; version: number; canEdit: boolean
  attachments: FileDto[]; prev: { id: number; title: string } | null; next: { id: number; title: string } | null
}
export interface PostInput { title: string; bodyHtml: string; programName?: string | null; externalUrl?: string | null; attachmentIds: string[]; version?: number }

export const boards = {
  list: (code: BoardCode, params: { type?: string; word?: string; page?: number }) =>
    api<Paged<PostRow>>(`/plus/boards/${code}?${queryString(params)}`),
  mine: (page: number) => api<Paged<PostRow>>(`/plus/boards/REVIEW/mine?${queryString({ page })}`),
  detail: (code: BoardCode, id: number | string) => api<PostDetail>(`/plus/boards/${code}/${id}`),
  hit: (code: BoardCode, id: number | string) => api<{ hits: number }>(`/plus/boards/${code}/${id}/hit`, { method: 'POST' }),
  create: (code: BoardCode, body: PostInput) => api<PostDetail>(`/plus/boards/${code}`, { method: 'POST', body: JSON.stringify(body) }),
  update: (code: BoardCode, id: number | string, body: PostInput) => api<PostDetail>(`/plus/boards/${code}/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  remove: (code: BoardCode, id: number | string) => api<void>(`/plus/boards/${code}/${id}`, { method: 'DELETE' }),
}

export interface AdminReviewRow { id: number; no: number; title: string; reviewState: ReviewState; writer: string; createdAt: string; hits: number }
export const adminReviews = {
  list: (params: { state?: string; type?: string; word?: string; page?: number }) => api<Paged<AdminReviewRow>>(`/plus/admin/reviews?${queryString(params)}`),
  setState: (ids: number[], state: 'APPROVED' | 'REJECTED') => api<{ updated: number }>('/plus/admin/reviews/state', { method: 'POST', body: JSON.stringify({ ids, state }) }),
  remove: (ids: number[]) => api<{ deleted: number }>('/plus/admin/reviews/delete', { method: 'POST', body: JSON.stringify({ ids }) }),
}

/** 업로드 — 본문은 원시 바이트, 파일명은 query(name). 기존 업로드 엔드포인트와 같은 방식이다. */
export const files = {
  upload: (file: File, kind: 'POST' | 'PROGRAM' | 'BANNER' | 'POPUP', purpose: 'ATTACHMENT' | 'IMAGE') =>
    api<FileDto>(`/plus/files?${queryString({ kind, purpose, name: file.name })}`,
      { method: 'POST', headers: { 'Content-Type': file.type || 'application/octet-stream' }, body: file }),
}

export type ProgramStatus = 'UPCOMING' | 'OPEN' | 'CLOSED'
export interface ProgramCard {
  id: number; title: string; thumbUrl: string | null; status: ProgramStatus
  applyStart: string; applyEnd: string; runStart: string; runEnd: string; capacity: number; applied: number
}
export interface ProgramRound {
  id: number; roundNo: number; applyStart: string; applyEnd: string; runStart: string; runEnd: string
  capacity: number; applied: number; canApply: boolean; myStatus: null | 'APPLIED' | 'COMPLETED'
}
export interface ProgramDetail {
  id: number; title: string; categoryCode: string; categoryName: string; eduMethodCode: string; eduMethodName: string
  place: string | null; bodyHtml: string; thumbUrl: string | null; status: ProgramStatus; rounds: ProgramRound[]
}
export interface MyApply { applyId: number; programId: number; title: string; roundNo: number; status: string; appliedAt: string; runStart: string; runEnd: string }

export const programs = {
  list: (sort: string, page: number) => api<Paged<ProgramCard>>(`/plus/programs?${queryString({ sort, page })}`),
  detail: (id: number | string) => api<ProgramDetail>(`/plus/programs/${id}`),
  apply: (roundId: number) => api<{ roundId: number; status: string }>(`/plus/programs/rounds/${roundId}/apply`, { method: 'POST' }),
  cancel: (roundId: number) => api<void>(`/plus/programs/rounds/${roundId}/apply`, { method: 'DELETE' }),
  mine: () => api<{ rows: MyApply[] }>('/plus/programs/mine'),
}

export interface AdminProgramRow {
  id: number; no: number; eduMethodCode: string; eduMethodName: string; title: string; roundCount: number
  capacity: number; applied: number; completed: number; operating: boolean; createdAt: string
}
export interface AdminRound { id?: number; roundNo: number; applyStart: string; applyEnd: string; runStart: string; runEnd: string; capacity: number; applied?: number }
export interface AdminProgram {
  id: number; title: string; categoryCode: string; eduMethodCode: string; operating: boolean; place: string | null
  bodyHtml: string; thumbFileId: string | null; thumbUrl: string | null; version: number; rounds: AdminRound[]
}
export interface ProgramInput {
  title: string; categoryCode: string; eduMethodCode: string; operating: boolean; place: string | null
  bodyHtml: string; thumbFileId: string | null; rounds: AdminRound[]; version?: number
}
export interface Applicant { applyId: number; roundNo: number; name: string; phone: string; affiliation: string | null; status: 'APPLIED' | 'COMPLETED' | 'CANCELED'; appliedAt: string }

export const adminPrograms = {
  list: (params: { method?: string; operating?: string; title?: string; content?: string; page?: number }) =>
    api<Paged<AdminProgramRow>>(`/plus/admin/programs?${queryString(params)}`),
  detail: (id: number | string) => api<AdminProgram>(`/plus/admin/programs/${id}`),
  create: (body: ProgramInput) => api<AdminProgram>('/plus/admin/programs', { method: 'POST', body: JSON.stringify(body) }),
  update: (id: number | string, body: ProgramInput) => api<AdminProgram>(`/plus/admin/programs/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  remove: (id: number) => api<void>(`/plus/admin/programs/${id}`, { method: 'DELETE' }),
  applicants: (id: number | string) => api<{ rows: Applicant[] }>(`/plus/admin/programs/${id}/applicants`),
  complete: (id: number | string, applyId: number, value: boolean) =>
    api<{ status: string }>(`/plus/admin/programs/${id}/applicants/${applyId}/complete`, { method: 'POST', body: JSON.stringify({ value }) }),
}

export interface AdminBanner { id?: number; sortOrder: number; title: string; linkUrl: string; imageFileId: string | null; imageUrl?: string | null }
export const adminBanners = {
  list: () => api<{ items: AdminBanner[] }>('/plus/admin/banners'),
  save: (items: AdminBanner[]) => api<{ items: AdminBanner[] }>('/plus/admin/banners', { method: 'PUT', body: JSON.stringify({ items }) }),
}

export interface PopupRow { id: number; no: number; title: string; posX: number; posY: number; width: number; height: number; enabled: boolean; showStart: string; showEnd: string; createdAt: string; active: boolean }
export interface PopupInput {
  title: string; bodyHtml: string; imageFileId: string | null; linkUrl: string | null
  posX: number; posY: number; width: number; height: number; showStart: string; showEnd: string; enabled: boolean
}
export type PopupDetail = PopupInput & { id: number; imageUrl: string | null }
export const adminPopups = {
  list: (page: number) => api<Paged<PopupRow>>(`/plus/admin/popups?${queryString({ page })}`),
  detail: (id: number | string) => api<PopupDetail>(`/plus/admin/popups/${id}`),
  create: (body: PopupInput) => api<PopupDetail>('/plus/admin/popups', { method: 'POST', body: JSON.stringify(body) }),
  update: (id: number | string, body: PopupInput) => api<PopupDetail>(`/plus/admin/popups/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  remove: (id: number) => api<void>(`/plus/admin/popups/${id}`, { method: 'DELETE' }),
}

export interface MemberRow {
  id: string; no: number; loginId: string; name: string; sexCode: 'M' | 'F' | null; birthDate: string | null
  phone: string | null; affiliation: string | null; createdAt: string; isOperator: boolean; status: string
}
export const adminMembers = {
  list: (params: { type?: string; word?: string; sex?: string; page?: number }) => api<Paged<MemberRow>>(`/plus/admin/members?${queryString(params)}`),
  setOperator: (id: string, value: boolean) => api<MemberRow>(`/plus/admin/members/${id}/operator`, { method: 'PUT', body: JSON.stringify({ value }) }),
}

export interface HomeData {
  banners: { id: number; title: string; linkUrl: string; imageUrl: string }[]
  popups: { id: number; title: string; bodyHtml: string; imageUrl: string | null; linkUrl: string | null; posX: number; posY: number; width: number; height: number }[]
}
export const home = { get: () => api<HomeData>('/plus/home') }

/** 'YYYY-MM-DD' 또는 ISO → 'YYYY.MM.DD' (현행 게시판 표기). 서버 값을 그대로 자른다 — 시간대 변환으로 날짜가 밀리지 않게. */
export const fmtDate = (value: string | null | undefined) => {
  if (!value) return ''
  // 시각이 붙은 값(timestamptz)은 한국 날짜로 바꿔 표시한다 — UTC 날짜 그대로 자르면 오전 9시 이전 글이 하루 전으로 보인다.
  const day = value.length > 10 ? new Date(value).toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' }) : value
  return day.slice(0, 10).replace(/-/g, '.')
}
/** 'YYYY-MM-DD' → 'YY. MM. DD' (프로그램 카드 표기). */
export const fmtShort = (value: string) => (value ? `${value.slice(2, 4)}. ${value.slice(5, 7)}. ${value.slice(8, 10)}` : '')

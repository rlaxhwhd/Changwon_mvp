// ─────────────────────────────────────────────────────────────────────────
// 성장활동 스토어 — roadmapStore 와 같은 규약이다.
//
// 성장 홈·성장일지·포트폴리오·상담사 학생상세가 **같은 행**을 읽는다. 지금까지는 각자
// 다른 저장소(학생별 localStorage · 학생별 JSON · 전 학생 공통 상수 · 화면 useState)를
// 봐서 학생이 고친 내용이 상담사에게 보이지 않았다.
//
// 이 스토어가 담지 않는 것 — 서버에 정책이 없기 때문이다(04-decisions Q3):
// 오늘 미션·퀘스트·XP·레벨·랭킹. 화면 상수를 서버 값으로 승격하지 않는다.
// ─────────────────────────────────────────────────────────────────────────
import { api, queryString } from './api'
import { beginStudentFetch, invalidateStudent, isStudentFresh, revalidateStudent, touchStudentCache } from './studentCache'

export const GROWTH_EVENT = 'dc_growth_changed'

export type GrowthKind = 'RECORD' | 'JOURNAL' | 'PROJECT' | 'SKILL' | 'CERTIFICATE' | 'LANGUAGE' | 'AWARD'

export const GROWTH_KINDS: GrowthKind[] = ['RECORD', 'JOURNAL', 'PROJECT', 'SKILL', 'CERTIFICATE',
                                           'LANGUAGE', 'AWARD']

export interface GrowthFile { id: string; name: string; size: number; contentType: string; downloadUrl: string }

export interface GrowthEntry {
  id: string
  kind: GrowthKind
  categoryCode: string | null
  title: string
  occurredOn: string | null
  dateText: string | null
  datePrecision: 'DAY' | 'MONTH' | 'YEAR' | 'RANGE' | 'UNKNOWN'
  tags: string[]
  content: Record<string, unknown>
  bookmarked: boolean
  resumeUsed: boolean
  certId: string | null
  sourceKind: 'SELF_REPORTED' | 'IMPORTED'
  version: number
  createdAt: string
  updatedAt: string
  files: GrowthFile[]
}

/** 학사 다전공 한 행 — 상태 라벨이 없으면 null(원천 상태 NULL). */
export interface GrowthAcademicMajor {
  typeLabel: string
  majorName: string
  statusLabel: string | null
}

const contentText = (entry: GrowthEntry, field: string) =>
  typeof entry.content[field] === 'string' ? entry.content[field] as string : ''

/** 스펙 기록 한 줄 부가정보 — 교직원 학생상세·로드맵 생성 재료가 같이 쓴다. */
export function growthSpecDetail(entry: GrowthEntry): string {
  if (entry.kind === 'PROJECT') return [contentText(entry, 'role'), contentText(entry, 'periodText')].filter(Boolean).join(' · ')
  if (entry.kind === 'SKILL') return Number(entry.content.level) ? `숙련도 ${Number(entry.content.level)}` : ''
  return [contentText(entry, 'language'), contentText(entry, 'issuer'), contentText(entry, 'scoreText')].filter(Boolean).join(' · ')
}

/** 다전공 한 줄 — 「복수전공 경영학과 · 이수 중」. 학생 마이페이지와 교직원 학생상세가 같이 쓴다. */
export function academicMajorText(major: GrowthAcademicMajor): string {
  return [`${major.typeLabel} ${major.majorName}`, major.statusLabel].filter(Boolean).join(' · ')
}

export interface GrowthAcademic {
  mobile: string | null
  email: string | null
  postCode: string | null
  address: string | null
  homePhone: string | null
  /** YYYY-MM-DD */
  birthDate: string | null
  /** YYYY-MM-DD */
  admissionDate: string | null
  completedSemesters: number | null
  /** YYYY-MM — 졸업사정 등록자만 있다. */
  graduationExpectedMonth: string | null
  majors: GrowthAcademicMajor[]
  /** 학사 증명사진 프록시 경로(0025) — 본인 전용. 사진 값이 없으면 null 이고 그때는 요청하지 않는다. */
  photoUrl: string | null
}

export interface GrowthProfile {
  name: string
  studentNo: string
  school: string
  dept: string
  grade: number | null
  /** 학사 평점이 있으면 그 값(0023), 없으면 기존 학생 레코드 값. */
  gpa: string | null
  /** 학사 이수학점(0023). */
  credits: number | null
  /** 학사 휴대폰·이메일·주소(0023)와 집전화·생년월일·입학일·이수학기·졸업예정·다전공(0024).
   *  학생 본인 GET 에만 값이 있다 — 교직원·PATCH 응답은 null. */
  academic: GrowthAcademic | null
  intro: string
  /** 자기입력 연락처. 본인만 받는다 — 합성 기본값을 만들지 않는다. */
  email: string | null
  phone: string | null
  /** 학생이 직접 적은 목표 기업(0027). 로드맵 값이 아니다 — 화면 우선순위는 data/growthTargetCompany 가 정한다. */
  targetCompany: string | null
  version: number
  capabilities: { canEdit: boolean }
}

export interface GrowthSummary {
  byKind: Record<GrowthKind, { total: number; bookmarked: number }>
  total: number
  tags: { tag: string; n: number }[]
}

export interface StarTrackEnvelope {
  record: Record<string, unknown> | null
  selected: boolean
  summary: { steps: number; done: number } | null
  /** 선발·마일리지·장학 정책이 미확정이다(DB.md #29·#30). null 을 0점이나 탈락으로 바꾸지 않는다. */
  metricsStatus: 'POLICY_PENDING'
}

export interface GrowthState {
  profile: GrowthProfile | null
  entries: GrowthEntry[]
  summary: GrowthSummary | null
  star: StarTrackEnvelope | null
}

const states = new Map<string, GrowthState>()
const pending = new Map<string, Promise<void>>()
const errors = new Map<string, string>()
let cacheEpoch = 0
let wishlist: { programId: string; wished: boolean; version: number }[] = []

/** read=true 는 「서버에서 읽어 왔다」일 뿐 무엇이 바뀐 게 아니다 — 화면은 다시 그리고, 바뀜에만 반응하는
 *  구독자(활동 기록 재조회)는 건너뛴다(detail.read). 쓰기 뒤 refresh 는 read 표시 없이 알린다. */
function publish(read = false): void {
  window.dispatchEvent(new CustomEvent(GROWTH_EVENT, { detail: { read } }))
}

export function growthState(studentId: string): GrowthState | undefined {
  return states.get(studentId)
}

export function growthEntries(studentId: string, kind?: GrowthKind): GrowthEntry[] {
  const rows = states.get(studentId)?.entries ?? []
  return kind ? rows.filter(row => row.kind === kind) : rows
}

export function growthLoadError(studentId: string): string | undefined {
  return errors.get(studentId)
}

async function allEntries(base: string): Promise<GrowthEntry[]> {
  const result: GrowthEntry[] = []
  for (let page = 1; ; page += 1) {
    const batch = await api<{ items: GrowthEntry[]; totalCount: number }>(`${base}/entries?pageSize=100&page=${page}`)
    result.push(...batch.items)
    if (!batch.items.length || result.length >= batch.totalCount) return result
  }
}

export async function loadGrowth(studentId: string, afterWrite = false): Promise<void> {
  const epoch = cacheEpoch
  const token = beginStudentFetch('growth', studentId)
  const base = `/students/${encodeURIComponent(studentId)}/growth`
  const [profile, entries, summary, star] = await Promise.all([
    api<GrowthProfile>(`${base}/profile`),
    allEntries(base),
    api<GrowthSummary>(`${base}/summary`),
    api<StarTrackEnvelope>(`/students/${encodeURIComponent(studentId)}/star-track`),
  ])
  if (epoch !== cacheEpoch) return
  errors.delete(studentId)
  states.set(studentId, { profile, entries, summary, star })
  touchStudentCache('growth', studentId, token)
  publish(!afterWrite)
}

/** reload 는 「오래됐으면 다시 읽는다」다 — 신선한 캐시는 그대로 쓴다(studentCache 재검증 규칙). */
export function ensureGrowth(studentId: string, reload = false): void {
  if (!studentId || pending.has(studentId)) return
  if (states.has(studentId) && (!reload || isStudentFresh('growth', studentId))) return
  const epoch = cacheEpoch
  const task = loadGrowth(studentId)
    .catch(() => { if (epoch !== cacheEpoch) return; errors.set(studentId, '성장 기록을 불러오지 못했습니다. 다시 시도해 주세요.'); publish(true) })
    .finally(() => { if (epoch === cacheEpoch) pending.delete(studentId) })
  pending.set(studentId, task)
}

/** 버전 충돌(409) 뒤 강제로 다시 읽는다 — 방금 읽은 캐시는 신선해서 ensureGrowth(id, true) 만으로는 다시 읽지 않는다. */
export function reloadGrowth(studentId: string): void {
  invalidateStudent('growth', studentId)
  ensureGrowth(studentId, true)
}

export function clearGrowthCache(): void {
  cacheEpoch += 1
  states.clear()
  errors.clear()
  pending.clear()
  portfolios.clear()
  invalidateStudent('growth')
  invalidateStudent('portfolio')
  wishlist = []
  publish()
}

async function refresh(studentId: string): Promise<void> {
  states.delete(studentId)
  // 포트폴리오는 성장 항목에서 파생된다 — 같은 쓰기가 둘 다 바꾼다.
  invalidateStudent('portfolio', studentId)
  await loadGrowth(studentId, true)
}

function key(): Record<string, string> {
  return { 'Idempotency-Key': crypto.randomUUID() }
}

function profileVersion(studentId: string): number {
  return states.get(studentId)?.profile?.version ?? 0
}

export interface EntryInput {
  kind: GrowthKind
  title: string
  categoryCode?: string | null
  occurredOn?: string | null
  dateText?: string | null
  datePrecision?: GrowthEntry['datePrecision']
  tags?: string[]
  content?: Record<string, unknown>
  bookmarked?: boolean
  resumeUsed?: boolean
  certId?: string | null
}

/** 보낸 키만 바뀐다(0027) — 생략은 유지, null 은 지움. undefined 키는 JSON.stringify 가 빼므로 생략이 된다. */
export async function saveGrowthProfile(studentId: string,
                                        input: { intro?: string; email?: string | null; phone?: string | null;
                                                 targetCompany?: string | null }): Promise<void> {
  await api(`/students/${encodeURIComponent(studentId)}/growth/profile`, {
    method: 'PATCH', headers: key(),
    body: JSON.stringify({ ...input, expectedVersion: profileVersion(studentId) }),
  })
  await refresh(studentId)
}

export async function createGrowthEntry(studentId: string, input: EntryInput): Promise<void> {
  await api(`/students/${encodeURIComponent(studentId)}/growth/entries`, {
    method: 'POST', headers: key(),
    body: JSON.stringify({ ...input, expectedProfileVersion: profileVersion(studentId) }),
  })
  await refresh(studentId)
}

export async function updateGrowthEntry(studentId: string, entry: GrowthEntry,
                                        input: EntryInput): Promise<void> {
  await api(`/students/${encodeURIComponent(studentId)}/growth/entries/${encodeURIComponent(entry.id)}`, {
    method: 'PATCH', headers: key(),
    body: JSON.stringify({ ...input, expectedVersion: entry.version,
                           expectedProfileVersion: profileVersion(studentId) }),
  })
  await refresh(studentId)
}

/** 삭제는 논리삭제 + 사건이다. 제출·AI 입력에 쓰인 과거 본문이 사라지면 안 된다. */
export async function deleteGrowthEntry(studentId: string, entry: GrowthEntry): Promise<void> {
  await api(`/students/${encodeURIComponent(studentId)}/growth/entries/${encodeURIComponent(entry.id)}/delete`, {
    method: 'POST', headers: key(),
    body: JSON.stringify({ expectedVersion: entry.version,
                           expectedProfileVersion: profileVersion(studentId) }),
  })
  await refresh(studentId)
}

// ── 포트폴리오 · 추천 ────────────────────────────────────────────────────

export interface PortfolioResume {
  id: string; title: string; company: string | null; position: string | null
  categoryCode: string | null; categoryLabel: string | null; content: string
  origin: 'USER' | 'LEGACY'; updatedAt: string; version: number
}

export interface PortfolioDTO {
  profile: GrowthProfile
  skills: GrowthEntry[]
  certs: GrowthEntry[]
  languages: GrowthEntry[]
  awards: GrowthEntry[]
  projects: GrowthEntry[]
  records: GrowthEntry[]
  journals: GrowthEntry[]
  resumes: PortfolioResume[]
  academicCerts: { certId: string; label: string; issuer: string; acquiredAt: string | null
                   certNo: string | null; verified: boolean }[]
  version: number
  capabilities: { canEdit: boolean }
}

export function loadPortfolio(studentId: string): Promise<PortfolioDTO> {
  return api<PortfolioDTO>(`/students/${encodeURIComponent(studentId)}/portfolio`)
}

const portfolios = new Map<string, PortfolioDTO>()

/** 같은 학생 재오픈은 캐시로 즉시, 오래됐으면 뒤에서 다시 읽는다. 갱신은 GROWTH_EVENT 로 알린다. */
export async function ensurePortfolio(studentId: string): Promise<PortfolioDTO> {
  await revalidateStudent('portfolio', studentId, async () => {
    const next = await loadPortfolio(studentId)
    const prev = portfolios.get(studentId)
    portfolios.set(studentId, next)
    if (prev && prev.version !== next.version) publish()
  })
  return portfolios.get(studentId)!
}

export interface Recommendation { category: string | null; title: string; reason: string | null
                                  meta: Record<string, unknown> }

/** 기존 ACTIVITY_RECO 산출물을 읽는다. 없는 결과를 시간 경과로 만들어 내지 않는다. */
export function loadRecommendations(studentId: string): Promise<{
  runId: string | null; model: string | null; items: Recommendation[]; available: boolean
}> {
  return api(`/students/${encodeURIComponent(studentId)}/growth/recommendations`)
}

export function queryGrowthEntries(studentId: string, query: {
  page?: number; pageSize?: number; kind?: GrowthKind; categoryCode?: string
  tag?: string; bookmarked?: boolean; q?: string
} = {}): Promise<{ items: GrowthEntry[]; totalCount: number; page: number; pageSize: number }> {
  return api(`/students/${encodeURIComponent(studentId)}/growth/entries?` + queryString(query))
}

// ── 비교과 찜 ────────────────────────────────────────────────────────────
// 현행 localStorage 키에는 학생 ID 가 아예 없어 계정을 바꿔도 같은 찜이 보였다.

export function wishedProgramIds(): string[] {
  return wishlist.filter(row => row.wished).map(row => row.programId)
}

export async function loadWishlist(): Promise<void> {
  wishlist = (await api<{ items: typeof wishlist }>('/program-wishlist')).items
  publish(true)
}

export async function setWish(programId: string, wished: boolean): Promise<void> {
  const current = wishlist.find(row => row.programId === programId)
  await api(`/program-wishlist/${encodeURIComponent(programId)}`, {
    method: 'PUT', body: JSON.stringify({ wished, expectedVersion: current?.version ?? 0 }),
  })
  await loadWishlist()
}

// ─────────────────────────────────────────────────────────────────────────
// 교내공고 관리 표의 필터 — 화면은 조건만 들고 있고 거르기는 여기서 한다(programManageFilter 미러).
// 추천·일반을 나누지 않고 등록 순서대로 한 표에 둔다(2026-12-16 사용자 확정 — 옛 전체/추천/일반/마감 탭 대체).
// 추천 공고는 표에서 「추천채용」 표시로만 구분한다.
// ─────────────────────────────────────────────────────────────────────────
import type { JobPosting } from './schema/job'
import { isJobClosed, jobDdayLabel, jobPostedDate } from './jobsSource'

/** 모집상태 — 서버 실효 상태(isJobClosed)와 마감 3일 이내(isDeadlineSoon)로만 가른다. */
export const JOB_RECRUIT_STATUSES = ['모집중', '마감임박', '마감'] as const
export type JobRecruitStatus = (typeof JOB_RECRUIT_STATUSES)[number]

export function jobRecruitStatus(job: JobPosting): JobRecruitStatus {
  if (isJobClosed(job)) return '마감'
  return isDeadlineSoon(job) ? '마감임박' : '모집중'
}

export type JobSearchField = 'all' | 'company' | 'role'

export interface JobManageFilters {
  postedFrom: string
  postedTo: string
  searchField: JobSearchField
  q: string
  careerType: string
  gender: string
  employmentType: string
  companyType: string
  region: string
  categories: string[]
  statuses: JobRecruitStatus[]
}

export const EMPTY_JOB_FILTERS: JobManageFilters = {
  postedFrom: '', postedTo: '', searchField: 'all', q: '',
  careerType: '', gender: '', employmentType: '', companyType: '', region: '', categories: [], statuses: [],
}

export function filterJobs(jobs: JobPosting[], f: JobManageFilters): JobPosting[] {
  const q = f.q.trim().toLowerCase()
  return jobs.filter(job => {
    const day = jobPostedDate(job)
    if (f.postedFrom && day < f.postedFrom) return false
    if (f.postedTo && day > f.postedTo) return false
    if (q) {
      const fields = f.searchField === 'company' ? [job.company] : f.searchField === 'role' ? [job.role] : [job.company, job.role]
      if (!fields.some(v => v.toLowerCase().includes(q))) return false
    }
    if (f.careerType && !job.careerTypes.includes(f.careerType)) return false
    if (f.gender && !job.genders.includes(f.gender)) return false
    if (f.employmentType && !job.employmentTypes.includes(f.employmentType)) return false
    if (f.companyType && job.companyType !== f.companyType) return false
    if (f.region && !job.regions.includes(f.region)) return false
    if (f.categories.length && !f.categories.some(c => job.jobCategories.includes(c))) return false
    if (f.statuses.length && !f.statuses.includes(jobRecruitStatus(job))) return false
    return true
  }).sort((a, b) => b.postedAt.localeCompare(a.postedAt))
}

/** 마감임박 — 게시 중이고 마감까지 3일 이내(D-day 포함). 판정 문구는 jobDdayLabel 하나를 따른다. */
export function isDeadlineSoon(job: JobPosting): boolean {
  const label = jobDdayLabel(job)
  if (label === 'D-day') return true
  const days = /^D-(\d+)$/.exec(label)
  return !!days && Number(days[1]) <= 3
}

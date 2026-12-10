import { useEffect, useState } from 'react'
import { api, queryString } from '../shared/api'

/* 공채속보 — 고용24 공채속보(210L21 목록 · 210D21 상세)를 서버가 대신 불러온다(backend/app/work24.py).
   현행 대플센터 iframe(work24.njob.net dhsOpenEmpInfoAPI)과 같은 API 다. 우리 DB 에 저장하지 않는다. */

export interface OpenJob {
  id: string
  title: string
  company: string
  companyType: string
  startsAt: string
  endsAt: string
  employmentType: string
  logoUrl: string
  applyUrl: string
  mobileApplyUrl: string
}

export interface OpenJobDetail extends OpenJob {
  homepage: string
  submitDocs: string
  receiptMethod: string
  announcement: string
  inquiry: string
  etc: string
  summary: string
  common: string
  questions: string[]
  steps: { name: string; schedule: string; content: string; memo: string }[]
  jobs: string[]
  recruits: { name: string; duty: string; career: string; education: string; qualification: string; headcount: string; memo: string; region: string }[]
}

export interface OpenJobPage { total: number; page: number; size: number; items: OpenJob[] }
export interface OpenJobQuery { page: number; size: number; companyType: string; wantedType: string; keyword: string }

/** 현행 검색 선택지 그대로(값 = 고용24 코드). 경력구분 라벨은 현행 화면 문구를 따른다. */
export const COMPANY_TYPES = [['', '기업구분'], ['10', '대기업'], ['20', '공기업'], ['30', '공공기관'], ['40', '중견기업'], ['50', '외국계기업']] as const
export const WANTED_TYPES = [['', '경력구분'], ['10', '경력무관'], ['20', '경력'], ['30', '신입'], ['40', '인턴']] as const

export const openJobDetail = (id: string) => api<OpenJobDetail>(`/plus/work24/jobs/${encodeURIComponent(id)}`)

/* 채용행사 — 고용24 210L11 목록 · 210D11 상세(상세는 지역코드가 있어야 열린다). */
export interface JobEvent { id: string; areaCode: string; area: string; title: string; term: string; startsAt: string }
export interface JobEventDetail {
  title: string; term: string; place: string; companies: string; extra: string
  phone: string; fax: string; manager: string; email: string; directions: string
}
export interface JobEventPage { total: number; page: number; size: number; items: JobEvent[] }
/** 현행 지역 선택지 그대로 */
export const EVENT_AREAS = [['', '- 지역 -'], ['51', '서울, 강원'], ['52', '부산, 경남'], ['53', '대구, 경북'], ['54', '경기, 인천'], ['55', '광주, 전라, 제주'], ['56', '대전, 충청']] as const
export const jobEvents = (page: number, area: string) => api<JobEventPage>(`/plus/work24/events?${queryString({ page, size: 10, area })}`)
export const jobEvent = (area: string, id: string) => api<JobEventDetail>(`/plus/work24/events/${encodeURIComponent(area)}/${encodeURIComponent(id)}`)

/** yyyymmdd → yyyy.mm.dd (모양이 다르면 그대로) */
export const ymd = (value: string) => /^\d{8}$/.test(value) ? `${value.slice(0, 4)}.${value.slice(4, 6)}.${value.slice(6)}` : value

interface Loaded { key: string; data?: OpenJobPage; error?: string }

/** 조건이 바뀌면 다시 부른다. 진행 중 여부는 마지막 응답의 조건과 현재 조건을 비교해 얻는다. */
export function useOpenJobs(query: OpenJobQuery) {
  const key = queryString(query)
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  useEffect(() => {
    let alive = true
    api<OpenJobPage>(`/plus/work24/jobs?${key}`)
      .then(data => { if (alive) setLoaded({ key, data }) })
      .catch((reason: unknown) => {
        if (alive) setLoaded({ key, error: reason instanceof Error ? reason.message : '공채속보를 불러오지 못했습니다.' })
      })
    return () => { alive = false }
  }, [key])
  const current = loaded?.key === key ? loaded : null
  return {
    // 새 조건을 부르는 동안에는 직전 목록을 그대로 보여 준다(깜빡임 방지).
    data: current?.data ?? (current ? undefined : loaded?.data),
    error: current?.error ?? '',
    loading: !current,
  }
}

/* 최근 조회한 공채 — 이 브라우저에서 공채속보 상세를 연 기록. 메인의 활동 로그가 읽는다(서버에 보내지 않는다). */
export interface ViewedJob { id: string; title: string; company: string; viewedAt: number }
const VIEWED_KEY = 'plus_recent_jobs'
export function recentJobs(): ViewedJob[] {
  try { return (JSON.parse(localStorage.getItem(VIEWED_KEY) ?? '[]') as ViewedJob[]).filter(row => row && row.id) } catch { return [] }
}
export function recordViewed(job: { id: string; title: string; company: string }) {
  try {
    const rest = recentJobs().filter(row => row.id !== job.id)
    localStorage.setItem(VIEWED_KEY, JSON.stringify([{ ...job, viewedAt: Date.now() }, ...rest].slice(0, 10)))
  } catch { /* 저장 불가 환경 — 기록만 못 남긴다 */ }
}

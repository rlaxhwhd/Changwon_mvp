import { useEffect, useState } from 'react'
import { api, queryString } from '../../shared/api'

/* AI 맞춤채용 — 외부 추천 API(wsu.deepi.kr)를 서버가 대신 부른다(backend/app/job_recommendations.py).
   학과는 서버가 학사 값으로 넣고, 희망 직무를 비워 두면(undefined) 로드맵 목표 직무를 쓴다. 우리 DB 에 저장하지 않는다. */

export type RecoQuality = 'HIGH' | 'MEDIUM' | 'LOW' | ''

export interface RecommendedJob {
  title: string
  company: string
  roles: string[]
  location: string
  url: string
  quality: RecoQuality
  /** 우측 미리보기(iframe) 주소 — 서버가 원 사이트의 iframe 차단 여부를 호스트별로 확인한다. '' 면 새 창 안내 */
  embedUrl: string
}

export interface JobRecommendations {
  department: string
  hope: string
  region: string
  targetRole: string
  items: RecommendedJob[]
}

export interface RecoQuery { hope?: string; region: string }

export const QUALITY_LABEL: Record<RecoQuality, string> = { HIGH: '적합도 높음', MEDIUM: '적합도 보통', LOW: '적합도 낮음', '': '적합도 미정' }

/** 외부 서비스가 지역 문자열을 그대로 받는다 — 시·도 단위로만 고르게 한다(빈 값 = 전국). */
export const REGIONS = ['', '서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기', '강원',
  '충북', '충남', '전북', '전남', '경북', '경남', '제주'] as const

// 메인 카드 → 전체 보기로 옮겨 가도 같은 조건은 다시 부르지 않는다(서버도 10분 캐시한다).
const loaded = new Map<string, Promise<JobRecommendations>>()

export function fetchJobRecommendations(query: RecoQuery): Promise<JobRecommendations> {
  const key = queryString(query)
  let pending = loaded.get(key)
  if (!pending) {
    pending = api<JobRecommendations>(`/job-recommendations?${key}`)
    pending.catch(() => loaded.delete(key))   // 실패는 기억하지 않는다 — 다음에 다시 부른다
    loaded.set(key, pending)
  }
  return pending
}

interface State { key: string; data?: JobRecommendations; error?: string }

/** 조건이 바뀌면 다시 부른다. 새 조건을 부르는 동안에는 직전 결과를 그대로 보여 준다. */
export function useJobRecommendations(query: RecoQuery) {
  const key = queryString(query)
  const [state, setState] = useState<State | null>(null)
  useEffect(() => {
    let alive = true
    fetchJobRecommendations(query)
      .then(data => { if (alive) setState({ key, data }) })
      .catch((reason: unknown) => {
        if (alive) setState({ key, error: reason instanceof Error ? reason.message : 'AI 맞춤채용을 불러오지 못했습니다.' })
      })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- query 는 key 로 비교한다
  }, [key])
  const current = state?.key === key ? state : null
  return {
    data: current?.data ?? (current ? undefined : state?.data),
    error: current?.error ?? '',
    loading: !current,
  }
}

/** 공고 출처 사이트 이름 — 「고용24에서 보기」. 모르는 사이트(기관 채용 페이지 등)는 빈 값 → 호출부가 「공고 보기」로 쓴다. */
export function sourceName(url: string): string {
  try {
    const host = new URL(url).hostname
    if (host.endsWith('work24.go.kr')) return '고용24'
    if (host.endsWith('jobkorea.co.kr')) return '잡코리아'
    if (host.endsWith('saramin.co.kr')) return '사람인'
  } catch { /* 서버가 http(s) 주소만 넘긴다 */ }
  return ''
}

/** 회사 이름 앞 두 글자 — 로고 자리. 법인 표기(㈜·(주)·주식회사)는 뺀다. */
export const companyMark = (company: string) =>
  company.replace(/\(주\)|（주）|㈜|주식회사|\(유\)|\s/g, '').slice(0, 2) || '·'

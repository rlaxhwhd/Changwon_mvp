import { useEffect, useState } from 'react'
import { api, queryString } from '../shared/api'

/* 공채속보 — 고용24 채용정보(210L01)를 서버가 대신 불러온다(backend/app/work24.py).
   우리 DB 에 저장하지 않고, 상세는 고용24 공고 화면으로 보낸다. */

export interface Work24Job {
  id: string
  company: string
  title: string
  industry: string
  salaryType: string
  salary: string
  region: string
  education: string
  career: string
  registeredAt: string
  closesAt: string
  url: string
}

export interface Work24Page { total: number; page: number; size: number; items: Work24Job[] }
export interface Work24Query { page: number; size: number; region: string; keyword: string }

interface Loaded { key: string; data?: Work24Page; error?: string }

/** 조건이 바뀌면 다시 부른다. 진행 중 여부는 마지막 응답의 조건과 현재 조건을 비교해 얻는다. */
export function useWork24Jobs(query: Work24Query) {
  const key = queryString(query)
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  useEffect(() => {
    let alive = true
    api<Work24Page>(`/plus/work24/jobs?${key}`)
      .then(data => { if (alive) setLoaded({ key, data }) })
      .catch((reason: unknown) => {
        if (alive) setLoaded({ key, error: reason instanceof Error ? reason.message : '채용정보를 불러오지 못했습니다.' })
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

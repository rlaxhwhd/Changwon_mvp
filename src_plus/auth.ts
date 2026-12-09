import { useSyncExternalStore } from 'react'
import { api } from '../shared/api'

/* 대플 지역청년 로그인 상태 — 서버 세션 쿠키(dc_plus_session)가 정본이고, 부팅 때 /plus/auth/me 를 한 번 읽는다. */

export interface PlusMember { id: string; loginId: string; name: string; affiliation: string | null; isOperator: boolean }

/** undefined = 아직 확인 중, null = 비로그인 */
let member: PlusMember | null | undefined
const listeners = new Set<() => void>()
const set = (next: PlusMember | null) => { member = next; listeners.forEach(listener => listener()) }

export function useMember() {
  return useSyncExternalStore(listener => { listeners.add(listener); return () => listeners.delete(listener) }, () => member)
}

export async function loadMember() {
  // 401(비로그인)·네트워크 오류 모두 비로그인 화면으로 둔다 — 로그인 시도에서 실제 오류가 다시 드러난다.
  set(await api<PlusMember>('/plus/auth/me').catch(() => null))
}

export async function login(loginId: string, password: string) {
  set(await api<PlusMember>('/plus/auth/login', { method: 'POST', body: JSON.stringify({ loginId, password }) }))
}

export async function logout() {
  await api<void>('/plus/auth/logout', { method: 'POST' })
  set(null)
}

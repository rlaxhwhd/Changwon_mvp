// ─────────────────────────────────────────────────────────────────────────
// 관리자 페이지 ↔ 사용자 페이지 (2026-12-18 사용자 확정).
// 상담사·교수 등 신분 역할에 시스템관리자(AUTH0006)를 함께 가진 교직원은 상단바 버튼으로 두 화면을 오간다.
// 시스템관리자 전용 계정(role 'admin')은 늘 관리자 페이지다. 권한이 하나뿐인 사람에게는 버튼이 없다.
// 어느 페이지인지는 탭(sessionStorage)마다 기억한다 — 메뉴만 바꾸는 표시 상태이고 데이터 권한은 API 가 판정한다.
// ─────────────────────────────────────────────────────────────────────────
import { useSyncExternalStore } from 'react'
import { isAdministrator } from '../../shared/metadataStore'
import { getActiveUser } from './staff'

const KEY = 'dc_admin_mode'
const listeners = new Set<() => void>()

function stored(): 'admin' | 'user' {
  try { return sessionStorage.getItem(KEY) === 'admin' ? 'admin' : 'user' } catch { return 'user' }
}

/** 관리자 화면을 쓸 수 있는 사람인가(전용 계정 또는 겸직). */
export function canUseAdmin(): boolean {
  return getActiveUser().role === 'admin' || isAdministrator
}

/** 전환 버튼을 보여 줄 사람인가 — 신분 역할과 시스템관리자를 함께 가진 사람만. */
export function canSwitchArea(): boolean {
  return getActiveUser().role !== 'admin' && isAdministrator
}

/** 지금 관리자 페이지인가. */
export function inAdminArea(): boolean {
  if (getActiveUser().role === 'admin') return true
  return isAdministrator && stored() === 'admin'
}

export function setAdminArea(on: boolean) {
  try { sessionStorage.setItem(KEY, on ? 'admin' : 'user') } catch { /* ignore */ }
  listeners.forEach(listener => listener())
}

/** 상단바·사이드바가 전환을 즉시 따라가게 구독한다. */
export function useAdminArea(): boolean {
  return useSyncExternalStore(listener => { listeners.add(listener); return () => { listeners.delete(listener) } }, inAdminArea)
}

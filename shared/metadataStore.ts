import { api } from './api'

export interface CodeItem {
  group_code: string; code: string; label: string; sort_order: number
  is_active: boolean; payload: Record<string, unknown>
  /** 계층 코드의 부모 코드(시·도 → 시·군·구, 175). 대부분 null */
  up_code?: string | null
}
export const codeItems: CodeItem[] = []
export interface MenuItem { menu_code: string; label: string; route: string; sort_order: number; is_active: boolean }
export const menuItems: MenuItem[] = []
export interface FactorDefinition {test_code: string;factor_code: string;label: string;secondary_label: string | null;sort_order: number}
export const factorDefinitions: FactorDefinition[] = []
/** 갈래별 현재 게시본의 구성. 문장·척도는 codeItems 에서 읽는다 — 여기엔 코드와 순서만 있다. */
/** 게시된 설문지의 구성 — 옛 버전도 포함한다. 프로그램별 선택본은 응답이 생기면 고정된다. */
export interface SurveyFormSummary { id: number; kind: 'COMPETENCY' | 'SATISFACTION'; version: number; isCurrent: boolean; areas: { key: string; items: string[] }[] }
export const publishedSurveyForms: SurveyFormSummary[] = []
export const METADATA_EVENT = 'dc_metadata_changed'
let revision = -1
/** 로그인 교직원이 시스템관리자(AUTH0006)도 가졌는가 — 관리자 ↔ 사용자 페이지 전환 버튼(2026-12-18). */
export let isAdministrator = false
export async function loadMetadata() {
  const result = await api<{revision: number; items: CodeItem[]; menus: MenuItem[]; factors: FactorDefinition[]; surveyForms: SurveyFormSummary[]; administrator?: boolean}>('/metadata')
  // 사용자별 값이라 리비전과 무관하게 매번 반영한다.
  isAdministrator = result.administrator === true
  if (result.revision === revision) return
  revision = result.revision
  codeItems.splice(0, codeItems.length, ...result.items)
  menuItems.splice(0, menuItems.length, ...result.menus)
  factorDefinitions.splice(0,factorDefinitions.length,...result.factors)
  publishedSurveyForms.splice(0, publishedSurveyForms.length, ...result.surveyForms ?? [])
  window.dispatchEvent(new Event(METADATA_EVENT))
}
export function codeLabel(group: string, code: string, fallback = code): string {
  return codeItems.find(x => x.group_code === group && x.code === code)?.label ?? fallback
}

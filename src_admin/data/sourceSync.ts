import { api } from '../../shared/api'

// 원천 자동 복제(학사·이뤄드림) 실패·정체 알림 — 시스템 관리자 전용(0028, migration 185).
// 서버는 코드만 준다. 한국어 라벨은 여기 한 곳에서 붙인다(코드+라벨 분리).

export type SyncSource = 'ACADEMIC' | 'ECO'
export type SyncPlan = 'daily' | 'weekly' | 'manual'
export type SyncFailureCode =
  | 'SOURCE_AUTH' | 'SOURCE_AUTH_BLOCKED' | 'SOURCE_UNREACHABLE' | 'SOURCE_TIMEOUT' | 'SCHEMA_DRIFT' | 'ROW_DROP'
  | 'VERIFY_MISMATCH' | 'KEY_DUPLICATE' | 'VALUE_INVALID' | 'TARGET_ERROR' | 'LOCK_BUSY' | 'INTERNAL'

export interface SourceSyncAlert {
  alertKey: string
  kind: 'FAILED' | 'STALE'
  source: SyncSource
  plan: SyncPlan
  failureCode: SyncFailureCode | null
  startedAt: string | null
  finishedAt: string | null
  /** STALE 만 — 그 계획의 마지막 실행 시각(없으면 null) */
  lastRunAt?: string | null
  /** 같은 원천이 이후 성공했다 */
  resolved: boolean
}

export interface SourceSyncAlerts { items: SourceSyncAlert[]; totalFailed: number }

export const SOURCE_LABEL: Record<SyncSource, string> = { ACADEMIC: '학사(전산원)', ECO: '이뤄드림 비교과' }
export const PLAN_LABEL: Record<SyncPlan, string> = { daily: '매일', weekly: '주간', manual: '수동' }
export const FAILURE_LABEL: Record<SyncFailureCode, string> = {
  SOURCE_AUTH: '원천 로그인 실패 — 접속 비밀번호를 확인하세요',
  SOURCE_AUTH_BLOCKED: '로그인 실패 후 접속 중지 — 비밀번호 수정 뒤 수동 재개가 필요합니다',
  SOURCE_UNREACHABLE: '원천 서버에 연결하지 못했습니다',
  SOURCE_TIMEOUT: '원천 응답 시간 초과',
  SCHEMA_DRIFT: '원천 구조(컬럼)가 바뀌었습니다',
  ROW_DROP: '행 수가 급격히 줄어 반영하지 않았습니다',
  VERIFY_MISMATCH: '값 대조가 일치하지 않아 반영하지 않았습니다',
  KEY_DUPLICATE: '키 중복·누락으로 반영하지 않았습니다',
  VALUE_INVALID: '값 형식 오류로 반영하지 않았습니다',
  TARGET_ERROR: '우리 DB 저장 중 오류',
  LOCK_BUSY: '다른 동기화가 진행 중이었습니다',
  INTERNAL: '수집기 내부 오류',
}

/** 정체 알림 문구 — 해당 기간 안에 실행 기록 자체가 없다. */
export function staleLabel(alert: SourceSyncAlert): string {
  return alert.plan === 'weekly' ? '최근 8일 동안 주간 복제가 실행되지 않았습니다' : '최근 26시간 동안 복제가 실행되지 않았습니다'
}

/** 서버 시각(UTC ISO) → KST 표시 */
export function kst(value: string | null | undefined): string {
  if (!value) return '기록 없음'
  return new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'medium', timeStyle: 'short' })
}

export const loadSourceSyncAlerts = (signal: AbortSignal) => api<SourceSyncAlerts>('/system/source-sync/alerts', { signal })
export const ackSourceSyncAlerts = (alertKeys: string[]) =>
  api<{ acked: number }>('/system/source-sync/alerts/ack', { method: 'POST', body: JSON.stringify({ alertKeys }) })

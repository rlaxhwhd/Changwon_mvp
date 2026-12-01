// 핵심역량 그래프는 프로필 API가 제공하는 DB 점수만 표시한다.
// 0029(2026-11-30 사용자 확정) — 교과·비교과 두 종류를 따로 보인다(합산 점수·합산 그래프 없음).
//   교과 = courseCompetencyScores(이수 강좌마다 학점 × 평점 × 강의계획서 반영비율 합 — 학교 산출식, 189),
//   비교과 = programCompetencyScores(이뤄드림 지급 합 = 마일리지 × 반영비율).
// 원점수는 100점 환산·목표선이 없다 —
// 그래프는 본인 최고 축을 바깥 테두리로 그린 모양(plot)만 보이고, 숫자는 원점수 그대로다.
// 개발 테스트 점수(0~100)는 기존처럼 점수 = 그래프, 계층 목표선과 갭을 쓴다(종류와 무관하게 같은 축).
import { COMPETENCY_LABELS, COMPETENCY_ORDER } from '../lib/scoring'
import type { Competency } from '../lib/scoring'
import { STUDENT_TYPE_MAP } from './careerProcess'
import type { StudentData } from './students'

export interface CompetencyAxisView {
  key: Competency
  /** 표시명 — '창의적 사고' 처럼 띄어쓰기가 있는 공식 표기 */
  label: string
  /** 현재 점수 — 학사면 원점수, 개발 테스트면 0~100 */
  score: number
  /** 그리기용 0~100 — 학사면 본인 최고 축 기준 비율, 아니면 score */
  plot: number
  /** 계층이 정하는 목표 도달선 0~100. 학사 원점수에는 없다(null). */
  target: number | null
  /** 갭 = score - target (음수면 미달). 목표선이 없으면 null. */
  gap: number | null
}

/** 계층별 목표 도달선 — 상위/중간/하위 학생에게 같은 잣대를 대지 않는다. */
const TIER_TARGET: Record<string, number> = { 상위: 90, 중간: 75, 하위: 60 }

const DB_CODES: Record<Competency, string> = {
  지역형리더: 'LOCAL_LEADER', 창의적사고: 'CREATIVE', 실용적융복합: 'CONVERGENCE',
  의사소통: 'COMMUNICATION', 글로벌: 'GLOBAL',
}

/** 핵심역량 종류 — 카드 하단 탭(CompetencyKindTabs)이 고른다. */
export type CompetencyKind = 'course' | 'program'

/** 종류별 원점수 키(프로필 API, 0029). */
const KIND_SCORES: Record<CompetencyKind, 'courseCompetencyScores' | 'programCompetencyScores'> = {
  course: 'courseCompetencyScores', program: 'programCompetencyScores',
}

/** 탭별 빈 상태 문구 — 네 화면이 같은 문장을 쓴다. */
export const COMPETENCY_EMPTY_TEXT: Record<CompetencyKind, string> = {
  course: '이수한 교과목의 핵심역량 점수가 아직 없습니다',
  program: '이뤄드림 비교과 핵심역량 점수가 아직 없습니다',
}

/** 5코드가 모두 유한수일 때만 점수로 본다(부분 점수를 전체로 그리지 않는다). */
function readScores(stored: Record<string, number> | null | undefined): Record<Competency, number> | null {
  if (!stored || COMPETENCY_ORDER.some(key => !Number.isFinite(stored[DB_CODES[key]]))) return null
  return Object.fromEntries(COMPETENCY_ORDER.map(key => [key, stored[DB_CODES[key]]])) as Record<Competency, number>
}

/** 학생 1명의 5대 핵심역량 축(종류별). 순서는 COMPETENCY_ORDER 를 따른다.
 *  판정 순서는 여기 한 곳이다 — ① 종류별 원점수 ② 출처가 정확히 개발 fixture 일 때만 0~100 개발 모드 ③ 빈 상태.
 *  ②를 「원점수가 아니면」으로 판정하지 않는다 — 배포 전환 중 캐시된 옛 합산 응답이 목표선 모드로 그려진다. */
export function getCompetencyAxes(student: StudentData, kind: CompetencyKind): CompetencyAxisView[] {
  const raw = readScores(student[KIND_SCORES[kind]])
  if (raw) {
    const peak = Math.max(...COMPETENCY_ORDER.map(key => raw[key]))
    return COMPETENCY_ORDER.map(key => ({
      key,
      label: COMPETENCY_LABELS[key],
      score: raw[key],
      plot: peak > 0 ? (raw[key] / peak) * 100 : 0,
      target: null,
      gap: null,
    }))
  }
  if (student.coreCompetencySource !== 'DEVELOPMENT_CARE7_TEST') return []
  const scores = readScores(student.coreCompetencyScores)
  if (!scores) return []
  // 계층은 6유형에서 파생된다(careerProcess 단일소스) — 학생 레코드에 따로 저장하지 않는다.
  // 유형이 없으면(진단 전) 계층도 없다 — 기본 목표선을 쓴다.
  const tierLabel = student.studentType ? STUDENT_TYPE_MAP[student.studentType]?.tierLabel : undefined
  const target = (tierLabel ? TIER_TARGET[tierLabel] : undefined) ?? 75

  return COMPETENCY_ORDER.map(key => ({
    key,
    label: COMPETENCY_LABELS[key],
    score: scores[key],
    plot: scores[key],
    target,
    gap: scores[key] - target,
  }))
}

/** 학사 원점수 표시 — 소수 둘째 자리까지, 뒤 0 은 뗀다. */
export function formatCompetencyScore(score: number): string {
  return String(Math.round(score * 100) / 100)
}

/** 탭 이름 — 하단 탭과 총점 줄이 같은 말을 쓴다. */
export const COMPETENCY_KIND_LABELS: Record<CompetencyKind, string> = { course: '교과', program: '비교과' }

/** 막대 위 「총점」 — 지금 탭 5개 역량 원점수의 합(2026-11-30 사용자 지시). 교과·비교과를 더하지 않는다.
 *  소수 둘째 자리까지 반올림하고 천 단위 쉼표를 찍는다(교과는 수백 점). 축이 없으면 null. */
export function formatCompetencyTotal(axes: CompetencyAxisView[]): string | null {
  if (!axes.length) return null
  const total = Math.round(axes.reduce((sum, a) => sum + a.score, 0) * 100) / 100
  return total.toLocaleString('ko-KR', { maximumFractionDigits: 2 })
}

/** 종합 점수 — 5개 축의 평균. 배점표가 나오면 가중평균으로 바뀔 수 있다.
 *  화면에 표시하지 않는다(0029) — 반올림이 비교과 소수 점수를 지운다. */
export function getCompetencyOverall(student: StudentData, kind: CompetencyKind): number {
  const axes = getCompetencyAxes(student, kind)
  if (!axes.length) return 0
  return Math.round(axes.reduce((sum, a) => sum + a.score, 0) / axes.length)
}

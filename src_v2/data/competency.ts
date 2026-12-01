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
  /** 목표 도달선 — 그리기용 0~100(plot 과 같은 눈금). 목표가 없으면 null. */
  target: number | null
  /** 목표 점수 — score 와 같은 단위(원점수면 영역별 목표 점수). 목표가 없으면 null. */
  targetScore: number | null
  /** 갭 = score - targetScore (음수면 미달). 목표가 없으면 null. */
  gap: number | null
}

/**
 * 원점수 목표 수준 — 2026-12-01 사용자 지시.
 * 교과: 총합 480 · 영역별 120. 비교과: 총합 120 · 영역별은 지시가 없어 총합을 5개 영역에 똑같이 나눈 24.
 * ⚠ 교과는 영역별 120 × 5 = 600 으로 총합 480 과 맞지 않는다 — 사용자 지시 값 그대로 쓴다(확인 필요).
 */
export const COMPETENCY_GOALS: Record<CompetencyKind, { axis: number; total: number }> = {
  course: { axis: 120, total: 480 },
  program: { axis: 24, total: 120 },
}

/** 목표선이 그려지는 반지름 비율 — 바깥 테두리와 목표 수준 사이에 여백을 남긴다. 막대의 목표 마커도 같은 자리. */
const TARGET_RING = 0.8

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
    // 그래프 바깥 테두리 — 목표선이 테두리에 붙지 않게 목표를 반지름의 TARGET_RING(80%) 자리에 둔다
    // (2026-12-01 사용자 지시: 목표 수준 오각형 바깥에 여백). 목표를 크게 넘긴 축이 있으면 그 점수가 테두리다.
    const goal = COMPETENCY_GOALS[kind].axis
    const scale = Math.max(goal / TARGET_RING, ...COMPETENCY_ORDER.map(key => raw[key]))
    return COMPETENCY_ORDER.map(key => ({
      key,
      label: COMPETENCY_LABELS[key],
      score: raw[key],
      plot: (raw[key] / scale) * 100,
      target: (goal / scale) * 100,
      targetScore: goal,
      gap: Math.round((raw[key] - goal) * 100) / 100,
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
    targetScore: target,
    gap: scores[key] - target,
  }))
}

/** 목표 달성 — 지금 탭의 총점 / 총합 목표. 100% 를 넘을 수 있다(넘긴 만큼 보인다). 축이 없으면 null.
 *  개발 테스트 점수(0~100, 계층 목표선)는 총합 목표가 없다 → null. */
export function getCompetencyGoal(axes: CompetencyAxisView[], kind: CompetencyKind):
  { total: number; targetTotal: number; rate: number } | null {
  if (!axes.length || axes[0].targetScore !== COMPETENCY_GOALS[kind].axis) return null
  const total = Math.round(axes.reduce((sum, a) => sum + a.score, 0) * 100) / 100
  const targetTotal = COMPETENCY_GOALS[kind].total
  return { total, targetTotal, rate: Math.round((total / targetTotal) * 100) }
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

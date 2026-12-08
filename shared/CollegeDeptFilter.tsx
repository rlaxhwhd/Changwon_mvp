import { useMemo } from 'react'
import { departments } from './departmentStore'

// ─────────────────────────────────────────────────────────────────────────
// 단과대학 → 학과·전공 필터 두 칸(2026-12-08). 두 SPA 의 목록·통계·선택 창이 같이 쓴다.
// 값은 항상 코드다 — 동명 학과가 과정별로 있으므로 이름으로 거르지 않는다(CLAUDE.md 규칙 7).
// 같은 이름이 여럿이면 과정(학부·대학원(석사)…)을 붙여 구별한다.
// 선택지: 서버가 준 목록(그 화면 모집단에 실제로 있는 학과) → 없으면 학사 학과 트리(활성만).
// 단과대학을 바꾸면 학과는 비운다. 마크업은 각 SPA 의 라벨 클래스를 받아 그 화면 모양을 따른다.
// ─────────────────────────────────────────────────────────────────────────

/** 서버 선택지 한 행 — 백엔드 org_options() 와 같은 형식. */
export interface OrgOption {
  collegeCode: string
  collegeName: string
  deptCode: string
  deptName: string
  course?: string | null
}

export interface CollegeDeptValue { college: string; dept: string }

interface Props extends CollegeDeptValue {
  onChange: (next: CollegeDeptValue) => void
  /** 생략하면 학사 학과 트리 전체(활성) */
  options?: OrgOption[]
  labelClassName?: string
  collegeLabel?: string
  deptLabel?: string
  allLabel?: string
  disabled?: boolean
  /** 라벨 없이 select 만 — 첫 선택지가 항목 이름을 대신한다(블랙리스트 필터 줄) */
  bare?: boolean
  selectClassName?: string
}

function treeOptions(): OrgOption[] {
  return departments.filter(d => d.active).map(d => ({
    collegeCode: d.collegeCode, collegeName: d.collegeName, deptCode: d.deptCode, deptName: d.deptName, course: d.course,
  }))
}

export default function CollegeDeptFilter({
  college, dept, onChange, options, labelClassName, collegeLabel = '단과대학', deptLabel = '학과·전공',
  allLabel = '전체', disabled, bare, selectClassName,
}: Props) {
  const source = useMemo(() => options ?? treeOptions(), [options])
  const colleges = useMemo(() => {
    const seen = new Map<string, string>()
    for (const o of source) if (!seen.has(o.collegeCode)) seen.set(o.collegeCode, o.collegeName || o.collegeCode)
    return [...seen.entries()].sort(([, a], [, b]) => a.localeCompare(b, 'ko'))
  }, [source])
  const depts = useMemo(() => {
    const scoped = new Map<string, OrgOption>()
    for (const o of source) if ((!college || o.collegeCode === college) && !scoped.has(o.deptCode)) scoped.set(o.deptCode, o)
    const names = new Map<string, number>()
    for (const o of scoped.values()) names.set(o.deptName, (names.get(o.deptName) ?? 0) + 1)
    return [...scoped.values()]
      .map(o => [o.deptCode, (names.get(o.deptName) ?? 0) > 1 && o.course ? `${o.deptName} (${o.course})` : o.deptName || o.deptCode] as [string, string])
      .sort(([, a], [, b]) => a.localeCompare(b, 'ko'))
  }, [source, college])

  const collegeSelect = (
    <select className={selectClassName} value={college} disabled={disabled} aria-label={collegeLabel}
            onChange={e => onChange({ college: e.target.value, dept: '' })}>
      <option value="">{bare ? collegeLabel : allLabel}</option>
      {colleges.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
    </select>
  )
  const deptSelect = (
    <select className={selectClassName} value={dept} disabled={disabled} aria-label={deptLabel}
            onChange={e => onChange({ college, dept: e.target.value })}>
      <option value="">{bare ? deptLabel : allLabel}</option>
      {depts.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
    </select>
  )
  if (bare) return <>{collegeSelect}{deptSelect}</>
  return (
    <>
      <label className={labelClassName}><span>{collegeLabel}</span>{collegeSelect}</label>
      <label className={labelClassName}><span>{deptLabel}</span>{deptSelect}</label>
    </>
  )
}

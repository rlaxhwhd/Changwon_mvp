// ─────────────────────────────────────────────────────────────────────────────
// 학과 트리 로더 — 단일소스는 PostgreSQL dc.department.
// '단과대학'이 필요한 모든 화면·집계는 이 로더만 구독한다. 화면에 학과명 리터럴 금지.
//
// 부팅 시 /departments 응답이 공유 배열에 제자리 적재되므로 이 모듈의 동기 selector도
// 같은 PostgreSQL 스냅샷을 계속 본다.
//
// ⚠ 학과명으로 조인하지 말 것. 이관 후에는 (collegeCode, deptCode) 쌍이 유일키다.
//   collegeOf(major)는 이관 전 mock 데이터에 학과 코드가 없어 남겨둔 이름 기반 폴백이며,
//   학생 레코드가 deptCode를 갖게 되면 collegeOfDept(deptCode)로 갈아탄다.
// ─────────────────────────────────────────────────────────────────────────────
import type { DepartmentNode } from './schema/department'
import { departments } from '../../shared/departmentStore'

const DEPARTMENTS: DepartmentNode[] = departments

/** 미등록 학과 표기 — 화면마다 다른 문자열을 쓰지 않도록 여기서 고정한다. */
export const UNKNOWN_COLLEGE = '기타'

const byDeptName = (name: string) => DEPARTMENTS.find(node => node.deptName === name)
const byDeptCode = (code: string) => DEPARTMENTS.find(node => node.deptCode === code)

/** 학과명 → 소속 단과대학명. 미등록은 UNKNOWN_COLLEGE. (이관 전 이름 기반 폴백) */
export function collegeOf(major: string): string {
  return byDeptName(major)?.collegeName ?? UNKNOWN_COLLEGE
}

/** 학과 코드 → 소속 단과대학명. 이관 후 정식 경로. */
export function collegeOfDept(deptCode: string): string {
  return byDeptCode(deptCode)?.collegeName ?? UNKNOWN_COLLEGE
}

/** 학과 코드 → 학과명. 코드로 보관한 dc.org_assignment를 화면 표기로 풀 때 쓴다. */
export function deptNameOf(deptCode: string): string | undefined {
  return byDeptCode(deptCode)?.deptName
}

/** 학과명 → 트리 노드(코드 포함). 코드가 필요한 호출부용. */
export function departmentOf(major: string): DepartmentNode | undefined {
  return byDeptName(major)
}

# 0235 설계 리뷰

**판정: ASTRA_APPROVED** (2026-12-24, 4차) — 차단 항목 없음. 적용 전 조건: 아래 해시의 파일로 전체 회귀 통과.

- 리뷰 주체: Codex `gpt-6-astra` 가 실제로 4회 실행했다(읽기 전용, 정적 검토). 1~3차 CHANGES REQUIRED, 4차 APPROVED.
  DB 실측은 Claude(리뷰 에이전트)가 했다. Astra 는 DB 에 접근하지 않았다.
- 리뷰어는 회귀 테스트를 실행하지 않았고 결과도 받지 못했다. 235 를 적용하지 않았다.
- `work-order.md` 에는 revision 표기가 없어 파일 해시로 승인 대상을 고정한다. 파일이 바뀌면 승인은 무효다.

| 승인한 파일 | SHA-256 |
|---|---|
| `backend/migrations/235_department_assignment_emp_no_grant.sql` | `46191F8655D68795C0C083620C83E7BC1A4B3A4CD482BF3F13F7AE8B7770EF01` |
| `backend/app/department_assignments.py` | `5E2FAA655A0A8A09CCEEED26D57992B620ED85DF69B000C59F4DFBE8E3115153` |
| `backend/tests/test_staff_academic_scope.py` | `1B0E4DB4176AAC4CA7C71699AC0847446DA4E6632C189F29F3B31CDB981889C8` |
| `backend/tests/test_staff_login.py` | `99B194FE229C38478F0CEB27858D6CC1927EAF5DA431B67A31E63A9864D7156C` |
| `backend/tests/test_department_assignments.py` | `24590510EE27DBC0258D06EF964646192D34F3E2E82DEC334701B88D0BE6A023` |

## 닫힌 항목

| 문제 | 조치 |
|---|---|
| 사번 재사용으로 후임이 배정을 물려받음 | 등록 때 남긴 `snapshot.intg_uid` 로만 연결. 기존 행은 사번·신분·이름·휴대전화가 모두 같을 때 한 번 채움 |
| 퇴직·직원 전환 뒤에도 굳은 `role_code` 로 권한 유지(228 부터) | 직접 키·소속 학과 가지 모두 학사 원본의 재직·신분 확인 |
| 직접 키가 다른 사람의 사번 배정과 겹침 | 학사 출신은 snapshot 연결이 본인과 같거나 없어야 함 |
| 등록 때 다른 사람을 연결 | 후보 이름까지 대조, 여러 명이면 409 |
| 사번 키 fixture 가 새 조건에 막힘 | 테스트 교직원 행을 `source='local'` 로 변경 |

## 실데이터 확인 (로컬 DB, 읽기 전용)

- 활성 비-legacy 169행 중 채움 대상 151행 / 60명. 나머지 18행(퇴직 12, 직원 0003 3, 미적중 3)은 권한이 없다.
- 이름 대조본과 `intg_uid` 대조본의 배정 결과 차이 0(3차 측정). 이름 대조본은 현행 대비 잃은 쌍 0, 새로 열린 쌍 173.
- 같은 사번·신분의 재직자 중복 0, 다른 사람의 `intg_uid` 와 같은 사번 0.
- 조회 시간은 교정 중간본 기준 0.6~2.6 ms(1회씩, `dc.staff` 20행). 최종본은 뷰를 만들 수 없어 재지 않았다.
- `dc_app` 은 두 교체 뷰를 읽을 수 있었고(최초본 기준) 새 뷰 직접 권한은 필요 없다.

## 비차단 · 후속

- `CURRENT_FACULTY`(department_assignments.py:48)는 사번만으로 조인한다. 이미 커밋된 다른 세션의 코드이며 235 가 악화시키지 않는다(Astra 확인).
  교수를 등록하기 전에 `AND (m.staff_uid = a.intg_uid OR m.snapshot->>'intg_uid' IS NOT DISTINCT FROM a.intg_uid)` 를 넣는다.
- 채움 조건은 양쪽 휴대전화에 숫자가 하나도 없으면 같은 값으로 본다. 로컬 해당 0행. 서버 적용 전에 같은 SELECT 로 확인한다.
- 등록 409(여러 명 일치)와 채움 UPDATE 를 직접 검증하는 테스트는 없다.
- `REFERENCE` 비교 테스트는 235 이전부터 옛 정의 기준이다.
- 작업지시서 수치는 154행/61명이 아니라 151행/60명이다.

## 적용·롤백

1. 위 해시의 파일로 전체 회귀 통과 → 로컬 적용 → 조교 사번 로그인으로 목록·상세 확인, 실행 계획 재측정.
2. 롤백은 새 마이그레이션으로 `department_academic_grant`(228)·`department_assignment_student_scope`(176) 정의를 되돌린 **뒤** 새 뷰를 DROP(CASCADE 금지).
   남은 `snapshot.intg_uid` 는 옛 정의가 읽지 않는다.

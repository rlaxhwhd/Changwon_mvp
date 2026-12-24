# 0235 교수학과배정 등록 학과를 열람 범위에 연결

사용자 확정(2026-12-24): "응 교수학과배정 등록 학과도 조회 권한에 연결해줘"

## 문제

`dc.department_staff_assignment.staff_uid` 는 사번(활성 조교 169행 전부) 또는 `intg_uid` 다. 228 이후 사번 로그인
교직원의 `dc.staff.intg_uid` 는 학사 `INTG_UID` 라 `st.intg_uid = a.staff_uid` 조인이 맞지 않아 배정이 권한이 되지 않는다.
학사 소속 학과(228 의 세 번째 가지)만 열린다.

## 실측 (로컬 DB)

- 활성 비-legacy 배정: 조교 169행(전부 전공 단위 `major_code<>''`, `source=academic_assistant`, 현행 FU_ASS_DEPT 이관). 교수 0행.
- 재직 조교와 사번 일치 154행 / 61명. 나머지 15행은 퇴직·미적중 사번 → 계속 무효여야 한다.
- 소속 학과 밖으로 새로 열리는 범위: 조교 29명, 학생 7,758명(재학·휴학 1,976명).
- 재직 행 기준 사번 중복 0. `academic.dc_v_usr_inf` 에 `emp_no`(부분)·`intg_uid`·`hakbu_cd` 인덱스 있음.

## 변경

1. `backend/migrations/235_department_assignment_emp_no_grant.sql` — 유효 배정을 `dc.staff` 키로 푸는 뷰 1개 신설,
   `department_academic_grant`·`department_assignment_student_scope` 가 그것을 읽게 교체. 테이블·데이터 변경 없음.
2. `src_admin/data/studentRoster.ts` `rosterScopes` — 읽는 곳이 없는 학과별 요약 호출 제거(학과가 최대 9개로 늘면 호출도 는다).
3. 계약 테스트(`test_staff_academic_scope.py`) — 사번 배정의 전공 한정·역할 일치·재직 한정·해제.

## 리뷰 요청

권한 과다 부여 경로(역할·재직·동일 사번 재사용), `staff_student_scope` 소비자의 성능(직원 단위·학생 단위 점조회),
`dc_app` 읽기 권한(새 뷰는 GRANT 하지 않는다 — 상위 뷰 소유자 권한으로 읽힌다), 롤백.

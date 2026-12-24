-- 235_department_assignment_emp_no_grant.sql
-- 교수학과배정(dc.department_staff_assignment)의 등록 학과를 실제 열람 범위에 연결한다(사용자 확정 2026-12-24).
--  · 배정의 staff_uid 는 등록 후보에 따라 사번(department_staff_candidates) 또는 intg_uid(dc.staff)다.
--    그런데 사번으로 로그인한 학사 교직원의 dc.staff 키는 intg_uid 라, 사번으로 등록된 배정이 권한으로 이어지지 않았다.
--  · 사번은 학사 재직(0006) 행 중 배정 역할과 신분이 같은 행(교수=0002, 조교=0004)으로만 intg_uid 에 잇는다.
--    사번은 재사용될 수 있어 등록할 때 남긴 그 사람의 snapshot.intg_uid 와 같아야 한다. 기존 활성 행은 지금 재직자와
--    사번·신분·이름·휴대전화가 모두 같을 때만 한 번 채운다. 못 채운 행(퇴직 등)은 권한이 없고, 필요하면 다시 등록한다.
--  · intg_uid 로 등록된 학사 교직원과 소속 학과도 재직·신분을 학사 원본으로 본다(dc.staff.role_code 는 로그인 때만 갱신된다).
--  · 전공 배정은 그대로 그 전공 학생만 연다. 해제(is_active=false)하면 바로 빠진다.
-- 롤백: 두 뷰를 228·176 정의로 CREATE OR REPLACE 하고 dc.department_staff_assignment_grant 를 DROP(snapshot.intg_uid 는 남겨도 무해).
SET LOCAL lock_timeout = '5s';

UPDATE dc.department_staff_assignment a
   SET snapshot = a.snapshot || jsonb_build_object('intg_uid', u.intg_uid)
  FROM academic.dc_v_usr_inf u
 WHERE a.is_active AND a.legacy_id IS NULL AND NOT a.snapshot ? 'intg_uid'
   AND u.emp_no = a.staff_uid AND u.hofc_sta_cd = '0006' AND u.intg_uid IS NOT NULL
   AND u.user_ty_cd = CASE a.role_code WHEN 'assistant' THEN '0004' ELSE '0002' END
   AND u.usr_nm::text = a.snapshot->>'name'
   AND regexp_replace(u.hp::text, '\D', '', 'g') = regexp_replace(a.snapshot->>'mobile', '\D', '', 'g');

-- 권한으로 유효한 배정 — staff_uid 는 언제나 dc.staff 의 키다.
CREATE VIEW dc.department_staff_assignment_grant AS
SELECT a.staff_uid, a.college_code, a.dept_code, a.major_code, a.role_code
FROM dc.department_staff_assignment a
JOIN dc.staff st ON st.intg_uid = a.staff_uid AND st.role_code = a.role_code
JOIN dc.person p ON p.intg_uid = st.intg_uid
WHERE a.is_active AND a.legacy_id IS NULL
  AND (p.source IS DISTINCT FROM 'academic'
       OR EXISTS (SELECT 1 FROM academic.dc_v_usr_inf u
                  WHERE u.intg_uid::text = st.intg_uid AND u.hofc_sta_cd = '0006'
                    AND COALESCE(a.snapshot->>'intg_uid', a.staff_uid) = a.staff_uid
                    AND u.user_ty_cd = CASE a.role_code WHEN 'assistant' THEN '0004' ELSE '0002' END))
  AND NOT EXISTS (SELECT 1 FROM dc.department_staff_candidates c
                  WHERE c.staff_uid = a.staff_uid AND c.role_code = a.role_code AND NOT c.is_active)
UNION ALL
SELECT st.intg_uid, a.college_code, a.dept_code, a.major_code, a.role_code
FROM dc.department_staff_assignment a
JOIN academic.dc_v_usr_inf u ON u.emp_no = a.staff_uid AND u.hofc_sta_cd = '0006'
  AND u.user_ty_cd = CASE a.role_code WHEN 'assistant' THEN '0004' ELSE '0002' END
  AND u.intg_uid::text = a.snapshot->>'intg_uid'
JOIN dc.staff st ON st.intg_uid = u.intg_uid::text AND st.role_code = a.role_code
JOIN dc.person p ON p.intg_uid = st.intg_uid AND p.source = 'academic'
WHERE a.is_active AND a.legacy_id IS NULL AND st.intg_uid <> a.staff_uid;

CREATE OR REPLACE VIEW dc.department_academic_grant AS
SELECT a.staff_uid, a.college_code, a.dept_code, ''::text AS major_code
FROM dc.org_assignment a
WHERE a.is_active AND a.valid_from <= CURRENT_DATE AND (a.valid_to IS NULL OR a.valid_to >= CURRENT_DATE)
UNION ALL
SELECT g.staff_uid, g.college_code, g.dept_code, g.major_code
FROM dc.department_staff_assignment_grant g
UNION ALL
-- 학사 재직 교수·조교의 소속 학과(학과 전체).
SELECT st.intg_uid, d.college_code, d.dept_code, ''::text
FROM dc.staff st
JOIN dc.person p ON p.intg_uid = st.intg_uid AND p.source = 'academic'
JOIN academic.dc_v_usr_inf u ON u.intg_uid::text = st.intg_uid AND u.hofc_sta_cd = '0006'
  AND u.user_ty_cd = CASE st.role_code WHEN 'assistant' THEN '0004' ELSE '0002' END
JOIN dc.department d ON d.dept_code = u.hakbu_cd::text
WHERE st.role_code IN ('professor', 'assistant');

CREATE OR REPLACE VIEW dc.department_assignment_student_scope AS
SELECT DISTINCT g.staff_uid, s.intg_uid AS student_uid, g.role_code
FROM dc.department_staff_assignment_grant g
JOIN dc.student s ON s.college_code = g.college_code AND s.dept_code = g.dept_code
WHERE g.major_code = '' OR EXISTS (SELECT 1 FROM dc.academic_people p
                                   WHERE p.intg_uid::text = s.intg_uid AND p.major_cd::text = g.major_code);

-- 228_staff_academic_login.sql
-- 실제 교직원 사번 로그인(사용자 확정 2026-12-23): 학사 재직 교직원을 첫 로그인 때 dc.person·dc.staff 로 들인다.
--  · 교원(0002)=교수, 조교(0004)=조교는 신분으로 정한다. 직원(0003)은 관리자가 부여한 역할이 있어야 들어온다.
--  · 상담사(career·psych)는 현행 AUTH0012(기본그룹 N)처럼 관리자가 사람에게 부여한다 → base_group=false.
--    기존 상담사 계정(데모)은 권한이 사라지지 않게 auth_user 로 옮겨 둔다(이력 행은 만들지 않는다 — 변경자가 없다).
--  · 학사에서 들어온 교수·조교는 학사 소속 학과(HAKBU_CD)의 학생을 본다 — 현행 V_USR_INF.ORGID/HAKBU_CD 규칙.
-- 롤백: career·psych base_group=true 로 되돌리고 179 의 department_academic_grant 정의로 CREATE OR REPLACE.
SET LOCAL lock_timeout = '5s';

UPDATE dc.auth_role
   SET base_group = false, version = version + 1,
       description = '명시 부여 — 현행 실무 상담사(AUTH0012, 기본그룹 N)를 진로·심리로 나눈 것. 관리자가 사람에게 부여한다'
 WHERE role_code IN ('career', 'psych');

INSERT INTO dc.auth_user (person_uid, role_code)
SELECT intg_uid, role_code FROM dc.staff WHERE role_code IN ('career', 'psych')
ON CONFLICT DO NOTHING;

CREATE OR REPLACE VIEW dc.department_academic_grant AS
SELECT a.staff_uid, a.college_code, a.dept_code, ''::text AS major_code
FROM dc.org_assignment a
WHERE a.is_active AND a.valid_from <= CURRENT_DATE AND (a.valid_to IS NULL OR a.valid_to >= CURRENT_DATE)
UNION ALL
SELECT a.staff_uid, a.college_code, a.dept_code, a.major_code
FROM dc.department_staff_assignment a
JOIN dc.staff st ON st.intg_uid = a.staff_uid AND st.role_code = a.role_code
WHERE a.is_active AND a.legacy_id IS NULL
  AND NOT EXISTS (SELECT 1 FROM dc.department_staff_candidates c
                  WHERE c.staff_uid = a.staff_uid AND c.role_code = a.role_code AND NOT c.is_active)
UNION ALL
-- 학사 재직 교수·조교의 소속 학과(학과 전체).
SELECT st.intg_uid, d.college_code, d.dept_code, ''::text
FROM dc.staff st
JOIN dc.person p ON p.intg_uid = st.intg_uid AND p.source = 'academic'
JOIN academic.dc_v_usr_inf u ON u.intg_uid::text = st.intg_uid AND u.hofc_sta_cd = '0006'
JOIN dc.department d ON d.dept_code = u.hakbu_cd::text
WHERE st.role_code IN ('professor', 'assistant');

-- 229_academic_staff_view.sql
-- 228 후속: 앱 역할(dc_app)은 academic 스키마를 직접 읽지 못한다. 사번 로그인·권한 부여가 쓰는 학사 재직 교직원을
-- 소유자 권한 뷰로 내준다(179 와 같은 방식 — security_invoker 끔). 필요한 열만 내보낸다(연락처는 이메일만).
-- 롤백: DROP VIEW dc.academic_staff.
SET LOCAL lock_timeout = '5s';

CREATE VIEW dc.academic_staff AS
SELECT u.intg_uid::text AS intg_uid, u.emp_no::text AS emp_no, u.usr_nm::text AS name,
       u.user_ty_cd::text AS user_ty_cd, u.email::text AS email, d.dept_name, d.college_name
FROM academic.dc_v_usr_inf u
LEFT JOIN dc.department d ON d.dept_code = u.hakbu_cd::text
WHERE u.user_ty_cd IN ('0002', '0003', '0004') AND u.hofc_sta_cd = '0006' AND u.emp_no IS NOT NULL;

GRANT SELECT ON dc.academic_staff TO dc_app;

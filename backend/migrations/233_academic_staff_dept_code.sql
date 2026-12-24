-- 233_academic_staff_dept_code.sql
-- 조교 「전담교수 상담실적」(현행 CoAs020L)은 조교 담당 학과의 교수 전원을 학과 코드로 거른다(현행 HB.DEPT_CD = HAKBU_CD).
-- 229 뷰에는 학과명만 있어 이름 비교(규칙 7 위반)가 되므로 소속 학과 코드(hakbu_cd = dc.department.dept_code)를 끝 열로 덧붙인다.
-- 열 추가만이라 CREATE OR REPLACE 로 기존 열 순서·권한을 유지한다. 롤백: 229 정의로 되돌린다(열 삭제는 DROP+CREATE+GRANT).
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE VIEW dc.academic_staff AS
SELECT u.intg_uid::text AS intg_uid, u.emp_no::text AS emp_no, u.usr_nm::text AS name,
       u.user_ty_cd::text AS user_ty_cd, u.email::text AS email, d.dept_name, d.college_name,
       d.dept_code
FROM academic.dc_v_usr_inf u
LEFT JOIN dc.department d ON d.dept_code = u.hakbu_cd::text
WHERE u.user_ty_cd IN ('0002', '0003', '0004') AND u.hofc_sta_cd = '0006' AND u.emp_no IS NOT NULL;

-- 234_academic_staff_rank_code.sql
-- 학사 「재직(0006) 교원(0002)」에는 강사·명예교수 등이 함께 들어 있다(1,843명). 조교 「전담교수 상담실적」은
-- 현행처럼 직급 1001·1002·1003(전임 교원)만 보여야 하므로 직급 코드(rankid)를 끝 열로 덧붙인다.
-- 열 추가만이라 CREATE OR REPLACE 로 기존 열 순서·권한을 유지한다. 롤백: 233 정의로 되돌린다(열 삭제는 DROP+CREATE+GRANT).
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE VIEW dc.academic_staff AS
SELECT u.intg_uid::text AS intg_uid, u.emp_no::text AS emp_no, u.usr_nm::text AS name,
       u.user_ty_cd::text AS user_ty_cd, u.email::text AS email, d.dept_name, d.college_name,
       d.dept_code, u.rankid::text AS rank_code
FROM academic.dc_v_usr_inf u
LEFT JOIN dc.department d ON d.dept_code = u.hakbu_cd::text
WHERE u.user_ty_cd IN ('0002', '0003', '0004') AND u.hofc_sta_cd = '0006' AND u.emp_no IS NOT NULL;

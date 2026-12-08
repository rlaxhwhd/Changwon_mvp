-- 학생 목록 학사 열 자기조인 제거(2026-12-08 성능).
-- 교직원 학생 목록(ROSTER)은 dc.student_login_source 와 dc.academic_student_details 를 intg_uid 로 붙였다.
-- 두 뷰 모두 academic.usr_inf(user_ty_cd='0001')를 읽는 같은 행이라 자기조인이다. 대학 필터처럼 행 추정이
-- 빗나가면 중첩 루프가 되어 usr_inf 의 로컬 가지(local_usr_inf 반조인)를 바깥 행마다 다시 돌렸다
-- (공과대학 7,473행에서 약 140ms). 목록이 쓰는 세 열(성별 코드·졸업일·학사 평점)을 이 뷰 끝에 덧붙이고
-- 목록은 조인 없이 읽는다. academic_student_details 는 그대로 둔다(상세·사진 점조회가 쓴다).
-- 덧붙인 열은 dc_app 이 이미 academic_student_details 로 읽던 값이다 — 열람 범위는 바뀌지 않는다.
-- Forward-only. 롤백: CREATE OR REPLACE 로는 열을 뺄 수 없다. dc.diagnosis_status(194)가 이 뷰에 의존하므로
-- 한 트랜잭션에서 DROP VIEW dc.diagnosis_status; DROP VIEW dc.student_login_source; → 200 정의·194 정의 재생성 → 두 뷰 GRANT 재부여.
-- 실무상 롤백은 앱만 되돌리면 충분하다(덧붙인 열은 무해).
SET LOCAL lock_timeout = '5s';

-- 앞 열 이름·타입·순서는 200 과 같고 끝에만 덧붙인다(CREATE OR REPLACE VIEW 조건). 권한은 유지된다.
CREATE OR REPLACE VIEW dc.student_login_source AS
SELECT a.intg_uid,
       COALESCE(f.student_no, a.intg_uid::text) AS student_no,
       COALESCE(o.name, a.usr_nm::text) AS name,
       COALESCE(o.college_code, d.col_code::text) AS college_code,
       COALESCE(o.dept_code, NULLIF(a.hakbu_cd::text, '')) AS dept_code,
       COALESCE(o.college_name, NULLIF(btrim(c.col_name::text), ''), NULLIF(btrim(d.dept_name::text), '')) AS college_name,
       COALESCE(o.dept_name, d.dept_name::text) AS dept_name,
       a.stu_schgr, a.hofc_sta_cd, a.user_ty_cd, a.univ_cd,
       (o.intg_uid IS NOT NULL OR a.origin = 'local') AS local_override,
       -- 201: 학생 목록(ROSTER)이 같은 academic.usr_inf 를 한 번 더 읽어 붙이던 세 열 — 정의는 academic_student_details(182)와 같다.
       a.sex AS sex_code, a.out_dt, a.grade AS academic_gpa
FROM academic.usr_inf a
LEFT JOIN dc.fixture_student_login f ON f.student_uid = a.intg_uid
LEFT JOIN dc.student_login_override o ON o.intg_uid = a.intg_uid
LEFT JOIN academic.dc_v_dept_inf d ON d.dept_code = a.hakbu_cd
LEFT JOIN academic.dc_v_col_inf c ON c.col_code = d.col_code
WHERE a.user_ty_cd = '0001';

-- 0029 보완: 교과 핵심역량 = Σ(마지막 이수 강좌의 학점 × 평점 × 강의계획서 반영비율) — 학교 산출식(사용자 제공 2026-12-01).
-- Astra 승인(.ai/handoff-db/0029-core-competency-course-program-split/amendment-189.md rev2).
-- 평점: A+ 4.5 … D0 1.0(gpa 원값), S 4.5, U 0. 반영비율 = cap_point × 0.01(나눗셈 대신 곱 — 소수 자릿수가 정확히 유지된다).
-- 학점·평점 NULL 이수는 0 기여. 이수 완료만·같은 과목 마지막 이수만(188)·환산·반올림 없음은 그대로.
-- 열 이름·순서·타입은 188 과 같다(API 불변). 인덱스 추가 없음 — 학점·평점은 188 이 이미 읽는 수강 heap 행에서 나온다.
-- 롤백(forward-only 관례, 필요 시 수동): 188 본문을 CREATE OR REPLACE VIEW 로 다시 실행하고 188 COMMENT 를 되돌린다.
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE VIEW dc.student_core_competency_course AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(m.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN LATERAL (
  SELECT count(*) AS n,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE1') AS ace1,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE2') AS ace2,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE3') AS ace3,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE4') AS ace4,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE5') AS ace5
  FROM (SELECT DISTINCT ON (s.grad_div, s.curi_num) s.year, s.smt, s.grad_div, s.curi_num, s.course_cls,
               s.get_cdt * CASE btrim(s.grade) WHEN 'S' THEN 4.5 WHEN 'U' THEN 0 ELSE s.gpa END AS w
        FROM academic.dc_v_stu_sugang_inf s
        WHERE s.intg_uid = u.intg_uid AND s.finish_yn = 'Y'
        ORDER BY s.grad_div, s.curi_num, s.year DESC,
                 CASE s.smt WHEN '1' THEN 1 WHEN '3' THEN 2 WHEN '2' THEN 3 WHEN '4' THEN 4 END DESC NULLS LAST,
                 s.course_cls DESC) s
  JOIN academic.dc_v_lect_cap_inf l
    ON l.year = s.year AND l.smt = s.smt AND l.grad_div = s.grad_div
   AND l.curi_num = s.curi_num AND l.course_cls = s.course_cls
  WHERE l.cap_div = 'CORE' AND l.cap_cd IN ('ACE1', 'ACE2', 'ACE3', 'ACE4', 'ACE5')
    AND l.cap_point IS NOT NULL) c
CROSS JOIN LATERAL (VALUES ('LOCAL_LEADER', c.ace1), ('CREATIVE', c.ace2), ('CONVERGENCE', c.ace3),
                           ('COMMUNICATION', c.ace4), ('GLOBAL', c.ace5)) m(code, score)
JOIN dc.core_competency k ON k.code = m.code
WHERE u.user_ty_cd = '0001'
  AND NOT EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = u.intg_uid)
  AND NOT EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = u.intg_uid)
  AND c.n > 0;
COMMENT ON VIEW dc.student_core_competency_course IS
 'Course (curricular) core competency score = sum over the LAST completion of each course (student, grad_div, curi_num; order year, then term 1<3<2<4) of credit (get_cdt) x grade point (gpa; S=4.5, U=0) x syllabus CORE ratio (cap_point x 0.01). School formula (2026-12-01). No normalization, no rounding. Point lookup by student_uid only. API must apply student access scope.';
-- 같은 상태를 다시 선언한다(CREATE OR REPLACE 는 권한을 보존한다). security_invoker 는 켜지 않는다(187).
REVOKE ALL ON dc.student_core_competency_course FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_course TO dc_app;

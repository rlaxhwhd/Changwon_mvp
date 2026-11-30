-- 0029: 핵심역량 교과·비교과 분리(사용자 확정 2026-11-30). 0026(183) 합산 화면을 대체한다.
-- Astra 조건부 승인(.ai/handoff-db/0029-core-competency-course-program-split/ architecture-review, rev2).
-- 교과 = 이수 완료(finish_yn='Y') 수강 × 강의계획서 역량 배정(academic.dc_v_lect_cap_inf CORE) 원값 합.
-- 비교과 = 이뤄드림 지급 합(eco.roadmap_application_skill_point). 환산·정규화·두 원천 합산 없음.
-- expand 단계: 183 합산 뷰·180 교과 뷰는 지우지 않는다(배포 전환 중 옛 API 가 읽는다). DEPRECATED 표시만.
--   삭제는 새 API 가 로컬·서버 모두에 배포된 뒤 별도 마이그레이션(DB.md §9).
-- 롤백(forward-only 관례, 필요 시 수동, 순서 중요. CASCADE 금지):
--   ① API·프론트를 183 합산 뷰 읽기(coreCompetencySource='ACADEMIC_PROGRAM')로 되돌린다.
--   ② DROP VIEW dc.student_core_competency_program; DROP VIEW dc.student_core_competency_course;
--   ③ DROP INDEX academic.ix_dc_v_lect_cap_inf_course;
--   ④ 180·183 뷰 COMMENT 를 각 마이그레이션 원문으로 되돌린다. 학사·업체 사본 표는 건드리지 않았다.
SET LOCAL lock_timeout = '5s';

-- 교과 점조회: 학생 이수 강좌(ix_dc_v_stu_sugang_inf_intg_uid) → 강좌 5열 등치 → 배정 5행 index-only.
-- 0028 동기화는 표를 다시 만들지 않고 ctid DELETE/INSERT 로 바뀐 행만 공개하므로 인덱스가 유지된다.
-- UNIQUE 로 만들지 않는다 — 사본은 원천 행을 보존한다(176). 원천에 중복이 생기면 공개 전체가 실패하게 된다.
CREATE INDEX ix_dc_v_lect_cap_inf_course ON academic.dc_v_lect_cap_inf
  (year, smt, grad_div, curi_num, course_cls) INCLUDE (cap_div, cap_cd, cap_point);

-- 교과 원점수. 대상 = 학사 원본 학생(dc_v_usr_inf) 중 override·fixture 로그인이 아닌 사람(183 과 같은 조건).
-- 배정이 연결된 이수 행이 하나라도 있으면 5개 축 전부(연결 안 된 축 0), 없으면 행 없음.
-- 학생당 수강⋈배정을 한 번만 돌린다(축별 LATERAL 5회 금지). 점조회 전용(WHERE student_uid = $1). CTE 금지.
-- ACE1~5 ↔ 우리 코드는 180 과 같은 고정 대응(이름 매칭 금지). 바뀌면 같은 열로 CREATE OR REPLACE.
CREATE VIEW dc.student_core_competency_course AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(m.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN LATERAL (
  SELECT count(*) AS n,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE1') AS ace1,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE2') AS ace2,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE3') AS ace3,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE4') AS ace4,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE5') AS ace5
  FROM academic.dc_v_stu_sugang_inf s
  JOIN academic.dc_v_lect_cap_inf l
    ON l.year = s.year AND l.smt = s.smt AND l.grad_div = s.grad_div
   AND l.curi_num = s.curi_num AND l.course_cls = s.course_cls
  WHERE s.intg_uid = u.intg_uid AND s.finish_yn = 'Y'
    AND l.cap_div = 'CORE' AND l.cap_cd IN ('ACE1', 'ACE2', 'ACE3', 'ACE4', 'ACE5')
    AND l.cap_point IS NOT NULL) c
CROSS JOIN LATERAL (VALUES ('LOCAL_LEADER', c.ace1), ('CREATIVE', c.ace2), ('CONVERGENCE', c.ace3),
                           ('COMMUNICATION', c.ace4), ('GLOBAL', c.ace5)) m(code, score)
JOIN dc.core_competency k ON k.code = m.code
WHERE u.user_ty_cd = '0001'
  AND NOT EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = u.intg_uid)
  AND NOT EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = u.intg_uid)
  AND c.n > 0;
COMMENT ON VIEW dc.student_core_competency_course IS
 'Course (curricular) core competency raw score = sum of syllabus CORE allocation over completed enrollments. No normalization. Point lookup by student_uid only. API must apply student access scope.';
-- security_invoker 는 켜지 않는다 — 소유자 권한으로 academic 을 읽는다(dc_app 은 academic 권한 없음, 176·180).
REVOKE ALL ON dc.student_core_competency_course FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_course TO dc_app;

-- 비교과 원점수 = 이뤄드림 지급 합(183 의 비교과 부분과 같은 식). 지급 행이 하나라도 있으면 5개 축 전부(없는 축 0).
CREATE VIEW dc.student_core_competency_program AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(p.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN (VALUES (1::smallint, 'LOCAL_LEADER'), (2::smallint, 'CREATIVE'), (3::smallint, 'CONVERGENCE'),
                   (4::smallint, 'COMMUNICATION'), (5::smallint, 'GLOBAL')) m(essential, code)
JOIN dc.core_competency k ON k.code = m.code
LEFT JOIN LATERAL (SELECT sum(q.point) AS score FROM eco.roadmap_application_skill_point q
                   WHERE q.student_id = u.intg_uid AND q.essential = m.essential) p ON true
WHERE u.user_ty_cd = '0001'
  AND NOT EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = u.intg_uid)
  AND NOT EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = u.intg_uid)
  AND EXISTS (SELECT 1 FROM eco.roadmap_application_skill_point q WHERE q.student_id = u.intg_uid);
COMMENT ON VIEW dc.student_core_competency_program IS
 'Program (extracurricular, Iruodream) core competency raw score = sum of vendor points. Point lookup by student_uid only. API must apply student access scope.';
-- 소유자 권한으로 eco 를 읽는다(dc_app 은 eco 권한 없음, 183).
REVOKE ALL ON dc.student_core_competency_program FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_program TO dc_app;

-- 0029 이후 읽지 않는다. 새 API 가 모든 환경에 배포된 뒤 별도 마이그레이션에서 DROP(183 → 180 순).
COMMENT ON VIEW dc.student_core_competency_combined IS
 'DEPRECATED (0029, 2026-11-30): replaced by dc.student_core_competency_course / _program. Do not read. Dropped by a later migration.';
COMMENT ON VIEW dc.academic_student_core_competency IS
 'DEPRECATED (0029, 2026-11-30): DC_V_STU_CAP_INF CORE (cohorts up to 2021) is no longer shown. Do not read. Dropped by a later migration.';

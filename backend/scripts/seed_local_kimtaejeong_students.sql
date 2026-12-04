-- 로컬 전용: 테스트 학생 6명(김태정1~6, 20244444…20249999)을 학사 사본에 만든다(2026-12-04 사용자 요청, migration 아님).
-- 실학생(기증자) 1명의 행을 학번·이름만 바꿔 복사한다 — 상세 모달·로드맵 생성에 빈 칸이 없도록.
--   인적: academic.dc_v_usr_inf (교과·비교과 핵심역량 뷰가 이 표만 읽어서 local_usr_inf 가 아니라 여기에 둔다)
--   수강·성적·역량·전공: academic.dc_v_stu_sugang_inf / dc_v_stu_cap_inf / dc_v_usr_major_inf
--   이뤄드림 신청·역량점수: eco.vw_eco_roadmap_application / eco.roadmap_application_skill_point (신청 ID 는 음수로 새로 발급)
-- 기증자: 학부(UNIV 00)·재학(0001), 인적 칸이 다 있고 수강(성적·2026 수강)·역량·전공 행이 있는 학생. 이뤄드림 이력이 있는 학생 우선.
-- ★ 전산원·이뤄드림 동기화는 원천에 없는 행을 지운다 → 동기화 뒤에는 이 스크립트를 다시 돌린다(재실행 안전).
-- ★ 복사된 연락처는 실제 학생 것이다. 외부 발송을 붙이면 이 6명은 반드시 제외한다.
-- 값은 출력하지 않는다(학과명·학년·건수만).
--   리허설: docker exec -i dreamcatch-dev-db psql -X -U postgres -d dreamcatch < backend/scripts/seed_local_kimtaejeong_students.sql
--   적용:   ... -v apply=true -v confirm_local=yes < backend/scripts/seed_local_kimtaejeong_students.sql
\set ON_ERROR_STOP on
\if :{?apply}
\else
  \set apply false
\endif
\if :{?confirm_local}
\else
  \set confirm_local no
\endif
SELECT current_database() = 'dreamcatch' AS on_local_db \gset
\if :on_local_db
\else
  DO $$ BEGIN RAISE EXCEPTION 'local dreamcatch database only'; END $$;
\endif
\if :apply
  SELECT :'confirm_local' = 'yes' AS confirmed \gset
  \if :confirmed
  \else
    DO $$ BEGIN RAISE EXCEPTION 'apply=true requires -v confirm_local=yes'; END $$;
  \endif
\endif

BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE TEMP TABLE kt_target ON COMMIT DROP AS
SELECT * FROM (VALUES ('20244444','김태정1','2',1), ('20245555','김태정2','3',1), ('20246666','김태정3','3',3),
                      ('20247777','김태정4','4',2), ('20248888','김태정5','4',5), ('20249999','김태정6','4',8)) t(uid, name, schgr, rn);
-- 1학년은 이력이 다 찬 기증자가 없고 2학년은 1명뿐이라 2·3·4학년 1·2·3명. rn 은 그 학년 안 단과대학 순번(겹치지 않게).

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM academic.dc_v_usr_inf u JOIN kt_target t ON t.uid = u.intg_uid WHERE u.usr_nm <> t.name) THEN
    RAISE EXCEPTION 'a target number belongs to a real academic person';
  END IF;
END $$;

CREATE TEMP TABLE kt_donor_pool ON COMMIT DROP AS
SELECT DISTINCT ON (u.daehak_cd, u.stu_schgr) u.intg_uid, u.daehak_cd, u.hakbu_cd, u.stu_schgr
FROM academic.dc_v_usr_inf u
WHERE u.user_ty_cd = '0001' AND u.univ_cd = '00' AND u.hofc_sta_cd = '0001'
  AND u.stu_schgr IN ('2','3','4')
  AND u.intg_uid NOT IN (SELECT uid FROM kt_target)
  AND num_nulls(u.hp, u.post, u.addr1, u.email, u.sex, u.enter_dt, u.isu_smt_cnt, u.curri_year,
                u.major_cd, u.age, u.daehak_cd, u.hakbu_cd) = 0
  AND EXISTS (SELECT 1 FROM academic.dc_v_stu_sugang_inf s WHERE s.intg_uid = u.intg_uid AND s.gpa IS NOT NULL)
  AND EXISTS (SELECT 1 FROM academic.dc_v_stu_sugang_inf s WHERE s.intg_uid = u.intg_uid AND s.year = '2026')
  AND EXISTS (SELECT 1 FROM academic.dc_v_stu_cap_inf c WHERE c.intg_uid = u.intg_uid)
  AND EXISTS (SELECT 1 FROM academic.dc_v_usr_major_inf m WHERE m.intg_uid = u.intg_uid)
  AND EXISTS (SELECT 1 FROM eco.roadmap_application_skill_point q WHERE q.student_id = u.intg_uid)
ORDER BY u.daehak_cd, u.stu_schgr, u.intg_uid;

CREATE TEMP TABLE kt_map ON COMMIT DROP AS
WITH ranked AS (
  SELECT p.*, row_number() OVER (PARTITION BY stu_schgr ORDER BY daehak_cd) AS rn,
         count(*) OVER (PARTITION BY stu_schgr) AS n FROM kt_donor_pool p
)
SELECT t.uid, t.name, r.intg_uid AS donor_uid, r.hakbu_cd, r.stu_schgr
FROM kt_target t LEFT JOIN ranked r ON r.stu_schgr = t.schgr AND r.rn = (t.rn - 1) % r.n + 1;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM kt_map WHERE donor_uid IS NULL) THEN RAISE EXCEPTION 'donor not found'; END IF;
END $$;

SELECT k.uid, k.name, k.stu_schgr AS schgr, c.col_name, d.dept_name
FROM kt_map k LEFT JOIN academic.dc_v_dept_inf d ON d.dept_code = k.hakbu_cd
LEFT JOIN academic.dc_v_col_inf c ON c.col_code = d.col_code ORDER BY k.uid;

\if :apply
DELETE FROM eco.roadmap_application_skill_point WHERE student_id IN (SELECT uid FROM kt_map);
DELETE FROM eco.vw_eco_roadmap_application WHERE student_id IN (SELECT uid FROM kt_map);
DELETE FROM academic.local_usr_inf WHERE intg_uid IN (SELECT uid FROM kt_map);
DELETE FROM academic.dc_v_usr_inf WHERE intg_uid IN (SELECT uid FROM kt_map);
DELETE FROM academic.dc_v_stu_sugang_inf WHERE intg_uid IN (SELECT uid FROM kt_map);
DELETE FROM academic.dc_v_stu_cap_inf WHERE intg_uid IN (SELECT uid FROM kt_map);
DELETE FROM academic.dc_v_usr_major_inf WHERE intg_uid IN (SELECT uid FROM kt_map);

INSERT INTO academic.dc_v_usr_inf (
  intg_uid, emp_no, orgid, partid, rankid, hofc_sta_cd, hofc_sta_nm, user_ty_cd, user_ty_nm, usr_nm,
  tel, hp, post, addr1, email, sex, stu_schgr, univ_cd, daehak_cd, hakbu_cd, major_cd, major_cd1, age,
  for_yn, grade, out_dt, enter_dt, isu_grade, photo, isu_smt_cnt, curri_year, track_cd, track_nm, grad_exp_ym, upd_dt)
SELECT k.uid, NULL, d.orgid, d.partid, d.rankid, d.hofc_sta_cd, d.hofc_sta_nm, d.user_ty_cd, d.user_ty_nm, k.name,
       d.tel, d.hp, d.post, d.addr1, d.email, d.sex, d.stu_schgr, d.univ_cd, d.daehak_cd, d.hakbu_cd, d.major_cd, d.major_cd1, d.age,
       d.for_yn, d.grade, d.out_dt, d.enter_dt, d.isu_grade, d.photo, d.isu_smt_cnt, d.curri_year, d.track_cd, d.track_nm,
       d.grad_exp_ym, d.upd_dt
FROM kt_map k JOIN academic.dc_v_usr_inf d ON d.intg_uid = k.donor_uid;

INSERT INTO academic.dc_v_stu_sugang_inf (intg_uid, year, smt, grad_div, curi_num, course_cls, comdiv_cd, grade, gpa, get_cdt, finish_yn, chk_recuri, upd_dt)
SELECT k.uid, s.year, s.smt, s.grad_div, s.curi_num, s.course_cls, s.comdiv_cd, s.grade, s.gpa, s.get_cdt, s.finish_yn, s.chk_recuri, s.upd_dt
FROM kt_map k JOIN academic.dc_v_stu_sugang_inf s ON s.intg_uid = k.donor_uid;

INSERT INTO academic.dc_v_stu_cap_inf (intg_uid, cap_div, dept_cd, cap_cd, cap_score, base_dt, upd_dt)
SELECT k.uid, c.cap_div, c.dept_cd, c.cap_cd, c.cap_score, c.base_dt, c.upd_dt
FROM kt_map k JOIN academic.dc_v_stu_cap_inf c ON c.intg_uid = k.donor_uid;

INSERT INTO academic.dc_v_usr_major_inf (intg_uid, major_type, major_seq, major_cd, major_stat, curri_year)
SELECT k.uid, m.major_type, m.major_seq, m.major_cd, m.major_stat, m.curri_year
FROM kt_map k JOIN academic.dc_v_usr_major_inf m ON m.intg_uid = k.donor_uid;

-- 이뤄드림: 신청 ID = -(학번×1000 + 순번) — 원천의 양수 ID 와 겹치지 않는다.
CREATE TEMP TABLE kt_app ON COMMIT DROP AS
SELECT k.uid, a.application_id AS old_id,
       -(k.uid::bigint * 1000 + row_number() OVER (PARTITION BY k.uid ORDER BY a.application_id)) AS new_id
FROM kt_map k JOIN eco.vw_eco_roadmap_application a ON a.student_id = k.donor_uid;

INSERT INTO eco.vw_eco_roadmap_application (application_id, student_id, program_id, topic_id, applied_at, application_status_code,
  application_status, is_completed, completion_date, skill_scores, updated_at)
SELECT x.new_id, x.uid, a.program_id, a.topic_id, a.applied_at, a.application_status_code, a.application_status,
       a.is_completed, a.completion_date, a.skill_scores, a.updated_at
FROM kt_app x JOIN eco.vw_eco_roadmap_application a ON a.application_id = x.old_id;

INSERT INTO eco.roadmap_application_skill_point (application_id, seq, student_id, essential, child, point)
SELECT x.new_id, q.seq, x.uid, q.essential, q.child, q.point
FROM kt_app x JOIN eco.roadmap_application_skill_point q ON q.application_id = x.old_id;

-- 이미 로그인해 서비스 행이 있으면(로그인은 ON CONFLICT DO NOTHING) 학과·학년을 새 학사 값에 맞춘다.
UPDATE dc.student s SET major_label = COALESCE(l.dept_name, s.major_label),
       grade = CASE WHEN l.stu_schgr ~ '^[0-9]+$' THEN l.stu_schgr::int END,
       college_code = d.college_code, dept_code = d.dept_code
FROM dc.student_login_source l
LEFT JOIN dc.department d ON d.college_code = l.college_code AND d.dept_code = l.dept_code
WHERE l.intg_uid = s.intg_uid AND s.intg_uid IN (SELECT uid FROM kt_map);
UPDATE dc.person p SET name = k.name, source = 'academic' FROM kt_map k WHERE p.intg_uid = k.uid;
\endif

SELECT k.uid,
  (SELECT count(*) FROM academic.usr_inf u WHERE u.intg_uid = k.uid) AS usr,
  (SELECT count(*) FROM academic.dc_v_stu_sugang_inf s WHERE s.intg_uid = k.uid) AS sugang,
  (SELECT count(*) FROM academic.dc_v_stu_cap_inf c WHERE c.intg_uid = k.uid) AS cap,
  (SELECT count(*) FROM academic.dc_v_usr_major_inf m WHERE m.intg_uid = k.uid) AS major,
  (SELECT count(*) FROM eco.vw_eco_roadmap_application a WHERE a.student_id = k.uid) AS eco_app,
  (SELECT count(*) FROM dc.student_core_competency_course v WHERE v.student_uid = k.uid) AS course_cap,
  (SELECT count(*) FROM dc.student_core_competency_program v WHERE v.student_uid = k.uid) AS program_cap,
  (SELECT count(*) FROM dc.student_login_source l WHERE l.intg_uid = k.uid) AS login
FROM kt_map k ORDER BY k.uid;

\if :apply
  COMMIT;
  \echo 'APPLIED'
\else
  ROLLBACK;
  \echo 'REHEARSAL ONLY'
\endif

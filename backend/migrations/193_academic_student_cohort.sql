-- 0032 (2026-12-02 사용자 지시): 학사 사본은 2014학번(입학일 2014-01-01) 이후 + 현재 재학·휴학 학생만 둔다.
-- 판정은 입학일(enter_dt, YYYYMMDD) — 1999년 이전 학번은 옛 형식이라 학번 문자열로 비교하면 틀린다.
-- 보호 조건: 규칙에 걸려도 dc.student 행이 이미 있는 학생(우리 서비스 이력 보유)은 남긴다.
-- 같은 규칙을 sync_academic.py dc-views 가 스테이징에서 이 함수로 거른다(규칙은 DB 한 곳).
-- 재실행해도 결과가 같다(격리 테스트가 본문을 다시 실행한다). VACUUM 은 적용 직후 운영 단계로 따로 한다(work-order A-3).
DO $$ BEGIN
  IF NOT pg_try_advisory_xact_lock(480093) THEN   -- sync_academic dc-views 와 같은 키
    RAISE EXCEPTION '193: academic dc-views sync is running; rerun migrate after it finishes';
  END IF;
END $$;

CREATE OR REPLACE FUNCTION academic.outside_student_cohort(p_user_ty_cd text, p_enter_dt text, p_hofc_sta_cd text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE
RETURN COALESCE(p_user_ty_cd = '0001'
  AND p_enter_dt ~ '^[0-9]{8}$'
  AND p_enter_dt COLLATE "C" < '20140101'
  AND COALESCE(p_hofc_sta_cd, '') NOT IN ('0001', '0002'), false);
COMMENT ON FUNCTION academic.outside_student_cohort(text, text, text) IS
  '0032 (사용자 지시 2026-12-02): true = 학사 사본에 두지 않는 학생 행. 2014-01-01 이전 입학 + 재학(0001)·휴학(0002) 아님(NULL 포함). '
  '교직원·enter_dt NULL·형식 위반은 false(남긴다). dc.student 행이 있는 학생은 호출부(193·sync_academic)가 따로 남긴다.';

-- 학생 단위 표 먼저, 사람 표는 마지막(같은 트랜잭션이라 순서는 가독성용 — 사람 표가 판정 원천이다).
DELETE FROM academic.dc_v_stu_sugang_inf t USING academic.dc_v_usr_inf u
 WHERE t.intg_uid = u.intg_uid AND academic.outside_student_cohort(u.user_ty_cd, u.enter_dt, u.hofc_sta_cd)
   AND NOT EXISTS (SELECT 1 FROM dc.student s WHERE s.intg_uid = u.intg_uid);
DELETE FROM academic.dc_v_stu_cap_inf t USING academic.dc_v_usr_inf u
 WHERE t.intg_uid = u.intg_uid AND academic.outside_student_cohort(u.user_ty_cd, u.enter_dt, u.hofc_sta_cd)
   AND NOT EXISTS (SELECT 1 FROM dc.student s WHERE s.intg_uid = u.intg_uid);
DELETE FROM academic.dc_v_usr_major_inf t USING academic.dc_v_usr_inf u
 WHERE t.intg_uid = u.intg_uid AND academic.outside_student_cohort(u.user_ty_cd, u.enter_dt, u.hofc_sta_cd)
   AND NOT EXISTS (SELECT 1 FROM dc.student s WHERE s.intg_uid = u.intg_uid);
DELETE FROM academic.dc_v_usr_inf u
 WHERE academic.outside_student_cohort(u.user_ty_cd, u.enter_dt, u.hofc_sta_cd)
   AND NOT EXISTS (SELECT 1 FROM dc.student s WHERE s.intg_uid = u.intg_uid);

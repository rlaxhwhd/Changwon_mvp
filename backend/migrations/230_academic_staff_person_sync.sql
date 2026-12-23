-- 230_academic_staff_person_sync.sql
-- 228 후속: 사번 로그인·권한 부여·회수 때 학사 교직원의 dc.person(이름·역할 프로필)을 맞춘다.
-- dc_app 은 dc.person 에 UPDATE 권한이 없다(의도) — 넓히지 않고, 학사 재직 교직원(dc.academic_staff) 행이면서
-- source='academic' 인 사람만 고치는 소유자 권한 함수 하나를 내준다. 데모·학생 행은 이 함수로 바뀌지 않는다.
-- 롤백: DROP FUNCTION dc.sync_academic_staff_person(text, text, jsonb).
SET LOCAL lock_timeout = '5s';

CREATE FUNCTION dc.sync_academic_staff_person(p_uid text, p_name text, p_profile jsonb) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $fn$
DECLARE
  emp text;
BEGIN
  SELECT s.emp_no INTO emp FROM dc.academic_staff s WHERE s.intg_uid = p_uid LIMIT 1;
  IF emp IS NULL THEN
    RAISE EXCEPTION 'not an active academic staff member' USING ERRCODE = 'no_data_found';
  END IF;
  INSERT INTO dc.person AS p (intg_uid, alias, name, kind, source, profile)
  VALUES (p_uid, emp, p_name, 'STAFF', 'academic', p_profile)
  ON CONFLICT (intg_uid) DO UPDATE SET name = excluded.name, profile = excluded.profile, version = p.version + 1
  WHERE p.source = 'academic' AND p.kind = 'STAFF'
    AND (p.name, p.profile) IS DISTINCT FROM (excluded.name, excluded.profile);
END
$fn$;

REVOKE ALL ON FUNCTION dc.sync_academic_staff_person(text, text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dc.sync_academic_staff_person(text, text, jsonb) TO dc_app;

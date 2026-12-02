-- 0030 교직원 임시 사번 로그인(사용자 지시 2026-12-02): SSO 전 사번 로그인·DeepResume 사번 가입 확인용.
-- Astra 승인(.ai/handoff-db/0030-staff-employee-login/architecture-review.md rev2).
-- 박서준(intg_uid 63044) empNo 63044 → 98123, 김진로(intg_uid local:career_kim) empNo 없음 → 98231. intg_uid 는 바꾸지 않는다(INTG_UID 불변).
-- 사번 정본은 dc.staff.profile->>'empNo' 다(dc.person.profile 은 시드 스냅샷 — 갱신하지 않는다).
-- 새 DB 는 migrate 가 seed 보다 먼저 돈다 → 대상 행이 없으면 건너뛴다(그 DB 에는 임시 사번이 없다. 테스트는 자기 행을 만든다).
-- 행은 있는데 가드(역할·이름·이전 사번)가 어긋나면 조용히 넘어가지 않고 실패한다. 이미 목표 사번이면 건너뛴다(재실행 안전).
-- 롤백(forward-only 관례, 필요 시 수동): 박서준 empNo 를 intg_uid(63044)로 되돌리고 김진로 empNo 키를 지운 뒤(version+1) 인덱스를 DROP.
SET LOCAL lock_timeout = '5s';

DO $$
DECLARE
  t record;
  changed int;
BEGIN
  FOR t IN SELECT * FROM (VALUES
      ('63044', '박서준', '63044', '98123'),
      ('local:career_kim', '김진로', NULL, '98231')) v(uid, name, before_emp, after_emp)
  LOOP
    IF NOT EXISTS (SELECT 1 FROM dc.staff WHERE intg_uid = t.uid) THEN
      RAISE NOTICE '190: staff % not seeded yet, skipped', t.uid;
      CONTINUE;
    END IF;
    IF EXISTS (SELECT 1 FROM dc.staff WHERE intg_uid = t.uid AND profile->>'empNo' = t.after_emp) THEN
      CONTINUE;
    END IF;
    UPDATE dc.staff
       SET profile = jsonb_set(profile, '{empNo}', to_jsonb(t.after_emp)), version = version + 1
     WHERE intg_uid = t.uid AND role_code = 'career' AND profile->>'name' = t.name
       AND profile->>'empNo' IS NOT DISTINCT FROM t.before_emp;
    GET DIAGNOSTICS changed = ROW_COUNT;
    IF changed <> 1 THEN
      RAISE EXCEPTION '190: staff % exists but does not match the expected role/name/empNo guard; resolve manually', t.uid;
    END IF;
  END LOOP;
END $$;

-- 사번 하나로 한 사람을 찾는다 — 중복 사번을 DB 가 막는다. 술어는 IS NOT NULL 이어야
-- 로그인 조회(profile->>'empNo' = $1)가 이 인덱스를 탄다(`profile ? 'empNo'` 술어는 플래너가 함의를 증명하지 못한다).
CREATE UNIQUE INDEX ux_dc_staff_emp_no ON dc.staff ((profile->>'empNo')) WHERE profile->>'empNo' IS NOT NULL;

-- 심리상담센터 연계 상담의뢰서·동의(2026-12-16 사용자 지시 · 0039, Astra 승인 rev 2).
-- 연계 요청 1건 = 의뢰서 1장. 작성 시점 학생 스냅샷 + 상담사 입력값을 referral_form 에, 동의 시각을 consented_at 에 둔다.
-- 이전 연계 행은 의뢰서가 없어 둘 다 NULL 로 남는다(backfill 없음). 새 요청은 API 가 필수로 받는다.
-- 의뢰서는 서명된 서류라 INSERT 이후 바뀌지 않는다 — dc_app 이 표 단위 UPDATE 권한을 가지므로 트리거로 막는다.
-- Rollback(forward-only): 앱을 되돌리면 두 열은 읽히지 않는다. 완전 제거가 필요하면 새 마이그레이션에서
--   DROP TRIGGER psych_referral_form_immutable ON dc.psych_referral; DROP FUNCTION dc.reject_psych_referral_form_change();
--   ALTER TABLE dc.psych_referral DROP COLUMN referral_form, DROP COLUMN consented_at; (CHECK 는 열과 함께 사라진다)
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE dc.psych_referral
  ADD COLUMN referral_form jsonb,
  ADD COLUMN consented_at timestamptz,
  ADD CONSTRAINT psych_referral_form_consent CHECK ((referral_form IS NULL) = (consented_at IS NULL)),
  ADD CONSTRAINT psych_referral_form_object CHECK (referral_form IS NULL OR jsonb_typeof(referral_form) = 'object'),
  ADD CONSTRAINT psych_referral_form_size CHECK (referral_form IS NULL OR octet_length(referral_form::text) <= 32768);

CREATE FUNCTION dc.reject_psych_referral_form_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  IF NEW.referral_form IS DISTINCT FROM OLD.referral_form OR NEW.consented_at IS DISTINCT FROM OLD.consented_at THEN
    RAISE EXCEPTION 'psych_referral referral form is immutable' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER psych_referral_form_immutable BEFORE UPDATE OF referral_form, consented_at ON dc.psych_referral
  FOR EACH ROW EXECUTE FUNCTION dc.reject_psych_referral_form_change();

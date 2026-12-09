-- 대학일자리플러스센터(/plus) 지역청년 회원·로그인 세션(2026-12-09 사용자 지시 · 0037, Astra 승인 rev2).
-- 현행 회원 이관·네이버 로그인을 위해 프로필·동의·비밀번호는 DB 에서 NULL 허용, 일반 가입 API 는 전부 필수로 검증한다.
SET LOCAL lock_timeout='5s';
CREATE TABLE dc.plus_member (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 login_id text NOT NULL UNIQUE CHECK (login_id = lower(btrim(login_id)) AND length(login_id) BETWEEN 3 AND 200),
 password_hash text CHECK (password_hash IS NULL OR password_hash LIKE 'scrypt-v1:%' OR password_hash LIKE 'legacy:%'),
 name text NOT NULL CHECK (length(name) BETWEEN 1 AND 30),
 sex_code text CHECK (sex_code IN ('M','F')),
 birth_date date CHECK (birth_date >= '1900-01-01'),
 phone text CHECK (phone ~ '^01[016789][0-9]{7,8}$'),
 affiliation text CHECK (length(affiliation) BETWEEN 1 AND 50),
 terms_agreed_at timestamptz,
 privacy_agreed_at timestamptz,
 status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','WITHDRAWN')),
 withdrawn_at timestamptz,
 is_operator boolean NOT NULL DEFAULT false,
 legacy_user_no text UNIQUE,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 version integer NOT NULL DEFAULT 1,
 CHECK ((status='WITHDRAWN') = (withdrawn_at IS NOT NULL))
);
CREATE TABLE dc.plus_login_session (
 token_hash text PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
 member_id uuid NOT NULL REFERENCES dc.plus_member(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 expires_at timestamptz NOT NULL DEFAULT now()+interval '8 hours'
);
CREATE INDEX plus_login_session_expiry ON dc.plus_login_session(expires_at);
CREATE INDEX plus_login_session_member ON dc.plus_login_session(member_id);
GRANT SELECT,INSERT,UPDATE ON dc.plus_member TO dc_app;
GRANT SELECT,INSERT,DELETE ON dc.plus_login_session TO dc_app;

# 0037 work-order — 대학일자리플러스센터(/plus) 지역청년 회원가입·로그인 (rev2, Astra 교정 2026-12-09 — rev1 팀장)

## 사용자 지시(원문)
"로그인 기능 구현해 우선 네이버 로그인은 나중에 붙이게 regJoin.do ego로 띄워놨으니까 확인하면서 필요한 입력 데이터들 이랑 폼 추가해봐 회원가입 해볼게"

## 배경
- /plus 는 드림캐치와 별개 시스템(CARE 7+ 없음). 학생·교직원·기업회원 세션과 섞지 않는다.
- 현행 regJoin.do(ego 확인) 입력: 아이디(이메일, 중복확인), 이름(30), 성별(남/여), 생년월일(8자리 yyyymmdd), 휴대폰(01[016789]+7~8자리), 소속기관(50), 약관 2종 필수 동의.
  일반 가입(네이버 연동이 아닌 경우) 비밀번호 + 확인: 6자 이상, 영문·숫자·특수문자 각 1개 이상. 가입 즉시 사용(승인 없음).
- 현행 regLogin: 아이디 + 비밀번호. 운영자(SESSION_REG_OPTR_AUTH_CD='Y')만 GNB 「마이페이지(관리자)」.
- 이메일 인증번호 발송은 메일 인프라가 없어 범위 밖. 네이버 로그인 범위 밖(나중에 컬럼 추가).
- 현행 회원 이관 예정 — legacy 식별자는 NULL 허용 컬럼.

## 재사용
- `backend/app/company_members.py` 의 `password_hash`/`password_matches`(scrypt-v1), `same_site`, `throttle`(dc.company_auth_rate, 버킷 = 경로+호스트 해시)를 import 해서 쓴다. 새 rate 표를 만들지 않는다.
- 세션 패턴(토큰 sha256 저장, httpOnly·SameSite=strict, 8시간)은 기업회원과 같게, 쿠키명 `dc_plus_session`.

## 마이그레이션 203_plus_member.sql (초안)
```sql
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
```
- rev2: 프로필·약관·비밀번호 컬럼은 DB 에서 NULL 허용(현행 이관·네이버 연동 회원 대비). **일반 가입 API 는 전부 필수로 검증**한다(Pydantic). birth_date <= 오늘은 API 에서 검사(CHECK 에 now() 금지).
- password_hash NULL 또는 `legacy:` 는 로그인 불가(password_matches 가 false). 이관 해시 형식은 이관 때 결정.
- login_id 는 서버에서 trim+lower 후 저장.
- 운영자 지정 화면은 다음 단계(회원관리). 로컬 검증은 SQL 로 is_operator 를 켠다.

## API (`backend/app/plus_auth.py`, prefix /api/v1)
| 메서드 | 경로 | 내용 |
|---|---|---|
| GET | /plus/auth/login-id?value= | throttle · 형식 검사 후 `{available}` (현행 regJoinDup 동등) |
| POST | /plus/auth/register | throttle · 검증 후 INSERT ... ON CONFLICT(login_id) DO NOTHING → 없으면 409. 201 |
| POST | /plus/auth/login | throttle · 조회 · 실패 401 동일 문구 · WITHDRAWN 401 · login_id 는 trim+lower 로 조회 · 없는 아이디도 password_matches(…, None) 로 scrypt 1회(타이밍 균일) · 한 트랜잭션에서 해당 회원 기존 세션 + 만료 세션 삭제 후 `secrets.token_urlsafe(32)` 의 sha256 hex INSERT · 쿠키(httpOnly, SameSite=strict, Secure 는 기업회원과 동일 조건, path=/) |
| GET | /plus/auth/me | 세션(expires_at>now()) JOIN 회원(status=ACTIVE)→회원 `{id,loginId,name,affiliation,isOperator}` 없으면 401 |
| POST | /plus/auth/logout | same_site · 세션 삭제 · 쿠키 삭제 204 |
- 422 응답에 비밀번호를 되돌리지 않도록 main.py validation_error 경로 조건에 `/api/v1/plus/auth/` 추가.
- 응답 `Cache-Control: no-store`.

## 프론트(src_plus)
- /login(현행 .login 마크업), /join(현행 항목·약관 원문·검증 문구), 헤더 로그인/로그아웃, 운영자만 「마이페이지(관리자)」. 부팅 시 /plus/auth/me 1회.

## 시험 `backend/tests/test_plus_auth.py`
가입→중복 409(동시 2건 중 1건만 201)→로그인→me→로그아웃→me 401, 대소문자 중복, 422(비밀번호 규칙·생년월일·휴대폰·약관·이름), 422 응답에 비밀번호 없음, 틀린 비밀번호 401.
- 시험 추가(rev2): 만료 세션 me 401, WITHDRAWN 로그인 401, 응답 Cache-Control no-store, cross-site 403.

# 0037 architecture-review — Astra

- 판정: **ASTRA_APPROVED** — work-order **rev2**
- DB 미적용·코드 미구현(리뷰만).

## 교정(rev1→rev2)
1. 이관 전제: sex/birth/phone/affiliation/약관 시각/password_hash 를 NULL 허용으로 바꿨다. 현행 회원·향후 네이버 회원은 이 값이 없을 수 있다. 일반 가입의 필수성은 API 가 보장한다.
2. password_hash 형식 CHECK(`scrypt-v1:` / `legacy:` / NULL) — 평문 오삽입을 막는다. NULL·legacy 는 로그인 불가.
3. login_id CHECK 에 btrim 을 포함했다. UNIQUE 가 소문자 정규화 값 위에 있어 대소문자 중복 경쟁도 DB 가 막는다(ON CONFLICT DO NOTHING → 409).
4. withdrawn_at 추가 + 상태 일치 CHECK. 탈퇴 아이디 재사용은 UNIQUE 로 불가(현행과 같다고 가정, 다르면 업무 결정).
5. 세션: token_hash 형식 CHECK, created_at 추가. /me 는 expires_at>now() AND status=ACTIVE 를 함께 본다. 로그인 시 해당 회원 기존 세션 삭제(세션 고정·누적 방지) + 만료 세션 청소.
6. 없는 아이디도 scrypt 1회 — 열거 타이밍 차 제거. login-id 중복확인은 현행 동등 기능이라 열거 가능하지만 throttle(경로별 30회/15분)로 제한.

## 주요 query ↔ 인덱스
| query | 인덱스 |
|---|---|
| 가입 중복·로그인 `WHERE login_id=$1` | login_id UNIQUE |
| me `session JOIN member WHERE token_hash=$1` | 두 PK |
| 로그인 `DELETE … WHERE member_id=$1 OR expires_at<now()` | session_member, session_expiry |
| throttle | company_auth_rate PK 재사용(버킷=경로+호스트 해시라 /plus 경로와 충돌 없음, 새 표 불필요) |

## 위험·migration
- additive 신규 2테이블, 기존 객체 무변경. 되돌리기: 두 테이블 삭제(세션 먼저).
- 회원 DELETE 권한 없음(탈퇴=상태). FK 기본 NO ACTION — 정상.
- is_operator 변경 이력·관리 화면은 다음 단계(회원관리)에서 append-only 이벤트로 설계.

## 계약 테스트
work-order 시험 목록 + rev2 추가분(만료 세션, WITHDRAWN, no-store, cross-site 403, 동시 가입 1건만 성공).

## Sol 실행 순서
203 SQL → plus_auth.py(company_members import) → main.py 라우터·422 마스킹 → test_plus_auth.py 통과 → src_plus /login·/join·헤더.

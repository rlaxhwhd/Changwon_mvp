# 0031 보완 — migration 195: 컨설팅 신청 「반려」(Deep 7일 자동 반려)

- 판정: **ASTRA_APPROVED — rev2** (2026-12-02)
- rev1 = 팀장 초안(195 SQL + `close_from_deep`·`sync_counselor_open`), rev2 = Astra 교정(§3).
- 확정 SQL: `backend/migrations/195_resume_consult_rejected.sql` — **어떤 DB 에도 적용하지 않았다.** 로컬 `dreamcatch-dev-db` 에서 `BEGIN … ROLLBACK` 실험만 했다(§5).
- 해소하는 위험: `architecture-review.md` 「Amendment 192」 §A-5-1(Deep 7일 마감 뒤 상태값을 몰라 우리 신청이 영원히 `REQUESTED`로 남고 재신청이 막히는 문제).
- 리뷰 근거: `docs/Deep_API_v1.xlsx` v8(「API 목록」 4. 컨설팅·「오류 코드」·「컨설팅 흐름」), 191·192 SQL, 로컬 DB 제약 실측, `resume_consults.py`(팀장 작업본), `deep.py` `consult_closed`·`consultant_statuses`·`consultant_call`·`client`, `src_admin/data/resumeConsults.ts`, `src_v2/pages/jobs/resumeConsults.ts`, 160 `psych_screening_referral_event`(시스템 행위자 선례).

## 1. 사용자 지시와 사실

> 자동으로 상태값 반려상태로 된다고 하네 우리도 똑같이 ui단에 표시해줘

- 사용자 전달(Deep 측 답변): 신청 후 7일 안에 컨설팅하지 않으면 Deep 이 자동으로 「반려」 상태로 바꾼다.
- 문서 v8에는 반려 상태 문자열이 없다. 「컨설팅 흐름」 7행에 따르면 iframe 작업 화면은 **반려·신청취소·되돌리기 버튼을 숨긴다.** 외부 연동 컨설턴트는 반려할 수단이 없으므로 **반려는 Deep 자동 처리뿐**이다(§3-1의 근거).
- `consulting/applications`·`consultant/applications` 응답은 문서상 `{results:[…]}`(최신순)이고 페이지 파라미터가 없다(§6-2 위험).

## 2. 설계 판정 (팀장 초안 1~3)

| # | 초안 | 판정 |
|---|---|---|
| 1 | status CHECK 에 `REJECTED`, event action CHECK 에 `REJECT` 추가(같은 이름으로 DROP/ADD) | **승인.** 자동 생성 이름(`resume_consult_request_status_code_check`·`resume_consult_event_action_check`)이 로컬 실측과 같다. 기존 값의 상위 집합이라 기존 행은 항상 통과한다. 행이 적어 `NOT VALID`+`VALIDATE` 분리가 필요 없다. `resume_consult_closed`가 그대로 `REJECTED ⇒ closed_at 필수`를 강제한다(실험 확인). `ux_resume_consult_open`은 `REQUESTED`만 봐서 반려 뒤 같은 자소서로 재신청할 수 있다(실험 확인). 반려는 업무상 「끝난 신청」이므로 재신청 허용은 사용자 지시(Deep과 똑같이)에 맞는다 |
| 2 | Deep 상태 → `DONE+COMPLETE` / `'반려' 포함 → REJECTED+REJECT`, 조건부 UPDATE … RETURNING 후 이벤트 `ON CONFLICT DO NOTHING`. **REJECT actor = 상담사** | 매핑·멱등성 **승인.** **행위자는 교정**(§3-1) |
| 3 | 상담사 목록 `GET /resume-consults`도 본인 `REQUESTED`가 있으면 Deep 목록을 5초 상한으로 1회 읽고 닫는다. Deep 실패 시 무시. `Depends(connection)` 대신 풀을 짧게 빌림 | **승인.** 학생 `/mine`과 같은 read-repair이며 같은 조건(§A-1 Q3)을 만족한다. 7일 반려는 상담사가 상세를 열지 않는 신청에서 생기므로, 목록에서 닫아야 「반려」가 보인다. 커넥션 미보유 원칙을 지켰다. 「Amendment 192」 §A-1 Q3에서 선택 사항으로 둔 항목을 이번에 채택했다 |

## 3. Astra 교정

### 3-1. REJECT 이력의 행위자 → `NULL`(시스템). SQL·코드 반영함

- 상담사를 행위자로 적으면 append-only 이력에 「상담사가 반려했다」는 **거짓 사실이 영구히 남는다.** 상담사는 반려할 수단이 없다(§1, iframe에서 반려 버튼 숨김). 앞으로 「상담사별 반려 건수」 같은 집계나 감사에서 잘못된 귀속이 된다. COMPLETE는 상담사가 Deep에서 실제로 완료를 누르므로 상담사 행위자가 맞다(192 결정 유지).
- 학생을 행위자로 적는 것은 더 틀리다. 새 「시스템 person」 행을 만드는 것은 「Amendment 192」 Q3의 「시스템 actor를 새로 만들지 않는다」와 충돌한다.
- **선례:** 160 `psych_screening_referral_event`가 `actor_uid` nullable + `CHECK((action='CREATE')=(actor_uid IS NULL))`로 시스템 행위를 표현한다. 같은 방식을 쓴다.
- 195에 추가한 SQL:
  ```sql
  ALTER TABLE dc.resume_consult_event ALTER COLUMN actor_uid DROP NOT NULL;
  ALTER TABLE dc.resume_consult_event ADD CONSTRAINT resume_consult_event_system_actor
   CHECK ((action = 'REJECT') = (actor_uid IS NULL));
  ```
  REQUEST·COMPLETE·CANCEL은 여전히 행위자가 필수다. 기존 행은 모두 actor가 있고 REJECT가 아니므로 통과한다. FK는 NULL이면 검사하지 않는다.
- 코드: `resume_consults.close_from_deep`의 이벤트 INSERT actor를 `None if target[1] == 'REJECT' else row['counselor_uid']`로 바꾸고 docstring을 고쳤다(`py_compile` 통과). 상세 DTO는 `action`·`occurredAt`만 내보내므로 응답 계약은 바뀌지 않는다. `resume_consult_event`를 읽는 다른 코드는 없다(grep: `resume_consults.py`, 테스트뿐).

### 3-2. 남은 필수 코드 항목 (팀장·Sol)

1. **모르는 Deep 상태 관측 로그.** 반려 문자열은 「'반려' 포함」으로 추정했다. 실제 값이 다르면(예: 「기간 만료」) 문제 A-5-1이 조용히 그대로 남는다. `close_from_deep`(또는 호출부)에서 진행 중 신청의 Deep 상태가 `신청 완료`·`컨설팅 중`·`컨설팅 완료`도 아니고 `반려`도 포함하지 않으면 `log.warning`으로 Deep 신청 id·상태 문자열만 남긴다(개인정보 없음). 우리 진행 중 apply id가 Deep 목록에 **없는** 경우도 같은 로그를 남긴다(§6-2). 상태는 바꾸지 않는다(fail-safe).
2. `src_admin/data/resumeConsults.ts`의 `events[].action` 타입에 `'REJECT'`를 추가한다(지금은 `'REQUEST' | 'COMPLETE' | 'CANCEL'`). `npx tsc -b`로 확인한다.
3. 상담사 `/sync`도 `close_from_deep`을 쓰므로 반려를 반영한다. 이미 반영되어 있음을 확인했다.

### 3-3. 권장 (차단 아님)

- **5초 상한의 실제 범위:** `httpx.Timeout(5, connect=5)`는 단계별 상한이다. 401 재시도(최대 2회)와 **토큰이 없을 때의 컨설턴트 로그인·가입**(`_consultant_login`은 `client()` 기본 20초)은 상한 밖이다. 프로세스 재시작 직후 첫 목록 GET은 5초를 넘을 수 있다. 학생 `/mine`의 `token_for`도 같은 성질로 192에서 수용했으므로 차단하지 않는다. 고치려면 `consultant_call(timeout=)`을 `consultant_token_for` → `_consultant_login`까지 넘긴다.
- 반려 알림(학생에게 「반려되어 다시 신청할 수 있습니다」)은 사용자 지시 범위(UI 표시) 밖이라 만들지 않는다. 필요하면 업무 결정 후 별도로 진행한다.
- 상세 본문 노출: `REJECTED`는 `shown = status != 'CANCELLED'` 규칙으로 배정 상담사에게 계속 보인다. 자기에게 배정됐던 신청 사본이므로 수용한다.

## 4. 예상 query와 인덱스

| 경로 | query | 인덱스 | 확인 |
|---|---|---|---|
| 상담사 목록 사전 확인 | `SELECT id,deep_apply_id … WHERE counselor_uid=$1 AND status_code='REQUESTED'` | `ux_resume_consult_open`(부분) + counselor filter, 또는 `ix_resume_consult_counselor` | 로컬 EXPLAIN에서 Index Scan(`ux_resume_consult_open`)을 확인했다. 진행 중 행은 7일 뒤 닫히므로 전체 진행 중 건수에 상한이 있다(대략 신청률 × 7일). 8천 명 규모에서 부분 인덱스로 충분하다 |
| 닫기 | `UPDATE … WHERE id=$1 AND status_code='REQUESTED' RETURNING counselor_uid` (행마다) | PK | 상담사 1명의 진행 중 건수만큼 반복한다. 작아서 묶을 필요가 없다 |
| 이벤트 멱등 | `INSERT … ON CONFLICT DO NOTHING` | `ux_resume_consult_event_action` | 실험에서 두 번째 INSERT가 0행임을 확인했다 |
| 목록 count/page | 192와 같다 | `ix_resume_consult_counselor` | — |
| 상태 필터 `?status=REJECTED` | `counselor_uid=$1 AND status_code=$2` | `ix_resume_consult_counselor` + filter | `STATUSES`에 REJECTED가 추가된 것을 확인했다 |

Deep 호출 수: 상담사 목록 = 진행 중 신청이 있을 때만 `consultant/applications` 1회(실패·지연은 무시). 진행 중 신청이 없으면 0회. 학생 `/mine`은 192와 같다.

## 5. 위험·migration·rollback — 로컬 실험 (2026-12-02, `BEGIN … ROLLBACK`)

로컬 상태: 191·192가 적용돼 있고 `REQUESTED` 1행·이벤트 1행이 있다(193·194는 다른 세션이 이미 적용했다. 195는 이 둘과 독립적이다).

1. 195 전문 성공 → 두 CHECK에 새 값이 들어간 것과 `resume_consult_event_system_actor`가 생긴 것을 확인했다.
2. `REJECTED` + `closed_at NULL` → `resume_consult_closed` 위반. `closed_at=now()`를 함께 쓰면 성공했다.
3. REJECT + actor=상담사 → `resume_consult_event_system_actor` 위반. REJECT + NULL은 성공했고, 두 번째 INSERT는 `ON CONFLICT` 0행이었다.
4. COMPLETE + NULL → 위반(다른 action은 여전히 행위자 필수). `'BOGUS'` 상태 → status CHECK 위반.
5. 반려된 자소서로 새 `REQUESTED` INSERT는 성공했다. 같은 자소서의 두 번째 `REQUESTED`는 `ux_resume_consult_open` 위반이다.
6. REJECT 이벤트 DELETE → `History is append-only`.
7. `ROLLBACK` 뒤 CHECK가 원래 3값으로 돌아가고 `actor_uid`가 NOT NULL로 복원된 것, 행이 `REQUESTED` 1건 그대로인 것을 확인했다.

- 잠금: `ALTER … ADD CONSTRAINT CHECK`·`DROP NOT NULL`은 ACCESS EXCLUSIVE이고 표가 작아 즉시 끝난다. `lock_timeout 3s`. `app.migrate`가 파일 하나를 한 트랜잭션으로 실행하므로 `SET LOCAL`이 유효하다.
- 배포 순서: 195는 191·192 뒤에 적용하고, **코드(`close_from_deep` REJECT 처리)와 함께** 배포한다. 195 없이 새 코드가 반려를 만나면 status CHECK 위반으로 GET이 500이 된다. 반대로 195만 있고 옛 코드면 반려가 반영되지 않을 뿐이다. 따라서 마이그레이션을 먼저 적용하고 코드를 그 뒤에 내는 순서가 안전하다. 서버에 191·192가 아직 없으므로 191·192·195를 같은 배포로 낸다.
- rollback: forward-only다. REJECTED·REJECT(NULL actor) 행이 생긴 뒤 CHECK·NOT NULL을 되돌리면 실패한다. 기능을 꺼야 하면 191 주석대로 `counsel.11` 비활성과 라우터 제거로 처리한다.
- 번호: 193·194는 다른 세션의 미커밋 파일이지만 로컬 `schema_migration`에는 이미 그 이름으로 들어가 있다. 그 세션이 번호를 바꾸면 로컬 이력과 어긋나므로 팀장이 확인한다. 195는 그 둘과 의존성이 없다.

## 6. 남은 위험 (차단 아님)

1. **반려 문자열 미확인.** 「'반려' 포함」은 사용자 전달 기반 추정이다. 지금 Deep 상태 집합(신청 완료·컨설팅 중·컨설팅 완료)에는 이 글자가 없어 오매칭 위험은 낮다. 실제 값이 다르면 §3-2-1의 로그로 드러난다. Deep 측에 정확한 문자열을 문의해 상수 `deep.CONSULT_REJECTED`를 확정하면 좋다.
2. **Deep 목록 페이지네이션.** 문서는 `{results:[…]}` 최신순이고 페이지 파라미터가 없다. 실제로 DRF 페이지네이션이라면 오래된 신청, 즉 바로 **7일 지나 반려된 신청**이 첫 페이지에서 빠질 수 있다. 그러면 그 신청은 우리 쪽에서 계속 `REQUESTED`로 남는다. 학생 쪽은 단건 `GET consulting/applications/<id>`가 있어 대체할 수 있다. 실제 응답에 `next`·`count`가 있는지 Deep 테스트 서버에서 확인한다. §3-2-1의 「목록에 없음」 로그가 이 문제를 감지한다.
3. 상태 반영은 lazy하다. 학생 `/mine`, 상담사 목록·`/sync` 중 하나가 호출돼야 닫힌다. 신청 화면은 `/mine` 결과(`openConsultByResume`)로 버튼을 정하므로 재신청 경로에는 영향이 없다. 다만 `/mine`의 Deep 호출이 실패한 상태에서 신청하면 `create`의 진행 중 검사가 409를 낸다. 다시 열면 해소된다.
4. 경쟁: 같은 신청을 학생 GET과 상담사 GET이 동시에 닫아도 조건부 UPDATE의 행 잠금과 재평가로 한쪽만 RETURNING한다. 이벤트는 1행이다. Deep 상태는 단조(반려된 건은 `not_workable`)이므로 DONE↔REJECTED 뒤집힘은 없다.

## 7. JSON 호환성·계약 테스트 (`backend/tests/test_resume_consults.py`에 추가)

1. **migration 195:** status CHECK가 `REJECTED`를 허용하고 `'BOGUS'`를 거부한다. `REJECTED`+`closed_at NULL`은 거부한다. event `REJECT`+NULL은 허용하고, `REJECT`+상담사와 `COMPLETE`+NULL은 거부한다.
2. **학생 `/mine` 반려:** 가짜 Deep 상태 「반려」 → `status:"REJECTED"`, `closedAt` 있음, version+1, 이벤트 REJECT 1행(actor NULL). 다시 GET하면 Deep 호출 0회, 이벤트 추가 없음.
3. **재신청:** 반려 뒤 같은 자소서로 `POST /resume-consults` → 201, 새 `REQUESTED` 행, 가짜 Deep 신청 호출 1회.
4. **상담사 목록 동기화:** 진행 중 신청이 없으면 Deep 호출 0회. 있으면 1회이고, 「반려」는 목록 항목 `status:"REJECTED"`, 「컨설팅 완료」는 `DONE`(COMPLETE actor=상담사). Deep 오류나 5초 초과(가짜 지연)에도 200이고 상태는 그대로다. 남의 신청은 닫지 않는다(다른 상담사의 진행 중 행이 그대로인지 확인).
5. `?status=REJECTED` → 200, 반려 행만. 모르는 상태는 422.
6. **상담사 `/sync` 반려:** `REJECTED`, 상세 `events`에 `{action:'REJECT'}`.
7. **동시성:** 학생 `/mine`과 상담사 목록을 동시에 호출 → REJECT 이벤트 정확히 1행.
8. 「신청 완료」·「컨설팅 중」·모르는 상태 → `REQUESTED` 유지, 경고 로그 1건(모르는 상태만, 개인정보 없음).
9. 응답 key 집합은 192 rev2와 같다(추가 키 없음). `deep_apply_id`는 어떤 응답에도 없다.

## 8. 실행 순서

1. 팀장이 이 승인을 확인한 뒤 로컬 DB에 195를 적용한다(`app.migrate`).
2. §3-2의 1·2를 반영한다(로그·admin 타입). `close_from_deep` actor 교정은 반영되어 있다.
3. §7 테스트를 추가하고 통과시킨다(기존 실패 4건 제외 관례). `test_deep.py` 회귀, `npx tsc -b`.
4. `npm run docker:up` 후 ego-browser로 확인한다. 진행 중 신청을 Deep(테스트 서버)에서 반려 상태로 만들 수 없으면, 가짜 Deep 또는 로컬에서 `REJECTED`로 닫은 행으로 학생 신청 화면 「반려」 배지·재신청 버튼과 상담사 목록·필터·상세 안내 문구를 확인한다. 상담사 목록에서 Deep 호출이 진행 중 신청이 있을 때만 1회인지 네트워크로 확인하고, 콘솔 오류 0·실패 요청 0을 본다.
5. 서버 배포는 191·192·195와 코드를 함께 낸다(명시 지시가 있을 때만).

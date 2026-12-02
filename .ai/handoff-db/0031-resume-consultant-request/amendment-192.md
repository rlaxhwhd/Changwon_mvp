# 0031 보완 — migration 192: DeepResume 컨설팅 API(v8) 연결 (팀장 2026-12-02)

상태: **ASTRA_APPROVED — rev2** (2026-12-02, `architecture-review.md` 「Amendment 192」). rev1 = 팀장 초안, rev2 = Astra 교정(§2-1·§5). 확정 SQL = `backend/migrations/192_resume_consult_deep_apply.sql` — 어떤 DB 에도 적용하지 않았다(로컬 `BEGIN … ROLLBACK` 실험만).
조건: §2-1 의 코드 교정(이미 반영)과 §5 테스트 통과. Deep 의 7일 마감 뒤 상태값은 Deep 쪽 확인 필요(차단 아님, review §A-5).
191 은 로컬에 적용·미커밋(백업 `_workspace/db-backups/local-before-migrate-20261202042250859.dump`, 행 0). 적용된 191 은 고치지 않고 192 로 보탠다.

## 1. 사용자 지시

> 다시 api_V1 문서 수정했으니까 읽고 작업진행해

`docs/Deep_API_v1.xlsx` v8(2026-12-02)에 **4. 컨설팅** API 가 생겼다.

| Deep API | 토큰 | 요지 |
|---|---|---|
| `POST consultant/auth/signup` · `login` | X-Service-Key | `consultant_id`(외부 서비스 식별자, 1~100자 영숫자 `_.-`), `name`(≤25), `introduction`(필수), `school_code`(선택). 로그인 404 not_registered → 가입. 컨설턴트 토큰은 학생 토큰과 별개 |
| `GET consultants` | 학생 | 같은 서비스 컨설턴트 목록 |
| `POST consulting/applications` `{consultant_id, cover_id}` | 학생 | 201 `{id, status:"신청 완료", …, closing_date(7일), end_date}`. 400 cover_has_no_topic, 404 consultant_not_found. **알림 없음 · 취소 API 없음 · 같은 자소서 중복 신청을 막지 않음** |
| `GET consulting/applications` · `/<id>` | 학생 | 상태 신청 완료 → 컨설팅 중 → 컨설팅 완료, 완료 후 `consulting{summary,rate,topics}` |
| `GET consultant/applications` | 컨설턴트 | 받은 신청 목록(알림이 없으니 외부 서비스가 조회) |
| `POST consultant/applications/<id>/session` `{parent_origin}` | 컨설턴트 | 작업 화면 iframe_url(60초·1회용). 완료하면 Deep 상태가 컨설팅 완료, iframe 이 postMessage `finished`(apply_id) |
| `POST consulting/applications/<id>/result-session` `{parent_origin}` | 학생 | 결과 화면(읽기 전용·PDF). 409 not_done |

## 2. 바뀌는 설계

- **컨설턴트 = 우리 진로취업상담사, `consultant_id` = 사번(`dc.staff.profile.empNo`)**, `school_code`=`changwon.ac.kr`, `introduction` = 프로필 specialty → scope → 「국립창원대학교 진로취업상담사」. 0030 사번 로그인은 학생 API 가 아니라 **컨설턴트 로그인/가입**으로 바꾼다(사용자 0030 의도 「사번 → 자동 가입 → 컨설턴트 권한」과 일치). 신청 때도 서버가 서비스 키로 그 상담사를 컨설턴트로 가입·로그인시킨 뒤 신청한다(상담사가 한 번도 로그인하지 않았어도 신청 가능).
- **신청**: ① 짧은 트랜잭션으로 본인 자소서·사번 있는 career 상담사·진행 중 없음 확인 → 커넥션 반납 ② `jobs.sync_resume` 로 Deep 자소서를 현재 version 으로 ③ 컨설턴트 보장 ④ 학생 토큰으로 Deep 신청 → `apply_id` ⑤ 새 트랜잭션: 자소서 `FOR UPDATE` · 진행 중 재확인 · INSERT(`deep_apply_id` 포함) · 이벤트 REQUEST · 알림(우리 알림은 그대로 — Deep 은 알림을 안 보낸다). ⑤에서 경쟁에 지면 409, 이미 만든 Deep 신청은 취소 API 가 없어 남는다(Deep 쪽 고아 — 상담사 Deep 목록에만 보임).
- **취소 없음**: Deep 에 취소 API 가 없어 학생 취소 API·버튼을 없앤다. `CANCELLED` 값은 191 CHECK 에 남겨 두되 새로 만들지 않는다.
- **완료 = Deep 상태 확인**: 수동 「완료」 버튼(`/complete`)을 없애고 `POST /resume-consults/{id}/sync` — 서버가 컨설턴트 토큰으로 `consultant/applications` 를 읽어 그 신청이 「컨설팅 완료」면 `DONE`+closed_at+version+1+이벤트 COMPLETE(actor=상담사). 상담사 화면은 iframe `finished` 를 받거나 「상태 새로고침」 때 부른다. 학생 `GET /resume-consults/mine` 은 진행 중 행이 있을 때만 학생 토큰 목록 1회로 같은 동기화를 한다(GET 안의 조건부 UPDATE — 멱등).
- **iframe**: 상담사 `POST /resume-consults/{id}/deep-session`(작업 화면), 학생 `POST /resume-consults/{id}/result-session`(DONE 만). parent_origin = 요청 Origin(기존 `jobs.open_interview_results` 와 같은 검사). 우리 DB에는 세션·결과를 남기지 않는다.
- 우리 본문 사본(`resume_content`)은 191 승인대로 유지 — iframe 이 열리지 않을 때의 대체 보기.

### 2-1. Astra 교정 (rev2 — 코드에 반영함)

| # | 교정 | 파일 |
|---|---|---|
| 1 | **신청 전체를 `jobs.resume_lock(resumeId)` 안에서 직렬화**(확인 → `sync_resume` → 컨설턴트 → Deep 신청 → INSERT). 확인과 Deep 신청 사이가 열려 있으면 이중 클릭이 Deep 신청 2건(1건 고아)이 된다. 같은 잠금이라 그 사이 자소서 삭제도 끼지 못한다 | `resume_consults.create` |
| 2 | `resume_lock` 을 **`threading.RLock`** 으로 — 신청이 잠금을 쥔 채 `sync_resume`(같은 잠금)을 부르므로 `Lock` 이면 자기 교착 | `jobs.resume_lock` |
| 3 | `sync_resume` 뒤 `deep_synced_version != version` 이면 **Deep 신청 전에 409**. INSERT 의 `resume_version`·`resume_content`·스냅샷 메타는 **Deep 에 보낸 판(`synced`)** 으로 — ⑤에서 다시 읽은 행은 그 사이 저장된 다른 판일 수 있다. ⑤의 `get_resume(lock=True)` 는 뺐다(삭제는 잠금으로 이미 막혀 있고, 404 로 Deep 고아를 만드는 경로를 없앤다) | `resume_consults.create` |
| 4 | 본문이 비면 Deep 호출 전에 422(`cover_has_no_topic` 왕복 절약). 상담사 조건을 `empNo IS NOT NULL` → 어댑터와 같은 정규식으로 | `resume_consults.create` |
| 5 | INSERT `UniqueViolation` 을 제약 이름으로 구분: `ux_resume_consult_open` → 409, `ux_resume_consult_deep_apply`(Deep 이 같은 id 를 다시 줌) → 502. 두 경우 모두 고아 Deep 신청 id 를 서버 로그에 남긴다(개인정보 없음) | `resume_consults.create` |
| 6 | 학생 `GET /mine` 의 Deep 상태 읽기에 **timeout 5초**(`deep.student_statuses(timeout=)`) — 실패·지연은 삼키고 우리 목록을 그대로 준다 | `resume_consults.my_requests`, `deep.student_statuses` |
| 7 | 상담사 `deep-session` 이 iframe 주소를 받으면 `audit_document(…,'resume_consult',id)` 1행 — Deep 작업 화면이 학생 자소서를 보여 주는 실제 열람 경로다 | `resume_consults.counselor_session` |
| 8 | `deep.consultant_identity` 를 **`role_code='career'` 로 한정** — Deep 컨설턴트는 학생에게 `GET consultants` 로 노출된다. 0030 사번 로그인이 교수·조교·심리·관리자까지 Deep 컨설턴트로 가입시키던 것을 막는다(그들은 `deep.ok=false`) | `deep.consultant_identity` |
| 9 | `main.py` 에 `resume_consults_router` 가 두 번 등록돼 있던 것을 하나로 | `main.py` |

- 학생 취소 없음·`/complete` 제거·`/sync`·`deep-session`·`result-session` 추가는 초안대로 승인. `result-session` 은 우리 상태를 보지 않고 Deep 판정(409 `not_done`)에 맡긴다 — 우리 쪽 동기화가 늦어도 완료 직후 결과를 열 수 있다.
- `deep_apply_id` 는 어떤 응답 DTO 에도 내보내지 않는다. 상담사 화면은 Deep origin 의 `finished` 메시지를 받으면 **현재 보고 있는 신청 id 로** `/sync` 만 부른다(`e.origin` = Deep 프론트 주소, `source='deepresume-interview'` 확인).

## 3. migration `192_resume_consult_deep_apply.sql` (초안)

```sql
SET LOCAL lock_timeout = '3s';
-- Deep 컨설팅 신청 id(v8 consulting/applications 응답 id). 191 에는 행이 없어(로컬만 적용) NOT NULL 로 바로 둔다.
ALTER TABLE dc.resume_consult_request ADD COLUMN deep_apply_id text NOT NULL
  CHECK (deep_apply_id ~ '^[A-Za-z0-9_-]{1,64}$');
ALTER TABLE dc.resume_consult_request ADD CONSTRAINT ux_resume_consult_deep_apply UNIQUE (deep_apply_id);
```

## 4. Astra 에게 묻는 것

1. 191 행이 0 인 전제로 `NOT NULL` 바로 추가가 맞는가(서버 DB 에는 191 이 아직 없다 — 191·192 를 같이 배포).
2. Deep id 형식을 모른다(정수/UUID). CHECK 정규식 범위가 적절한가.
3. GET 안 조건부 동기화 UPDATE 가 허용되는가, 아니면 학생도 POST sync 로 나누는가.
4. ⑤ 경쟁에서 생기는 Deep 고아 신청 처리 — 허용 범위인가.

→ 답은 `architecture-review.md` 「Amendment 192」 §A-1.

## 5. 바뀐 계약 테스트 (`backend/tests/test_resume_consults.py` — 가짜 Deep 서버, dc_app 역할)

work-order §5 의 5(취소)·9(완료) 항목은 **삭제**한다. 나머지는 유지하고 아래를 더한다.

1. **migration 192**: `deep_apply_id` NOT NULL·형식 CHECK(`'12 3'`·`''` 거부, 정수·UUID 허용)·`ux_resume_consult_deep_apply` UNIQUE 존재.
2. **신청 201**: 가짜 Deep 호출 순서 = 자소서 반영(필요할 때만) → 컨설턴트 로그인(404 면 가입) → `consulting/applications`(학생 토큰, `consultant_id`=사번, `cover_id`=`deep_cover_id`). 행의 `deep_apply_id` = Deep 응답 id, `resume_version`=`deep_synced_version`=자소서 version, `resume_content` = Deep 에 보낸 본문. 응답·목록·상세 어디에도 `deepApplyId`/`deep_apply_id` 키 없음.
3. **Deep 실패 시 아무것도 남지 않음**: Deep 신청 502/429/`consultant_not_found`/`cover_has_no_topic` → 각 매핑 코드, 요청·이벤트·알림 0행. Deep 비활성 → 503, Deep 호출 0회.
4. **Deep 호출 전 거절**: 빈 본문 422·사번 없는 career 상담사 422·심리/교수 alias 422·진행 중 409 — 각각 가짜 Deep 의 신청 호출 0회.
5. **동시성**: 같은 자소서로 두 스레드 동시 신청 → 201 하나·409 하나, **가짜 Deep 의 `consulting/applications` 호출 정확히 1회**, 요청 1행.
6. **판 일치**: 가짜 Deep 의 자소서 반영 도중(훅) 학생이 우리 DB 에 다시 저장 → 409, Deep 신청 호출 0회, 요청 0행.
7. **최종 방어**: Deep 신청 성공 뒤 같은 자소서 진행 중 행을 직접 넣어 둔 상태(다중 워커 모사) → 409 + 요청 0행. Deep 이 이미 쓰인 apply id 를 돌려주면 502.
8. **학생 `/mine` 동기화**: 진행 중 행이 없으면 Deep 호출 0회 / 있으면 1회. Deep 상태 「컨설팅 완료」 → `DONE`+`closed_at`+version+1+이벤트 COMPLETE(actor=상담사) 1행. 다시 GET → 이벤트 추가 없음·Deep 호출 0회. Deep 오류·5초 초과(가짜 지연) → 200, 상태 그대로. 「신청 완료」「컨설팅 중」·모르는 상태 → 그대로 `REQUESTED`.
9. **상담사 `/sync`**: 남의 신청 404(Deep 호출 0회). 완료면 DONE, 두 번째 호출은 Deep 호출 없이 같은 응답. 학생 GET 과 상담사 sync 를 동시에 → COMPLETE 이벤트 정확히 1행.
10. **`deep-session`**: Origin 없음·형식 위반 400(Deep 호출 0회), 다른 진로상담사·심리·교수 404, 성공 201 `{iframeUrl}` + `job_access_event(VIEW_DOCUMENT,'resume_consult',id,row_count=1)` 1행, Deep 409 `not_workable` → 409 이고 감사 0행.
11. **`result-session`**: 다른 학생 404, Deep 409 `not_done` → 409, 성공 201 `{iframeUrl}`. 교직원 403.
12. **삭제된 라우트**: `POST /resume-consults/{id}/cancel`·`/complete` → 404/405.
13. **컨설턴트 범위**: `deep.consultant_identity` 가 career 가 아닌 교직원에 403 → 사번 로그인 응답 `deep.ok=false`(우리 로그인은 200).
14. 응답 key 계약: `/mine` 항목·상담사 목록·상세 키 집합은 rev2 그대로(추가 키 금지), `deep-session`·`result-session` 은 `{iframeUrl}` 만.

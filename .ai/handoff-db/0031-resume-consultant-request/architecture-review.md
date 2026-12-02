# 0031 자소서 컨설턴트 컨설팅 신청 — Astra 설계 리뷰

- 판정: **ASTRA_APPROVED**
- 승인 revision: **work-order.md rev2** (2026-12-02)
- 확정 SQL: `backend/migrations/191_resume_consult_request.sql` — 어떤 DB 에도 적용하지 않았다. 로컬 `dreamcatch-dev-db` 에서 `BEGIN … ROLLBACK` 실험만 했다(아래 §4).
- 리뷰 근거: `dc.job_resume`·`job_resume_event`·`notification`·`job_access_event`·`staff`·`menu`/`menu_auth`/`auth_role` 실제 스키마, `jobs.py`(`get_resume`·`update_resume`·`delete_resume`·`apply` 추천 선생님·`audit_document`), `counsel_operations.profiles`, `administration.save_role_menus`, `program_managers.notify_application`, `psych_referrals.listing`, `migrate.py`, `src_admin/components/navConfig.ts`, 마이그레이션 172·174·190.

## 1. §4 질문에 대한 답

### Q1. snapshot 에 자소서 본문 복사 — **복사가 맞다. 단 jsonb 밖의 열로.**
- `job_resume.content` 는 제자리 UPDATE 되고 `job_resume_event` 는 `changed_fields` 만 남긴다 → 신청 시점 본문을 되살릴 곳이 없다. 현재 행을 매번 읽으면 상담사가 보는 글이 학생의 이후 수정에 따라 바뀌어 "무엇을 컨설팅했는가"가 흔들린다. 규칙 2(이벤트 시점 스냅샷)와도 맞다.
- 본문 상한이 `ResumeBody.content max_length=100000` 이다. jsonb 에 넣으면 목록에서 `snapshot->'student'` 만 읽어도 행마다 jsonb 전체가 detoast 된다 → **`resume_content text NOT NULL` 별도 열**(TOAST 외부 저장, 목록 SELECT 에서 빼면 읽지 않음) + **`resume_version bigint NOT NULL`**(현재 version 과 비교해 "수정됨" 표시). snapshot jsonb 는 학생·자소서 메타만(작다).
- 최소 노출: snapshot 에 연락처·주소·성적을 넣지 않는다. **취소된 신청은 상담사 상세에서 본문을 돌려주지 않는다**(`content=null`, 감사도 없음). 이 선택은 업무 의미를 바꾸지 않는 보수적 기본값이다 — 팀장이 반대하면 API 한 줄로 되돌린다.

### Q2. 부분 unique + `job_resume FOR UPDATE` — **충분하다.**
- `jobs.get_resume(lock=True)` 는 `update_resume`·`delete_resume` 와 같은 행 잠금이다 → 신청이 스냅샷을 뜨는 동안 수정·삭제가 끼지 못해 `resume_version`·`resume_content` 가 한 시점으로 일치한다. 같은 자소서 동시 신청은 두 번째가 잠금 대기 후 열린 신청을 보고 409.
- `ux_resume_consult_open` 은 잠금을 빼먹는 미래 경로에 대한 최종 방어 → `UniqueViolation` 을 409 로(`advisor_assignments.assign` 관례). 409 뒤 트랜잭션은 예외로 롤백되므로 savepoint 불필요.
- 취소·완료는 상태 가드(`status_code='REQUESTED'`) 조건 UPDATE 라 학생 취소 vs 상담사 완료 경쟁에서 정확히 하나만 이긴다. 완료만 `expectedVersion` 을 받는다(상담사 화면이 오래된 경우 409). 이벤트 `UNIQUE(request_id, action)` 이 같은 동작 이중 기록을 DB 에서 막는다.
- 멱등 키는 두지 않는다 — 열린 신청 1건 규칙 자체가 이중 클릭 중복을 막는다(두 번째는 409, 화면은 재조회).

### Q3. 열람 감사를 `job_access_event` 로 — **맞다. 기존 `jobs.audit_document` 를 재사용한다.**
- 교직원의 학생 자소서 본문 열람이라는 같은 의미·같은 소유권(채용·자소서 도메인)이고, `target_kind` 에 CHECK 가 없어 `'resume_consult'` 추가에 마이그레이션이 필요 없다. 학생 본인 열람은 기록하지 않는 함수 규약도 그대로다.
- 본문을 실제로 돌려준 응답에만 1행. 404·취소 건은 기록하지 않는다.

### Q4. 메뉴·역할 version·인덱스·권한
- `counsel.11` 은 navConfig `counsel` children 의 **다음 배열 인덱스(11)** 가 맞다(현재 0~10, 089 규약). 프론트는 반드시 배열 끝에 붙인다. sort_order 9 는 진로상담사가 보는 형제(0,1,2,3,4,6,8) 뒤라 마지막에 나온다.
- grant 는 `career` 만. `auth_role.version+1` 은 174 와 같은 이유(열린 메뉴관리 화면의 전체 치환이 새 grant 를 지우지 못하게)로 필요하다. 대상이 한 역할이라 174 의 정렬 `FOR UPDATE` 단계는 생략해도 된다(`UPDATE` 가 같은 행 잠금을 잡는다). 로컬 현재 `career` version=2 → 적용 후 3.
- API 권한은 **메뉴가 아니라 배정(`counselor_uid = 나`)으로** 판정한다. 메뉴는 GNB 노출이고, 역할 변경·메뉴 해제와 무관하게 "나에게 온 신청"만 보인다. 신청 대상은 `role_code='career'` 로 한정(추천 선생님 규칙과 동일).
- 인덱스: §3 표. `resume_id` FK 는 부분 unique 만 있고 전체 인덱스가 없다 — `job_resume` 는 하드 삭제가 없어(소프트 삭제) FK 역방향 검사가 일어나지 않고, 자소서별 이력 조회 경로도 없으므로 의도적으로 생략했다.
- GRANT: 요청 `SELECT, INSERT, UPDATE`(DELETE 없음), 이벤트 `SELECT, INSERT` + 불변 트리거.

## 2. 교정한 설계와 근거 (rev1 → rev2)

| 교정 | 근거 |
|---|---|
| 본문을 `snapshot` 에서 `resume_content`·`resume_version` 열로 분리 | 본문 최대 100,000자. 목록·알림 경로가 본문을 읽지 않게 |
| `snapshot` 모양 CHECK, `id` 형식 CHECK, `status_code DEFAULT 'REQUESTED'` | 앱 버그로 빈 스냅샷·임의 id 저장 방지 |
| 이벤트 `UNIQUE(request_id, action)`, 별도 occurred_at 인덱스 제거 | 직선 수명주기 불변식을 DB 가 지킨다. 요청당 이벤트 ≤2행이라 정렬 인덱스 불필요 |
| POST 에서 `jobs.get_resume(lock=True)` 재사용 | 소유·삭제 판정과 잠금을 기존 한 곳에서(규칙 12) |
| 알림 body 에 학생 이름만, `ON CONFLICT DO NOTHING` | 알림은 불변·장기 보존 — 본문·학번을 넣지 않는다 |
| 상담사 목록 페이지(20건)·status 검증 | `psych_referrals.listing` 관례. 진로상담사 4명에 8천 명 신청이 몰릴 수 있다 |
| 취소 건 본문 비노출·감사 생략 | 개인정보 최소 노출 |
| 상세 `currentResume{changed,deleted}` | 학생이 이후 고치거나 지운 사실만 알리고 현재 본문은 주지 않는다(교직원은 학생 개인 자소서 목록에 접근하지 않는다는 `list_resumes` 규약 유지) |
| `lock_timeout` 3s | 172·174 관례 |

`DB_SCHEMA.md` 변경은 필요 없다(이 저장소의 정본 문서 체계에서 새 테이블 기록은 `DB.md` §8-3 대장 — 팀장 몫, work-order §6-6).

## 3. 예상 주요 query 와 인덱스

| 경로 | query | 인덱스 | 로컬 EXPLAIN |
|---|---|---|---|
| 신청 중복 검사 | `WHERE resume_id=$1 AND status_code='REQUESTED'` | `ux_resume_consult_open` | Index Scan |
| 상담사 목록 | `WHERE counselor_uid=$1 [AND status_code=$2] ORDER BY requested_at DESC,id LIMIT 20 OFFSET` + count | `ix_resume_consult_counselor` | Index Scan(+status Filter) |
| 학생 내 목록 | `WHERE student_uid=$1 ORDER BY requested_at DESC,id` | `ix_resume_consult_student` | Index Only Scan |
| 상세·취소·완료 | `WHERE id=$1` (+`counselor_uid`/`student_uid` 가드) | PK | — |
| 이벤트 | `WHERE request_id=$1` | `ux_resume_consult_event_action` 앞 열 | — |
| 상세 현재 자소서 | `job_resume WHERE id=$1` | `job_resume_pkey` | — |

상태 필터는 인덱스 Filter 로 처리한다. 상담사당 행 수는 수천 건 이하이고 `REQUESTED` 는 최근 행이라 LIMIT 이 일찍 끝난다 — 상태 선두 복합 인덱스는 측정 후 필요할 때만.

## 4. 위험·migration·rollback

- **additive**: 새 테이블 2개 + 메뉴 1행 + grant 1행 + `career` version+1. 기존 테이블 구조 변경 없음. 러너가 한 트랜잭션으로 적용한다.
- **재실행**: 러너가 체크섬으로 1회만 돈다. 메뉴 INSERT 는 `ON CONFLICT DO NOTHING`. 테이블 생성은 재실행 불가지만 러너 밖 수동 재실행은 하지 않는다.
- **seed 순서**: 메뉴·역할 행은 앞선 마이그레이션이 만든다(seed 무관). 새 DB 에서 `auth_role` 에 career 가 없으면 UPDATE 0행 — 실패하지 않는다.
- **배포 시 주의**: 메뉴관리 화면을 열어 둔 관리자는 저장 시 409 → 재조회(의도).
- **rollback**: forward-only. 기능 끄기 = 새 마이그레이션에서 `counsel.11` `is_active=false` + 라우터 제거. 테이블은 남겨도 된다. version 은 되돌리지 않는다.
- **ROLLBACK 실험 결과(로컬)**: 191 전문 실행 성공 → 같은 자소서 두 번째 REQUESTED `ux_resume_consult_open` 위반, `DONE` + `closed_at NULL` `resume_consult_closed` 위반, 같은 이벤트 동작 2회 `ux_resume_consult_event_action` 위반, 이벤트 UPDATE `History is append-only` → `ROLLBACK` 후 `career` version 2 그대로, 테이블 없음 확인.
- **남은 업무 위험(차단 아님, 팀장 확인 권장)**: ① 학생이 자소서를 지우면 카드가 사라져 진행 중 신청을 화면에서 취소할 길이 없다(신청은 상담사가 완료할 때까지 남음). ② 학생 1명이 자소서 여러 개로 같은 상담사에게 여러 건 신청 가능 — 상한이 필요하면 업무 규칙으로 정한다. ③ 상담사 비활성 플래그가 `dc.staff` 에 없어 퇴직 상담사도 선택 목록에 남는다(기존 `/counselor-profiles` 와 같은 한계).

## 5. JSON 호환성 테스트 항목

기존 mock JSON 이 없는 신규 엔티티다. 계약은 work-order §3-2 rev2 의 키 집합이고, 테스트는 work-order §5 의 11개 항목(키 집합 정확 비교·추가 키 금지, 상담사 목록에 본문 키 없음, 취소 건 `content=null` 포함).

## 6. Sol 실행 순서

work-order §6 그대로: 191 로컬 적용(팀장 확인 후) → `resume_consults.py`(기존 `get_resume`·`audit_document` 재사용) → §5 테스트 통과 → 프론트(navConfig 배열 끝, 라우트, 학생 카드·신청 페이지) → `npx tsc -b`·`npm run docker:up`·ego-browser 재측정 → 문서 대장(팀장).

---

# Amendment 192 — DeepResume 컨설팅 API(v8) 연결

- 판정: **ASTRA_APPROVED**
- 승인 revision: **amendment-192.md rev2** (2026-12-02) — 팀장 초안(rev1) + Astra 교정 §2-1
- 확정 SQL: `backend/migrations/192_resume_consult_deep_apply.sql` — 어떤 DB 에도 적용하지 않았다. 로컬 `dreamcatch-dev-db` 에서 `BEGIN … ROLLBACK` 만(§A-4).
- 리뷰 근거: `docs/Deep_API_v1.xlsx` v8 시트 「API 목록」 4. 컨설팅·「요청 필드 상세」·「오류 코드」·「컨설팅 흐름」·「확인 현황」, `backend/app/resume_consults.py`(팀장 초안 13:51), `deep.py` 컨설턴트 함수(L526~), `jobs.py` `resume_lock`·`sync_resume`·`delete_resume`·`ai_draft`·`open_interview_results`, `staff_login.py`, `main.py`, 로컬 191 상태(행 0).

## A-1. §4 질문에 대한 답

### Q1. `NOT NULL` 바로 추가 — **맞다.**
- 로컬 191 행 0, 서버에는 191 이 없다 → 191·192 를 같은 배포로 내면 빈 테이블에 붙는다. 기본값·백필 단계가 필요 없고, 빈 문자열 같은 가짜 기본값을 두는 것보다 안전하다.
- 행이 있는 DB 에 잘못 적용되면 `contains null values` 로 **마이그레이션 전체가 실패**한다(로컬 실험으로 확인) — 조용히 지나가지 않는 fail-closed 다. 별도 가드 DO 블록은 두지 않았다.
- 배포 순서 조건: **191 과 192 를 같은 배포에서 함께 적용**하고, 191 만 먼저 나간 서버에서 행이 생기기 전에 192 를 적용한다. 191 만 단독 배포하지 않는다.

### Q2. id 형식 CHECK — **`^[A-Za-z0-9_-]{1,64}$` 그대로 승인.**
- 문서는 신청 id 타입을 밝히지 않는다(자소서 `cover_id` 는 UUID 라고 명시, 신청 id 는 미명시 — Django 정수 PK 일 가능성이 높다). 정수·UUID(하이픈 포함) 둘 다 통과하고, 공백·`/`·`?`·`.` 은 막아 Deep 경로(`consultant/applications/<id>/session`)에 그대로 넣어도 경로 조작이 안 된다.
- 어댑터 `deep._apply_id` 와 **같은 정규식**이다 — 한쪽만 바꾸지 않도록 SQL 주석에 적었다. text 로 둔다(정수로 고정하면 Deep 이 UUID 로 바꿀 때 마이그레이션이 필요).
- `UNIQUE(deep_apply_id)` 승인: Deep 신청 1건이 우리 신청 2건에 붙는 것을 막고, iframe `finished(apply_id)` 역조회 인덱스를 겸한다.

### Q3. GET 안 조건부 동기화 UPDATE — **허용한다. 학생용 POST sync 로 나누지 않는다.** 조건:
- 외부 원천(Deep)의 이미 일어난 사실을 우리 사본에 맞추는 read-repair 다. 사용자 의도의 상태 변경이 아니고, `WHERE status_code='REQUESTED'` 조건부 UPDATE + `RETURNING` 행에만 이벤트를 쓰므로 몇 번 불러도 결과가 같다(멱등). 학생 GET·상담사 sync 가 겹쳐도 두 번째 UPDATE 는 행 잠금 뒤 조건 재평가로 0행 → COMPLETE 이벤트 1행(`UNIQUE(request_id, action)` 가 이중 방어).
- 진행 중 행이 있을 때만 Deep 1회, **timeout 5초**, Deep 실패·지연은 삼키고 우리 목록을 돌려준다(교정 6). Deep 호출 동안 커넥션을 쥐지 않는다(초안대로).
- 학생에게 POST 를 따로 주면 화면이 GET 뒤 POST 를 또 부르는 2왕복이 되고, 빠뜨리면 완료가 영영 반영되지 않는다 — GET 한 번이 더 단순하다.
- COMPLETE 이벤트 actor = 배정 상담사(Deep 에서 완료를 누른 사람). 시스템 actor 를 새로 만들지 않는다.
- 선택(차단 아님): 상담사 목록 `GET /resume-consults` 에는 동기화가 없어 상담사가 상세를 열거나 「상태 새로고침」 전까지 `REQUESTED` 로 보인다. 필요하면 같은 방식(페이지에 REQUESTED 가 있을 때만 `consultant_statuses` 1회·5초)으로 붙인다.

### Q4. Deep 고아 신청 — **초안의 열린 창은 허용하지 않았고(교정 1), 남는 경로만 허용한다.**
- 초안은 ① 확인과 ④ Deep 신청 사이에 잠금이 없어 **두 번 누르기만 해도** 두 요청이 모두 ①을 통과해 Deep 신청 2건 → 하나는 409·고아가 된다(Deep 은 중복을 막지 않고 취소 API 가 없다). 상담사 Deep 목록에 유령 신청이 쌓이는 흔한 경로라 허용 범위가 아니다 → 신청 전체를 `resume_lock` 으로 직렬화했다. 두 번째 요청은 잠금 뒤 진행 중 행을 보고 Deep 을 부르지 않고 409.
- 초안 ⑤의 `get_resume(lock=True)` 는 그 사이 삭제되면 404 → 고아였다. 삭제는 이제 같은 잠금에 막히고, ⑤ 는 자소서를 다시 읽지 않는다(교정 3).
- **남는 고아 경로(허용, 드묾)**: (a) Deep 이 신청을 만들었지만 응답을 잃음(타임아웃·연결 끊김) → 우리는 502, 학생 재시도 시 Deep 2건. Deep 목록 응답에 `cover_id` 가 없어 우리 쪽에서 안전하게 짝을 찾을 수 없다. (b) ⑤ INSERT 자체의 DB 장애. (c) 워커를 여럿으로 늘린 경우(프로세스 잠금 전제 — `jobs.resume_lock`·Deep 토큰 캐시와 같은 전제, 부분 unique 가 우리 쪽 중복은 막는다).
- 고아는 서버 로그(`resume consult: Deep application … left without our request`)에 Deep id·우리 자소서 id 만 남긴다. 정리는 Deep 운영자(웹 관리자)가 한다 — 운영 메모로 팀장이 Deep 측에 전달.
- 검토 후 기각한 대안: Deep 호출 전에 `PENDING` 예약 행을 먼저 쓰는 방식 — `deep_apply_id` NULL 허용·상태 추가·부분 unique 확장·크래시 후 PENDING 정리 작업이 필요하고, 그래도 (a) 는 못 막는다. 이득 대비 복잡도가 커서 채택하지 않았다.

## A-2. 교정한 설계·코드와 근거

amendment-192.md §2-1 표(9건)가 정본이다. 핵심만:

| 교정 | 근거 |
|---|---|
| 신청 전체 `resume_lock` 직렬화 + `RLock` | 이중 클릭 Deep 고아 제거. `sync_resume` 재진입 시 `Lock` 자기 교착. 호출자 `delete_resume`·`sync_resume` 뿐(graft) — 재진입 허용이 둘의 동작을 바꾸지 않는다 |
| `synced` 판으로 기록, 판 어긋나면 Deep 신청 전 409 | Deep 은 신청 순간 사본을 만든다. 우리 `resume_content` 는 그 사본과 같은 판이어야 상담사 대체 보기가 Deep 화면과 일치한다. `update_resume` 의 DB 저장은 프로세스 잠금 밖이라 ⑤에서 다시 읽으면 다른 판이 된다 |
| `UniqueViolation` 제약별 409/502 + 고아 로그 | Deep id 중복은 경쟁이 아니라 원천 이상 |
| GET 동기화 timeout 5초 | 기본 20초면 Deep 지연이 학생 자소서 홈 로딩을 20초 붙잡는다 |
| `deep-session` 열람 감사 | 상세 GET 감사는 우리 사본 열람만 기록한다. Deep 작업 화면도 같은 학생 자소서를 교직원에게 보여 준다 |
| 컨설턴트 가입을 career 로 한정 | Deep `GET consultants` 는 같은 서비스의 컨설턴트를 학생에게 보여 준다 — 교수·조교·관리자·심리상담사가 「컨설턴트」로 노출되면 안 된다. 0030 사번 로그인의 Deep 연결은 진로상담사만 `ok=true` |
| `main.py` 중복 `include_router` 제거 | 같은 라우트 2벌 등록(OpenAPI operationId 중복) |

`DB_SCHEMA.md` 변경 필요 없음(191 과 같은 이유 — 대장은 `DB.md` §8-3, 팀장 몫).

## A-3. 예상 query 와 인덱스 (191 표에 추가)

| 경로 | query | 인덱스 | 로컬 EXPLAIN(ROLLBACK 안) |
|---|---|---|---|
| iframe `finished(apply_id)` 역조회(필요 시) | `WHERE deep_apply_id=$1` | `ux_resume_consult_deep_apply` | Index Scan |
| 학생 `/mine` 동기화 | `UPDATE … WHERE id=ANY($1) AND status_code='REQUESTED'` | PK | — |
| 상담사 `/sync`·`deep-session` | `WHERE id=$1 AND counselor_uid=$2` | PK | — |
| 신청 진행 중 검사 | 191 그대로(`ux_resume_consult_open`) | — | — |

Deep 호출 수: 신청 1건 = 자소서 반영 0~1 + 컨설턴트 로그인 0~2(캐시) + 신청 1. 학생 자소서 홈 = 진행 중 있을 때만 Deep 목록 1. 상담사 상세 = sync 1(누를 때) + session 1.

## A-4. 위험·migration·rollback

- **additive**: 열 1개 + CHECK + UNIQUE. 191 행 0 전제(§A-1 Q1). `lock_timeout` 3s.
- **ROLLBACK 실험(로컬, 2026-12-02)**: 191 행 0 확인 → `BEGIN; 192 전문` 성공 → 정수 id INSERT 성공, `'12 3'`·`''` 은 `resume_consult_deep_apply_format` 위반, UUID 통과, NULL 은 NOT NULL 위반, `WHERE deep_apply_id=…` Index Scan(`ux_resume_consult_deep_apply`) → `ROLLBACK` 후 열 없음 확인. 별도로 191 모양 행 1건을 넣은 뒤 192 → `contains null values` 실패 → `ROLLBACK`, 행 0 그대로.
- **rollback**: forward-only. 기능 끄기 = 191 주석대로 `counsel.11` 비활성 + 라우터 제거. 열은 남긴다.
- **CANCELLED**: 191 CHECK 에 남는다. 새로 만들지 않는다. 상담사 목록 `?status=CANCELLED` 는 0건으로 유효(422 아님).

## A-5. 남은 위험 (차단 아님 — 팀장 확인)

1. **Deep 7일 마감 뒤 상태 미상**: 문서는 「마감은 신청 후 7일 이내」, 세션 409 `not_workable` 은 「신청 완료·컨설팅 중·컨설팅 완료가 아닌 상태」가 있음을 암시하지만 값(마감·반려 등)을 밝히지 않는다. 지금 코드는 「컨설팅 완료」만 반영하므로, Deep 에서 마감·반려된 신청은 우리 쪽에 **영원히 `REQUESTED`** 로 남고 `ux_resume_consult_open` 때문에 **그 자소서로 다시 신청할 수 없다**. Deep 에 마감 후 상태값을 확인한 뒤, 그 값을 우리 `CANCELLED`(또는 새 코드)로 닫는 규칙을 정한다 — 업무 의미(학생 재신청 허용 여부) 선택이므로 임의로 매핑하지 않았다.
2. `ai_draft` 의 `deep.write_ai`(save=true)는 `resume_lock` 밖에서 Deep 자소서를 고친다 — 신청과 정확히 겹치면 Deep 사본이 AI 초안 판, 우리 `resume_content` 가 직전 판일 수 있다. 상담사가 보는 정본은 Deep iframe 이고 우리 사본은 대체 보기라 수용.
3. 학생이 진행 중 신청이 있는 자소서를 지우면 우리 삭제는 확정되지만 Deep `DELETE covers` 가 400(진행 중 컨설팅) → `deepSync FAILED` 메시지가 학생에게 보인다. Deep 사본 컨설팅은 계속된다. 문구 조정은 프론트 몫.
4. `/counselor-profiles` 는 사번 없는 진로상담사도 보여 준다 → 그 상담사를 고르면 422. 운영에서 진로상담사 전원 사번 등록이 전제(0030).
5. 상담사 사번이 바뀌면 Deep 컨설턴트가 달라져 이전 신청의 `/sync`·`deep-session` 이 Deep 404 가 된다. 사번은 불변 전제.

## A-6. JSON 호환성 테스트 항목

amendment-192.md §5 (14개). 신규 엔티티라 mock JSON 은 없고, rev2 DTO 키 집합 + `{iframeUrl}` 을 정확 비교한다. `deep_apply_id` 는 어떤 응답에도 없어야 한다.

## A-7. Sol(또는 팀장) 실행 순서

1. 192 를 로컬 DB 에 적용(`app.migrate`) — 팀장이 이 승인을 확인한 뒤. 191 이 이미 적용된 로컬은 192 만 적용된다(행 0 확인 후).
2. 코드 교정은 이미 반영됨(`resume_consults.py`·`jobs.resume_lock`·`deep.consultant_identity`·`deep.student_statuses`·`main.py`) — `python -m py_compile` 만 확인했고 테스트는 돌리지 않았다(테스트 DB 기동이 192 를 적용하므로 승인 전에는 실행하지 않음).
3. `test_resume_consults.py` 를 amendment §5 로 맞추고 통과(기존 실패 4건 제외 관례). `test_staff_login.py`·`test_deep.py` 회귀.
4. 프론트: 학생 취소 버튼 제거, 완료 건 「결과 보기」(result-session iframe), 상담사 상세 Deep iframe + `finished` 수신 시 `/sync` + 「상태 새로고침」. `npx tsc -b`.
5. `npm run docker:up` → ego-browser: 학생 `20262324` 신청 → 진로상담사 알림·상세 iframe·완료 → 학생 결과 iframe. 콘솔 오류 0·실패 요청 0, `/mine` 의 Deep 호출이 진행 중 있을 때만 1회인지 네트워크로 확인.
6. 191·192 는 같은 배포로만 나간다. Deep 7일 마감 상태값 확인(A-5-1)은 Deep 측 문의.

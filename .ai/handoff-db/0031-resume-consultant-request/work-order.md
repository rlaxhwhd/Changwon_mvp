# 0031 자소서 컨설턴트 컨설팅 신청 (팀장 작성 2026-12-02)

상태: **ASTRA_APPROVED — rev2** (2026-12-02, `architecture-review.md`). 확정 SQL = `backend/migrations/191_resume_consult_request.sql`(어떤 DB 에도 아직 적용하지 않았다 — 로컬 ROLLBACK 실험만).
rev2 변경: 본문을 jsonb 에서 분리(`resume_content`·`resume_version` 열), id 형식 CHECK, 이벤트 `(request_id, action)` UNIQUE, 취소 건 본문 비노출, API 세부(§3-2), 계약 테스트(§5), 실행 순서(§6).

## 1. 사용자 지시 (2026-12-02)

> 학생이 자소서 컨설팅에서 지금 ai컨설팅만 있는데 자소서 카드에 컨설턴트 컨설팅 버튼 추가하고 눌렀을 때 신청페이지 하나 만들고
> 이건 상담사 목록중에 1명 선택하면 상담사에게 알림도 가고 컨설팅 페이지 가면 자소서 iframe이 열리는거지

Deep 문서(v1·V2·v3·v7)에는 상담사가 학생 자소서를 여는 iframe·컨설팅 기록 API 가 없다(iframe 은 본인 면접·면접 결과뿐).
사용자 선택 **A안**: 신청·상담사 선택·알림·상담사 컨설팅 페이지를 지금 만들고, 컨설팅 페이지에는 **우리 DB 자소서**를 보여 준다. Deep iframe 자리는 API 가 나오면 끼운다.
0030 확정: **컨설팅 기록(의견)은 우리 DB에 저장하지 않는다** — 이 작업은 신청과 상태만 저장한다.

## 2. 확인한 사실

| 항목 | 값 |
|---|---|
| 자소서 | `dc.job_resume`(id text, student_uid, title, company_text, job_type_text, position_text, category_code, content, version, deleted_at) + append-only `job_resume_event` |
| 상담사 목록 | `GET /counselor-profiles`(학생도 읽음, career·psych). 채용 지원 「추천 선생님」은 `role_code='career'` 만 고른다(`jobs.py:1013`) → 같은 규칙 |
| 알림 | `dc.notification(recipient_uid, source_kind, source_id, tone∈{counsel,roadmap,diagnosis,job,program}, title, body, route)` UNIQUE(recipient,source_kind,source_id), 불변. 예: `program_managers.notify_application` |
| 열람 감사 | `dc.job_access_event(actor_uid, action∈{EXPORT_CSV,VIEW_DOCUMENT}, target_kind, target_id, filter_hash, row_count)` — 교직원이 자소서 본문을 볼 때 쓴다 |
| 메뉴 | `dc.menu`/`dc.menu_auth`, 코드 = navConfig 배열 인덱스(089). 상담 관리 하위 마지막이 `counsel.10` → 새 메뉴 `counsel.11` |

## 3. 설계

### 3-1. migration `191_resume_consult_request.sql`

> **rev2 — 정본은 `backend/migrations/191_resume_consult_request.sql` 파일이다.** 아래 rev1 초안과 다른 점:
> - `snapshot` 에서 자소서 본문을 빼고 `resume_content text NOT NULL`·`resume_version bigint NOT NULL` 열로 분리(본문 최대 100,000자 — 목록 조회가 본문을 detoast 하지 않게).
> - `snapshot` 모양 CHECK(`object` + `student`·`resume` 키), `id ~ '^rcr_[0-9a-f]{12}$'`, `status_code DEFAULT 'REQUESTED'`.
> - 이벤트는 `UNIQUE(request_id, action)`(직선 수명주기라 동작당 1회) — 별도 `(request_id, occurred_at)` 인덱스는 뺐다(이 UNIQUE 가 FK·조회를 받는다).
> - `lock_timeout` 3s(174 관례).

```sql
-- rev1 초안(참고용, 적용 금지)
SET LOCAL lock_timeout = '5s';

CREATE TABLE dc.resume_consult_request (
 id             text PRIMARY KEY,                                  -- 'rcr_' + 12 hex
 resume_id      text NOT NULL REFERENCES dc.job_resume(id),
 student_uid    text NOT NULL REFERENCES dc.student(intg_uid),
 counselor_uid  text NOT NULL REFERENCES dc.staff(intg_uid),
 status_code    text NOT NULL CHECK(status_code IN ('REQUESTED','DONE','CANCELLED')),
 message        text NOT NULL DEFAULT '' CHECK(length(message) <= 1000),
 snapshot       jsonb NOT NULL,   -- 신청 시점 학생(이름·학번·학과·학년)·자소서(제목·기업·직종·직무·분야·본문·version)
 requested_at   timestamptz NOT NULL DEFAULT now(),
 closed_at      timestamptz,
 version        bigint NOT NULL DEFAULT 1 CHECK(version > 0),
 CHECK((status_code = 'REQUESTED') = (closed_at IS NULL))
);
-- 한 자소서에 진행 중 신청은 하나.
CREATE UNIQUE INDEX ux_resume_consult_open ON dc.resume_consult_request(resume_id) WHERE status_code = 'REQUESTED';
CREATE INDEX ix_resume_consult_counselor ON dc.resume_consult_request(counselor_uid, requested_at DESC, id);
CREATE INDEX ix_resume_consult_student ON dc.resume_consult_request(student_uid, requested_at DESC, id);

CREATE TABLE dc.resume_consult_event (
 id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 request_id  text NOT NULL REFERENCES dc.resume_consult_request(id),
 action      text NOT NULL CHECK(action IN ('REQUEST','COMPLETE','CANCEL')),
 actor_uid   text NOT NULL REFERENCES dc.person(intg_uid),
 occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_resume_consult_event_request ON dc.resume_consult_event(request_id, occurred_at);
CREATE TRIGGER resume_consult_event_immutable BEFORE UPDATE OR DELETE ON dc.resume_consult_event
 FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();

GRANT SELECT, INSERT, UPDATE ON dc.resume_consult_request TO dc_app;
GRANT SELECT, INSERT ON dc.resume_consult_event TO dc_app;

-- 상담 관리 > 자소서 컨설팅(진로취업상담사). 174 와 같이 역할 version 을 올린다.
INSERT INTO dc.menu(menu_code,parent_code,portal,label,route,sort_order) VALUES
 ('counsel.11','counsel','admin','자소서 컨설팅','/counsel/resume-consults',9) ON CONFLICT DO NOTHING;
INSERT INTO dc.menu_auth(menu_code,role_code) VALUES ('counsel.11','career') ON CONFLICT DO NOTHING;
UPDATE dc.auth_role SET version = version + 1 WHERE role_code = 'career';
```

- 컨설팅 의견 컬럼 없음(사용자 확정: 우리 쪽에 저장하지 않음).
- 상태는 코드만 저장, 라벨은 화면(규칙 4).

### 3-2. API (`backend/app/resume_consults.py` 신규)

| 메서드·경로 | 누가 | 동작 |
|---|---|---|
| `GET /resume-consults/mine` | 학생 | 내 신청 목록(최신순): id, resumeId, counselor{id,name}, status, requestedAt, closedAt |
| `POST /resume-consults` `{resumeId, counselorId, message}` | 학생 | 내 자소서(삭제 안 됨)·`role_code='career'` 상담사만. 자소서 `FOR UPDATE` 후 진행 중 신청 있으면 409(부분 unique 경쟁도 409). 요청 행 + event REQUEST + 상담사 알림(`source_kind='RESUME_CONSULT'`, source_id=요청 id, tone `job`, route `/counsel/resume-consults/{id}`) 한 트랜잭션 |
| `POST /resume-consults/{id}/cancel` | 학생 본인 | REQUESTED 만 → CANCELLED, closed_at, version+1, event CANCEL |
| `GET /resume-consults` `?status=` | 진로취업상담사 | **본인에게 온 신청만**(counselor_uid=나). 목록에는 본문 없이 학생·자소서 제목만 |
| `GET /resume-consults/{id}` | 배정 상담사 | snapshot(본문 포함) + 학생이 지금 자소서를 고쳤는지(현재 version ≠ snapshot version). `job_access_event(VIEW_DOCUMENT, target_kind='resume_consult', target_id=id, row_count=1)` 기록 |
| `POST /resume-consults/{id}/complete` `{expectedVersion}` | 배정 상담사 | REQUESTED 만 → DONE, 낙관적 잠금, event COMPLETE |

- 다른 상담사·교수·조교·심리상담사는 403/404(존재 여부를 드러내지 않게 404).
- 학생 완료 알림은 이번 범위 밖(지시에 없음).

#### rev2 API 교정 (Astra)

- **신청(POST)** 한 트랜잭션 순서: ① `user.kind=='STUDENT'` 아니면 403 → ② `jobs.get_resume(conn, user, resumeId, lock=True)` 재사용(본인·미삭제 아니면 404, 행 잠금이 자소서 수정·삭제와 직렬화) → ③ 상담사 `p.alias=%s AND s.role_code='career'`(`jobs.py` 추천 선생님 쿼리와 같은 규칙, 표시명 `COALESCE(profile->>'displayName', p.name)`) 없으면 422 → ④ `ux_resume_consult_open` 조회로 진행 중이면 409 → ⑤ INSERT(`'rcr_'+uuid4().hex[:12]`, snapshot, `resume_version`=잠근 행 version, `resume_content`=잠근 행 content) — `UniqueViolation` 은 409 로 변환 → ⑥ 이벤트 REQUEST → ⑦ 알림 `INSERT … ON CONFLICT DO NOTHING`(`recipient_uid`=상담사, `source_kind='RESUME_CONSULT'`, `source_id`=요청 id, tone `job`, title 「새 자소서 컨설팅 신청」, body 에 학생 이름만(본문·학번 넣지 않음), route `/counsel/resume-consults/{id}`).
- body 모델: `extra='forbid'`, `str_strip_whitespace`, `message` max 1000(DB CHECK 와 같음), `counselorId` = 상담사 **alias**(`/counselor-profiles` 의 `id`). 학생·상담사 intg_uid 를 응답에 내보내지 않는다.
- **snapshot 키**: `student{studentNo,name,major,grade,collegeCode,deptCode}`, `resume{title,company,jobType,position,categoryCode}`, `counselorName`. 연락처·주소·성적은 넣지 않는다(최소 노출).
- **취소(학생)**: `SELECT … FOR UPDATE` 로 본인 건 확인(아니면 404) → `REQUESTED` 아니면 409 → `status_code='CANCELLED', closed_at=now(), version=version+1` + 이벤트 CANCEL. expectedVersion 은 받지 않는다(상태 가드로 충분).
- **완료(상담사)**: `UPDATE … SET status_code='DONE', closed_at=now(), version=version+1 WHERE id=%s AND counselor_uid=%s AND status_code='REQUESTED' AND version=%s RETURNING *` — 0행이면 본인 건 아님 404 / 그 외 409 로 구분해 응답. 이벤트 COMPLETE.
- **상담사 목록**: `require_staff` + `counselor_uid = 나` 고정. `?status=`(REQUESTED·DONE·CANCELLED 검증, 422) `&page=`(20건, psych-referrals 관례) → `{items,totalCount,page}`. 항목: `id,status,requestedAt,closedAt,student{name,studentNo,major,grade},resume{title,company,position},message` — **본문(`resume_content`)은 SELECT 하지 않는다.**
- **상담사 상세**: `counselor_uid = 나` 아니면 404(학생·다른 교직원 동일). 응답에 `resumeVersion`, `currentResume{changed: 현재 version ≠ resume_version, deleted: deleted_at IS NOT NULL}`, `content`, `events[{action,at}]`, `version`. **`CANCELLED` 이면 `content=null` 이고 열람 감사도 남기지 않는다**(취소된 신청의 본문은 상담사에게 다시 보여 주지 않는다 — 개인정보 최소 노출). 본문을 돌려줄 때만 `jobs.audit_document(conn, user, 'resume_consult', id)` 1행.
- **학생 내 목록**: `id,resumeId,status,requestedAt,closedAt,version,counselor{id(alias),name},resume{title}` — `resume_content` 미포함.
- 학생이 자소서를 삭제해도 진행 중 신청은 그대로 남고 상담사는 신청 시점 본문을 본다(팀장 가정 유지, `delete_resume` 는 건드리지 않는다). 상세의 `currentResume.deleted=true` 로 표시한다.

### 3-3. 화면

- 학생 `/jobs/home/cover` 카드: 「컨설턴트 컨설팅」 버튼(진행 중이면 「컨설턴트 신청됨」) → `/jobs/home/cover/consultant?resumeId=` 신청 페이지(자소서 요약, 진로취업상담사 카드 목록 1명 선택, 요청 메모, 신청/진행 중 신청 취소).
- 교직원 `/counsel/resume-consults` 목록 + `/counsel/resume-consults/:id` 상세(학생·자소서 본문, 「DeepResume 컨설팅 화면 — API 준비 중」 자리, 「컨설팅 완료」).

## 4. Astra 에게 묻는 것

1. snapshot 에 자소서 본문을 복사하는 것이 맞는가(현재 자소서를 매번 읽는 대안 대비). 학생이 자소서를 삭제해도 상담사는 신청 시점 본문을 봐야 한다는 가정.
2. 진행 중 1건 부분 unique + `job_resume FOR UPDATE` 직렬화가 충분한가.
3. 열람 감사를 `job_access_event` 로 남기는 것이 맞는가.
4. 메뉴·역할 version 처리, 인덱스, 권한.

→ 답은 `architecture-review.md` §1.

## 5. 계약 테스트 (`backend/tests/test_resume_consults.py`, dc_app 역할로 실행 — 기존 `*_as_app_role` 관례)

1. 마이그레이션: 두 테이블·제약 존재, 이벤트 UPDATE/DELETE → SQLSTATE 55000, dc_app 은 요청 DELETE 권한 없음.
2. 신청 201: 요청 1행(`REQUESTED`, `resume_version`=자소서 version, `resume_content`=본문, snapshot 키 집합), 이벤트 REQUEST 1행, 상담사 알림 1행(`RESUME_CONSULT`/`job`/route), 상담사 `GET /notifications` 에 보임. 알림 body 에 자소서 본문·학번 없음.
3. 422: 심리상담사·교수 alias, 없는 alias, message 1001자. 404: 다른 학생 자소서, 삭제된 자소서. 403: 교직원이 신청.
4. 409: 같은 자소서 진행 중 재신청. 취소 후 재신청은 201. **동시성**: 두 연결이 같은 자소서로 동시에 신청 → 정확히 201 하나·409 하나, 요청 1행.
5. 취소: 본인 → `CANCELLED`, `closed_at`, version+1, 이벤트 CANCEL. 다른 학생 → 404. 두 번째 취소·완료 후 취소 → 409.
6. 상담사 목록: 본인에게 온 것만(다른 진로상담사 0건), 항목에 `content`/`resumeContent` 키 없음, status 필터·잘못된 status 422, 페이지.
7. 상세: 배정 상담사 200 + `job_access_event(VIEW_DOCUMENT,'resume_consult',id,row_count=1)` 1행. 다른 진로상담사·심리상담사·교수·학생 → 404, 감사 행 없음. `CANCELLED` → `content=null`, 감사 행 없음.
8. 신청 후 학생이 자소서 수정 → 상세 `content`=신청 시점 본문, `currentResume.changed=true`. 삭제 → `currentResume.deleted=true`, 상세 여전히 200.
9. 완료: 틀린 expectedVersion 409, 이미 닫힌 건 409, 성공 시 `DONE`+이벤트 COMPLETE, 그 뒤 학생 취소 409.
10. 메뉴: 진로상담사 `/metadata` 에 `counsel.11`, 심리상담사에는 없음. 191 이전 version 으로 `PUT /system/auth-roles/career/menus` → 409.
11. 응답 key·타입 계약: `/resume-consults/mine` 항목, 상담사 목록 `{items,totalCount,page}` 항목, 상세 — 위 §3-2 rev2 키 집합을 정확히 비교(추가 키 금지).

## 6. Sol 실행 순서

1. 191 을 로컬 DB 에 적용(`app.migrate`) — 팀장이 이 승인을 확인한 뒤.
2. `backend/app/resume_consults.py` + 라우터 등록(§3-2 rev2). `jobs.get_resume`·`jobs.audit_document` 재사용, 새 헬퍼 복제 금지.
3. §5 테스트 작성·통과(기존 실패 4건 제외 관례 유지).
4. 프론트: `src_admin/components/navConfig.ts` counsel children **배열 끝(인덱스 11)** 에 「자소서 컨설팅」 추가, `App.tsx` 라우트 2개, 데이터 모듈(동기 셀렉터·쓰기 `await`+실패 표시). 학생 `/jobs/home/cover` 카드 버튼 + 신청 페이지.
5. `npx tsc -b`, `npm run docker:up`, ego-browser 로 학생 `20262324` 신청 → 진로상담사 알림·목록·상세·완료, 콘솔 오류 0·실패 요청 0·중복 호출 확인.
6. `DB.md` §8-3 이관 대장·`CLAUDE.md` 이벤트 표에 한 줄(팀장).

# 0038 work-order — 대학일자리플러스센터(/plus) 게시판·프로그램·후기·배너·팝업·회원관리 (rev2 Astra 교정본)

## 사용자 지시(원문)
"오케이 그러면 이제 세부 하위페이지들 기능 구현해 디자인도 동일하게 그리고 링크들도 다 걸어주고 딥인터뷰나 딥레주메는 우선 기능구현하지말아봐" /
"회원관리나 하위페이지들 왜 기능구현 안해놨어"

## 배경(현행 대플센터에서 확인, 2026-12-09 ego 읽기 전용 수집)
- 게시판 3종: 공지사항(BD 42) · 홍보게시판(44) · 채용정보(45). 목록(번호·제목·작성자·작성일·조회수, 검색 제목/작성자/내용, 10건 페이징), 상세(제목·작성자·등록일·조회수·첨부·본문 HTML·이전글/다음글), 관리자 등록·수정·삭제. 본문은 편집기 HTML. 채용정보는 고용24 공고 링크로 보낸다.
- 프로그램 참여후기: 일반 로그인 회원이 등록(제목·프로그램명·본문·첨부) → 상태 신청(0001)→관리자 승인(0002)/미승인(0003). 공개 목록은 승인 건만, 「내가 등록한 후기」 탭은 본인 전체. 관리자는 목록 검색·일괄 삭제·승인·미승인.
- 진로·취업프로그램: 카드 목록(12건/쪽, 종료임박순·인기순·최신순, 총 N개), 카드=상태배지(모집중/모집완료)·썸네일·제목·모집기간·진행기간·모집인원. 상세=썸네일·제목·모집기간·진행기간·모집인원(신청수 / 정원)·구분·교육방법·운영장소·세부내용(HTML)·신청 버튼. 관리자: 프로그램 등록(진행여부·구분 5종[자격증교육/직무교육/취업소양교육/행사/공모전]·모집제목·교육방법[오프라인/온라인]·회차별 일정·세부내용·썸네일·첨부)·수정·삭제·신청자·수료 처리. 관리자 목록 열: 번호·교육방법·모집제목·총회차·모집인원·신청인원·수료인원·운영상태·등록일.
- 배너관리: 순서·미리보기·이미지 업로드·제목·링크URL, 항목추가·저장·삭제(최대 5개 노출). 팝업관리: 번호·제목·위치·등록일·상태·관리 + 등록.
- 회원관리: 번호·아이디·이름·성별·생년월일·휴대폰·소속기관·가입일·관리자·관리승인(운영자 지정/해제). 검색 아이디/이름/휴대폰/성별.
- 이 시스템은 CARE 7+ 와 별개. 학생·교직원·기업회원 세션과 섞지 않는다(plus_member 세션만). 현행 이관 예정 → legacy 식별자 NULL 허용 컬럼.
- DeepResume/DeepInterview 는 이번 범위 밖(준비 중 유지).

## 설계 결정 (rev2)
1. **파일은 /plus 전용 `dc.plus_file`** — 기존 `dc.file_object`·`files.store/claim/get_file/discard` 는 CARE 용(`owner_kind`/`slot` CHECK, `uploaded_by`=intg_uid)이라 호출하지 않는다. 재사용하는 것은 `files.location/safe_name/extension/read_body/ALLOWED 확장자 집합/CONTENT_TYPES`, `upload_security.validate_content` 뿐이다. `files.py` 의 `ALLOWED`·`store` 는 수정하지 않는다(plus 용 `plus_files.py` 신설). 다운로드는 API 스트리밍.
2. **게시판 4종(공지·홍보·채용·후기)은 한 테이블 `dc.plus_post`**.
3. 본문은 서버에서 `html_security.clean_html` 로 정제해 저장한다. 추가 규칙: ① 정제 후 길이 상한(DB CHECK 1,000,000자) — `safe_image_url` 이 최대 2MB 의 `data:` 이미지를 허용하므로 편집기는 이미지를 `/plus/files`(purpose=IMAGE) 업로드 후 내부 경로로 삽입한다. ② **운영자가 아닌 회원이 쓴 본문(후기)의 `<img src>` 는 `/api/v1/plus/files/` 내부 경로만 허용**(외부 추적 픽셀·`data:` 차단).
4. 프로그램은 회차(`plus_program_round`)가 모집·진행 기간·정원을 가진다. 신청은 회차 단위. 정원 초과 방지는 회차 행 `FOR UPDATE` 후 신청 수 비교.
5. 조회수는 **별도 `POST …/hit`** 로 올린다(상세 GET 은 읽기 전용·`no-store`). 운영자·작성자 본인은 올리지 않는다.
6. 운영자 판정은 `dc.plus_member.is_operator` — 요청마다 DB 에서 다시 읽으므로 해제는 즉시 반영된다. 운영자 지정·해제·후기 승인·수료·삭제 등 특권 행위는 `dc.plus_admin_event` 에 append-only 로 남긴다(0037 에서 미룬 항목).
7. "오늘" 판정은 전부 KST: `(now() AT TIME ZONE 'Asia/Seoul')::date`. `CURRENT_DATE`·파이썬 `date.today()` 금지(DB·컨테이너 시간대 UTC 일 수 있음).
8. 공개 판정: 프로그램 = `state='ACTIVE' AND operating`, 게시글 = `state='ACTIVE'`(후기는 + `review_state='APPROVED'`, 작성자·운영자는 예외).

## 마이그레이션 204_plus_boards_programs.sql (rev2)
```sql
SET LOCAL lock_timeout='5s';

CREATE TABLE dc.plus_file (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 owner_kind text NOT NULL CHECK (owner_kind IN ('POST','PROGRAM','BANNER','POPUP')),
 purpose text NOT NULL CHECK (purpose IN ('ATTACHMENT','IMAGE')),
 owner_id bigint,
 original_name text NOT NULL CHECK (length(original_name) BETWEEN 1 AND 200),
 content_type text NOT NULL CHECK (length(content_type) <= 100),
 byte_size integer NOT NULL CHECK (byte_size > 0),
 checksum text NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
 uploaded_by uuid NOT NULL REFERENCES dc.plus_member(id),
 state text NOT NULL DEFAULT 'READY' CHECK (state IN ('READY','DELETED')),
 created_at timestamptz NOT NULL DEFAULT now(),
 deleted_at timestamptz,
 CHECK ((state='DELETED') = (deleted_at IS NOT NULL)),
 CHECK (owner_kind NOT IN ('BANNER','POPUP') OR purpose='IMAGE')
);
CREATE INDEX plus_file_owner ON dc.plus_file(owner_kind, owner_id, created_at, id) WHERE owner_id IS NOT NULL AND state='READY';
CREATE INDEX plus_file_orphan ON dc.plus_file(uploaded_by, created_at) WHERE owner_id IS NULL AND state='READY';

CREATE TABLE dc.plus_post (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 board_code text NOT NULL CHECK (board_code IN ('NOTICE','PROMO','JOBS','REVIEW')),
 title text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
 body_html text NOT NULL DEFAULT '' CHECK (length(body_html) <= 1000000),
 writer_id uuid REFERENCES dc.plus_member(id),
 writer_name text NOT NULL CHECK (length(writer_name) BETWEEN 1 AND 30),
 program_name text CHECK (program_name IS NULL OR length(program_name) BETWEEN 1 AND 200),
 external_url text CHECK (external_url IS NULL OR (external_url ~ '^https?://[^[:space:]]+$' AND length(external_url) <= 500)),
 review_state text CHECK (review_state IN ('REQUESTED','APPROVED','REJECTED')),
 hits integer NOT NULL DEFAULT 0 CHECK (hits >= 0),
 state text NOT NULL DEFAULT 'ACTIVE' CHECK (state IN ('ACTIVE','DELETED')),
 deleted_at timestamptz,
 legacy_post_no text,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
 CHECK ((board_code='REVIEW') = (review_state IS NOT NULL)),
 CHECK (board_code='REVIEW' OR program_name IS NULL),
 CHECK (board_code='JOBS' OR external_url IS NULL),
 CHECK (board_code<>'REVIEW' OR writer_id IS NOT NULL OR legacy_post_no IS NOT NULL),
 CHECK ((state='DELETED') = (deleted_at IS NOT NULL))
) WITH (fillfactor=90);   -- hits 갱신이 HOT update 가 되도록(hits 는 어떤 인덱스에도 넣지 않는다)
CREATE INDEX plus_post_board ON dc.plus_post(board_code, id DESC) WHERE state='ACTIVE';
CREATE INDEX plus_post_review_public ON dc.plus_post(id DESC) WHERE state='ACTIVE' AND board_code='REVIEW' AND review_state='APPROVED';
CREATE INDEX plus_post_writer ON dc.plus_post(writer_id, id DESC) WHERE state='ACTIVE' AND writer_id IS NOT NULL;
CREATE UNIQUE INDEX plus_post_legacy ON dc.plus_post(board_code, legacy_post_no) WHERE legacy_post_no IS NOT NULL;

CREATE TABLE dc.plus_program (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 title text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
 category_code text NOT NULL CHECK (category_code IN ('01','02','03','04','05')),   -- 01 자격증교육 02 직무교육 03 취업소양교육 04 행사 05 공모전 (현행 코드값 확인 후 이관 때 매핑)
 edu_method_code text NOT NULL CHECK (edu_method_code IN ('01','02')),              -- 01 오프라인 02 온라인
 operating boolean NOT NULL DEFAULT true,
 place text CHECK (place IS NULL OR length(place) <= 200),
 body_html text NOT NULL DEFAULT '' CHECK (length(body_html) <= 1000000),
 thumb_file_id uuid REFERENCES dc.plus_file(id),
 state text NOT NULL DEFAULT 'ACTIVE' CHECK (state IN ('ACTIVE','DELETED')),
 deleted_at timestamptz,
 legacy_program_no text UNIQUE,
 created_by uuid REFERENCES dc.plus_member(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
 CHECK ((state='DELETED') = (deleted_at IS NOT NULL))
);
CREATE INDEX plus_program_list ON dc.plus_program(id DESC) WHERE state='ACTIVE';

CREATE TABLE dc.plus_program_round (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 program_id bigint NOT NULL REFERENCES dc.plus_program(id),
 round_no integer NOT NULL CHECK (round_no > 0),
 apply_start date NOT NULL,
 apply_end date NOT NULL,
 run_start date NOT NULL,
 run_end date NOT NULL,
 capacity integer NOT NULL CHECK (capacity > 0),
 CONSTRAINT plus_program_round_no UNIQUE (program_id, round_no) DEFERRABLE INITIALLY DEFERRED,  -- 회차 번호 맞바꾸기 허용
 CHECK (apply_end >= apply_start AND run_end >= run_start)
);
CREATE INDEX plus_program_round_close ON dc.plus_program_round(program_id, apply_end);

CREATE TABLE dc.plus_program_apply (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 round_id bigint NOT NULL REFERENCES dc.plus_program_round(id),
 member_id uuid NOT NULL REFERENCES dc.plus_member(id),
 status text NOT NULL DEFAULT 'APPLIED' CHECK (status IN ('APPLIED','CANCELED','COMPLETED')),
 applicant jsonb NOT NULL CHECK (jsonb_typeof(applicant) = 'object'),   -- 신청 시점 {name, phone, affiliation} 만. 생년월일·성별은 복사하지 않는다(최소 수집)
 canceled_at timestamptz,
 completed_at timestamptz,
 completed_by uuid REFERENCES dc.plus_member(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (round_id, member_id),
 CHECK ((status='CANCELED') = (canceled_at IS NOT NULL)),
 CHECK ((status='COMPLETED') = (completed_at IS NOT NULL)),
 CHECK ((completed_at IS NULL) = (completed_by IS NULL))
);
CREATE INDEX plus_program_apply_member ON dc.plus_program_apply(member_id, created_at DESC);
CREATE INDEX plus_program_apply_live ON dc.plus_program_apply(round_id) WHERE status <> 'CANCELED';   -- 정원·신청수 집계(index-only)

CREATE TABLE dc.plus_banner (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 sort_order integer NOT NULL CHECK (sort_order BETWEEN 1 AND 20),
 title text NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
 link_url text NOT NULL CHECK (link_url ~ '^(https?://[^[:space:]]+|/[^/[:space:]][^[:space:]]*)$' AND length(link_url) <= 500),
 image_file_id uuid NOT NULL REFERENCES dc.plus_file(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT plus_banner_order UNIQUE (sort_order) DEFERRABLE INITIALLY DEFERRED   -- 순서 맞바꾸기 허용
);

CREATE TABLE dc.plus_popup (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 title text NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
 body_html text NOT NULL DEFAULT '' CHECK (length(body_html) <= 200000),
 image_file_id uuid REFERENCES dc.plus_file(id),
 link_url text CHECK (link_url IS NULL OR (link_url ~ '^(https?://[^[:space:]]+|/[^/[:space:]][^[:space:]]*)$' AND length(link_url) <= 500)),
 pos_x integer NOT NULL DEFAULT 0 CHECK (pos_x BETWEEN 0 AND 4000),
 pos_y integer NOT NULL DEFAULT 0 CHECK (pos_y BETWEEN 0 AND 4000),
 width integer NOT NULL DEFAULT 400 CHECK (width BETWEEN 100 AND 1600),
 height integer NOT NULL DEFAULT 500 CHECK (height BETWEEN 100 AND 1600),
 show_start date NOT NULL,
 show_end date NOT NULL,
 enabled boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 CHECK (show_end >= show_start),
 CHECK (body_html <> '' OR image_file_id IS NOT NULL)
);

CREATE TABLE dc.plus_admin_event (          -- append-only 특권 행위 이력
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 actor_id uuid NOT NULL REFERENCES dc.plus_member(id),
 entity text NOT NULL CHECK (entity IN ('MEMBER','POST','PROGRAM','APPLY','BANNER','POPUP')),
 entity_id text NOT NULL CHECK (length(entity_id) BETWEEN 1 AND 64),
 action text NOT NULL CHECK (length(action) BETWEEN 1 AND 40),
 detail jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(detail) = 'object'),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX plus_admin_event_entity ON dc.plus_admin_event(entity, entity_id, id DESC);

-- 0037 plus_member 에 대한 additive 인덱스(회원관리 목록·운영자 집계)
CREATE INDEX plus_member_created ON dc.plus_member(created_at DESC, id DESC);
CREATE INDEX plus_member_operator ON dc.plus_member(id) WHERE is_operator AND status='ACTIVE';

GRANT SELECT,INSERT,UPDATE ON dc.plus_file, dc.plus_post, dc.plus_program, dc.plus_program_round,
  dc.plus_program_apply, dc.plus_banner, dc.plus_popup TO dc_app;
GRANT DELETE ON dc.plus_program_round, dc.plus_banner, dc.plus_popup TO dc_app;
GRANT SELECT,INSERT ON dc.plus_admin_event TO dc_app;
```
삭제: 게시글·프로그램은 논리삭제(`state='DELETED'`+`deleted_at`), 회차·배너·팝업은 물리 삭제(회차는 신청 행이 **한 건이라도**(CANCELED 포함) 있으면 API 가 409 — FK 가 마지막 방어선). 배너·팝업 삭제 때는 같은 트랜잭션에서 연결된 `plus_file` 을 `DELETED` 로 바꾼다. 롤백: 이벤트 → 신청 → 회차 → 팝업 → 배너 → 프로그램 → 게시글 → 파일 순으로 DROP, `plus_member_created`·`plus_member_operator` DROP(볼륨의 바이트는 별도 정리).

## API (`backend/app/plus_boards.py`, `plus_programs.py`, `plus_admin.py`, `plus_files.py`, prefix /api/v1/plus)
공통: `plus_member`(필수)·`plus_member_optional`(공개 API 에서 작성자 예외 판정용, 쿠키 없으면 None)·`require_operator`(403) 의존성. 모든 쓰기 `same_site`. 목록 `page` 는 1..10000 로 클램프, `word` ≤ 50자, LIKE 는 `%`·`_`·`\` 이스케이프(`ESCAPE '\'`). 목록 쿼리는 `body_html` 을 SELECT 하지 않는다. 수정 PUT 은 본문에 `version` 필수 → `UPDATE … WHERE id=%s AND version=%s`, 0행이면 409.

공개(로그인 불필요):
- GET /boards/{code}?type=T|R|C&word=&page= · NOTICE/PROMO/JOBS 와 승인된 REVIEW. 응답 `{total, page, size, rows:[{id, no, title, writer, createdAt, hits}]}`. 번호 = `total - offset - 행순번`(0 기준) — `count(*) OVER()` 한 쿼리로 total 을 얻고, 결과가 0행이면서 page>1 이면 `count(*)` 를 따로 실행해 `total` 만 채운다. 후기 작성자명은 비작성자·비운영자에게 마스킹(홍*동) — 현행이 전체 노출이면 `mask_name()` 한 곳만 바꾼다.
- GET /boards/{code}/{id} · 상세 + 이전/다음글(각각 `id<$`/`id>$` `LIMIT 1`, 같은 가시성 조건) + 첨부. REVIEW 가 승인되지 않았으면 작성자·운영자만, 그 외 404. `Cache-Control: no-store`. 조회수 증가 없음.
- POST /boards/{code}/{id}/hit · `UPDATE plus_post SET hits=hits+1 WHERE id=%s AND state='ACTIVE' AND (가시성) RETURNING hits`(version·updated_at 은 건드리지 않는다). 운영자·작성자 본인은 증가 없이 현재 값 반환.
- GET /files/{id} · `plus_file` 의 소유자(owner_kind/owner_id)가 공개 상태일 때만(POST: 게시글 가시성, PROGRAM: 공개 프로그램, BANNER: 존재, POPUP: enabled 이고 오늘 노출 기간, 운영자는 항상). purpose=IMAGE 이고 소유자가 공개 상태면 `Content-Disposition: inline` + `Cache-Control: public, max-age=3600` + `nosniff`(이미지는 업로드 때 Pillow 로 재인코딩됨), 그 외(첨부·미공개)는 `files.stream` 과 같이 attachment·`private, no-store`.
- GET /programs?sort=close|popular|new&page= (12건/쪽) · 아래 「대표 회차」 규칙의 단일 쿼리. 카드 DTO(상태 모집중/모집완료/예정, 모집기간·진행기간·정원=대표 회차 기준).
- GET /programs/{id} · 회차 목록 + 각 회차의 신청수·신청 가능 여부(1쿼리 집계, 회차별 반복 쿼리 금지). 비공개·삭제 404.
- GET /home · 노출 배너(sort_order)·오늘 노출 팝업, `Cache-Control: public, max-age=60`.
회원(plus_member 세션):
- POST /boards/REVIEW · 후기 등록(REQUESTED). GET /boards/REVIEW/mine · 내 후기 전체(상태 포함). PUT 본인 글: `review_state IN ('REQUESTED','REJECTED')` 일 때만(수정하면 REQUESTED 로 되돌림), DELETE 본인 글: 상태 무관(논리삭제, 첨부 DELETED).
- POST /files?kind=&purpose= · 업로드(`read_body` 스트림 한도 → 확장자 allowlist → `validate_content` → 볼륨 쓰기 → INSERT, INSERT 실패 시 바이트 unlink). owner_id NULL 로 예약, 글 저장 때 귀속. **회원당 미귀속(READY·owner_id NULL) 파일 20개 상한**(초과 429). 비운영자는 owner_kind=POST·REVIEW 용 purpose 만.
- POST /programs/rounds/{roundId}/apply · DELETE 취소(`status='APPLIED'` 이고 오늘(KST) ≤ apply_end 일 때만, 아니면 409). 재신청은 `ON CONFLICT (round_id, member_id) DO UPDATE SET status='APPLIED', canceled_at=NULL, created_at=now() WHERE status='CANCELED'`.
- GET /programs/mine · 내 신청 내역(round→program 조인 1쿼리, 삭제된 프로그램도 제목 표시).
운영자(is_operator):
- POST/PUT/DELETE /admin/boards/{code}[/{id}] · 후기는 POST /admin/reviews/state {ids≤100,state} 일괄 승인/미승인, DELETE 일괄(논리삭제). 일괄은 `SELECT id … WHERE id=ANY(%s) ORDER BY id FOR UPDATE` 로 잠근 뒤 UPDATE, 이벤트 행 기록.
- GET/POST/PUT/DELETE /admin/programs · 저장 규칙은 아래 「회차 저장」. GET /admin/programs 는 목록 페이지의 program_id 배열로 신청·수료 수를 **한 번의** GROUP BY(`FILTER`)로 집계. GET /admin/programs/{id}/applicants, POST …/applicants/{applyId}/complete `{value}`(APPLIED↔COMPLETED, 이벤트 기록).
- GET /admin/banners · PUT /admin/banners(전체 목록 저장: 트랜잭션 시작에 `pg_advisory_xact_lock(hashtext('plus_banner'))` → id 기준 삭제/수정/추가, 총 5개 초과 422, 순서는 DEFERRABLE unique 덕에 맞바꿈 가능) · GET/POST/PUT/DELETE /admin/popups.
- GET /admin/members?type=&word=&sex=&page= · 명시 컬럼만 SELECT(password_hash·version 제외), 정렬 `created_at DESC, id DESC`. PUT /admin/members/{id}/operator {value}: 트랜잭션 시작에 `pg_advisory_xact_lock(hashtext('plus_operator'))` → 본인 해제 거부 → 해제 후 남는 ACTIVE 운영자 0명이면 거부 → UPDATE(version+1, updated_at) → 이벤트. 지정 대상은 ACTIVE 회원만. **최초 운영자는 API 로 만들 수 없다** — 배포 때 운영 SQL 로 1명 지정(마이그레이션에 넣지 않는다).
- 모든 쓰기는 `same_site`. **IP 기반 `company_members.throttle` 은 apply·upload 에 쓰지 않는다**(아래 교정 4번).

### 회차 저장 규칙 (PUT /admin/programs/{id})
락 순서 고정: ① `plus_program` 행 `FOR UPDATE`(+version 검사) → ② 그 프로그램의 회차를 `ORDER BY id FOR UPDATE` → ③ 변경. 회원 신청 경로는 회차 행만 잠그고 program 행은 잠그지 않는다(순환 대기 없음).
- 본문에 id 가 있는 회차는 UPDATE, 없는 회차는 INSERT, **본문에서 빠진 회차는 신청 행이 하나도 없을 때만 DELETE**(있으면 409 + 해당 회차 목록).
- capacity 를 현재 `status<>'CANCELED'` 신청 수 미만으로 낮추는 것은 409. round_no 는 DEFERRABLE unique 라 한 트랜잭션에서 맞바꿀 수 있다. 신청이 있는 회차의 모집·진행 기간 수정은 허용(기존 신청 영향 없음).
- 회차 수 1..50, 프로그램은 회차 1개 이상.
### 대표 회차(카드 목록)
회차 중 `apply_end >= 오늘(KST)` 가 있으면 그중 `apply_end` 가 가장 가까운 것, 없으면 `apply_end` 가 가장 늦은 것. `DISTINCT ON (program_id) … ORDER BY program_id, (apply_end < today), abs(apply_end - today), round_no` 한 CTE. 상태: 오늘<apply_start=예정, 기간 안이고 신청수<정원=모집중, 그 외=모집완료.

## 시험 `backend/tests/test_plus_boards.py`
게시판: 운영자만 쓰기(일반회원 403·비회원 401), 정제(script 제거), 비운영자 후기의 외부/`data:` img 거부, 목록 검색(와일드카드 이스케이프)·페이징·번호 역순·마지막 페이지 이후 page, 상세 GET 은 hits 불변·POST /hit 로만 증가(운영자·작성자 제외), 이전/다음, 삭제 후 목록 제외, version 충돌 409.
후기: 회원 등록→목록 비노출→운영자 승인→공개 노출, 내 후기 탭, 본인 외 수정 403, 승인 후 수정 409, 반려 후 수정→REQUESTED, 일괄 승인 이벤트 기록.
프로그램: 정원 1 회차에 동시 신청 2건 중 1건만 201·나머지 409, 모집기간 밖(KST 경계일 포함) 거부, 중복 409, 취소 후 재신청, 대표 회차 선정(진행중 여러 회차·전부 종료), 목록 쿼리 수 상수(카드 12건에서 N+1 없음), 신청 있는 회차 삭제 거부·capacity 하향 거부·회차 번호 맞바꾸기, program 삭제는 논리삭제, 동시 운영자 수정 시 version 409.
파일: 확장자·내용 검증 실패 422, 미공개·미승인 글 첨부 404, 남의 예약 파일 귀속 403, 재귀속 409, 미귀속 20개 초과 429, IMAGE 공개 캐시 헤더·첨부 no-store.
회원관리: 운영자 지정/해제, 마지막 운영자·본인 해제 거부, **두 운영자가 서로를 동시에 해제해도 최소 1명 유지**(advisory lock), 비밀번호 해시 미노출, 이벤트 기록.
배너·팝업: 순서 맞바꾸기, 5개 초과 422, `//evil.com`·`javascript:` 링크 거부, 기간 밖 팝업 비노출·이미지 404, 삭제 시 파일 DELETED.

## Astra 교정 (rev1 → rev2)
1. **plus_file 분리 승인.** `file_object` 의 owner_kind/slot CHECK·`uploaded_by`(intg_uid) 의미가 달라 확장하면 CARE 쪽 제약을 풀어야 한다. `purpose`(ATTACHMENT/IMAGE) 추가 — 이미지는 인라인·공개 캐시, 첨부는 attachment·no-store 로 다르게 내려야 하기 때문. 소유자 가시성은 `owner_kind/owner_id` 가 정본이고 부모의 `thumb_file_id`/`image_file_id` FK 는 조인·삭제 방어용이다(귀속과 같은 트랜잭션에서 둘 다 세팅). 미귀속 파일 상한·인덱스(`uploaded_by, created_at`)로 디스크 남용을 막고 청소기가 같은 인덱스를 쓴다(청소 작업 자체는 이번 범위 밖, 24시간 지난 미귀속·DELETED 바이트 정리 필요).
2. **hits**: 상세 GET 에서 쓰기를 빼 `POST /hit` 로 분리(프리패치·크롤러·재시도가 GET 으로 올리지 않고, 읽기 경로가 행 잠금을 잡지 않는다). 단일 행 `hits=hits+1` 은 이 규모에서 핫로우가 문제 되지 않고, 인덱스에 hits 가 없고 fillfactor 90 이라 HOT update. `version`·`updated_at` 을 건드리지 않아야 편집기의 낙관적 잠금과 충돌하지 않는다. 어뷰징 방어(IP·세션 중복)는 현행과 같게 범위 밖, 운영자·작성자 제외만 둔다.
3. **대표 회차**: 위 규칙의 `DISTINCT ON` 단일 CTE + 12건 페이지의 신청수는 `plus_program_apply_live` 부분 인덱스로 집계. 프로그램은 수백 건 규모라 정렬 전 전체 CTE 계산이 충분하다(카운터 컬럼은 드리프트 위험으로 두지 않음). `plus_program_round_close(program_id, apply_end)` 추가. 목록 공개 조건에 `operating` 포함.
4. **회차 보호**: 락 순서(program→rounds, 신청은 rounds 만) 고정, 신청 행이 있는 회차 삭제·capacity 하향 409, round_no unique 를 DEFERRABLE 로(맞바꾸기). 취소 상태 행도 FK 가 막으므로 `CANCELED` 포함해 판정. 재신청은 UNIQUE(round_id, member_id) 때문에 INSERT 가 아니라 CANCELED 행 UPDATE. **`throttle` 금지 이유**: 버킷이 `경로+request.client.host` 인데 앱은 프록시 헤더를 신뢰하지 않으므로 프록시 뒤에서는 모든 학생이 한 버킷을 공유한다 — 모집 오픈 때 회차당 30건/15분에서 429. 신청은 UNIQUE·`FOR UPDATE`·`same_site`·로그인 세션으로 충분하고 업로드는 회원별 미귀속 20개 상한을 쓴다.
5. **목록 번호**: `count(*) OVER()` 한 쿼리가 별도 count 보다 싸다(어차피 필터된 행을 훑음). 윈도 `row_number()` 로 전체 행 번호를 매길 필요 없이 `total-offset-i`. 후기는 `plus_post_review_public` 부분 인덱스로 승인 건만 정렬 스캔. 검색은 LIKE 이스케이프 필수(`%` 입력이 전체 스캔·오검색을 만든다), 본문 검색은 HTML 태그·속성 텍스트도 매칭되는 한계가 있으나(trgm 미사용) 게시글 수천 건 규모에서 수용. 정렬을 `id` 로 하므로 이관 적재는 작성일 오름차순으로 넣는다.
6. **빠진 것 보충**: 외부/상대경로 링크 정규식이 `//evil.com`(프로토콜 상대)을 통과하던 문제 수정(banner/popup/external_url, 공백 금지·길이 상한). `body_html` 길이 CHECK. 후기는 `writer_id` 필수(이관분 예외). `deleted_at` 일치 CHECK. 신청 `canceled_at`/`completed_at/by` 상태 일치 CHECK·`applicant` 객체 CHECK(생년월일·성별 미복사). 배너 순서 unique 를 DEFERRABLE 제약으로(인덱스는 지연 불가라 맞바꾸기 불가). 팝업은 본문·이미지 둘 다 비면 거부. **`dc.plus_admin_event`(append-only)** 신설 — 운영자 지정·후기 승인·수료·삭제 이력. 마지막 운영자 보호는 단순 count 검사로는 두 운영자 동시 해제 경쟁에 뚫리므로 advisory lock 직렬화. 회원 목록·운영자 집계 인덱스 추가. KST 날짜 규칙. 비운영자 후기의 외부 이미지 금지. IMAGE 이외 BANNER/POPUP 첨부 불가 CHECK.

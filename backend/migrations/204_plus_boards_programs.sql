-- 대학일자리플러스센터(/plus) 게시판·프로그램·후기·배너·팝업·회원관리 (2026-12-09 사용자 지시 · 0038, Astra 승인 rev2).
-- 신규 8테이블 + plus_member 인덱스 2개. 기존 객체는 바꾸지 않는다.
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
 edu_method_code text NOT NULL CHECK (edu_method_code IN ('01','02')),              -- 01 온라인 운영 02 오프라인 운영 (현행 관리자 화면 재확인, 2026-12-09)
 operating boolean NOT NULL DEFAULT true,                                           -- true=진행 false=마감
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

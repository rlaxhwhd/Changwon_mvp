-- 학생 특이사항 메모(2026-12-15 사용자 지시) — 벌점과 별개로, 상담·비교과 운영 중 특이사항·블랙리스트 판단을 남긴다.
-- 작성 위치 4곳: 상담 진행(상담일지 작성란) · 상담일지 · 비교과 신청자 관리 · 선발자 관리. 보기는 학생 상세 모달 「특이사항 메모」 탭.
-- 열람: 그 학생을 볼 수 있는 교직원 전체(auth.student_access). 학생 본인에게는 어떤 API 로도 내보내지 않는다.
-- 수정·삭제: 상담사(career·psych) 누구나. 삭제는 행을 지우지 않고 deleted_at 을 채운다 — 모든 변경은 event 에 쌓는다(append-only).
-- Rollback(forward-only): /student-notes 라우트를 내린 뒤 새 마이그레이션에서 두 표를 지운다.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

CREATE TABLE dc.student_note (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_uid text NOT NULL REFERENCES dc.student(intg_uid),
  body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 2000),
  -- 어느 화면에서 썼는지(표시용). 상담 신청 id 또는 프로그램 id 를 source_ref 에 둔다.
  source_code text NOT NULL CHECK (source_code IN ('COUNSEL_SESSION','COUNSEL_JOURNAL','PROGRAM_APPLICANT','PROGRAM_SELECTED')),
  source_ref text,
  -- 작성 시점 스냅샷(CLAUDE.md 규칙 2) — 프로그램명·상담 주제가 바뀌거나 지워져도 출처 라벨이 남는다.
  source_label text CHECK (source_label IS NULL OR length(source_label) <= 300),
  version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
  created_by text NOT NULL REFERENCES dc.person(intg_uid),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_by text NOT NULL REFERENCES dc.person(intg_uid),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
-- 상세 탭 목록·목록 화면의 메모 표시(학생 id 묶음 개수)가 둘 다 이 부분 인덱스를 탄다.
CREATE INDEX student_note_active ON dc.student_note(student_uid, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX student_note_created_by ON dc.student_note(created_by);
CREATE INDEX student_note_updated_by ON dc.student_note(updated_by);

CREATE TABLE dc.student_note_event (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  note_id bigint NOT NULL REFERENCES dc.student_note(id),
  kind text NOT NULL CHECK (kind IN ('CREATE','UPDATE','DELETE')),
  body text NOT NULL,
  version bigint NOT NULL CHECK (version > 0),
  actor_uid text NOT NULL REFERENCES dc.person(intg_uid),
  occurred_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (note_id, version)
);
CREATE INDEX student_note_event_actor ON dc.student_note_event(actor_uid);
CREATE TRIGGER student_note_event_immutable BEFORE UPDATE OR DELETE ON dc.student_note_event
  FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();

GRANT SELECT, INSERT, UPDATE ON dc.student_note TO dc_app;
GRANT SELECT, INSERT ON dc.student_note_event TO dc_app;
GRANT USAGE ON SEQUENCE dc.student_note_id_seq, dc.student_note_event_id_seq TO dc_app;

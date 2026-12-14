-- 비교과 참여인증서(2026-12-14 사용자 지시) — 현행 양식(제 YYYY-N 호 · 프로그램 · 운영기간 · 성명 · 학과 · 학번 · 수료시간).
-- 1) 수료시간: 등록 화면에 입력칸만 있고 저장되지 않았다. 기존 프로그램은 NULL(인증서에 「-」), 새로 저장하면 값이 들어간다.
-- 2) 발급 대장: 수료자가 처음 내려받을 때 그 해의 다음 번호를 1회 매기고, 다시 받아도 같은 번호다(append-only, 수정·삭제 없음).
--    번호는 발급 연도별 1부터. 동시 발급은 API 가 연도별 advisory xact lock 으로 직렬화하고, UNIQUE 가 최종 방어선이다.
-- Rollback(forward-only): API 의 completion_hours·program_certificate 읽기를 되돌린 뒤 새 마이그레이션에서 표·컬럼을 지운다.
SET LOCAL lock_timeout = '3s';

ALTER TABLE dc.program ADD COLUMN completion_hours numeric(5,1) CHECK (completion_hours >= 0);

CREATE TABLE dc.program_certificate (
  program_id text NOT NULL,
  student_uid text NOT NULL,
  cert_year smallint NOT NULL,
  cert_seq integer NOT NULL CHECK (cert_seq > 0),
  issued_at timestamptz NOT NULL DEFAULT now(),
  issued_by text NOT NULL,
  -- 발급 시점 스냅샷(CLAUDE.md 규칙 2) — 프로그램명·운영기간·학생 학적이 나중에 바뀌어도 같은 증서를 다시 낸다.
  snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
  PRIMARY KEY (program_id, student_uid),
  UNIQUE (cert_year, cert_seq)
);
GRANT SELECT, INSERT ON dc.program_certificate TO dc_app;

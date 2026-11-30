-- 0028: 학사·이뤄드림 원천 자동 복제의 실행 기록(관리자 요약) · 실패 알림 확인.
-- 승인: .ai/handoff-db/0028-nightly-source-sync/ work-order rev2 §3-4, architecture-review ASTRA_APPROVED(rev2, 조건부).
-- 기존 academic.sync_run·eco.sync_run 은 그대로 둔다(뷰별 해시 = 다음 실행 unchanged 기준, 소유자 전용).
-- 이 표는 dc_app 이 읽는 요약이다 — dc_app 에 academic/eco 권한을 주지 않으려고 따로 둔다(중복은 의도).
-- 롤백(수동, CASCADE 금지): 프론트·API 를 되돌린 뒤 DROP TABLE dc.source_sync_alert_ack; DROP TABLE dc.source_sync_run;
SET LOCAL lock_timeout = '5s';

-- 원천별 실행 1건 = 1행. 쓰기는 수집기(소유자)만. summary 에는 고정 키·정수·고정 코드만(값·학번·호스트·예외 문자열 금지).
CREATE TABLE dc.source_sync_run (
  id uuid PRIMARY KEY,
  source text NOT NULL CHECK (source IN ('ACADEMIC', 'ECO')),
  plan text NOT NULL CHECK (plan IN ('daily', 'weekly', 'manual')),
  started_at timestamptz NOT NULL,
  finished_at timestamptz NOT NULL DEFAULT now(),
  status text NOT NULL CHECK (status IN ('SUCCESS', 'FAILED', 'SKIPPED')),
  failure_code text CHECK (failure_code IN ('SOURCE_AUTH', 'SOURCE_AUTH_BLOCKED', 'SOURCE_UNREACHABLE', 'SOURCE_TIMEOUT',
    'SCHEMA_DRIFT', 'ROW_DROP', 'VERIFY_MISMATCH', 'KEY_DUPLICATE', 'VALUE_INVALID', 'TARGET_ERROR', 'LOCK_BUSY', 'INTERNAL')),
  summary jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(summary) = 'object'),
  CHECK ((status = 'SUCCESS') = (failure_code IS NULL)),
  CHECK (status <> 'SKIPPED' OR failure_code = 'LOCK_BUSY')
);
-- 인증 차단·정체·최근 실패 판정이 모두 이 인덱스로 끝난다(연 ~730행).
CREATE INDEX ix_source_sync_run_source_started ON dc.source_sync_run (source, started_at DESC);
CREATE TRIGGER source_sync_run_immutable BEFORE UPDATE OR DELETE ON dc.source_sync_run
  FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();
REVOKE ALL ON dc.source_sync_run FROM PUBLIC;
GRANT SELECT ON dc.source_sync_run TO dc_app;

-- 알림 확인 1회. 확인은 전역이다(한 관리자가 확인하면 다른 관리자에게도 다시 뜨지 않는다).
-- RUN:<실행 id> = 실패 실행, STALE:<원천>:<계획>:<그 계획의 가장 최근 실행 id|NONE> = 정체.
CREATE TABLE dc.source_sync_alert_ack (
  alert_key text PRIMARY KEY
    CHECK (alert_key ~ '^(RUN:[0-9a-f-]{36}|STALE:(ACADEMIC|ECO):(daily|weekly):([0-9a-f-]{36}|NONE))$'),
  acked_by text NOT NULL,            -- 관리자 intg_uid
  acked_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER source_sync_alert_ack_immutable BEFORE UPDATE OR DELETE ON dc.source_sync_alert_ack
  FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();
REVOKE ALL ON dc.source_sync_alert_ack FROM PUBLIC;
GRANT SELECT, INSERT ON dc.source_sync_alert_ack TO dc_app;

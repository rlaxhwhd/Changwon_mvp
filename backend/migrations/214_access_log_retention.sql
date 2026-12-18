-- 접속·업무접근 기록 보존기간 1년(2026-12-18 사용자 확정). 현행 「사용자 접속이력」은 옮기지 않는다(같은 날 확정).
-- 213 은 두 로그를 dc.reject_history_change() 로 수정·삭제 금지했다. 이제 「1년이 지난 행의 삭제」만 허용한다.
-- 정리는 소유자 권한 함수 dc.purge_expired_access_logs() 하나로만 한다 — dc_app 에 DELETE 권한은 주지 않는다.
-- API 가 새 접속을 쌓을 때 한 번에 batch 건까지 지운다(인덱스 accessed_at 범위 검색, 대부분 0건).
-- Rollback(forward-only): 새 마이그레이션에서 두 트리거를 dc.reject_history_change() 로 되돌리고 함수를 DROP 한다.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '60s';

CREATE FUNCTION dc.reject_unexpired_access_log_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' AND OLD.accessed_at < now() - interval '1 year' THEN
    RETURN OLD;
  END IF;
  RAISE EXCEPTION 'History is append-only' USING ERRCODE = '55000';
END $$;

DROP TRIGGER access_log_immutable ON dc.access_log;
CREATE TRIGGER access_log_immutable BEFORE UPDATE OR DELETE ON dc.access_log
 FOR EACH ROW EXECUTE FUNCTION dc.reject_unexpired_access_log_change();
DROP TRIGGER work_access_log_immutable ON dc.work_access_log;
CREATE TRIGGER work_access_log_immutable BEFORE UPDATE OR DELETE ON dc.work_access_log
 FOR EACH ROW EXECUTE FUNCTION dc.reject_unexpired_access_log_change();

-- 보존기간(1년)이 지난 행을 표마다 오래된 순으로 최대 batch 건 지우고 지운 건수를 돌려준다.
-- SKIP LOCKED: 동시에 부른 다른 요청이 잡은 행은 건너뛴다 — 요청 경로가 행 잠금을 기다리지 않는다.
CREATE FUNCTION dc.purge_expired_access_logs(batch integer DEFAULT 5000) RETURNS integer
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, dc AS $$
  WITH da AS (
    SELECT id FROM dc.access_log WHERE accessed_at < now() - interval '1 year'
    ORDER BY accessed_at LIMIT least(greatest(batch, 0), 50000) FOR UPDATE SKIP LOCKED
  ), a AS (
    DELETE FROM dc.access_log t USING da WHERE t.id = da.id RETURNING 1
  ), dw AS (
    SELECT id FROM dc.work_access_log WHERE accessed_at < now() - interval '1 year'
    ORDER BY accessed_at LIMIT least(greatest(batch, 0), 50000) FOR UPDATE SKIP LOCKED
  ), w AS (
    DELETE FROM dc.work_access_log t USING dw WHERE t.id = dw.id RETURNING 1
  )
  SELECT ((SELECT count(*) FROM a) + (SELECT count(*) FROM w))::integer
$$;
REVOKE ALL ON FUNCTION dc.purge_expired_access_logs(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dc.purge_expired_access_logs(integer) TO dc_app;

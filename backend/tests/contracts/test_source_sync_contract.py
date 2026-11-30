"""0028 — GET /system/source-sync/alerts 응답 계약. 기존 mock 이 없는 새 관리자 기능이라
fixtures/source_sync_alerts.json(work-order rev2 §3-4 응답 예시를 옮긴 것: FAILED · STALE(마지막 실행 있음) ·
STALE(실행 없음) 세 변형)과 키·중첩·타입을 대조한다. 실행 행은 합성값, 시험 전후 소유자 TRUNCATE(격리 테스트 DB)."""
import json
from pathlib import Path
import uuid

import psycopg

from app.settings import settings
from contracts.contract_assertions import assert_same_json_shape
from test_api import headers

FIXTURE = json.loads((Path(__file__).parent / 'fixtures' / 'source_sync_alerts.json').read_text(encoding='utf-8'))


def test_source_sync_alerts_response_matches_contract(client):
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as conn:
        conn.execute('TRUNCATE dc.source_sync_run, dc.source_sync_alert_ack')
        try:
            # ACADEMIC: 최근 실패 1건(daily 정체 아님), weekly 실행 없음 → 정체 NONE. ECO: 3일 전 성공 → 정체.
            conn.execute('''INSERT INTO dc.source_sync_run(id,source,plan,started_at,status,failure_code) VALUES
              (%s,'ACADEMIC','daily',now()-interval '1 hour','FAILED','SCHEMA_DRIFT'),
              (%s,'ECO','daily',now()-interval '3 days','SUCCESS',NULL)''', (uuid.uuid4(), uuid.uuid4()))
            response = client.get('/api/v1/system/source-sync/alerts', headers=headers('system-admin'))
            assert response.status_code == 200, response.text
            assert_same_json_shape(FIXTURE, response.json())
            assert 'summary' not in response.text
        finally:
            conn.execute('TRUNCATE dc.source_sync_run, dc.source_sync_alert_ack')

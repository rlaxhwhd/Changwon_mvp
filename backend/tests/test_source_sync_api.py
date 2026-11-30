"""0028 T6 — 원천 동기화 실패·정체 알림 API(관리자 전용). 실행 행은 합성값이고 시험마다 소유자 TRUNCATE 로 비운다
(두 표는 append-only 행 트리거 — TRUNCATE 는 거치지 않는다. 격리 테스트 DB 전용)."""
import re
import uuid

import psycopg
import pytest

from app.settings import settings
from test_api import headers

PATH = '/api/v1/system/source-sync/alerts'
ISO_Z = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z')


@pytest.fixture
def owner():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as conn:
        conn.execute('TRUNCATE dc.source_sync_run, dc.source_sync_alert_ack')
        yield conn
        conn.execute('TRUNCATE dc.source_sync_run, dc.source_sync_alert_ack')


def add(conn, source, status, ago, plan='daily', failure=None):
    run_id = uuid.uuid4()
    failure = 'LOCK_BUSY' if status == 'SKIPPED' else failure or ('SCHEMA_DRIFT' if status == 'FAILED' else None)
    conn.execute('''INSERT INTO dc.source_sync_run(id,source,plan,started_at,finished_at,status,failure_code)
      VALUES(%s,%s,%s,now()-%s::interval,now()-%s::interval+interval '1 minute',%s,%s)''',
                 (run_id, source, plan, ago, ago, status, failure))
    return str(run_id)


def fresh(conn, ago='1 hour'):
    add(conn, 'ACADEMIC', 'SUCCESS', ago, plan='weekly')       # ACADEMIC daily·weekly 정체 해소
    add(conn, 'ECO', 'SUCCESS', ago)


def get(client, who='system-admin'):
    response = client.get(PATH, headers=headers(who))
    assert response.status_code == 200, response.text
    return response.json()


def ack(client, keys, who='system-admin'):
    return client.post(PATH + '/ack', headers=headers(who), json={'alertKeys': keys})


def test_non_admin_roles_are_forbidden(client, owner):
    fresh(owner)
    for who in ('career_kim', 'psych_lee', 'cse-1', 'asst_kim', 'chaewon'):
        assert client.get(PATH, headers=headers(who)).status_code == 403
        assert ack(client, ['STALE:ECO:daily:NONE'], who).status_code == 403
    assert owner.execute('SELECT count(*) FROM dc.source_sync_alert_ack').fetchone()[0] == 0


def test_a_only_unacked_failures_latest_20_with_total(client, owner):
    fresh(owner)
    failed = [add(owner, 'ACADEMIC', 'FAILED', f'{30 + i} minutes', failure='ROW_DROP') for i in range(24)]
    add(owner, 'ECO', 'SKIPPED', '10 minutes')
    body = get(client)
    assert set(body) == {'items', 'totalFailed'} and body['totalFailed'] == 24
    assert [i['alertKey'] for i in body['items']] == [f'RUN:{r}' for r in failed[:20]]
    item = body['items'][0]
    assert set(item) == {'alertKey', 'kind', 'source', 'plan', 'failureCode', 'startedAt', 'finishedAt', 'resolved'}
    assert (item['kind'], item['source'], item['plan'], item['failureCode'], item['resolved']) == \
        ('FAILED', 'ACADEMIC', 'daily', 'ROW_DROP', False)
    assert ISO_Z.fullmatch(item['startedAt']) and ISO_Z.fullmatch(item['finishedAt'])
    assert ack(client, [f'RUN:{failed[0]}']).json() == {'acked': 1}
    body = get(client)
    assert body['totalFailed'] == 23 and f'RUN:{failed[0]}' not in {i['alertKey'] for i in body['items']}


def test_b_later_success_marks_resolved(client, owner):
    fresh(owner)
    old = add(owner, 'ACADEMIC', 'FAILED', '2 hours', failure='SOURCE_TIMEOUT')
    new = add(owner, 'ECO', 'FAILED', '30 minutes', failure='SOURCE_AUTH')
    items = {i['alertKey']: i for i in get(client)['items']}
    assert set(items) == {f'RUN:{old}', f'RUN:{new}'}
    assert items[f'RUN:{old}']['resolved'] is True and items[f'RUN:{new}']['resolved'] is False


@pytest.mark.parametrize('ago,stale', [('25 hours 59 minutes', False), ('26 hours 1 minute', True)])
def test_c_daily_boundary(client, owner, ago, stale):
    add(owner, 'ECO', 'SUCCESS', '1 hour')
    add(owner, 'ACADEMIC', 'SUCCESS', '2 days', plan='weekly')
    last = add(owner, 'ACADEMIC', 'SUCCESS', ago, plan='manual')        # 아무 plan 이든 daily 정체를 해소
    keys = {i['alertKey'] for i in get(client)['items']}
    assert (f'STALE:ACADEMIC:daily:{last}' in keys) is stale
    assert keys <= {f'STALE:ACADEMIC:daily:{last}'}


@pytest.mark.parametrize('ago,stale', [('7 days 23 hours 59 minutes', False), ('8 days 1 minute', True)])
def test_c_weekly_boundary(client, owner, ago, stale):
    add(owner, 'ECO', 'SUCCESS', '1 hour')
    add(owner, 'ACADEMIC', 'SUCCESS', '1 hour', plan='daily')          # daily 는 weekly 정체를 해소하지 않는다
    last = add(owner, 'ACADEMIC', 'FAILED', ago, plan='weekly')
    items = [i for i in get(client)['items'] if i['kind'] == 'STALE']
    assert [i['alertKey'] for i in items] == ([f'STALE:ACADEMIC:weekly:{last}'] if stale else [])
    if stale:
        assert ISO_Z.fullmatch(items[0]['lastRunAt']) and items[0]['failureCode'] is None


def test_c_no_runs_or_only_skipped_is_stale(client, owner):
    expected = ['STALE:ACADEMIC:daily:NONE', 'STALE:ACADEMIC:weekly:NONE', 'STALE:ECO:daily:NONE']
    body = get(client)
    assert [i['alertKey'] for i in body['items']] == expected and body['totalFailed'] == 0
    assert all(i['lastRunAt'] is None and i['startedAt'] is None and i['resolved'] is False for i in body['items'])
    add(owner, 'ECO', 'SKIPPED', '5 minutes')
    assert [i['alertKey'] for i in get(client)['items']] == expected


def test_d_ack_idempotent_validation_and_new_run_reopens_stale(client, owner):
    add(owner, 'ACADEMIC', 'SUCCESS', '1 hour', plan='weekly')
    failed = add(owner, 'ACADEMIC', 'FAILED', '30 minutes')
    keys = [i['alertKey'] for i in get(client)['items']]
    assert keys == [f'RUN:{failed}', 'STALE:ECO:daily:NONE']
    assert ack(client, keys + keys[:1]).json() == {'acked': 2}           # 요청 안 중복은 한 번
    assert get(client)['items'] == []
    assert ack(client, keys).json() == {'acked': 0}                      # 재전송 = 200·0
    assert owner.execute("SELECT count(*) FROM dc.source_sync_alert_ack WHERE acked_by <> ''").fetchone()[0] == 2
    success = add(owner, 'ECO', 'SUCCESS', '27 hours')
    assert ack(client, [f'RUN:{success}']).status_code == 404            # 실패가 아닌 실행
    assert ack(client, [f'RUN:{uuid.uuid4()}']).status_code == 404       # 없는 실행
    assert ack(client, [f'STALE:ECO:daily:{uuid.uuid4()}']).status_code == 404   # 지금 계산되지 않는 정체 키
    assert ack(client, ['RUN:' + '-' * 36]).status_code == 404
    for body in ({'alertKeys': ['RUN:abc']}, {'alertKeys': []}, {'alertKeys': ['STALE:ECO:daily:NONE'] * 51},
                 {'alertKeys': ['STALE:ECO:daily:NONE'], 'extra': 1}, {}):
        assert client.post(PATH + '/ack', headers=headers('system-admin'), json=body).status_code == 422
    # 새 실행이 생기면 정체 키가 바뀌어 다시 뜬다(확인한 NONE 키는 그대로 확인됨).
    assert [i['alertKey'] for i in get(client)['items']] == [f'STALE:ECO:daily:{success}']

"""월별 상담 만족도 조사(236) — 실제 커밋을 하는 독립 연결로 제출·기간 변경·삭제·결과 공개 경쟁을 본다. *_test DB 전용."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Pending
from datetime import date
import threading

import psycopg
from psycopg.rows import dict_row
import pytest

from app import counsel_surveys
from app.settings import settings
from test_api import headers
from test_counsel_surveys import SCALES, STAFF, STUDENT, UID, counseled, create, others_respond

WAIT = 20


def connect(**options):
    conn = psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row, **options)
    conn.execute("SET lock_timeout='10s'")
    return conn


@pytest.fixture
def clock(monkeypatch):
    now = {'day': date(2032, 5, 20)}
    monkeypatch.setattr(counsel_surveys, 'today', lambda: now['day'])
    monkeypatch.setattr(counsel_surveys, 'MIN_RESPONSES', 3)
    return now


@pytest.fixture
def survey(client, clock):
    with connect(autocommit=True) as db:
        try:
            counseled(db, '2032-05-05')
            yield create(client, '2032-05', '2032-05-01', '2032-05-31').json()['id']
        finally:
            ids = "(SELECT id FROM dc.counsel_survey WHERE survey_month='2032-05-01')"
            db.execute(f'''DELETE FROM dc.counsel_survey_answer WHERE response_id IN (
              SELECT id FROM dc.counsel_survey_response WHERE survey_id IN {ids})''')
            db.execute(f'DELETE FROM dc.counsel_survey_response WHERE survey_id IN {ids}')
            db.execute(f'DELETE FROM dc.counsel_survey_participant WHERE survey_id IN {ids}')
            db.execute("DELETE FROM dc.counsel_survey WHERE survey_month='2032-05-01'")
            db.execute("DELETE FROM dc.counsel_request WHERE id='cs-test-2032-05-05-CAREER-DONE' AND student_uid=%s", (UID,))


def submit(client, survey_id):
    return client.post(f'/api/v1/my/counsel-surveys/{survey_id}', headers=headers(STUDENT), json={'answers': SCALES})


def while_locked(lock, survey_id, change, request, release=lambda: None):
    """다른 연결이 조사 행을 잡고 change 를 한 채 커밋하지 않은 동안 request 가 기다리는지 보고, 커밋 뒤 결과를 준다."""
    with connect() as holder, ThreadPoolExecutor(1) as executor:
        holder.execute(f'SELECT 1 FROM dc.counsel_survey WHERE id=%s {lock}', (survey_id,))
        change(holder)
        future = executor.submit(request)
        try:
            with pytest.raises(Pending):
                future.result(timeout=0.7)
            release()
        finally:
            holder.commit()
        return future.result(timeout=WAIT)


def test_concurrent_submit_is_stored_once(client, survey):
    gate = threading.Barrier(2)

    def run():
        gate.wait(WAIT)
        return submit(client, survey).status_code
    with ThreadPoolExecutor(2) as executor:
        codes = [f.result(timeout=WAIT) for f in [executor.submit(run), executor.submit(run)]]
    assert sorted(codes) == [201, 409]
    with connect() as db:
        assert db.execute('''SELECT (SELECT count(*) FROM dc.counsel_survey_participant WHERE survey_id=%(id)s) AS p,
          (SELECT count(*) FROM dc.counsel_survey_response WHERE survey_id=%(id)s) AS r''', {'id': survey}).fetchone() == {'p': 1, 'r': 1}


def test_delete_waits_for_a_submit_and_then_refuses(client, survey):
    result = while_locked('FOR SHARE', survey, lambda db: others_respond(db, survey, SCALES, 1),
                          lambda: client.delete(f'/api/v1/counsel-surveys/{survey}?expectedVersion=1', headers=headers(STAFF)))
    assert result.status_code == 409


def test_submit_waits_for_a_period_change_and_uses_the_new_period(client, survey):
    result = while_locked('FOR UPDATE', survey,
                          lambda db: db.execute("UPDATE dc.counsel_survey SET closes_on='2032-05-10' WHERE id=%s", (survey,)),
                          lambda: submit(client, survey))
    assert result.status_code == 409


def test_submit_that_waits_past_the_deadline_is_refused(client, survey, clock):
    result = while_locked('FOR UPDATE', survey, lambda db: None, lambda: submit(client, survey),
                          release=lambda: clock.update(day=date(2032, 6, 1)))
    assert result.status_code == 409


@pytest.mark.parametrize('path', ['/api/v1/counsel-surveys/{id}/stats', '/api/v1/stats/kpi?from=2032-05-01&to=2032-05-31'])
def test_results_wait_for_a_submit_that_crosses_the_deadline(client, survey, clock, path):
    with connect(autocommit=True) as db:
        others_respond(db, survey, SCALES)                          # 2명 — 세 번째가 자정을 넘겨 커밋한다
        third = db.execute('SELECT intg_uid FROM dc.student WHERE intg_uid<>%s ORDER BY 1 OFFSET 2 LIMIT 1', (UID,)).fetchone()['intg_uid']
    clock['day'] = date(2032, 6, 1)

    def third_submit(db):
        db.execute('INSERT INTO dc.counsel_survey_participant VALUES(%s,%s,%s)', (survey, third, date(2032, 5, 31)))
        response = db.execute('INSERT INTO dc.counsel_survey_response(survey_id) VALUES(%s) RETURNING id', (survey,)).fetchone()['id']
        for code in SCALES:
            db.execute('INSERT INTO dc.counsel_survey_answer(response_id,item_code,value) VALUES(%s,%s,4)', (response, code))
    body = while_locked('FOR SHARE', survey, third_submit, lambda: client.get(path.format(id=survey), headers=headers(STAFF))).json()
    score = body['score'] if 'score' in body else next(
        i['value'] for g in body['groups'] for i in g['indicators'] if i['key'] == 'counsel_satisfaction')
    assert score == 80.0

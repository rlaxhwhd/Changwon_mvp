"""월별 상담 만족도 조사(236) — 등록·대상 판정·익명 저장·매일 알림·할 일·KPI. *_test DB 에서만 돈다."""
from datetime import date

import pytest

from app import counsel_surveys, lounge
from app.lounge import weekly_items
from test_api import headers
from test_psych_referrals import db  # noqa: F401 — 테스트마다 한 트랜잭션, 끝나면 되돌린다

DAY = date(2031, 3, 20)
STUDENT, UID, STAFF, ADMIN = 'chaewon', '20211304', 'career_kim', 'system-admin'
SCALES = {f'Q{n:02}': 4 for n in range(1, 10)}


@pytest.fixture(autouse=True)
def freeze(monkeypatch, db):  # noqa: F811
    monkeypatch.setattr(counsel_surveys, 'today', lambda: DAY)
    monkeypatch.setattr(lounge, 'today', lambda: DAY)
    monkeypatch.setattr(counsel_surveys, 'MIN_RESPONSES', 3)        # 격리 DB 의 학생은 4명뿐이다


def counseled(db, day, kind='CAREER', status='DONE'):  # noqa: F811
    legacy, track = ('진로취업', 'general') if kind == 'CAREER' else ('교수', None)
    db.execute('''INSERT INTO dc.counsel_request(id,student_uid,type_code,legacy_type,care_track,status_code,method_code,
      topic,requested_at,slot_date,snapshot,source_payload) VALUES(%s,%s,%s,%s,%s,%s,'OFFLINE','검증',now(),%s,'{}','{}')''',
      (f'cs-test-{day}-{kind}-{status}', UID, kind, legacy, track, status, day))


def create(client, month='2031-03', opens='2031-03-01', closes='2031-03-31', who=STAFF):
    return client.post('/api/v1/counsel-surveys', headers=headers(who),
                       json={'month': month, 'opensOn': opens, 'closesOn': closes})


def mine(client):
    return client.get('/api/v1/my/counsel-surveys', headers=headers(STUDENT)).json()['items']


def submit(client, survey_id, answers=None):
    return client.post(f'/api/v1/my/counsel-surveys/{survey_id}', headers=headers(STUDENT), json={'answers': answers or SCALES})


def others_respond(db, survey_id, answers, count=2):  # noqa: F811
    """다른 학생들의 응답 — 결과 공개 기준을 채운다."""
    for row in db.execute('SELECT intg_uid FROM dc.student WHERE intg_uid<>%s ORDER BY 1 LIMIT %s', (UID, count)).fetchall():
        db.execute('INSERT INTO dc.counsel_survey_participant VALUES(%s,%s,%s)', (survey_id, row['intg_uid'], DAY))
        response = db.execute('INSERT INTO dc.counsel_survey_response(survey_id) VALUES(%s) RETURNING id', (survey_id,)).fetchone()['id']
        for code, value in answers.items():
            db.execute('INSERT INTO dc.counsel_survey_answer(response_id,item_code,value) VALUES(%s,%s,%s)', (response, code, value))


def stats_of(client, survey):
    return client.get(f"/api/v1/counsel-surveys/{survey['id']}/stats", headers=headers(STAFF)).json()


def close(monkeypatch):
    monkeypatch.setattr(counsel_surveys, 'today', lambda: date(2031, 4, 1))


def test_only_career_counselor_and_admin_manage(client):
    assert create(client, who=STUDENT).status_code == 403
    assert create(client, who='psych_lee').status_code == 403
    assert create(client).status_code == 201
    assert create(client).status_code == 409                       # 한 달에 한 건
    assert create(client, '2031-02', '2031-02-01', '2031-02-28', ADMIN).status_code == 201
    assert create(client, '2031-04', '2031-03-31', '2031-04-30').status_code == 422
    assert create(client, '2031-04', '2031-04-10', '2031-04-01').status_code == 422
    assert client.get('/api/v1/my/counsel-surveys', headers=headers(STAFF)).status_code == 403


def test_target_is_a_completed_career_counsel_in_that_month(client, db):  # noqa: F811
    survey = create(client).json()
    counseled(db, '2031-02-28')
    counseled(db, '2031-03-05', status='CONFIRMED')
    counseled(db, '2031-03-06', 'PROF')
    assert [(i['month'], i['status'], i['eligible']) for i in mine(client)] == [('2031-03', 'OPEN', False)]
    assert submit(client, survey['id']).status_code == 403
    counseled(db, '2031-03-31')
    assert mine(client)[0]['eligible'] is True
    assert client.get('/api/v1/counsel-surveys', headers=headers(STAFF)).json()['items'][0]['targets'] == 1


def test_status_follows_the_period(client, db):  # noqa: F811
    counseled(db, '2031-01-10')
    closed = create(client, '2031-01', '2031-01-01', '2031-03-19').json()
    create(client, '2031-03', '2031-03-21', '2031-03-31')          # 아직 시작 전 — 학생에게 안 보인다
    assert closed['status'] == 'CLOSED'
    assert [i['month'] for i in mine(client)] == ['2031-01']
    assert submit(client, closed['id']).status_code == 409


def test_submit_once_and_answers_are_not_linked_to_the_student(client, db, monkeypatch):  # noqa: F811
    counseled(db, '2031-03-05')
    survey = create(client).json()
    form = client.get(f"/api/v1/my/counsel-surveys/{survey['id']}", headers=headers(STUDENT)).json()
    assert [len(a['items']) for a in form['areas']] == [2, 2, 3, 2, 1]
    assert submit(client, survey['id'], {'Q01': 5}).status_code == 422
    assert submit(client, survey['id'], {**SCALES, 'Q01': 6}).status_code == 422
    assert submit(client, survey['id'], {**SCALES, 'Q99': 5}).status_code == 422
    assert submit(client, survey['id'], {**SCALES, 'Q10': ' 친절했습니다 '}).status_code == 201
    assert submit(client, survey['id']).status_code == 409
    columns = {r['column_name'] for r in db.execute('''SELECT column_name FROM information_schema.columns
      WHERE table_schema='dc' AND table_name IN ('counsel_survey_response','counsel_survey_answer')''').fetchall()}
    assert columns == {'id', 'survey_id', 'response_id', 'item_group', 'item_code', 'value', 'text_value'}
    others_respond(db, survey['id'], SCALES)
    stats = stats_of(client, survey)                                # 인원을 채워도 진행 중이면 참여 수만
    assert (stats['responses'], stats['published'], stats['score'], stats['areas'], stats['comments']) == (3, False, None, [], [])
    close(monkeypatch)
    stats = stats_of(client, survey)
    assert (stats['responses'], stats['published'], stats['score'], stats['total']['avg']) == (3, True, 80.0, 4.0)
    assert [(a['label'], len(a['items'])) for a in stats['areas']] == [
        ('예약 만족도', 2), ('서비스 만족도', 2), ('대응 만족도', 3), ('사후관리 만족도', 2)]
    assert stats['comments'][0]['answers'] == ['친절했습니다']
    assert UID not in str(stats)


def test_results_stay_hidden_below_the_minimum_and_lock_the_period_once_shown(client, db, monkeypatch):  # noqa: F811
    counseled(db, '2031-03-05')
    survey = create(client).json()
    assert submit(client, survey['id']).status_code == 201
    others_respond(db, survey['id'], SCALES, 1)
    close(monkeypatch)
    assert (stats_of(client, survey)['published'], stats_of(client, survey)['score']) == (False, None)
    url, body = f"/api/v1/counsel-surveys/{survey['id']}", {'opensOn': '2031-03-01', 'closesOn': '2031-04-10'}
    assert client.patch(url, headers=headers(STAFF), json={**body, 'expectedVersion': 1}).json()['status'] == 'OPEN'
    assert client.patch(url, headers=headers(STAFF), json={**body, 'closesOn': '2031-03-31', 'expectedVersion': 2}).status_code == 200
    last = db.execute('SELECT intg_uid FROM dc.student WHERE intg_uid<>%s ORDER BY 1 OFFSET 1 LIMIT 1', (UID,)).fetchone()['intg_uid']
    db.execute('INSERT INTO dc.counsel_survey_participant VALUES(%s,%s,%s)', (survey['id'], last, DAY))
    assert client.patch(url, headers=headers(STAFF), json={**body, 'expectedVersion': 3}).status_code == 409


def test_score_averages_areas_not_questions(client, db, monkeypatch):  # noqa: F811
    counseled(db, '2031-03-05')
    survey = create(client).json()
    # 대응(3문항)만 1점 — 문항 평균이면 73.3점, 영역 평균이면 (5+5+1+5)/4×20 = 80점.
    answers = {**{code: 5 for code in SCALES}, 'Q05': 1, 'Q06': 1, 'Q07': 1}
    assert submit(client, survey['id'], answers).status_code == 201
    others_respond(db, survey['id'], answers)

    def indicator(**params):
        body = client.get('/api/v1/stats/kpi', params={'from': '2031-03-15', 'to': '2031-03-20', **params}, headers=headers(STAFF)).json()
        return next(i for g in body['groups'] for i in g['indicators'] if i['key'] == 'counsel_satisfaction')
    assert indicator()['value'] is None                             # 마감 전에는 KPI 에도 넣지 않는다
    close(monkeypatch)
    # 문항의 영역을 나중에 바꿔도 등록 때 저장한 영역으로 계산한다.
    db.execute("UPDATE dc.code_item SET up_code='RESERVE' WHERE group_code='COUNSEL_SURVEY_ITEM' AND code='Q05'")
    assert stats_of(client, survey)['score'] == 80.0
    assert (indicator()['value'], indicator()['status']) == (80.0, 'OK')
    assert indicator(grade=3)['value'] is None and '익명' in indicator(grade=3)['note']


def test_reminder_once_a_day_until_submitted(client, db, monkeypatch):  # noqa: F811
    counseled(db, '2031-03-05')
    survey = create(client).json()

    def count():
        return db.execute('''SELECT count(*) AS n FROM dc.notification WHERE recipient_uid=%s
          AND source_kind='COUNSEL_SURVEY' AND source_id LIKE %s''', (UID, f"{survey['id']}:%")).fetchone()['n']

    def todos(day):
        return [i for i in weekly_items(db, UID, day)['items'] if i['id'].startswith('counsel-survey:')]

    def poll():
        assert client.get('/api/v1/notifications/summary', headers=headers(STUDENT)).status_code == 200
    poll()
    poll()
    assert count() == 1
    assert [(i['dday'], i['done'], i['to']) for i in todos(DAY)] == [(0, False, f"/counsel/satisfaction/{survey['id']}")]
    monkeypatch.setattr(counsel_surveys, 'today', lambda: date(2031, 3, 21))
    poll()
    assert count() == 2
    assert submit(client, survey['id']).status_code == 201
    monkeypatch.setattr(counsel_surveys, 'today', lambda: date(2031, 3, 22))
    poll()
    assert count() == 2
    assert [(i['state'], i['date']) for i in todos(date(2031, 3, 22))] == [('completed', '2031-03-21')]


def test_update_and_delete_guard_versions_and_responses(client, db):  # noqa: F811
    counseled(db, '2031-03-05')
    survey = create(client).json()
    url = f"/api/v1/counsel-surveys/{survey['id']}"
    body = {'opensOn': '2031-03-01', 'closesOn': '2031-04-10', 'expectedVersion': 1}
    assert client.patch(url, headers=headers(STAFF), json=body).json()['closesOn'] == '2031-04-10'
    assert client.patch(url, headers=headers(STAFF), json=body).status_code == 409
    assert submit(client, survey['id']).status_code == 201
    assert client.delete(url+'?expectedVersion=2', headers=headers(STAFF)).status_code == 409
    empty = create(client, '2031-02', '2031-02-01', '2031-02-28').json()
    assert client.delete(f"/api/v1/counsel-surveys/{empty['id']}?expectedVersion=1", headers=headers(STAFF)).status_code == 200


def test_menus(db):  # noqa: F811
    rows = db.execute('''SELECT menu_code,role_code FROM dc.menu_auth
      WHERE menu_code IN ('stu-counsel.5','counsel.12','adm-counsel.satisfaction')''').fetchall()
    assert {(r['menu_code'], r['role_code']) for r in rows} == {
        ('stu-counsel.5', 'student'), ('counsel.12', 'career'), ('adm-counsel.satisfaction', 'AUTH0006')}


def test_kpi_counts_only_the_surveys_it_locked(client, db, monkeypatch):  # noqa: F811
    counseled(db, '2031-03-05')
    survey = create(client).json()
    assert submit(client, survey['id']).status_code == 201
    others_respond(db, survey['id'], SCALES)
    days = iter([date(2031, 3, 31)])                                # 잠글 때는 마지막 날, 그다음 자정이 지난다
    monkeypatch.setattr(counsel_surveys, 'today', lambda: next(days, date(2031, 4, 1)))
    assert counsel_surveys.score_100(db, 's.id=%s', [survey['id']]) is None
    assert counsel_surveys.score_100(db, 's.id=%s', [survey['id']]) == 80.0

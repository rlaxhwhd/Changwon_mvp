"""Referral access boundaries and transactional workflow in a rollback-only DB."""
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row
from app.db import connection
from app.main import app
from app.settings import settings
from test_api import headers


@pytest.fixture
def db(client):
    assert settings.db_name.endswith('_test')
    conn = psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row)
    conn.execute('SET LOCAL jit=off')
    def override():
        yield conn
    app.dependency_overrides[connection] = override
    try:
        yield conn
    finally:
        app.dependency_overrides.pop(connection, None)
        conn.rollback()
        conn.close()


def prefill(client, student='chaewon', who='career_kim'):
    return client.get(f'/api/v1/psych-referrals/form-prefill?studentId={student}', headers=headers(who))


def form(client, student='chaewon', **changes):
    # 서명은 의뢰서에 찍히는 학생 이름과 같아야 한다 — 미리 채우기 응답에서 가져온다.
    return {'background': '상담 중 학생이 불면·불안을 호소해 심리상담을 권했고 학생이 희망함', 'notes': '',
            'emergencyPhone': '010-0000-0000', 'manager': {'kind': 'ADVISOR', 'name': '김교수', 'phone': ''},
            'studentSignature': prefill(client, student).json()['name'], 'consent': True, **changes}


def create(client, **changes):
    student = changes.get('studentId', 'chaewon')
    body = {'studentId': 'chaewon', 'counselorId': 'psych_lee', 'reasonCode': 'BEHAVIOR_HABIT', **changes}
    if 'form' not in changes:
        body['form'] = form(client, student)
    elif changes['form'] is None:
        body.pop('form')
    return client.post('/api/v1/psych-referrals', headers=headers('career_kim'), json=body)


def transition(client, row, action, who='psych_lee'):
    return client.post(f"/api/v1/psych-referrals/{row['id']}/transition", headers=headers(who),
                       json={'action': action, 'version': row['version']})


def test_workflow_and_immutable_history(client, db):
    response = create(client)
    assert response.status_code == 201, response.text
    row = response.json()
    assert row['reason'] == '행동·습관'
    assert row['status'] == 'PENDING'
    inbox = client.get('/api/v1/psych-referrals', headers=headers('psych_lee')).json()
    assert row['id'] in [r['id'] for r in inbox['items']]
    assert inbox['counts']['PENDING'] >= 1
    accepted = transition(client, row, 'ACCEPT')
    assert accepted.status_code == 200
    assert accepted.json()['acceptedAt']
    assert transition(client, row, 'ACCEPT').status_code == 409
    done = transition(client, accepted.json(), 'COMPLETE')
    assert done.status_code == 200 and done.json()['status'] == 'DONE'
    assert done.json()['completedAt']
    notifications = db.execute("SELECT source_id,body FROM dc.notification WHERE source_kind='PSYCH_REFERRAL' AND source_id LIKE %s", (row['id']+':%',)).fetchall()
    assert len(notifications) == 3
    assert all('행동·습관' not in n['body'] for n in notifications)
    assert db.execute('SELECT count(*) AS n FROM dc.psych_referral_event WHERE referral_id=%s', (row['id'],)).fetchone()['n'] == 3
    with pytest.raises(psycopg.Error), db.transaction():
        db.execute('DELETE FROM dc.psych_referral_event WHERE referral_id=%s', (row['id'],))


def test_duplicate_and_invalid_transition_and_cancel(client, db):
    row = create(client).json()
    assert create(client).status_code == 409
    assert transition(client, row, 'COMPLETE').status_code == 409
    assert transition(client, row, 'ACCEPT', 'career_kim').status_code == 409
    cancelled = transition(client, row, 'CANCEL', 'career_kim')
    assert cancelled.status_code == 200 and cancelled.json()['cancelledAt']
    assert create(client).status_code == 201


def test_cannot_cancel_after_acceptance(client, db):
    row = transition(client, create(client).json(), 'ACCEPT').json()
    assert transition(client, row, 'CANCEL', 'career_kim').status_code == 409


@pytest.mark.parametrize('kind', ['STUDENT', 'professor', 'admin'])
def test_non_counselor_denied(client, db, kind):
    who = 'chaewon'
    if kind != 'STUDENT':
        who = 'referral-denied-' + uuid4().hex
        db.execute("INSERT INTO dc.person VALUES(%s,%s,'Denied role','STAFF','local','{}',1)", (who, who))
        db.execute("INSERT INTO dc.staff VALUES(%s,%s,'{}',1)", (who, kind))
    response = client.get('/api/v1/psych-referrals', headers=headers(who))
    assert response.status_code == 403


def test_other_psych_cannot_read_or_change(client, db):
    other = 'psych-referral-test-' + uuid4().hex
    db.execute("INSERT INTO dc.person VALUES(%s,%s,'Other psych','STAFF','local','{}',1)", (other, other))
    db.execute("INSERT INTO dc.staff VALUES(%s,'psych','{}',1)", (other,))
    row = create(client).json()
    assert client.get('/api/v1/psych-referrals', headers=headers(other)).json()['items'] == []
    assert transition(client, row, 'ACCEPT', other).status_code == 404


def test_scope_reason_and_recipient_validation(client, db):
    assert create(client, reasonCode='free text').status_code == 422
    assert create(client, counselorId='career_kim').status_code == 422
    assert create(client, notes='not allowed').status_code == 422
    new = 'referral-student-' + uuid4().hex
    db.execute("INSERT INTO dc.person VALUES(%s,%s,'Unscoped','STUDENT','local','{}',1)", (new, new))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label) VALUES(%s,%s,'test')", (new, new))
    # 담당 학생 개념이 없다(2026-10-26) — 배정·상담 이력이 없는 학생도 학생 목록 검색(GET /students)으로 찾아 연계한다.
    search = client.get('/api/v1/students?q=Unscoped', headers=headers('career_kim')).json()
    assert new in [s['id'] for s in search['items']]
    assert create(client, studentId=new).status_code == 201


def test_options_and_search_and_psych_cannot_send(client, db):
    options = client.get('/api/v1/psych-referrals/options', headers=headers('career_kim')).json()
    assert [(r['code'], r['label']) for r in options['reasons']] == [
        ('ADJUSTMENT', '적응문제'), ('RELATIONSHIP', '대인관계'), ('PERSONALITY_EMOTION', '성격·정서'),
        ('BEHAVIOR_HABIT', '행동·습관'), ('EXISTENTIAL', '실존문제')]
    assert 'psych_lee' in [r['id'] for r in options['counselors']]
    assert client.post('/api/v1/psych-referrals', headers=headers('psych_lee'), json={
        'studentId': 'chaewon', 'counselorId': 'psych_lee', 'reasonCode': 'BEHAVIOR_HABIT', 'form': form(client)}).status_code == 403


def test_status_filter_and_page_validation(client, db):
    row = create(client).json()
    result = client.get('/api/v1/psych-referrals?status=DONE', headers=headers('career_kim')).json()
    assert row['id'] not in [r['id'] for r in result['items']]
    assert client.get('/api/v1/psych-referrals?page=0', headers=headers('career_kim')).status_code == 422


def test_referral_form_consent_required(client, db):
    # 상담의뢰서(0039) — 동의·서명·의뢰 경위가 없으면 연계 요청이 만들어지지 않는다.
    assert create(client, form=None).status_code == 422
    assert create(client, form=form(client, consent=False)).status_code == 422
    no_consent = form(client); no_consent.pop('consent')
    assert create(client, form=no_consent).status_code == 422
    assert create(client, form=form(client, studentSignature='다른사람')).status_code == 422
    assert create(client, form=form(client, background='   ')).status_code == 422
    assert create(client, form=form(client, background='가' * 2001)).status_code == 422
    assert create(client, form=form(client, senderName='x')).status_code == 422
    assert create(client, form=form(client, manager={'kind': 'FRIEND'})).status_code == 422
    name = prefill(client).json()['name']
    spaced = ' '.join(name)
    response = create(client, form=form(client, studentSignature=spaced, manager=None))
    assert response.status_code == 201, response.text
    row = response.json()
    assert row['hasForm'] is True
    saved = db.execute('SELECT referral_form,consented_at FROM dc.psych_referral WHERE id=%s', (row['id'],)).fetchone()
    assert saved['consented_at'] is not None
    assert saved['referral_form']['student']['name'] == name
    assert saved['referral_form']['senderName'] == row['senderName']
    assert saved['referral_form']['manager'] is None and 'consent' not in saved['referral_form']


def test_referral_form_prefill_and_view_scope(client, db):
    data = prefill(client)
    assert data.status_code == 200 and data.headers['cache-control'] == 'no-store'
    assert set(data.json()) == {'name', 'studentNo', 'sex', 'college', 'dept', 'grade'}
    assert prefill(client, who='psych_lee').status_code == 403
    assert prefill(client, student='no-such-student').status_code == 404
    row = create(client).json()
    url = f"/api/v1/psych-referrals/{row['id']}/form"
    sent = client.get(url, headers=headers('career_kim'))
    assert sent.status_code == 200 and sent.headers['cache-control'] == 'no-store'
    assert sent.json()['form']['background'].startswith('상담 중') and sent.json()['consentedAt']
    assert client.get(url, headers=headers('psych_lee')).status_code == 200
    for kind in ('psych', 'career'):
        other = f'referral-form-{kind}-' + uuid4().hex
        db.execute("INSERT INTO dc.person VALUES(%s,%s,'Other','STAFF','local','{}',1)", (other, other))
        db.execute("INSERT INTO dc.staff VALUES(%s,%s,'{}',1)", (other, kind))
        assert client.get(url, headers=headers(other)).status_code == 404
    assert client.get(url, headers=headers('chaewon')).status_code == 403
    # 의뢰서 이전의 옛 연계(두 열 NULL)는 열람할 의뢰서가 없다. 같은 학생의 열린 연계는 하나뿐이라 취소 상태로 넣는다.
    legacy = db.execute('''INSERT INTO dc.psych_referral(student_uid,sender_uid,recipient_uid,reason_code,status,cancelled_at)
      SELECT student_uid,sender_uid,recipient_uid,reason_code,'CANCELLED',now() FROM dc.psych_referral WHERE id=%s RETURNING id''',
      (row['id'],)).fetchone()['id']
    assert client.get(f'/api/v1/psych-referrals/{legacy}/form', headers=headers('career_kim')).status_code == 404


def test_referral_form_is_immutable_in_db(client, db):
    row = create(client).json()
    with pytest.raises(psycopg.Error), db.transaction():
        db.execute("UPDATE dc.psych_referral SET referral_form='{}'::jsonb WHERE id=%s", (row['id'],))
    with pytest.raises(psycopg.Error), db.transaction():
        db.execute('''INSERT INTO dc.psych_referral(student_uid,sender_uid,recipient_uid,reason_code,status,cancelled_at,consented_at)
          SELECT student_uid,sender_uid,recipient_uid,reason_code,'CANCELLED',now(),now() FROM dc.psych_referral WHERE id=%s''', (row['id'],))
    # 상태 전이 UPDATE 는 의뢰서 열을 건드리지 않아 트리거가 발동하지 않는다.
    assert transition(client, row, 'ACCEPT').status_code == 200

from datetime import datetime, timedelta, timezone
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi import HTTPException

from app import hrtest_sync
from app.diagnosis_retake import state
from app.gates import diagnosis_gate
from app.db import pool
from app.roadmap import check_counsel_basis
from test_api import headers
from academic_test_support import add_academic_dept, add_academic_user
from test_hrtest import item
from test_psych_referrals import db  # noqa: F401


def student(db):
    return db.execute("SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid) WHERE p.alias='chaewon'").fetchone()


def result(db, who, test='ccore', kind='진로설정형', future=False):
    body = item()
    body['attempt_id'] = int(uuid4().hex[:12], 16)
    moment = datetime.now(timezone.utc) + (timedelta(seconds=2) if future else -timedelta(days=2))
    body.update(started_at=moment.isoformat(), completed_at=(moment + timedelta(seconds=1)).isoformat())
    body['types'] = {'overall': kind}
    hrtest_sync.store_results(db, who, test, [body])
    return body


def test_shared_request_approval_permissions_and_history(client, db):
    who = student(db)
    result(db, who)
    result(db, who, test='c2')
    c2_count = db.execute("SELECT count(*) AS n FROM dc.diagnosis_attempt WHERE student_uid=%s AND test_id='c2'", (who['intg_uid'],)).fetchone()['n']
    db.execute("UPDATE dc.diagnosis_attempt SET status_code='NOT_STARTED',completed_at=NULL WHERE student_uid=%s AND test_id='c3'", (who['intg_uid'],))
    db.execute("UPDATE dc.roadmap_item SET status='TODO',completion_source_code=NULL,completed_at=NULL WHERE student_uid=%s", (who['intg_uid'],))
    assert client.post('/api/v1/diagnosis/external/ccore/launch', headers=headers('chaewon')).status_code == 403
    first = client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'))
    assert first.status_code == 201, first.text
    second = client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'))
    assert len(second.json()['requests']) == len(first.json()['requests']) == 1
    key = str(first.json()['requests'][0]['id'])
    assert db.execute("SELECT count(*) AS n FROM dc.notification WHERE source_kind='diagnosis-request' AND source_id=%s", (key,)).fetchone()['n'] == 8
    # No assignment is needed for any career counselor.
    url = '/api/v1/diagnosis/students/chaewon/retakes/ccore'
    assert client.post(url, headers=headers('chaewon')).status_code == 403
    assert client.post(url, headers=headers('kor-1')).status_code == 403
    for counselor in ('career_park', 'career_kim', 'psych_lee'):
        approved = client.post(url, headers=headers(counselor))
        assert approved.status_code == 200, approved.text
        assert approved.json()['permissions']['ccore'] is True
        assert len(approved.json()['requests']) == 1
    assert client.post('/api/v1/diagnosis/external/ccore/launch', headers=headers('chaewon')).status_code == 200
    result(db, who)  # Old imported history cannot consume approval.
    assert state(db, who['intg_uid'])['permissions']['ccore']
    result(db, who, kind='역량성장형', future=True)
    data = state(db, who['intg_uid'])
    assert data['requests'][0]['status'] == 'COMPLETED'
    assert data['diagnosticType'] == 'T3'
    assert data['permissions']['ccore'] is False
    assert data['permissions']['c3'] is True
    assert 'c2' not in data['permissions']
    assert db.execute("SELECT count(*) AS n FROM dc.diagnosis_attempt WHERE student_uid=%s AND test_id='c2'", (who['intg_uid'],)).fetchone()['n'] == c2_count
    assert diagnosis_gate(db, who['intg_uid'])[0]['code'] == 'T3'


@pytest.mark.parametrize('test_id', ['ccore', 'c3'])
def test_reject_pending_request_preserves_history_and_new_request(client, db, test_id):
    who = student(db)
    result(db, who, kind='역량성장형')
    result(db, who, test='c3', kind='역량성장형')
    uid = who['intg_uid']
    before = db.execute('SELECT count(*) AS n FROM dc.diagnosis_attempt WHERE student_uid=%s', (uid,)).fetchone()['n']
    response = client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId': test_id})
    assert response.status_code == 201, response.text
    request = next(q for q in response.json()['requests'] if q['testId'] == test_id and q['status'] == 'PENDING')
    base = f'/api/v1/diagnosis/students/chaewon/retakes/{test_id}'
    path = f"{base}/{request['id']}/reject"
    for actor in ('chaewon', 'kor-1'):
        assert client.post(path, headers=headers(actor)).status_code == 403
    assert client.post(path.replace('/chaewon/', '/jiwoo/'), headers=headers('career_kim')).status_code == 409
    assert client.post(path.replace(f'/{test_id}/', '/c6/'), headers=headers('career_kim')).status_code == 409
    rejected = client.post(path, headers=headers('career_kim'))
    assert rejected.status_code == 200, rejected.text
    row = next(q for q in rejected.json()['requests'] if q['id'] == request['id'])
    assert row['status'] == 'CANCELLED' and row['approvedAt'] is None
    assert row['cancelledAt'] and row['cancelledBy']
    assert not rejected.json()['permissions'].get(test_id)
    assert db.execute('SELECT count(*) AS n FROM dc.diagnosis_attempt WHERE student_uid=%s', (uid,)).fetchone()['n'] == before
    assert client.post(path, headers=headers('psych_lee')).status_code == 409
    assert db.execute("SELECT count(*) AS n FROM dc.notification WHERE source_kind='diagnosis-request-rejected' AND source_id=%s", (str(request['id']),)).fetchone()['n'] == 1
    again = client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId': test_id})
    new = next(q for q in again.json()['requests'] if q['testId'] == test_id and q['status'] == 'PENDING')
    assert new['id'] != request['id']
    assert client.post(path, headers=headers('career_kim')).status_code == 409
    approved = client.post(base, headers=headers('career_kim'))
    assert approved.status_code == 200, approved.text
    assert client.post(f"{base}/{new['id']}/reject", headers=headers('career_kim')).status_code == 409
    assert state(db, uid)['permissions'][test_id]
    result(db, who, test=test_id, kind='역량성장형', future=True)
    assert next(q for q in state(db, uid)['requests'] if q['id'] == new['id'])['status'] == 'COMPLETED'
    assert client.post(f"{base}/{new['id']}/reject", headers=headers('career_kim')).status_code == 409


def test_progress_exact_threshold_and_repeat_per_plan(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who)
    # Use the actual roadmap aggregation over 200 live required items.
    db.execute('DELETE FROM dc.roadmap_item WHERE student_uid=%s', (uid,))
    db.execute('''INSERT INTO dc.roadmap_item(id,student_uid,axis,position,title,priority,importance,why,entry,status,completion_source_code)
      SELECT 'retake-'||%s||'-'||n,%s,'IAP',n,'Threshold test','P0','REQUIRED','Test','REQUIRED',CASE WHEN n<=99 THEN 'DONE' ELSE 'TODO' END,
      CASE WHEN n<=99 THEN 'LEGACY' END
      FROM generate_series(1,200) n''', (uuid4().hex, uid))
    assert db.execute('SELECT pct FROM dc.roadmap_progress(%s,now())', (uid,)).fetchone()['pct'] == 50
    assert state(db, uid)['requests'] == []
    db.execute("UPDATE dc.roadmap_item SET status='DONE',completion_source_code='LEGACY' WHERE student_uid=%s AND position=100", (uid,))
    data = state(db, uid)
    assert data['guide']['stage'] == 'core'
    assert len(state(db, uid)['requests']) == 1
    result(db, who, future=True)
    db.execute('UPDATE dc.roadmap SET version=version+1 WHERE student_uid=%s', (uid,))
    assert len(state(db, uid)['requests']) == 2


def test_t5_no_automatic_grant_and_first_attempt_no_request(client, db):
    who = student(db)
    db.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source) VALUES(%s,'T5','counsel')", (who['intg_uid'],))
    db.execute("UPDATE dc.roadmap_item SET status='DONE',completion_source_code='LEGACY' WHERE student_uid=%s", (who['intg_uid'],))
    assert state(db, who['intg_uid'])['requests'] == []
    assert client.post('/api/v1/diagnosis/retake-request', headers=headers('jiwoo')).status_code == 409


def test_t5_is_psych_center_type_and_locks_care7(client, db):
    # 2026-12-15: C-5 폐지 — T5 는 후속진단이 없는 학생상담센터 연계 유형이고, 이미 얻은 자격이 있어도 CARE 7+ 가 잠긴다.
    from app.care7_cycle import year_start
    from app.gates import employment_gate, program_gate
    who = student(db)
    db.execute('''INSERT INTO dc.care7_annual_access(student_uid,year,roadmap_version) VALUES(%s,%s,1)
      ON CONFLICT DO NOTHING''', (who['intg_uid'], year_start().year))
    result(db, who, kind='취약관리형')
    assert not program_gate(db, who['intg_uid'])['eligible'] and not employment_gate(db, who['intg_uid'])['eligible']
    data = state(db, who['intg_uid'])
    assert data['diagnosticType'] == 'T5' and data['followUpTest'] is None and 'c5' not in data['permissions']
    assert data['annual']['psychCenter'] is True and data['annual']['eligible'] is False
    _, reasons = diagnosis_gate(db, who['intg_uid'])
    assert [r['code'] for r in reasons] == ['PSYCH_CENTER_TYPE']
    # 아니오 → C-CORE 재진단 요청(상담사 승인)은 그대로 열린다.
    assert client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon')).status_code == 201


@pytest.mark.parametrize('test_id', ['ccore', 'c3'])
def test_concurrent_requests_and_approvals_are_single_use(client, test_id):
    uid = 'retake-' + uuid4().hex
    with pool.connection() as conn:
        conn.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'Retake concurrency fixture','STUDENT','fixture')", (uid, uid))
        conn.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade) VALUES(%s,%s,'Test',1)", (uid, uuid4().hex[:18]))
        conn.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source) VALUES(%s,'T3','counsel')", (uid,))
        conn.execute("INSERT INTO dc.diagnosis_attempt(id,student_uid,test_id,attempt_no,status_code,started_at,completed_at,payload) VALUES(%s,%s,%s,1,'DONE',now(),now(),'{}')", (uuid4().hex, uid, test_id))
    def request(_):
        return client.post('/api/v1/diagnosis/retake-request', headers=headers(uid),
                           **({'json': {'testId': test_id}} if test_id != 'ccore' else {}))
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(request, range(2)))
    assert all(r.status_code == 201 for r in responses)
    assert responses[0].json()['requests'][0]['id'] == responses[1].json()['requests'][0]['id']
    def approve(actor):
        return client.post(f'/api/v1/diagnosis/students/{uid}/retakes/{test_id}', headers=headers(actor))
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(approve, ('career_kim', 'psych_lee')))
    assert all(r.status_code == 200 for r in responses)
    with pool.connection() as conn:
        assert conn.execute('SELECT count(*) AS n FROM dc.diagnosis_retake WHERE student_uid=%s', (uid,)).fetchone()['n'] == 1
        assert conn.execute("SELECT count(*) AS n FROM dc.notification WHERE recipient_uid=%s AND source_kind='diagnosis-approved'", (uid,)).fetchone()['n'] == 1


def test_followup_request_approval_and_completion_preserve_other_tests(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who, test='c3')
    assert not state(db, uid)['permissions']['c3']
    first = client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId': 'c3'})
    assert first.status_code == 201, first.text
    request = next(q for q in first.json()['requests'] if q['testId'] == 'c3')
    assert request['status'] == 'PENDING'
    assert not any(q['testId'] == 'ccore' for q in first.json()['requests'])
    assert first.json()['annual']['eligible']
    second = client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId': 'c3'})
    assert next(q['id'] for q in second.json()['requests'] if q['testId'] == 'c3') == request['id']
    notices = db.execute("SELECT title FROM dc.notification WHERE source_kind='diagnosis-request' AND source_id=%s", (str(request['id']),)).fetchall()
    assert len(notices) == 8 and all('C-3' in row['title'] for row in notices)
    assert client.post('/api/v1/diagnosis/external/c3/launch', headers=headers('chaewon')).status_code == 403
    approved = client.post('/api/v1/diagnosis/students/chaewon/retakes/c3', headers=headers('career_park'))
    assert approved.status_code == 200 and approved.json()['permissions']['c3']
    assert client.post('/api/v1/diagnosis/external/c3/launch', headers=headers('chaewon')).status_code == 200
    result(db, who, test='c3', future=True)
    data = state(db, uid)
    assert next(q['status'] for q in data['requests'] if q['testId'] == 'c3') == 'COMPLETED'
    assert not data['permissions']['c3'] and data['annual']['eligible']


def test_old_followup_remains_readable_but_student_cannot_request_after_type_change(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who, test='c3')
    db.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source) VALUES(%s,'T4','counsel')", (uid,))
    response = client.get('/api/v1/diagnosis/students/chaewon', headers=headers('chaewon'))
    assert response.status_code == 200
    assert any(r['testId'] == 'c3' for r in response.json()['results'])
    assert response.json()['retake']['followUpTest'] == 'c4'
    assert client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId': 'c3'}).status_code == 409
    assert client.post('/api/v1/diagnosis/external/c3/launch', headers=headers('chaewon')).status_code == 403
    result(db, who, test='c4')
    assert client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId': 'c4'}).status_code == 201


def test_followup_request_validation_and_student_only(client, db):
    url = '/api/v1/diagnosis/retake-request'
    assert client.post(url, headers=headers('career_kim'), json={'testId': 'c3'}).status_code == 403
    assert client.post(url, headers=headers('chaewon'), json={'testId': 'unknown'}).status_code == 422
    assert client.post(url, headers=headers('chaewon'), json={'testId': 'c3', 'studentId': 'jiwoo'}).status_code == 422
    assert client.post(url, headers=headers('jiwoo'), json={'testId': 'c3'}).status_code == 409


def test_diagnosed_roster_and_metadata_use_same_filter(client, db):
    who = student(db)
    uid = who['intg_uid']
    add_academic_user(db, uid, usr_nm='Retake Test', hofc_sta_cd='0001', stu_schgr='3')
    db.execute("INSERT INTO dc.diagnosis_retake(student_uid,test_id,source,status) VALUES(%s,'ccore','STUDENT','PENDING')", (uid,))
    db.execute('SET LOCAL ROLE dc_app')
    response = client.get('/api/v1/academic-students?filters.diagnosed=Y', headers=headers('psych_lee'))
    assert response.status_code == 200, response.text
    # 진단관리 표의 신청 날짜 — 학생이 낸 마지막 재검사 요청 시각.
    assert next(r for r in response.json()['items'] if r['id'] == uid)['retakeRequestedAt']
    metadata = client.get('/api/v1/academic-students/metadata?diagnosed=true', headers=headers('psych_lee'))
    assert metadata.status_code == 200, metadata.text
    assert response.json()['totalCount'] == metadata.json()['summary']['total']
    assert any(r['id'] == uid for r in response.json()['items'])
    for row in response.json()['items']:
        assert db.execute("SELECT 1 FROM dc.diagnosis_attempt WHERE student_uid=%s AND status_code IN ('DONE','REVIEW','INCOMPLETE')", (row['id'],)).fetchone()


def test_old_counsel_cannot_bypass_retest_roadmap_cycle(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who)
    old = db.execute("SELECT id FROM dc.counsel_request WHERE student_uid=%s AND care_track='care7' AND status_code='DONE' LIMIT 1", (uid,)).fetchone()
    assert old
    response = client.post('/api/v1/diagnosis/students/chaewon/retakes/ccore', headers=headers('career_kim'))
    assert response.status_code == 200
    with pytest.raises(HTTPException) as error:
        check_counsel_basis(db, uid, old['id'])
    assert error.value.detail['code'] == 'RETEST_COUNSEL_REQUIRED'
    result(db, who, kind='역량성장형', future=True)
    with pytest.raises(HTTPException) as error:
        check_counsel_basis(db, uid, old['id'])
    assert error.value.detail['code'] == 'RETEST_COUNSEL_REQUIRED'


def test_stale_followup_approval_cannot_bypass_new_core_type(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who, test='c3')
    approved = client.post('/api/v1/diagnosis/students/chaewon/retakes/c3', headers=headers('career_kim'))
    assert approved.status_code == 200, approved.text
    assert approved.json()['permissions']['c3']
    assert client.post('/api/v1/diagnosis/students/chaewon/retakes/ccore', headers=headers('career_kim')).status_code == 200
    result(db, who, kind='우수인재형', future=True)
    data = state(db, uid)
    assert data['followUpTest'] == 'c6' and data['permissions']['c6']
    assert not data['permissions']['c3']
    # The old grant still exists for audit/cancellation, but can never launch.
    assert any(q['testId'] == 'c3' and q['status'] == 'APPROVED' for q in data['requests'])
    assert client.post('/api/v1/diagnosis/external/c3/launch', headers=headers('chaewon')).status_code == 403
    assert client.post('/api/v1/diagnosis/students/chaewon/retakes/c3', headers=headers('career_park')).status_code == 409
    assert client.post('/api/v1/diagnosis/retake-request', headers=headers('chaewon'), json={'testId':'c3'}).status_code == 409
    readable = client.get('/api/v1/diagnosis/students/chaewon', headers=headers('chaewon')).json()
    assert any(r['testId'] == 'c3' for r in readable['results'])
    grant = next(q for q in data['requests'] if q['testId'] == 'c3' and q['status'] == 'APPROVED')
    assert client.delete(f"/api/v1/diagnosis/students/chaewon/retakes/c3/{grant['id']}", headers=headers('career_kim')).status_code == 200
    completed = next(q for q in data['requests'] if q['testId'] == 'ccore' and q['status'] == 'COMPLETED')
    assert client.delete(f"/api/v1/diagnosis/students/chaewon/retakes/ccore/{completed['id']}", headers=headers('career_kim')).status_code == 409


def test_cancel_approval_preserves_history_and_does_not_cancel_new_grant(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who, test='c3')
    before = db.execute('SELECT count(*) AS n FROM dc.diagnosis_attempt WHERE student_uid=%s', (uid,)).fetchone()['n']
    response = client.post('/api/v1/diagnosis/students/chaewon/retakes/c3', headers=headers('career_kim'))
    assert response.status_code == 200, response.text
    grant = next(q for q in response.json()['requests'] if q['testId'] == 'c3' and q['status'] == 'APPROVED')
    path = f"/api/v1/diagnosis/students/chaewon/retakes/c3/{grant['id']}"
    assert client.delete(path, headers=headers('chaewon')).status_code == 403
    assert client.delete(path, headers=headers('kor-1')).status_code == 403
    assert client.delete(path.replace('/c3/', '/c4/'), headers=headers('career_kim')).status_code == 409
    cancelled = client.delete(path, headers=headers('psych_lee'))
    assert cancelled.status_code == 200, cancelled.text
    row = next(q for q in cancelled.json()['requests'] if q['id'] == grant['id'])
    assert row['status'] == 'CANCELLED' and row['cancelledAt'] and row['cancelledBy']
    assert row['approvedAt'] == grant['approvedAt'] and row['approvedBy'] == grant['approvedBy']
    assert not cancelled.json()['permissions']['c3']
    assert client.post('/api/v1/diagnosis/external/c3/launch', headers=headers('chaewon')).status_code == 403
    assert db.execute('SELECT count(*) AS n FROM dc.diagnosis_attempt WHERE student_uid=%s', (uid,)).fetchone()['n'] == before
    again = client.post('/api/v1/diagnosis/students/chaewon/retakes/c3', headers=headers('career_park'))
    assert again.status_code == 200, again.text
    new = next(q for q in again.json()['requests'] if q['testId'] == 'c3' and q['status'] == 'APPROVED')
    assert new['id'] != grant['id']
    stale = client.delete(path, headers=headers('career_kim'))
    assert stale.status_code == 200 and stale.json()['permissions']['c3']
    assert next(q for q in stale.json()['requests'] if q['id'] == new['id'])['status'] == 'APPROVED'
    assert db.execute("SELECT count(*) AS n FROM dc.notification WHERE source_kind='diagnosis-approval-cancelled' AND source_id=%s", (str(grant['id']),)).fetchone()['n'] == 1


def test_cancel_progress_core_is_not_automatically_reapproved(client, db):
    who = student(db)
    uid = who['intg_uid']
    result(db, who)
    db.execute("UPDATE dc.roadmap_item SET status='DONE',completion_source_code='LEGACY' WHERE student_uid=%s", (uid,))
    data = state(db, uid)
    grant = next(q for q in data['requests'] if q['testId'] == 'ccore' and q['status'] == 'APPROVED')
    path = f"/api/v1/diagnosis/students/chaewon/retakes/ccore/{grant['id']}"
    response = client.delete(path, headers=headers('career_kim'))
    assert response.status_code == 200, response.text
    assert not response.json()['permissions']['ccore']
    assert not state(db, uid)['permissions']['ccore']
    assert not any(q['id'] == grant['id'] and q['status'] != 'CANCELLED' for q in state(db, uid)['requests'])

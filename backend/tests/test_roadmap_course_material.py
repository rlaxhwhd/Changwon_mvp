"""Course materials remain readable without a selected counseling basis."""
from uuid import uuid4

from app import ai_comments, counsel_ai, diagnosis_retake, roadmap_generator
from app.roadmap_candidates import terms
from test_api import headers
from test_psych_referrals import db  # noqa: F401
from test_roadmap_candidates import student, subject, sugang


def test_courses_without_counsel_do_not_load_diagnoses(client, db, monkeypatch):
    uid = student(db)
    now = db.execute('SELECT now() AS t').fetchone()['t']
    current, _ = terms(now)
    tag = 'CM' + uuid4().hex[:4].upper()
    for suffix in ('passed', 'enrolled', 'failed'):
        subject(db, tag + suffix, suffix)
    sugang(db, uid, tag + 'passed', str(current[0] - 1), '2', 'Y', grade='1')
    sugang(db, uid, tag + 'enrolled', str(current[0]), str(current[1]), None)
    sugang(db, uid, tag + 'failed', str(current[0] - 1), '1', 'N', grade='9')
    assert db.execute('SELECT count(*) AS n FROM dc.counsel_request WHERE student_uid=%s', (uid,)).fetchone()['n'] == 0
    expected = roadmap_generator.academic_courses(db, uid, now)

    def unrelated(*args, **kwargs):
        raise AssertionError('Course display must not depend on counseling or diagnosis state')
    monkeypatch.setattr(counsel_ai, 'get_request', unrelated)
    monkeypatch.setattr(ai_comments, 'context_for', unrelated)
    monkeypatch.setattr(diagnosis_retake, 'state', unrelated)
    response = client.get('/api/v1/ai/roadmap-courses/' + uid, headers=headers('career_kim'))
    assert response.status_code == 200, response.text
    assert response.json() == {'courses': expected}
    assert {r['name']: r['state'] for r in expected} == {'passed': 'PASSED', 'enrolled': 'ENROLLED'}
    assert all(set(r) == {'name', 'term', 'comdiv', 'state'} for r in expected)


def test_course_material_access_scope(client, db):
    uid = student(db)
    path = '/api/v1/ai/roadmap-courses/' + uid
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers('chaewon')).status_code == 403
    assert client.get(path, headers=headers('kor-1')).status_code == 404
    assert client.get('/api/v1/ai/roadmap-courses/unknown-material-student', headers=headers('career_kim')).status_code == 404


def test_empty_course_material_is_loaded_empty(client, db):
    uid = student(db)
    response = client.get('/api/v1/ai/roadmap-courses/' + uid, headers=headers('career_kim'))
    assert response.status_code == 200
    assert response.json() == {'courses': []}


def test_legacy_evidence_contract_and_no_duplicate_course_read(client, db, monkeypatch):
    request = db.execute("SELECT id,student_uid FROM dc.counsel_request WHERE legacy_type='진로취업' LIMIT 1").fetchone()
    assert request
    monkeypatch.setattr(ai_comments, 'context_for', lambda *a, **k: {'diagnoses': []})
    calls = []
    def courses(conn, uid, now):
        calls.append(uid)
        return [{'name': 'Existing client course', 'term': '2030-2', 'comdiv': None, 'state': 'PASSED'}]
    monkeypatch.setattr(roadmap_generator, 'academic_courses', courses)
    path = '/api/v1/ai/roadmap-evidence/' + request['student_uid']
    params = {'requestId': request['id']}
    legacy = client.get(path, headers=headers('career_kim'), params=params)
    assert legacy.status_code == 200, legacy.text
    assert set(legacy.json()) == {'aiJournal', 'diagnosisComments', 'courses'}
    assert len(calls) == 1
    analysis = client.get(path, headers=headers('career_kim'), params={**params, 'includeCourses': False})
    assert analysis.status_code == 200
    assert analysis.json() == {key: value for key, value in legacy.json().items() if key != 'courses'}
    assert len(calls) == 1
    assert client.get(path, headers=headers('career_kim')).status_code == 422
    assert client.get(path, headers=headers('career_kim'), params={'requestId': 'missing-request'}).status_code == 404
    other = student(db)
    assert client.get('/api/v1/ai/roadmap-evidence/' + other, headers=headers('career_kim'), params=params).status_code == 404

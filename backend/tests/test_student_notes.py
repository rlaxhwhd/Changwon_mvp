import psycopg
import pytest
from test_api import headers
from test_psych_referrals import db  # noqa: F401

BASE = '/api/v1/student-notes'
KEYS = {'id', 'studentId', 'body', 'sourceCode', 'sourceRef', 'sourceLabel', 'version',
        'createdAt', 'createdByName', 'updatedAt', 'updatedByName'}


def create(client, actor='career_kim', **changes):
    return client.post(BASE, headers=headers(actor), json={
        'studentId': 'chaewon', 'body': '노쇼 반복 — 다음 선발 때 확인', 'sourceCode': 'PROGRAM_APPLICANT',
        'sourceRef': 'P-1', 'sourceLabel': '취업캠프', **changes})


def test_note_lifecycle_history_and_contract(client, db):
    db.execute('SET LOCAL ROLE dc_app')
    made = create(client)
    assert made.status_code == 201, made.text
    note = made.json()
    assert set(note) == KEYS and note['version'] == 1 and note['studentId'] == 'chaewon'
    listed = client.get(BASE, headers=headers('psych_lee'), params={'studentId': 'chaewon'}).json()
    assert listed['canEdit'] and [n['id'] for n in listed['items']] == [note['id']]
    counts = client.post(BASE+'/summary', headers=headers('career_kim'), json={'studentIds': ['chaewon', 'jiwoo']}).json()
    assert counts == {'counts': {'chaewon': 1}}
    # 다른 상담사도 고친다(2026-12-15 확정). 옛 버전으로 고치면 409.
    edited = client.patch(f"{BASE}/{note['id']}", headers=headers('psych_lee'), json={'body': '정정', 'expectedVersion': 1})
    assert edited.status_code == 200 and edited.json()['version'] == 2 and edited.json()['body'] == '정정'
    assert client.patch(f"{BASE}/{note['id']}", headers=headers('career_kim'), json={'body': 'x', 'expectedVersion': 1}).status_code == 409
    assert client.delete(f"{BASE}/{note['id']}", headers=headers('career_kim'), params={'expectedVersion': 2}).status_code == 204
    assert client.get(BASE, headers=headers('career_kim'), params={'studentId': 'chaewon'}).json()['items'] == []
    assert client.post(BASE+'/summary', headers=headers('career_kim'), json={'studentIds': ['chaewon']}).json() == {'counts': {}}
    assert client.delete(f"{BASE}/{note['id']}", headers=headers('career_kim'), params={'expectedVersion': 3}).status_code == 404
    kinds = [r['kind'] for r in db.execute('SELECT kind FROM dc.student_note_event WHERE note_id=%s ORDER BY version', (note['id'],))]
    assert kinds == ['CREATE', 'UPDATE', 'DELETE']
    with pytest.raises(psycopg.Error), db.transaction():
        db.execute('DELETE FROM dc.student_note_event')


def test_note_access_rules(client, db):
    # 학생 본인에게는 어떤 경로로도 보이지 않는다.
    assert client.get(BASE, headers=headers('chaewon'), params={'studentId': 'chaewon'}).status_code == 403
    assert client.post(BASE+'/summary', headers=headers('chaewon'), json={'studentIds': ['chaewon']}).status_code == 403
    assert create(client, actor='chaewon').status_code == 403
    note = create(client).json()
    # 상담사가 아닌 교직원은 범위 안이면 읽고 쓰지만 고치거나 지우지 못한다.
    assert client.patch(f"{BASE}/{note['id']}", headers=headers('asst_kim'), json={'body': 'x', 'expectedVersion': 1}).status_code == 403
    assert client.delete(f"{BASE}/{note['id']}", headers=headers('asst_kim'), params={'expectedVersion': 1}).status_code == 403
    # 범위 밖 교직원(다른 학과 교수 kor-1)은 404 이고 집계에서도 빠진다.
    assert client.get(BASE, headers=headers('kor-1'), params={'studentId': 'chaewon'}).status_code == 404
    assert create(client, actor='kor-1').status_code == 404
    assert client.post(BASE+'/summary', headers=headers('kor-1'), json={'studentIds': ['chaewon']}).json() == {'counts': {}}


def test_note_validation(client, db):
    assert create(client, body='   ').status_code == 422
    assert create(client, body='x'*2001).status_code == 422
    assert create(client, sourceCode='OTHER').status_code == 422
    assert create(client, studentId='missing-student').status_code == 404
    assert client.post(BASE+'/summary', headers=headers('career_kim'), json={'studentIds': ['']}).status_code == 422

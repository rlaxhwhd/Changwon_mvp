"""자소서 컨설턴트 컨설팅(0031 rev2 + amendment 192) 계약 — Deep_API v8 컨설팅 API 를 흉내 낸 가짜 서버로 검증한다.

실제 Deep 서버는 부르지 않는다. 컨설턴트 = 진로취업상담사(consultant_id = 사번), 의견은 Deep 에만 있고
우리 쪽은 신청·상태·이력·알림만 남긴다. 취소 API 는 없고 완료는 Deep 상태로만 바뀐다.
"""
import json
import uuid

import httpx
import psycopg
import pytest
from psycopg.types.json import Jsonb

from app import deep
from app.db import pool
from app.settings import settings
from test_api import headers
from test_deep import FakeDeep

ORIGIN = {'Origin': 'https://dreamcatch.test'}
DONE = '컨설팅 완료'


class FakeConsulting(FakeDeep):
    """FakeDeep(학생 API) + v8 컨설턴트·컨설팅 API."""

    def __init__(self):
        super().__init__()
        self.consultants, self.applications = {}, {}

    def __call__(self, request):
        path = request.url.path.removeprefix('/external/v1/')
        payload = json.loads(request.content) if request.content else {}
        if path.startswith('consultant/auth/'):
            self.calls.append((request.method, path, payload))
            assert request.headers['X-Service-Key'] == 'dr_test'
            cid = payload['consultant_id']
            if path.endswith('/login'):
                if cid not in self.consultants:
                    return httpx.Response(404, json={'code': 'not_registered'})
                return httpx.Response(200, json={'access_token': 'drc_' + cid, 'expires_in': 3600})
            assert payload['introduction'] and len(payload['name']) <= 25
            self.consultants[cid] = payload
            return httpx.Response(201, json={'access_token': 'drc_' + cid, 'expires_in': 3600})
        token = request.headers.get('Authorization', '').removeprefix('Bearer ')
        if path.startswith('consultant/applications'):
            self.calls.append((request.method, path, payload))
            assert token.startswith('drc_')   # 컨설턴트 토큰만
            mine = {k: v for k, v in self.applications.items() if v['consultant_id'] == token.removeprefix('drc_')}
            if path == 'consultant/applications':
                return httpx.Response(200, json={'results': [{'id': int(k), 'status': v['status']} for k, v in mine.items()]})
            apply_id = path.split('/')[2]
            if apply_id not in mine:
                return httpx.Response(404, json={'detail': 'not found'})
            if payload.get('parent_origin') not in self.origins:
                return httpx.Response(403, json={'code': 'origin_not_allowed'})
            return httpx.Response(201, json={'session_id': 's', 'apply_id': apply_id, 'expires_in': 60,
                                             'iframe_url': 'https://front.deep.test/external/interview/launch?ticket=drl_c'})
        if path.startswith('consulting/applications'):
            self.calls.append((request.method, path, payload))
            assert token.startswith('drt_')   # 학생 토큰만
            if path == 'consulting/applications' and request.method == 'POST':
                if payload['consultant_id'] not in self.consultants:
                    return httpx.Response(404, json={'code': 'consultant_not_found'})
                if payload['cover_id'] not in self.covers:
                    return httpx.Response(404, json={'detail': 'not found'})
                apply_id = str(uuid.uuid4().int % 10**12)   # 테스트끼리 같은 DB 를 써서 매번 고유해야 한다(UNIQUE)
                self.applications[apply_id] = {'consultant_id': payload['consultant_id'], 'cover_id': payload['cover_id'],
                                               'status': '신청 완료', 'student': token}
                return httpx.Response(201, json={'id': int(apply_id), 'status': '신청 완료'})
            mine = {k: v for k, v in self.applications.items() if v['student'] == token}
            if path == 'consulting/applications':
                return httpx.Response(200, json={'results': [{'id': int(k), 'status': v['status']} for k, v in mine.items()]})
            apply_id = path.split('/')[2]
            if apply_id not in mine:
                return httpx.Response(404, json={'detail': 'not found'})
            if mine[apply_id]['status'] != DONE:
                return httpx.Response(409, json={'code': 'not_done'})
            return httpx.Response(201, json={'session_id': 's', 'apply_id': apply_id, 'expires_in': 60,
                                             'iframe_url': 'https://front.deep.test/external/interview/launch?ticket=drl_s'})
        return super().__call__(request)


@pytest.fixture
def fake(monkeypatch, tmp_path):
    key = tmp_path / 'deep_key'
    key.write_text('dr_test\n')
    server = FakeConsulting()
    monkeypatch.setattr(settings, 'deep_key_file', str(key))
    monkeypatch.setattr(settings, 'deep_school_code', 'changwon.ac.kr')
    monkeypatch.setattr(deep, 'client', lambda timeout=20: httpx.Client(
        base_url='https://deep.test/external/v1/', transport=httpx.MockTransport(server)))
    deep._tokens.clear()
    deep._consultant_tokens.clear()
    yield server
    deep._tokens.clear()
    deep._consultant_tokens.clear()


def make_staff(role='career', emp_no=True):
    uid, alias = 'test:' + uuid.uuid4().hex[:12], 'rc-' + uuid.uuid4().hex[:8]
    profile = {'name': '컨설턴트시험', 'role': role, 'specialty': '자소서 첨삭'}
    if emp_no:
        profile['empNo'] = 'e' + uuid.uuid4().hex[:9]
    with pool.connection() as conn:
        conn.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'컨설턴트시험','STAFF','local')", (uid, alias))
        conn.execute('INSERT INTO dc.staff(intg_uid,role_code,profile) VALUES(%s,%s,%s)', (uid, role, Jsonb(profile)))
    return {'uid': uid, 'alias': alias, 'empNo': profile.get('empNo')}


def resume(client, **change):
    body = {'title': '컨설팅 자소서', 'categoryCode': 'MOTIVE', 'content': '지원 동기 본문',
            'jobType': '경영·사무·금융', 'company': '엔잡', 'position': '인사', **change}
    response = client.post('/api/v1/job-resumes', headers=headers('chaewon'), json=body)
    assert response.status_code == 201, response.text
    return response.json()


def apply(client, resume_id, counselor_alias, message=''):
    return client.post('/api/v1/resume-consults', headers=headers('chaewon'),
                       json={'resumeId': resume_id, 'counselorId': counselor_alias, 'message': message})


def db(sql, args=()):
    with pool.connection() as conn:
        return conn.execute(sql, args).fetchall()


def test_request_creates_deep_application_row_event_and_notification(client, fake):
    staff, res = make_staff(), resume(client)
    response = apply(client, res['id'], staff['alias'], '지원동기를 봐 주세요')
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {'id', 'resumeId', 'status', 'requestedAt', 'closedAt', 'version', 'counselor', 'resume'}
    assert body['status'] == 'REQUESTED' and body['counselor']['id'] == staff['alias']
    # 상담사가 한 번도 로그인하지 않았어도 서비스 키로 컨설턴트 가입 후 신청한다. consultant_id = 사번.
    assert staff['empNo'] in fake.consultants
    application = next(iter(fake.applications.values()))
    assert application['consultant_id'] == staff['empNo']
    row = db('SELECT * FROM dc.resume_consult_request WHERE id=%s', (body['id'],))[0]
    assert row['deep_apply_id'] in fake.applications and row['resume_content'] == '지원 동기 본문'
    assert set(row['snapshot']) == {'student', 'resume', 'counselorName'}
    assert [e['action'] for e in db('SELECT action FROM dc.resume_consult_event WHERE request_id=%s', (body['id'],))] == ['REQUEST']
    note = db("SELECT * FROM dc.notification WHERE source_kind='RESUME_CONSULT' AND source_id=%s", (body['id'],))[0]
    assert note['recipient_uid'] == staff['uid'] and note['tone'] == 'job'
    assert note['route'] == f"/counsel/resume-consults/{body['id']}" and '지원 동기 본문' not in note['body']


def test_refuses_wrong_counselor_long_message_others_resume_and_staff(client, fake):
    res = resume(client)
    assert apply(client, res['id'], make_staff(role='psych')['alias']).status_code == 422
    assert apply(client, res['id'], make_staff(emp_no=False)['alias']).status_code == 422
    assert apply(client, res['id'], 'no-such-counselor').status_code == 422
    assert apply(client, res['id'], make_staff()['alias'], 'x' * 1001).status_code == 422
    other = client.post('/api/v1/resume-consults', headers=headers('changwon'),
                        json={'resumeId': res['id'], 'counselorId': make_staff()['alias']})
    assert other.status_code == 404
    staff = make_staff()
    as_staff = client.post('/api/v1/resume-consults', headers=headers(staff['alias']),
                           json={'resumeId': res['id'], 'counselorId': staff['alias']})
    assert as_staff.status_code == 403
    assert db('SELECT count(*) AS n FROM dc.resume_consult_request WHERE resume_id=%s', (res['id'],))[0]['n'] == 0


def test_one_open_request_per_resume(client, fake):
    staff, res = make_staff(), resume(client)
    assert apply(client, res['id'], staff['alias']).status_code == 201
    again = apply(client, res['id'], make_staff()['alias'])
    assert again.status_code == 409
    assert len(fake.applications) == 1   # 우리 쪽에서 먼저 막아 Deep 신청을 만들지 않는다


def test_counselor_sees_only_own_requests_without_body(client, fake):
    staff, other = make_staff(), make_staff()
    request_id = apply(client, resume(client)['id'], staff['alias']).json()['id']
    mine = client.get('/api/v1/resume-consults', headers=headers(staff['alias'])).json()
    assert set(mine) == {'items', 'totalCount', 'page'} and mine['totalCount'] == 1
    assert set(mine['items'][0]) == {'id', 'status', 'requestedAt', 'closedAt', 'student', 'resume', 'message'}
    assert client.get('/api/v1/resume-consults', headers=headers(other['alias'])).json()['totalCount'] == 0
    assert client.get('/api/v1/resume-consults?status=NOPE', headers=headers(staff['alias'])).status_code == 422
    assert client.get('/api/v1/resume-consults', headers=headers('chaewon')).status_code == 403
    # 상세: 배정 상담사만, 본문을 돌려줄 때 열람 감사 1행.
    detail = client.get(f'/api/v1/resume-consults/{request_id}', headers=headers(staff['alias']))
    assert detail.status_code == 200 and detail.json()['content'] == '지원 동기 본문'
    assert detail.json()['currentResume'] == {'changed': False, 'deleted': False}
    audits = db("SELECT row_count FROM dc.job_access_event WHERE target_kind='resume_consult' AND target_id=%s", (request_id,))
    assert [a['row_count'] for a in audits] == [1]
    assert client.get(f'/api/v1/resume-consults/{request_id}', headers=headers(other['alias'])).status_code == 404


def test_counselor_opens_deep_work_screen(client, fake):
    staff = make_staff()
    request_id = apply(client, resume(client)['id'], staff['alias']).json()['id']
    url = f'/api/v1/resume-consults/{request_id}/deep-session'
    opened = client.post(url, headers={**headers(staff['alias']), **ORIGIN})
    assert opened.status_code == 201 and opened.json()['iframeUrl'].startswith('https://front.deep.test/')
    assert client.post(url, headers=headers(staff['alias'])).status_code == 400   # Origin 없음
    assert client.post(url, headers={**headers(make_staff()['alias']), **ORIGIN}).status_code == 404


def test_completion_follows_deep_status_only(client, fake):
    staff = make_staff()
    request_id = apply(client, resume(client)['id'], staff['alias']).json()['id']
    sync = f'/api/v1/resume-consults/{request_id}/sync'
    assert client.post(sync, headers=headers(staff['alias'])).json()['status'] == 'REQUESTED'
    next(iter(fake.applications.values()))['status'] = DONE
    done = client.post(sync, headers=headers(staff['alias'])).json()
    assert done['status'] == 'DONE' and done['closedAt']
    assert client.post(sync, headers=headers(staff['alias'])).json()['status'] == 'DONE'   # 멱등
    actions = [e['action'] for e in db('SELECT action FROM dc.resume_consult_event WHERE request_id=%s ORDER BY occurred_at', (request_id,))]
    assert actions == ['REQUEST', 'COMPLETE']


def test_student_list_picks_up_completion_and_opens_result(client, fake):
    staff = make_staff()
    request_id = apply(client, resume(client)['id'], staff['alias']).json()['id']
    result = f'/api/v1/resume-consults/{request_id}/result-session'
    assert client.post(result, headers={**headers('chaewon'), **ORIGIN}).status_code == 409   # 아직 완료 전
    next(iter(fake.applications.values()))['status'] = DONE
    mine = client.get('/api/v1/resume-consults/mine', headers=headers('chaewon')).json()
    assert next(r for r in mine if r['id'] == request_id)['status'] == 'DONE'
    opened = client.post(result, headers={**headers('chaewon'), **ORIGIN})
    assert opened.status_code == 201 and opened.json()['iframeUrl'].startswith('https://front.deep.test/')
    assert client.post(result, headers={**headers('changwon'), **ORIGIN}).status_code == 404


def test_deep_auto_rejection_closes_request_and_allows_reapply(client, fake):
    # Deep 은 신청 후 7일 안에 컨설팅하지 않으면 자동으로 「반려」로 바꾼다(195). 상담사 목록만 열어도 반영된다.
    staff, res = make_staff(), resume(client)
    request_id = apply(client, res['id'], staff['alias']).json()['id']
    next(iter(fake.applications.values()))['status'] = '반려'
    listed = client.get('/api/v1/resume-consults?status=REJECTED', headers=headers(staff['alias'])).json()
    assert [r['id'] for r in listed['items']] == [request_id] and listed['items'][0]['closedAt']
    assert client.get('/api/v1/resume-consults?status=REQUESTED', headers=headers(staff['alias'])).json()['totalCount'] == 0
    mine = client.get('/api/v1/resume-consults/mine', headers=headers('chaewon')).json()
    assert next(r for r in mine if r['id'] == request_id)['status'] == 'REJECTED'
    events = db('SELECT action,actor_uid FROM dc.resume_consult_event WHERE request_id=%s ORDER BY occurred_at', (request_id,))
    assert [e['action'] for e in events] == ['REQUEST', 'REJECT']
    assert events[1]['actor_uid'] is None   # Deep 자동 반려 — 상담사가 반려한 것으로 적지 않는다
    # 반려된 자소서는 다시 신청할 수 있다.
    assert apply(client, res['id'], staff['alias']).status_code == 201


def test_student_list_picks_up_rejection(client, fake):
    staff = make_staff()
    request_id = apply(client, resume(client)['id'], staff['alias']).json()['id']
    next(iter(fake.applications.values()))['status'] = '반려'
    mine = client.get('/api/v1/resume-consults/mine', headers=headers('chaewon')).json()
    assert next(r for r in mine if r['id'] == request_id)['status'] == 'REJECTED'
    sync = client.post(f'/api/v1/resume-consults/{request_id}/sync', headers=headers(staff['alias'])).json()
    assert sync['status'] == 'REJECTED'   # 이미 닫힘 — 멱등


def test_snapshot_survives_resume_edit(client, fake):
    staff, res = make_staff(), resume(client)
    request_id = apply(client, res['id'], staff['alias']).json()['id']
    edited = client.patch(f"/api/v1/job-resumes/{res['id']}", headers=headers('chaewon'),
                          json={'title': res['title'], 'content': '고친 본문', 'expectedVersion': res['version']})
    assert edited.status_code == 200, edited.text
    detail = client.get(f'/api/v1/resume-consults/{request_id}', headers=headers(staff['alias'])).json()
    assert detail['content'] == '지원 동기 본문' and detail['currentResume']['changed'] is True


def test_event_history_is_append_only(client, fake):
    request_id = apply(client, resume(client)['id'], make_staff()['alias']).json()['id']
    with pytest.raises(psycopg.Error):
        db("UPDATE dc.resume_consult_event SET action='CANCEL' WHERE request_id=%s", (request_id,))


def test_menu_is_for_career_counselors(client):
    rows = db("SELECT role_code FROM dc.menu_auth WHERE menu_code='counsel.11'")
    assert [r['role_code'] for r in rows] == ['career']

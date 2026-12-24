"""임시 교직원 사번 로그인(0030) 계약. 테스트 행은 고유 사번으로 직접 만든다 — 새 DB 에는 98123 이 없다."""
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb

from app import deep, staff_login
from app.db import pool
from app.settings import settings

FAILED = '사번 또는 비밀번호가 올바르지 않습니다.'


def token_headers():
    return {'X-DC-Token': Path(settings.development_token_file).read_text().strip(), 'X-DC-Portal': 'admin'}


def login(client, emp_no, password='!'):
    return client.post('/api/v1/auth/staff/login', headers=token_headers(), json={'empNo': emp_no, 'password': password})


def make_staff(emp_no):
    uid, alias = 'test:' + uuid.uuid4().hex[:12], 'staff-' + uuid.uuid4().hex[:8]
    with pool.connection() as conn:
        conn.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'사번시험','STAFF','local')", (uid, alias))
        conn.execute("INSERT INTO dc.staff(intg_uid,role_code,profile) VALUES(%s,'career',%s)",
                     (uid, Jsonb({'name': '사번시험', 'empNo': emp_no, 'role': 'career', 'dept': '진로취업지원센터'})))
    return alias


@pytest.fixture
def emp_no():
    return 't' + uuid.uuid4().hex[:10]


def test_login_resolves_alias_and_reports_deep(client, emp_no, monkeypatch):
    alias = make_staff(emp_no)
    monkeypatch.setattr(settings, 'deep_key_file', None)  # Deep 비활성이어도 로그인은 된다
    body = login(client, emp_no).json()
    assert body['id'] == alias and body['role'] == 'career' and body['name'] == '사번시험'
    assert body['deep']['ok'] is False and body['deep']['message']


def test_deep_failure_does_not_block_login(client, emp_no, monkeypatch):
    make_staff(emp_no)
    monkeypatch.setattr(deep, 'enabled', lambda: True)

    def boom(staff_uid, refresh=False):
        raise deep.DeepError(502, deep.UNAVAILABLE)
    monkeypatch.setattr(deep, 'consultant_token_for', boom)
    response = login(client, emp_no)
    assert response.status_code == 200
    assert response.json()['deep'] == {'ok': False, 'message': deep.UNAVAILABLE}


def test_wrong_password_and_unknown_number_look_the_same(client, emp_no):
    make_staff(emp_no)
    wrong, unknown = login(client, emp_no, password='x'), login(client, emp_no + 'zz')
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()['detail'] == unknown.json()['detail'] == FAILED


def test_only_in_development(client, emp_no, monkeypatch):
    make_staff(emp_no)
    monkeypatch.setattr(staff_login.settings, 'environment', 'production')
    assert login(client, emp_no).status_code == 403


def test_employee_number_is_unique(client, emp_no):
    make_staff(emp_no)
    with pytest.raises(psycopg.errors.UniqueViolation):
        make_staff(emp_no)


# ── 학사 재직 교직원 사번 로그인(228·229·230) ─────────────────────────────

def academic_staff(user_ty_cd, status='0006', with_dept=True):
    """학사 사본에 재직 교직원 한 명을 넣는다. 학과는 시드의 실제 학과 하나."""
    uid, emp = 'acs' + uuid.uuid4().hex[:10], 'e' + uuid.uuid4().hex[:8]
    with pool.connection() as conn:
        dept = conn.execute('SELECT college_code,dept_code FROM dc.department ORDER BY dept_code LIMIT 1').fetchone()
        conn.execute('''INSERT INTO academic.dc_v_usr_inf(intg_uid,emp_no,usr_nm,user_ty_cd,hofc_sta_cd,hakbu_cd)
          VALUES(%s,%s,'학사교직원',%s,%s,%s)''', (uid, emp, user_ty_cd, status, dept['dept_code'] if with_dept else None))
    return uid, emp, dept


def test_academic_professor_logs_in_with_own_department_scope(client):
    uid, emp, dept = academic_staff('0002')
    body = login(client, emp).json()
    assert body['id'] == emp and body['role'] == 'professor'
    with pool.connection() as conn:
        grant = conn.execute('SELECT college_code,dept_code FROM dc.department_academic_grant WHERE staff_uid=%s', (uid,)).fetchall()
        person = conn.execute('SELECT source,kind FROM dc.person WHERE intg_uid=%s', (uid,)).fetchone()
    assert grant == [dict(dept)] and person == {'source': 'academic', 'kind': 'STAFF'}
    # 두 번째 로그인도 같은 행을 쓴다(중복 없음).
    assert login(client, emp).status_code == 200


def test_academic_assistant_and_retired_staff(client):
    _, emp, _ = academic_staff('0004')
    assert login(client, emp).json()['role'] == 'assistant'
    _, retired, _ = academic_staff('0002', status='00007')
    assert login(client, retired).status_code == 401


def test_academic_assistant_identity_carries_own_departments(client):
    # 화면은 담당 학과 목록으로 그린다 — 학사 소속 학과가 실리고, 소속이 없으면 빈 목록이다(필드 누락 금지).
    for with_dept in (True, False):
        _, emp, dept = academic_staff('0004', with_dept=with_dept)
        assert login(client, emp).status_code == 200
        staff = client.get('/api/v1/development/identities', headers={**token_headers(), 'X-DC-Identity': emp}).json()['staff']
        with pool.connection() as conn:
            name = conn.execute('SELECT dept_name FROM dc.department WHERE college_code=%s AND dept_code=%s',
                                (dept['college_code'], dept['dept_code'])).fetchone()['dept_name']
        assert next(s for s in staff if s['id'] == emp)['departments'] == ([name] if with_dept else [])


def test_registered_department_reaches_assistant_after_login(client):
    """관리자가 교수학과배정에 등록하면 로그인한 조교의 담당 학과에 바로 들어오고, 해제하면 빠진다(235)."""
    from test_access_control import ADMIN
    _, emp, home = academic_staff('0004')
    assert login(client, emp).status_code == 200

    def departments():
        staff = client.get('/api/v1/development/identities', headers={**token_headers(), 'X-DC-Identity': emp}).json()['staff']
        return next(s for s in staff if s['id'] == emp)['departments']
    base = '/api/v1/system/department-assignments'
    rows = client.get(base, headers=ADMIN, params={'role': 'assistant', 'pageSize': 100}).json()['items']
    target = next(r for r in rows if r['dept_code'] != home['dept_code'] and r['dept_name'] not in departments())
    made = client.post(base, headers=ADMIN, json={'role': 'assistant', 'collegeCode': target['college_code'], 'deptCode': target['dept_code'],
                                                  'majorCode': target['major_code'], 'staffUid': emp})
    assert made.status_code == 201, made.text
    assert target['dept_name'] in departments()
    assert client.post(f"{base}/{made.json()['id']}/release", headers=ADMIN, json={'expectedVersion': 1}).status_code == 200
    assert target['dept_name'] not in departments()


def test_plain_employee_needs_an_admin_grant(client):
    """직원(0003)은 막힌다 — 관리자가 상담사를 부여하면 들어오고, 회수하면 로그인·API 모두 막힌다."""
    from test_access_control import ADMIN
    uid, emp, _ = academic_staff('0003', with_dept=False)
    part = 'T' + emp[-3:]
    with pool.connection() as conn:
        conn.execute("INSERT INTO academic.dc_v_part_inf(part_code,part_name) VALUES(%s,'취업전략센터')", (part,))
        conn.execute('UPDATE academic.dc_v_usr_inf SET partid=%s WHERE intg_uid=%s', (part, uid))
    denied = login(client, emp)
    assert denied.status_code == 403 and '권한' in denied.json()['detail']
    # 로그인한 적 없어도 권한관리에서 찾고 부여할 수 있다.
    found = client.get('/api/v1/system/staff', headers=ADMIN, params={'q': emp, 'academic': 'true'}).json()['items']
    assert [s['intg_uid'] for s in found] == [uid]
    url = f'/api/v1/system/auth-users/{uid}/roles/career'
    assert client.put(url, headers=ADMIN, json={'reason': '진로상담 담당'}).status_code == 200
    assert login(client, emp).json()['role'] == 'career'
    # 직원은 학과가 없다 — 상담사 관리의 소속에는 학사 부서명이 나온다.
    counselors = client.get('/api/v1/counselor-profiles', headers=ADMIN).json()
    assert next(c for c in counselors if c['id'] == emp)['dept'] == '취업전략센터'
    assert client.post(f'{url}/revoke', headers=ADMIN, json={'reason': '담당 종료'}).status_code == 200
    assert login(client, emp).status_code == 403
    assert client.get('/api/v1/metadata', headers={**token_headers(), 'X-DC-Identity': emp}).status_code == 403

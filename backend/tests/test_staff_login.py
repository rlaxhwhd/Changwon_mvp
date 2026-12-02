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

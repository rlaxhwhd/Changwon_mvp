"""대학일자리플러스센터 지역청년 회원가입·로그인(0037)."""
import threading

import pytest

from app.db import pool

BODY = {'loginId': ' Youth@Example.com ', 'password': 'abc12!', 'name': '홍길동', 'sex': 'M', 'birth': '19990510',
        'phone': '01012345678', 'affiliation': '없음', 'agreeTerms': True, 'agreePrivacy': True}


@pytest.fixture(autouse=True)
def clean():
    def wipe():
        with pool.connection() as conn:
            conn.execute('DELETE FROM dc.plus_login_session')
            conn.execute('DELETE FROM dc.plus_member')
            conn.execute('DELETE FROM dc.company_auth_rate')
    wipe()
    yield
    wipe()


def test_register_login_me_logout(client):
    assert client.get('/api/v1/plus/auth/login-id', params={'value': 'youth@example.com'}).json() == {'available': True}
    response = client.post('/api/v1/plus/auth/register', json=BODY)
    assert response.status_code == 201 and response.headers['cache-control'] == 'no-store'
    assert client.get('/api/v1/plus/auth/login-id', params={'value': 'YOUTH@example.com'}).json() == {'available': False}
    assert client.post('/api/v1/plus/auth/register', json={**BODY, 'loginId': 'YOUTH@EXAMPLE.COM'}).status_code == 409

    assert client.post('/api/v1/plus/auth/login', json={'loginId': 'youth@example.com', 'password': 'wrong1!'}).status_code == 401
    assert client.post('/api/v1/plus/auth/login', json={'loginId': 'nobody@example.com', 'password': 'abc12!'}).status_code == 401
    login = client.post('/api/v1/plus/auth/login', json={'loginId': 'Youth@example.com', 'password': 'abc12!'})
    assert login.status_code == 200 and login.json()['isOperator'] is False
    me = client.get('/api/v1/plus/auth/me')
    assert me.status_code == 200 and me.json()['loginId'] == 'youth@example.com' and me.json()['name'] == '홍길동'
    assert client.post('/api/v1/plus/auth/logout').status_code == 204
    assert client.get('/api/v1/plus/auth/me').status_code == 401


def test_validation_never_echoes_password(client):
    cases = [
        {'password': 'abcdef1'},
        {'password': 'a1!'},
        {'birth': '19991332'},
        {'birth': '29990101'},
        {'phone': '0212345678'},
        {'agreeTerms': False},
        {'agreePrivacy': False},
        {'name': '   '},
        {'sex': 'X'},
        {'loginId': 'not-an-email'},
    ]
    for case in cases:
        response = client.post('/api/v1/plus/auth/register', json={**BODY, **case})
        assert response.status_code == 422, case
        assert 'abc12!' not in response.text and 'abcdef1' not in response.text


def test_expired_withdrawn_and_cross_site(client):
    client.post('/api/v1/plus/auth/register', json=BODY)
    client.post('/api/v1/plus/auth/login', json={'loginId': 'youth@example.com', 'password': 'abc12!'})
    with pool.connection() as conn:
        conn.execute("UPDATE dc.plus_login_session SET expires_at=now()-interval '1 minute'")
    assert client.get('/api/v1/plus/auth/me').status_code == 401
    with pool.connection() as conn:
        conn.execute("UPDATE dc.plus_member SET status='WITHDRAWN',withdrawn_at=now()")
    assert client.post('/api/v1/plus/auth/login', json={'loginId': 'youth@example.com', 'password': 'abc12!'}).status_code == 401
    assert client.post('/api/v1/plus/auth/logout', headers={'sec-fetch-site': 'cross-site'}).status_code == 403


def test_concurrent_same_id_one_wins(client):
    results = []

    def attempt():
        results.append(client.post('/api/v1/plus/auth/register', json=BODY).status_code)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [201, 409]

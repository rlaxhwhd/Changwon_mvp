from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from app import portal_content
from app.db import pool
from test_api import headers

BASE = '/api/v1/system/content/'
ADMIN = headers('system-admin')
STUDENT = headers('chaewon')


@pytest.mark.parametrize('kind', ['board', 'promotion', 'banner', 'popup'])
def test_content(client, kind):
    url = BASE + kind
    media = kind in ('banner', 'popup')
    public = '/api/v1/popups' if media else '/api/v1/portal-posts/' + kind
    key = 'banners' if kind == 'banner' else 'items'
    request = {**ADMIN, 'Idempotency-Key': str(uuid4())}
    body = dict(title='테스트', active=True, sortOrder=-1, expectedVersion=0,
                body='본문', image='/pop01.png', href='/jobs/notices')

    def visible():
        rows = client.get(public, headers=STUDENT).json()[key]
        return any(r['id'] == identity for r in rows)

    assert client.get(url, headers=STUDENT).status_code == 403
    if not media:
        assert client.get(public, headers=ADMIN).status_code == 403
    else:
        for bad in ['//other', '/%2fother', '/a/../admin', '/\\other']:
            assert client.post(url, headers=request, json={**body, 'href': bad}).status_code == 422
    first = client.post(url, headers=request, json=body)
    assert first.status_code == 200, first.text
    identity = first.json()['id']
    assert client.post(url, headers=request, json=body).json() == first.json()
    assert client.post(url, headers=request, json={**body, 'title': '수정'}).status_code == 409
    assert visible()
    if kind == 'banner':
        data = client.get(public, headers=STUDENT).json()
        assert all(r['id'] != identity and set(r) == {'id','image','alt','href'} for r in data['items'])
        with pool.connection() as conn:
            assert not conn.execute('SELECT id FROM dc.main_popup WHERE id=%s', (identity,)).fetchone()
    path = url + '/' + identity
    def save(_):
        return client.put(path, headers=ADMIN, json={**body, 'expectedVersion': 1, 'active': False}).status_code
    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(save, range(2))) == [200, 409]
    assert not visible()
    for version, dates in [(2, {'startsAt': '2099-01-01'}), (3, {'endsAt': '2000-01-01'})]:
        assert client.put(path, headers=ADMIN, json={**body, **dates, 'expectedVersion': version}).status_code == 200
        assert not visible()


def test_event_failure_rolls_back(client, monkeypatch):
    url = BASE + 'board'
    request = {**ADMIN, 'Idempotency-Key': str(uuid4())}
    body = dict(title='롤백', body='본문', active=False, sortOrder=0, expectedVersion=0)
    total = client.get(url, headers=ADMIN).json()['totalCount']
    def fail(*args):
        raise RuntimeError('event failed')
    with monkeypatch.context() as patch:
        patch.setattr(portal_content, 'event', fail)
        with pytest.raises(RuntimeError, match='event failed'):
            client.post(url, headers=request, json=body)
    assert client.get(url, headers=ADMIN).json()['totalCount'] == total
    assert client.post(url, headers=request, json=body).status_code == 200
    with pool.connection() as conn:
        for privilege in ('UPDATE', 'DELETE', 'TRUNCATE'):
            assert not conn.execute("SELECT has_table_privilege('dc_app','dc.portal_content_event',%s) AS ok",
                                    (privilege,)).fetchone()['ok']

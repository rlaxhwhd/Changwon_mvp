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


def test_popup_layout(client, tmp_path, monkeypatch):
    from app import files
    from io import BytesIO
    from PIL import Image
    monkeypatch.setattr(files, 'root', lambda: tmp_path)
    buf = BytesIO()
    Image.new('RGB', (20, 20)).save(buf, 'PNG')
    def upload(user):
        return client.post('/api/v1/system/popup-images', content=buf.getvalue(),
                           headers={**user, 'Content-Type': 'image/png'})
    assert upload(STUDENT).status_code == 403
    image = upload(ADMIN).json()['image']
    assert client.get(image).status_code == 404
    assert client.get(image.replace('/v1/', '/v1/system/'), headers=ADMIN).status_code == 200
    url = BASE + 'popup'
    body = dict(title='Layout', image=image, href='/main', active=True, sortOrder=-1, expectedVersion=0)
    layout = dict(posX=0, posY=10000, widthPx=180)
    for invalid in [dict(posX=None), dict(posY=-1), dict(posX=10001), dict(widthPx=1201)]:
        assert client.post(url, headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
                           json={**body, **invalid}).status_code == 422
    saved = client.post(url, headers={**ADMIN, 'Idempotency-Key': str(uuid4())}, json={**body, **layout})
    identity = saved.json()['id']
    assert client.get(image).status_code == 200
    path = url + '/' + identity
    assert client.put(path, headers=ADMIN, json={**body, 'expectedVersion': 1}).status_code == 200
    rows = client.get('/api/v1/popups?placement=true', headers=STUDENT).json()['items']
    row = next(row for row in rows if row['id'] == identity)
    assert layout.items() <= row.items()
    assert client.put(path, headers=ADMIN, json={**body, 'active': False, 'expectedVersion': 2}).status_code == 200
    assert client.get(image).status_code == 404


def test_popup_backfill(client):
    from pathlib import Path
    sql = (Path(__file__).parents[1] / 'migrations/217_popup_layout.sql').read_text()
    update = 'WITH ranked AS' + sql.split('WITH ranked AS')[1].split(';')[0]
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute('CREATE TEMP TABLE sample (LIKE dc.main_popup INCLUDING DEFAULTS)')
        for count, expected in [(0, []), (1, [5000]), (4, [0,3333,6667,10000])]:
            conn.execute('TRUNCATE sample')
            conn.execute('''INSERT INTO sample(id,image_path,alt,href,sort_order)
                          SELECT n::text,'/sample.png','sample','/main',0 FROM generate_series(1,%s) n''', (count,))
            conn.execute(update.replace('dc.main_popup', 'sample'))
            assert [r['pos_x'] for r in conn.execute('SELECT pos_x FROM sample ORDER BY id')] == expected


def test_popup_storage(client, tmp_path, monkeypatch):
    from app import files, content_images
    from io import BytesIO
    from PIL import Image
    from fastapi import HTTPException
    from pathlib import Path
    monkeypatch.setattr(files, 'root', lambda: tmp_path)
    buf = BytesIO()
    Image.new('RGB', (10, 10)).save(buf, 'PNG')
    data = buf.getvalue()
    fixed = uuid4()
    monkeypatch.setattr(files, 'uuid4', lambda: fixed)
    path = files.popup_location(fixed.hex)
    path.parent.mkdir(parents=True)
    path.write_bytes(b'original')
    with pytest.raises(HTTPException) as exc:
        files.store(None, {}, 'POPUP_IMAGE', 'popup.png', data)
    assert exc.value.status_code == 409 and path.read_bytes() == b'original'
    path.unlink()
    with monkeypatch.context() as patch:
        class Broken:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def write(self, data): raise OSError('partial')
        original = Path.open
        def broken(p, mode):
            with original(p, mode) as f: f.write(b'partial')
            return Broken()
        patch.setattr(Path, 'open', broken)
        with pytest.raises(OSError):
            files.store(None, {}, 'POPUP_IMAGE', 'popup.png', data)
        assert not path.exists()
    response = client.post('/api/v1/system/popup-images', content=data,
                           headers={**ADMIN, 'Content-Type': 'image/png'})
    assert response.status_code == 200
    with pool.connection() as conn:
        user = conn.execute('''UPDATE dc.file_object SET uploaded_at=now()-interval '2 days'
            WHERE id=%s RETURNING uploaded_by AS intg_uid''', (fixed.hex,)).fetchone()
    with ThreadPoolExecutor(1) as executor:
        with pool.connection() as conn:
            files.claim(conn, user, fixed.hex, 'MAIN_POPUP', 'fixture', 'POPUP_IMAGE')
            future = executor.submit(content_images.sweep)
        future.result(timeout=10)
    with pool.connection() as conn:
        assert files.get_file(conn, fixed.hex)['owner_id'] == 'fixture'

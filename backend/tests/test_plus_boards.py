"""대학일자리플러스센터(/plus) 게시판·후기·프로그램·파일·배너·팝업·회원관리(0038)."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import secrets
from uuid import uuid4

import psycopg
import pytest
from PIL import Image
from pypdf import PdfWriter

from app.db import pool
from app.plus_auth import COOKIE, token_hash
from app.settings import settings

API = '/api/v1/plus'
TABLES = ('plus_admin_event', 'plus_program_apply', 'plus_program_round', 'plus_popup', 'plus_banner', 'plus_post',
          'plus_program', 'plus_file', 'plus_login_session', 'plus_member')


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'file_root', str(tmp_path / 'files'))

    def wipe():
        with pool.connection() as conn:
            for table in TABLES:
                conn.execute(f'DELETE FROM dc.{table}')
    wipe()
    yield
    wipe()


def member(login=None, operator=False, name='홍길동', phone='01012345678'):
    token = secrets.token_urlsafe(16)
    login = login or f'u{uuid4().hex[:10]}@example.com'
    with pool.connection() as conn:
        row = conn.execute('''INSERT INTO dc.plus_member(login_id,password_hash,name,sex_code,birth_date,phone,affiliation,
          terms_agreed_at,privacy_agreed_at,is_operator) VALUES(%s,NULL,%s,'M','1999-05-10',%s,'테스트기관',now(),now(),%s) RETURNING id''',
          (login, name, phone, operator)).fetchone()
        conn.execute('INSERT INTO dc.plus_login_session(token_hash,member_id) VALUES(%s,%s)', (token_hash(token), row['id']))
    return {'id': str(row['id']), 'h': {'Cookie': f'{COOKIE}={token}'}}


def db_one(sql, *args):
    with pool.connection() as conn:
        return conn.execute(sql, args).fetchone()


def db_all(sql, *args):
    with pool.connection() as conn:
        return conn.execute(sql, args).fetchall()


def kst_today():
    return db_one("SELECT (now() AT TIME ZONE 'Asia/Seoul')::date AS d")['d']


def png(color='red'):
    out = BytesIO()
    Image.new('RGB', (8, 8), color).save(out, 'PNG')
    return out.getvalue()


def pdf():
    out = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(72, 72)
    writer.write(out)
    return out.getvalue()


def upload(client, who, kind='POST', purpose='ATTACHMENT', name='a.pdf', data=None):
    data = data if data is not None else (png() if purpose == 'IMAGE' else pdf())
    return client.post(f'{API}/files', params={'kind': kind, 'purpose': purpose, 'name': name}, content=data, headers=who['h'])


def post(client, who, code='NOTICE', **body):
    return client.post(f'{API}/boards/{code}', json={'title': 'T', 'bodyHtml': '<p>x</p>', **body}, headers=who['h'])


def seed_posts(count, code='NOTICE', writer=None, prefix='공지'):
    with pool.connection() as conn:
        for i in range(count):
            conn.execute("INSERT INTO dc.plus_post(board_code,title,body_html,writer_id,writer_name,review_state) VALUES(%s,%s,%s,%s,'관리자',%s)",
                         (code, f'{prefix} {i + 1}', f'<p>본문 {i + 1}</p>', writer, 'APPROVED' if code == 'REVIEW' else None))


ROW_KEYS = {'id', 'no', 'title', 'writer', 'createdAt', 'hits'}
DETAIL_KEYS = {'id', 'board', 'title', 'bodyHtml', 'writer', 'createdAt', 'hits', 'programName', 'reviewState', 'externalUrl',
               'version', 'canEdit', 'attachments', 'prev', 'next'}


def test_grants_work_for_the_application_role():
    with pool.connection() as conn:
        conn.execute('SET LOCAL ROLE dc_app')
        for table in TABLES[:-3] + ('plus_member',):
            conn.execute(f'SELECT count(*) FROM dc.{table}')
        conn.execute("INSERT INTO dc.plus_admin_event(actor_id,entity,entity_id,action) SELECT gen_random_uuid(),'POST','1','X' WHERE false")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute('DELETE FROM dc.plus_admin_event')


# ── 게시판 ───────────────────────────────────────────────────────────────

def test_only_operators_write_boards_and_html_is_sanitized(client):
    user, op = member(), member(operator=True)
    assert client.post(f'{API}/boards/NOTICE', json={'title': 'a'}).status_code == 401
    assert post(client, user).status_code == 403
    assert client.post(f'{API}/boards/NOPE', json={'title': 'a'}, headers=op['h']).status_code == 404
    assert client.post(f'{API}/boards/NOTICE', json={'title': '  '}, headers=op['h']).status_code == 422
    assert client.post(f'{API}/boards/NOTICE', json={'title': 'a'}, headers={**op['h'], 'sec-fetch-site': 'cross-site'}).status_code == 403
    assert post(client, op, programName='x').status_code == 422
    assert post(client, op, externalUrl='https://work24.go.kr').status_code == 422
    created = post(client, op, bodyHtml='<p onclick="x()">hi</p><script>alert(1)</script><img src="javascript:alert(1)">')
    assert created.status_code == 201, created.text
    data = created.json()
    assert set(data) == DETAIL_KEYS
    assert 'script' not in data['bodyHtml'] and 'onclick' not in data['bodyHtml'] and 'javascript' not in data['bodyHtml']
    assert data['writer'] == '관리자' and data['canEdit'] is True and data['attachments'] == []
    assert data['reviewState'] is None and data['programName'] is None and data['externalUrl'] is None
    assert data['prev'] is None and data['next'] is None
    jobs = post(client, op, 'JOBS', title='채용', externalUrl='https://www.work24.go.kr/x?y=1')
    assert jobs.status_code == 201 and jobs.json()['externalUrl'] == 'https://www.work24.go.kr/x?y=1'
    assert post(client, op, 'JOBS', externalUrl='ftp://bad').status_code == 422
    assert post(client, op, 'JOBS', externalUrl='https://a b').status_code == 422
    huge = post(client, op, bodyHtml='<p>' + 'a' * 1_100_000 + '</p>')
    assert huge.status_code == 422
    # 비운영자 후기: 외부·data: 이미지는 제거, 내부 파일 경로만 남는다.
    image = upload(client, user, 'POST', 'IMAGE', 'i.png').json()
    body = f'<img src="https://evil.example/p.gif"><img src="data:image/png;base64,{__import__("base64").b64encode(png()).decode()}"><img src="{image["downloadUrl"]}">'
    review = post(client, user, 'REVIEW', bodyHtml=body, programName='프로그램').json()
    assert 'evil.example' not in review['bodyHtml'] and 'data:image' not in review['bodyHtml'] and image['downloadUrl'] in review['bodyHtml']
    # 운영자는 외부 이미지를 쓸 수 있다.
    assert 'https://ok.example/p.gif' in post(client, op, bodyHtml='<img src="https://ok.example/p.gif">').json()['bodyHtml']


def test_list_search_paging_and_numbering(client):
    op = member(operator=True)
    seed_posts(23)
    seed_posts(2, 'PROMO', prefix='홍보')
    with pool.connection() as conn:
        conn.execute("UPDATE dc.plus_post SET title='100% _완료_' WHERE title='공지 5'")
        conn.execute("UPDATE dc.plus_post SET title='1000 다완료다' WHERE title='공지 6'")
        conn.execute("UPDATE dc.plus_post SET writer_name='김철수' WHERE title='공지 7'")
    first = client.get(f'{API}/boards/NOTICE').json()
    assert set(first) == {'total', 'page', 'size', 'rows'} and (first['total'], first['page'], first['size']) == (23, 1, 10)
    assert set(first['rows'][0]) == ROW_KEYS and [r['no'] for r in first['rows']] == list(range(23, 13, -1))
    assert first['rows'][0]['title'] == '공지 23'
    last = client.get(f'{API}/boards/NOTICE', params={'page': 3}).json()
    assert len(last['rows']) == 3 and [r['no'] for r in last['rows']] == [3, 2, 1]
    beyond = client.get(f'{API}/boards/NOTICE', params={'page': 9}).json()
    assert beyond['rows'] == [] and beyond['total'] == 23
    assert client.get(f'{API}/boards/NOTICE', params={'page': 0}).json()['page'] == 1
    assert client.get(f'{API}/boards/NOTICE', params={'page': 99999999}).json()['page'] == 10000
    # LIKE 와일드카드는 글자 그대로 찾는다.
    assert [r['title'] for r in client.get(f'{API}/boards/NOTICE', params={'type': 'T', 'word': '%'}).json()['rows']] == ['100% _완료_']
    assert [r['title'] for r in client.get(f'{API}/boards/NOTICE', params={'type': 'T', 'word': '_완'}).json()['rows']] == ['100% _완료_']
    assert [r['title'] for r in client.get(f'{API}/boards/NOTICE', params={'type': 'R', 'word': '철수'}).json()['rows']] == ['공지 7']
    assert client.get(f'{API}/boards/NOTICE', params={'type': 'C', 'word': '본문 12'}).json()['total'] == 1
    assert client.get(f'{API}/boards/NOTICE', params={'word': 'x' * 51}).status_code == 422
    assert client.get(f'{API}/boards/NOTICE', params={'type': 'Z'}).status_code == 422
    assert client.get(f'{API}/boards/PROMO').json()['total'] == 2 and client.get(f'{API}/boards/NOPE').status_code == 404


def test_detail_is_read_only_hit_counts_prev_next_and_delete(client):
    op, user = member(operator=True), member()
    ids = [post(client, op, title=f'글{i}').json()['id'] for i in range(3)]
    mid = ids[1]
    detail = client.get(f'{API}/boards/NOTICE/{mid}')
    assert detail.status_code == 200 and detail.headers['cache-control'] == 'no-store'
    assert detail.json()['prev']['id'] == ids[0] and detail.json()['next']['id'] == ids[2] and detail.json()['hits'] == 0
    assert client.get(f'{API}/boards/NOTICE/{mid}').json()['hits'] == 0          # GET 은 올리지 않는다
    assert client.post(f'{API}/boards/NOTICE/{mid}/hit').json() == {'hits': 1}
    assert client.post(f'{API}/boards/NOTICE/{mid}/hit', headers=user['h']).json() == {'hits': 2}
    assert client.post(f'{API}/boards/NOTICE/{mid}/hit', headers=op['h']).json() == {'hits': 2}   # 운영자는 제외
    assert client.post(f'{API}/boards/NOTICE/{mid}/hit', headers={'sec-fetch-site': 'cross-site'}).status_code == 403
    assert client.post(f'{API}/boards/PROMO/{mid}/hit').status_code == 404
    assert db_one('SELECT version FROM dc.plus_post WHERE id=%s', mid)['version'] == 1   # hit 는 version 을 건드리지 않는다
    # 수정: version 필수, 오래된 version 은 409.
    path = f'{API}/boards/NOTICE/{mid}'
    assert client.put(path, json={'title': 'n'}, headers=op['h']).status_code == 422
    assert client.put(path, json={'title': 'n', 'version': 1}, headers=user['h']).status_code == 403
    done = client.put(path, json={'title': '수정', 'bodyHtml': '<p>new</p>', 'version': 1}, headers=op['h'])
    assert done.status_code == 200 and done.json()['version'] == 2 and done.json()['title'] == '수정'
    assert client.put(path, json={'title': 'again', 'version': 1}, headers=op['h']).status_code == 409
    assert client.put(f'{API}/boards/NOTICE/99999', json={'title': 'n', 'version': 1}, headers=op['h']).status_code == 404
    # 삭제 후 목록·상세에서 사라지고 이전/다음은 건너뛴다.
    assert client.delete(path, headers=user['h']).status_code == 403
    assert client.delete(path, headers=op['h']).status_code == 204
    assert client.get(path).status_code == 404
    assert [r['id'] for r in client.get(f'{API}/boards/NOTICE').json()['rows']] == [ids[2], ids[0]]
    assert client.get(f'{API}/boards/NOTICE/{ids[2]}').json()['prev']['id'] == ids[0]
    actions = [r['action'] for r in db_all("SELECT action FROM dc.plus_admin_event WHERE entity='POST' AND entity_id=%s ORDER BY id", str(mid))]
    assert actions == ['CREATE', 'UPDATE', 'DELETE']


def test_review_lifecycle(client):
    op, author, other = member(operator=True), member(name='홍길동'), member(name='김철수')
    created = post(client, author, 'REVIEW', title='후기', programName='취업캠프')
    assert created.status_code == 201
    rid = created.json()['id']
    assert created.json()['reviewState'] == 'REQUESTED' and created.json()['programName'] == '취업캠프'
    assert post(client, {'h': {}}, 'REVIEW').status_code == 401
    # 승인 전에는 공개 목록·상세에 안 보이고 작성자·운영자만 본다.
    assert client.get(f'{API}/boards/REVIEW').json()['total'] == 0
    assert client.get(f'{API}/boards/REVIEW/{rid}').status_code == 404
    assert client.get(f'{API}/boards/REVIEW/{rid}', headers=other['h']).status_code == 404
    assert client.get(f'{API}/boards/REVIEW/{rid}', headers=author['h']).json()['canEdit'] is True
    assert client.get(f'{API}/boards/REVIEW/{rid}', headers=op['h']).status_code == 200
    mine = client.get(f'{API}/boards/REVIEW/mine', headers=author['h']).json()
    assert mine['total'] == 1 and mine['rows'][0]['reviewState'] == 'REQUESTED' and mine['rows'][0]['writer'] == '홍길동'
    assert client.get(f'{API}/boards/REVIEW/mine').status_code == 401
    assert client.get(f'{API}/boards/REVIEW/mine', headers=other['h']).json()['total'] == 0
    # 본인 외 수정 403.
    assert client.put(f'{API}/boards/REVIEW/{rid}', json={'title': 'x', 'version': 1}, headers=other['h']).status_code == 403
    assert client.delete(f'{API}/boards/REVIEW/{rid}', headers=other['h']).status_code == 403
    # 관리자 목록·일괄 승인.
    listing = client.get(f'{API}/admin/reviews', params={'state': 'REQUESTED'}, headers=op['h']).json()
    assert listing['total'] == 1 and listing['rows'][0]['writer'] == '홍길동' and listing['rows'][0]['reviewState'] == 'REQUESTED'
    assert set(listing['rows'][0]) == {'id', 'no', 'title', 'reviewState', 'writer', 'createdAt', 'hits'}
    assert client.get(f'{API}/admin/reviews', headers=author['h']).status_code == 403
    assert client.get(f'{API}/admin/reviews').status_code == 401
    assert client.post(f'{API}/admin/reviews/state', json={'ids': [rid], 'state': 'APPROVED'}, headers=author['h']).status_code == 403
    assert client.post(f'{API}/admin/reviews/state', json={'ids': [], 'state': 'APPROVED'}, headers=op['h']).status_code == 422
    assert client.post(f'{API}/admin/reviews/state', json={'ids': list(range(101)), 'state': 'APPROVED'}, headers=op['h']).status_code == 422
    assert client.post(f'{API}/admin/reviews/state', json={'ids': [rid], 'state': 'REQUESTED'}, headers=op['h']).status_code == 422
    assert client.post(f'{API}/admin/reviews/state', json={'ids': [rid, rid, 99999], 'state': 'APPROVED'}, headers=op['h']).json() == {'updated': 1}
    assert client.post(f'{API}/admin/reviews/state', json={'ids': [rid], 'state': 'APPROVED'}, headers=op['h']).json() == {'updated': 0}
    events = db_one("SELECT count(*) AS n FROM dc.plus_admin_event WHERE entity='POST' AND action='REVIEW_APPROVE' AND entity_id=%s", str(rid))
    assert events['n'] == 1
    # 승인 후 공개 노출. 작성자명은 비작성자에게 마스킹, 본인·운영자에게는 실명.
    public = client.get(f'{API}/boards/REVIEW').json()
    assert public['total'] == 1 and public['rows'][0]['writer'] == '홍*동'
    assert client.get(f'{API}/boards/REVIEW/{rid}').json()['writer'] == '홍*동'
    assert client.get(f'{API}/boards/REVIEW', headers=author['h']).json()['rows'][0]['writer'] == '홍길동'
    assert client.get(f'{API}/boards/REVIEW', headers=op['h']).json()['rows'][0]['writer'] == '홍길동'
    assert client.get(f'{API}/boards/REVIEW', params={'type': 'R', 'word': '홍길동'}).json()['total'] == 0   # 마스킹 우회 차단
    assert client.get(f'{API}/boards/REVIEW', params={'type': 'R', 'word': '홍길동'}, headers=op['h']).json()['total'] == 1
    # 승인 후 수정 409, 삭제는 가능.
    assert client.put(f'{API}/boards/REVIEW/{rid}', json={'title': 'x', 'version': 2}, headers=author['h']).status_code == 409
    # 반려 → 수정하면 REQUESTED 로 되돌아간다.
    client.post(f'{API}/admin/reviews/state', json={'ids': [rid], 'state': 'REJECTED'}, headers=op['h'])
    assert client.get(f'{API}/boards/REVIEW').json()['total'] == 0
    current = client.get(f'{API}/boards/REVIEW/{rid}', headers=author['h']).json()
    edited = client.put(f'{API}/boards/REVIEW/{rid}', json={'title': '고침', 'version': current['version']}, headers=author['h'])
    assert edited.status_code == 200 and edited.json()['reviewState'] == 'REQUESTED'
    # 일괄 삭제(논리삭제) + 이벤트.
    assert client.post(f'{API}/admin/reviews/delete', json={'ids': [rid]}, headers=op['h']).json() == {'deleted': 1}
    assert client.get(f'{API}/boards/REVIEW/mine', headers=author['h']).json()['total'] == 0
    assert db_one("SELECT state FROM dc.plus_post WHERE id=%s", rid)['state'] == 'DELETED'
    # 본인 삭제(상태 무관).
    again = post(client, author, 'REVIEW', title='또').json()['id']
    assert client.delete(f'{API}/boards/REVIEW/{again}', headers=author['h']).status_code == 204


# ── 파일 ─────────────────────────────────────────────────────────────────

def test_file_rules(client):
    op, user, other = member(operator=True), member(), member()
    assert client.post(f'{API}/files', params={'kind': 'POST', 'purpose': 'ATTACHMENT', 'name': 'a.pdf'}, content=pdf()).status_code == 401
    ok = upload(client, user)
    assert ok.status_code == 201 and set(ok.json()) == {'id', 'name', 'size', 'contentType', 'downloadUrl'}
    assert ok.json()['downloadUrl'] == f"/api/v1/plus/files/{ok.json()['id']}"
    assert upload(client, user, name='a.exe').status_code == 422
    assert upload(client, user, name='a.pdf', data=b'not a pdf').status_code == 422
    assert upload(client, user, name='a.pdf', data=b'').status_code == 422
    assert upload(client, user, 'POST', 'IMAGE', 'a.png', b'not png').status_code == 422
    assert upload(client, user, 'POST', 'IMAGE', 'a.pdf').status_code == 422
    assert upload(client, user, 'BANNER', 'IMAGE', 'a.png').status_code == 403           # 비운영자는 POST 용만
    assert upload(client, op, 'BANNER', 'ATTACHMENT', 'a.pdf').status_code == 422        # 배너·팝업은 이미지만
    assert upload(client, op, 'BANNER', 'IMAGE', 'a.png').status_code == 201
    assert client.post(f'{API}/files', params={'kind': 'POST', 'purpose': 'ATTACHMENT', 'name': 'a.pdf'}, content=pdf(),
                       headers={**user['h'], 'sec-fetch-site': 'cross-site'}).status_code == 403
    fid = ok.json()['id']
    # 귀속 전에는 올린 본인과 운영자만 받는다.
    assert client.get(f'{API}/files/{fid}').status_code == 404
    assert client.get(f'{API}/files/{fid}', headers=other['h']).status_code == 404
    assert client.get(f'{API}/files/{fid}', headers=user['h']).status_code == 200
    assert client.get(f'{API}/files/{fid}', headers=op['h']).status_code == 200
    assert client.get(f'{API}/files/not-a-uuid').status_code == 404
    # 남의 예약 파일 귀속 403, 없는 파일 404.
    assert post(client, other, 'REVIEW', attachmentIds=[fid]).status_code == 403
    assert post(client, other, 'REVIEW', attachmentIds=[str(uuid4())]).status_code == 404
    assert post(client, op, attachmentIds=[fid]).status_code == 403
    # 정상 귀속 후 재귀속 409.
    review = post(client, user, 'REVIEW', attachmentIds=[fid])
    assert review.status_code == 201 and [a['id'] for a in review.json()['attachments']] == [fid]
    assert post(client, user, 'REVIEW', attachmentIds=[fid]).status_code == 409
    rid = review.json()['id']
    # 미승인 후기의 첨부는 비공개(작성자·운영자만), 승인 후 공개.
    assert client.get(f'{API}/files/{fid}').status_code == 404
    assert client.get(f'{API}/files/{fid}', headers=user['h']).status_code == 200
    client.post(f'{API}/admin/reviews/state', json={'ids': [rid], 'state': 'APPROVED'}, headers=op['h'])
    got = client.get(f'{API}/files/{fid}')
    assert got.status_code == 200 and got.headers['cache-control'] == 'private, no-store'
    assert got.headers['content-disposition'].startswith('attachment') and got.headers['x-content-type-options'] == 'nosniff'
    assert got.content[:5] == b'%PDF-'
    # 첨부를 빼고 저장하면 파일이 삭제 처리된다.
    client.put(f'{API}/boards/REVIEW/{rid}', json={'title': 'T', 'attachmentIds': [], 'version': 2}, headers=op['h'])
    assert client.get(f'{API}/files/{fid}').status_code == 404
    assert db_one('SELECT state FROM dc.plus_file WHERE id=%s', fid)['state'] == 'DELETED'


def test_image_files_are_inline_and_publicly_cached(client):
    op = member(operator=True)
    image = upload(client, op, 'POST', 'IMAGE', 'i.png').json()
    note = post(client, op, bodyHtml=f'<p><img src="{image["downloadUrl"]}"></p>').json()   # 본문 참조로 귀속
    assert db_one('SELECT owner_id FROM dc.plus_file WHERE id=%s', image['id'])['owner_id'] == note['id']
    got = client.get(image['downloadUrl'])
    assert got.status_code == 200 and got.headers['content-disposition'] == 'inline'
    assert got.headers['cache-control'] == 'public, max-age=3600' and got.headers['x-content-type-options'] == 'nosniff'
    assert got.content[:4] == b'\x89PNG'
    client.delete(f'{API}/boards/NOTICE/{note["id"]}', headers=op['h'])
    assert client.get(image['downloadUrl']).status_code == 404


def test_unattached_upload_limit(client):
    user = member()
    for _ in range(20):
        assert upload(client, user).status_code == 201
    assert upload(client, user).status_code == 429
    assert upload(client, member()).status_code == 201   # 다른 회원은 영향 없음


# ── 프로그램 ─────────────────────────────────────────────────────────────

def round_body(offset_start=-1, offset_end=5, capacity=2, no=1, **extra):
    from datetime import timedelta
    today = kst_today()
    return {'roundNo': no, 'applyStart': str(today + timedelta(days=offset_start)), 'applyEnd': str(today + timedelta(days=offset_end)),
            'runStart': str(today + timedelta(days=offset_end + 1)), 'runEnd': str(today + timedelta(days=offset_end + 10)),
            'capacity': capacity, **extra}


def program_body(rounds=None, **extra):
    return {'title': '프로그램', 'categoryCode': '01', 'eduMethodCode': '02', 'operating': True, 'place': '창원대',
            'bodyHtml': '<p>세부</p>', 'thumbFileId': None, 'rounds': rounds or [round_body()], **extra}


def make_program(client, op, **kwargs):
    response = client.post(f'{API}/admin/programs', json=program_body(**kwargs), headers=op['h'])
    assert response.status_code == 201, response.text
    return response.json()


def test_admin_program_crud_shapes_and_permissions(client):
    op, user = member(operator=True), member()
    assert client.post(f'{API}/admin/programs', json=program_body(), headers=user['h']).status_code == 403
    assert client.get(f'{API}/admin/programs').status_code == 401
    thumb = upload(client, op, 'PROGRAM', 'IMAGE', 't.png').json()
    created = make_program(client, op, thumbFileId=thumb['id'])
    assert set(created) == {'id', 'title', 'categoryCode', 'eduMethodCode', 'operating', 'place', 'bodyHtml', 'thumbFileId',
                            'thumbUrl', 'version', 'rounds'}
    assert set(created['rounds'][0]) == {'id', 'roundNo', 'applyStart', 'applyEnd', 'runStart', 'runEnd', 'capacity', 'applied'}
    assert created['thumbUrl'] == thumb['downloadUrl'] and created['version'] == 1
    bad = [{**program_body(), 'rounds': []}, program_body(rounds=[round_body(), round_body()]), program_body(categoryCode='09'),
           program_body(eduMethodCode='03'), program_body(rounds=[{**round_body(), 'applyEnd': '2020-01-01'}]),
           program_body(rounds=[round_body(capacity=0)]), program_body(title=' ')]
    for body in bad:
        assert client.post(f'{API}/admin/programs', json=body, headers=op['h']).status_code == 422
    listing = client.get(f'{API}/admin/programs', headers=op['h']).json()
    assert listing['total'] == 1 and set(listing['rows'][0]) == {'id', 'no', 'eduMethodCode', 'eduMethodName', 'title', 'roundCount',
        'capacity', 'applied', 'completed', 'operating', 'createdAt'}
    assert listing['rows'][0]['eduMethodName'] == '오프라인 운영' and listing['rows'][0]['roundCount'] == 1 and listing['rows'][0]['capacity'] == 2
    other = make_program(client, op, title='온라인 강좌', eduMethodCode='01', operating=False, bodyHtml='<p>파이썬</p>')
    q = lambda **p: client.get(f'{API}/admin/programs', params=p, headers=op['h']).json()['total']
    assert (q(method='01'), q(method='02'), q(operating='false'), q(operating='true'), q(title='강좌'), q(content='파이썬'), q(title='%')) == (1, 1, 1, 1, 1, 1, 0)
    assert client.get(f'{API}/admin/programs', params={'method': '09'}, headers=op['h']).status_code == 422
    # 비진행(operating=false) 프로그램은 공개에서 숨긴다.
    assert [r['id'] for r in client.get(f'{API}/programs').json()['rows']] == [created['id']]
    assert client.get(f'{API}/programs/{other["id"]}').status_code == 404
    assert client.get(f'{API}/programs/{other["id"]}', headers=op['h']).status_code == 200
    # 이미지 썸네일은 공개 프로그램일 때 공개 캐시로 내려간다.
    assert client.get(thumb['downloadUrl']).headers['cache-control'] == 'public, max-age=3600'
    assert client.get(f'{API}/programs/{created["id"]}').json()['categoryName'] == '자격증교육'
    assert client.get(f'{API}/programs/{created["id"]}').json()['eduMethodName'] == '오프라인 운영'
    assert client.get(f'{API}/programs/{other["id"]}', headers=op['h']).json()['eduMethodName'] == '온라인 운영'
    # 논리삭제.
    assert client.delete(f'{API}/admin/programs/{created["id"]}', headers=op['h']).status_code == 204
    assert client.get(f'{API}/programs/{created["id"]}').status_code == 404
    assert client.get(f'{API}/admin/programs/{created["id"]}', headers=op['h']).status_code == 404
    assert db_one('SELECT state FROM dc.plus_program WHERE id=%s', created['id'])['state'] == 'DELETED'
    assert client.get(thumb['downloadUrl']).status_code == 404


def test_apply_rules_and_cancel(client):
    op, a, b = member(operator=True), member(name='가나다', phone='01011112222'), member()
    program = make_program(client, op, rounds=[round_body(capacity=1), round_body(no=2, capacity=3, offset_start=-10, offset_end=-1),
                                               round_body(no=3, capacity=3, offset_start=2, offset_end=9)])
    open_round, closed_round, future_round = (r['id'] for r in program['rounds'])
    url = lambda rid: f'{API}/programs/rounds/{rid}/apply'
    assert client.post(url(open_round)).status_code == 401
    assert client.post(url(open_round), headers={**a['h'], 'sec-fetch-site': 'cross-site'}).status_code == 403
    assert client.post(url(closed_round), headers=a['h']).status_code == 409
    assert client.post(url(future_round), headers=a['h']).status_code == 409
    assert client.post(url(999999), headers=a['h']).status_code == 404
    first = client.post(url(open_round), headers=a['h'])
    assert first.status_code == 201 and first.json() == {'roundId': open_round, 'status': 'APPLIED'}
    assert client.post(url(open_round), headers=a['h']).status_code == 409          # 중복
    assert client.post(url(open_round), headers=b['h']).status_code == 409          # 정원 1 마감
    snapshot = db_one('SELECT applicant FROM dc.plus_program_apply')['applicant']
    assert snapshot == {'name': '가나다', 'phone': '01011112222', 'affiliation': '테스트기관'}
    detail = client.get(f'{API}/programs/{program["id"]}', headers=a['h']).json()
    assert set(detail) == {'id', 'title', 'categoryCode', 'categoryName', 'eduMethodCode', 'eduMethodName', 'place', 'bodyHtml',
                           'thumbUrl', 'status', 'rounds'}
    states = {r['roundNo']: (r['applied'], r['canApply'], r['myStatus']) for r in detail['rounds']}
    assert states == {1: (1, False, 'APPLIED'), 2: (0, False, None), 3: (0, False, None)}
    assert {r['myStatus'] for r in client.get(f'{API}/programs/{program["id"]}').json()['rounds']} == {None}
    mine = client.get(f'{API}/programs/mine', headers=a['h']).json()
    assert set(mine['rows'][0]) == {'applyId', 'programId', 'title', 'roundNo', 'status', 'appliedAt', 'runStart', 'runEnd'}
    assert mine['rows'][0]['status'] == 'APPLIED' and mine['rows'][0]['title'] == '프로그램'
    assert client.get(f'{API}/programs/mine', headers=b['h']).json()['rows'] == []
    assert client.get(f'{API}/programs/mine').status_code == 401
    # 취소 후 다른 사람이 신청, 원래 신청자는 정원 마감으로 재신청 불가 → 그 사람이 취소하면 재신청.
    assert client.delete(url(open_round), headers=b['h']).status_code == 404
    assert client.delete(url(open_round), headers=a['h']).status_code == 204
    assert client.delete(url(open_round), headers=a['h']).status_code == 404
    assert client.post(url(open_round), headers=b['h']).status_code == 201
    assert client.post(url(open_round), headers=a['h']).status_code == 409
    client.delete(url(open_round), headers=b['h'])
    again = client.post(url(open_round), headers=a['h'])
    assert again.status_code == 201
    assert db_one('SELECT count(*) AS n FROM dc.plus_program_apply WHERE member_id=%s', a['id'])['n'] == 1   # 같은 행을 되살린다
    # 수료 처리 후에는 취소할 수 없다.
    apply_id = client.get(f'{API}/admin/programs/{program["id"]}/applicants', headers=op['h']).json()['rows'][0]['applyId']
    complete = f'{API}/admin/programs/{program["id"]}/applicants/{apply_id}/complete'
    assert client.post(complete, json={'value': True}, headers=a['h']).status_code == 403
    assert client.post(complete, json={'value': True}, headers=op['h']).json() == {'status': 'COMPLETED'}
    assert client.delete(url(open_round), headers=a['h']).status_code == 409
    rows = client.get(f'{API}/admin/programs/{program["id"]}/applicants', headers=op['h']).json()['rows']
    assert rows == [{'applyId': apply_id, 'roundNo': 1, 'name': '가나다', 'phone': '01011112222', 'affiliation': '테스트기관',
                     'status': 'COMPLETED', 'appliedAt': rows[0]['appliedAt']}]
    listing = client.get(f'{API}/admin/programs', headers=op['h']).json()['rows'][0]
    assert (listing['roundCount'], listing['capacity'], listing['applied'], listing['completed']) == (3, 7, 1, 1)
    assert client.post(complete, json={'value': False}, headers=op['h']).json() == {'status': 'APPLIED'}
    assert client.post(f'{API}/admin/programs/{program["id"]}/applicants/999999/complete', json={'value': True}, headers=op['h']).status_code == 404
    assert db_one("SELECT count(*) AS n FROM dc.plus_admin_event WHERE entity='APPLY'")['n'] == 2


def test_apply_period_boundaries_use_kst_dates(client):
    op, user = member(operator=True), member()
    program = make_program(client, op, rounds=[round_body(offset_start=0, offset_end=0), round_body(no=2, offset_start=1, offset_end=2),
                                               round_body(no=3, offset_start=-2, offset_end=-1)])
    today_round, tomorrow_round, yesterday_round = (r['id'] for r in program['rounds'])
    assert client.post(f'{API}/programs/rounds/{today_round}/apply', headers=user['h']).status_code == 201       # 시작·마감일 당일 포함
    assert client.post(f'{API}/programs/rounds/{tomorrow_round}/apply', headers=user['h']).status_code == 409
    assert client.post(f'{API}/programs/rounds/{yesterday_round}/apply', headers=user['h']).status_code == 409
    # 마감일 다음 날부터는 취소 불가.
    with pool.connection() as conn:
        conn.execute('UPDATE dc.plus_program_round SET apply_start=apply_start-3,apply_end=apply_end-1 WHERE id=%s', (today_round,))
    assert client.delete(f'{API}/programs/rounds/{today_round}/apply', headers=user['h']).status_code == 409


def test_concurrent_apply_respects_capacity(client):
    op = member(operator=True)
    program = make_program(client, op, rounds=[round_body(capacity=1)])
    rid = program['rounds'][0]['id']
    users = [member() for _ in range(6)]
    with ThreadPoolExecutor(max_workers=6) as pool_:
        codes = list(pool_.map(lambda u: client.post(f'{API}/programs/rounds/{rid}/apply', headers=u['h']).status_code, users))
    assert sorted(codes) == [201] + [409] * 5
    assert db_one("SELECT count(*) AS n FROM dc.plus_program_apply WHERE status<>'CANCELED'")['n'] == 1


def test_list_sort_representative_round_and_constant_queries(client, monkeypatch):
    op = member(operator=True)
    # A: 마감 임박(오늘+2) 과 먼 회차(+30) → 대표는 +2. B: 전부 종료 → 가장 늦게 끝난 회차. C: 아직 시작 전.
    a = make_program(client, op, title='A', rounds=[round_body(no=1, offset_end=30), round_body(no=2, offset_end=2), round_body(no=3, offset_end=-5, offset_start=-9)])
    b = make_program(client, op, title='B', rounds=[round_body(no=1, offset_start=-20, offset_end=-10), round_body(no=2, offset_start=-9, offset_end=-3)])
    c = make_program(client, op, title='C', rounds=[round_body(no=1, offset_start=3, offset_end=9)])
    rows = {r['title']: r for r in client.get(f'{API}/programs').json()['rows']}
    today = kst_today()
    from datetime import timedelta
    assert rows['A']['applyEnd'] == str(today + timedelta(days=2)) and rows['A']['status'] == 'OPEN'
    assert rows['B']['applyEnd'] == str(today + timedelta(days=-3)) and rows['B']['status'] == 'CLOSED'
    assert rows['C']['status'] == 'UPCOMING'
    assert set(rows['A']) == {'id', 'title', 'thumbUrl', 'status', 'applyStart', 'applyEnd', 'runStart', 'runEnd', 'capacity', 'applied'}
    assert [r['title'] for r in client.get(f'{API}/programs', params={'sort': 'close'}).json()['rows']] == ['A', 'C', 'B']
    assert [r['title'] for r in client.get(f'{API}/programs', params={'sort': 'new'}).json()['rows']] == ['C', 'B', 'A']
    # 인기순: 신청이 많은 프로그램이 먼저.
    users = [member() for _ in range(2)]
    with pool.connection() as conn:   # B 는 마감 지난 회차라 API 로는 신청 못 하므로 직접 넣는다.
        for u in users:
            conn.execute("INSERT INTO dc.plus_program_apply(round_id,member_id,applicant) VALUES(%s,%s,'{}')", (b['rounds'][1]['id'], u['id']))
    assert [r['title'] for r in client.get(f'{API}/programs', params={'sort': 'popular'}).json()['rows']][0] == 'B'
    assert client.get(f'{API}/programs', params={'sort': 'x'}).status_code == 422
    # 정원이 찬 대표 회차는 마감(CLOSED).
    full = {r['title']: r for r in client.get(f'{API}/programs').json()['rows']}
    assert full['B']['applied'] == 2 and full['B']['capacity'] == 2
    # 마지막 쪽 너머는 빈 목록 + total 유지.
    beyond = client.get(f'{API}/programs', params={'page': 5}).json()
    assert beyond['rows'] == [] and beyond['total'] == 3 and beyond['size'] == 12
    # 카드 수가 늘어도 쿼리 수는 같다(N+1 없음).
    counter = {'n': 0}
    original = psycopg.Cursor.execute

    def counting(self, *args, **kwargs):
        counter['n'] += 1
        return original(self, *args, **kwargs)
    monkeypatch.setattr(psycopg.Cursor, 'execute', counting)
    client.get(f'{API}/programs')
    few = counter['n']
    monkeypatch.undo()
    for i in range(12):
        make_program(client, op, title=f'추가{i}')
    monkeypatch.setattr(psycopg.Cursor, 'execute', counting)
    counter['n'] = 0
    page = client.get(f'{API}/programs').json()
    assert len(page['rows']) == 12 and counter['n'] == few


def test_round_protection_and_swap_and_version(client):
    op, user = member(operator=True), member()
    program = make_program(client, op, rounds=[round_body(no=1, capacity=3), round_body(no=2, capacity=3)])
    r1, r2 = program['rounds']
    client.post(f'{API}/programs/rounds/{r1["id"]}/apply', headers=user['h'])
    path = f'{API}/admin/programs/{program["id"]}'

    def put(rounds, version=1, **extra):
        return client.put(path, json=program_body(rounds=rounds, version=version, **extra), headers=op['h'])
    as_body = lambda r, **kw: {k: r[k] for k in ('id', 'roundNo', 'applyStart', 'applyEnd', 'runStart', 'runEnd', 'capacity')} | kw
    assert client.put(path, json=program_body(), headers=op['h']).status_code == 422                       # version 필수
    assert put([as_body(r2)]).status_code == 409                                                           # 신청 있는 회차 삭제 거부
    assert put([as_body(r1, capacity=0), as_body(r2)]).status_code == 422
    # 이미 신청한 1명 미만으로는 못 줄이지만 1명까지는 줄일 수 있다.
    client.post(f'{API}/programs/rounds/{r1["id"]}/apply', headers=member()['h'])
    assert put([as_body(r1, capacity=1), as_body(r2)]).status_code == 409
    assert put([as_body(r1, capacity=2), as_body(r2)]).status_code == 200
    # 회차 번호 맞바꾸기 + 신청 없는 회차 삭제/추가.
    swapped = put([as_body(r1, roundNo=2), as_body(r2, roundNo=1), round_body(no=3)], version=2)
    assert swapped.status_code == 200, swapped.text
    assert {r['id']: r['roundNo'] for r in swapped.json()['rounds'] if r['id'] in (r1['id'], r2['id'])} == {r1['id']: 2, r2['id']: 1}
    assert len(swapped.json()['rounds']) == 3 and swapped.json()['version'] == 3
    assert put([as_body(r1, roundNo=2)], version=3).status_code == 200                                    # r2·3번 회차는 신청이 없어 삭제된다
    assert put([as_body(r1, roundNo=2)], version=3).status_code == 409                                     # 오래된 version
    foreign = make_program(client, op, title='다른')['rounds'][0]
    assert put([as_body(foreign)], version=4).status_code == 422                                           # 남의 회차 id
    assert put([as_body(r1, roundNo=2)], version=4, title='제목변경').json()['title'] == '제목변경'


def test_concurrent_program_edits_conflict_on_version(client):
    op = member(operator=True)
    program = make_program(client, op)
    path = f'{API}/admin/programs/{program["id"]}'
    rounds = [{k: program['rounds'][0][k] for k in ('id', 'roundNo', 'applyStart', 'applyEnd', 'runStart', 'runEnd', 'capacity')}]
    with ThreadPoolExecutor(max_workers=2) as pool_:
        codes = list(pool_.map(lambda t: client.put(path, json=program_body(rounds=rounds, version=1, title=t), headers=op['h']).status_code, ['가', '나']))
    assert sorted(codes) == [200, 409]


# ── 배너·팝업·홈 ─────────────────────────────────────────────────────────

def banner_item(image, order, **extra):
    return {'sortOrder': order, 'title': f'배너{order}', 'linkUrl': 'https://example.com/a', 'imageFileId': image['id'], **extra}


def test_banners(client):
    op, user = member(operator=True), member()
    imgs = [upload(client, op, 'BANNER', 'IMAGE', f'b{i}.png', png(c)).json() for i, c in enumerate(['red', 'blue', 'green', 'white', 'black', 'gray'])]
    path = f'{API}/admin/banners'
    assert client.get(path, headers=user['h']).status_code == 403
    assert client.put(path, json={'items': []}, headers=user['h']).status_code == 403
    assert client.get(path, headers=op['h']).json() == {'items': []}
    saved = client.put(path, json={'items': [banner_item(imgs[0], 1), banner_item(imgs[1], 2)]}, headers=op['h'])
    assert saved.status_code == 200, saved.text
    items = saved.json()['items']
    assert set(items[0]) == {'id', 'sortOrder', 'title', 'linkUrl', 'imageFileId', 'imageUrl'} and items[0]['imageUrl'] == imgs[0]['downloadUrl']
    # 순서 맞바꾸기 + 하나 삭제 + 하나 추가.
    swapped = client.put(path, json={'items': [{**banner_item(imgs[1], 1), 'id': items[1]['id']}, {**banner_item(imgs[0], 2), 'id': items[0]['id']},
                                               banner_item(imgs[2], 3)]}, headers=op['h'])
    assert swapped.status_code == 200, swapped.text
    assert [(i['id'], i['sortOrder']) for i in swapped.json()['items']][:2] == [(items[1]['id'], 1), (items[0]['id'], 2)]
    # 6개 초과·링크 오류·중복 순서·남의 id 는 거부.
    six = [banner_item(imgs[i], i + 1) for i in range(6)]
    assert client.put(path, json={'items': six}, headers=op['h']).status_code == 422
    for link in ('//evil.com/x', 'javascript:alert(1)', 'http://a b', 'ftp://x.com', '/'):
        assert client.put(path, json={'items': [{**banner_item(imgs[3], 1), 'linkUrl': link}]}, headers=op['h']).status_code == 422, link
    assert client.put(path, json={'items': [banner_item(imgs[3], 1), banner_item(imgs[4], 1)]}, headers=op['h']).status_code == 422
    assert client.put(path, json={'items': [{**banner_item(imgs[3], 1), 'id': 999999}]}, headers=op['h']).status_code == 404
    assert client.put(path, json={'items': [{**banner_item(imgs[3], 1), 'linkUrl': '/plus/programs'}]}, headers=op['h']).status_code == 200
    # 삭제된 배너의 파일은 DELETED, 공개 홈에는 남은 배너만 보인다.
    assert db_one("SELECT count(*) AS n FROM dc.plus_file WHERE owner_kind='BANNER' AND owner_id IS NOT NULL AND state='READY'")['n'] == 1
    home = client.get(f'{API}/home')
    assert home.headers['cache-control'] == 'public, max-age=60'
    assert set(home.json()) == {'banners', 'popups'} and len(home.json()['banners']) == 1
    assert set(home.json()['banners'][0]) == {'id', 'title', 'linkUrl', 'imageUrl'}
    assert client.get(home.json()['banners'][0]['imageUrl']).status_code == 200
    assert client.get(imgs[0]['downloadUrl']).status_code == 404
    # 같은 이미지를 두 배너에 쓸 수 없다.
    assert client.put(path, json={'items': [banner_item(imgs[3], 1), banner_item(imgs[3], 2)]}, headers=op['h']).status_code == 422


def popup_body(**extra):
    today = kst_today()
    from datetime import timedelta
    return {'title': '팝업', 'bodyHtml': '<p>안내</p>', 'imageFileId': None, 'linkUrl': None, 'posX': 10, 'posY': 20, 'width': 300,
            'height': 400, 'showStart': str(today - timedelta(days=1)), 'showEnd': str(today + timedelta(days=1)), 'enabled': True, **extra}


def test_popups(client):
    from datetime import timedelta
    op, user = member(operator=True), member()
    path = f'{API}/admin/popups'
    assert client.post(path, json=popup_body(), headers=user['h']).status_code == 403
    assert client.get(path).status_code == 401
    created = client.post(path, json=popup_body(), headers=op['h'])
    assert created.status_code == 201, created.text
    pid = created.json()['id']
    assert set(created.json()) == {'id', 'title', 'bodyHtml', 'imageFileId', 'imageUrl', 'linkUrl', 'posX', 'posY', 'width', 'height',
                                   'showStart', 'showEnd', 'enabled'}
    for bad in (popup_body(bodyHtml=''), popup_body(width=50), popup_body(posX=-1), popup_body(linkUrl='//evil.com'),
                popup_body(linkUrl='javascript:x'), popup_body(showEnd=str(kst_today() - timedelta(days=5)))):
        assert client.post(path, json=bad, headers=op['h']).status_code == 422
    listing = client.get(path, headers=op['h']).json()
    assert set(listing['rows'][0]) == {'id', 'no', 'title', 'posX', 'posY', 'width', 'height', 'enabled', 'showStart', 'showEnd', 'createdAt', 'active'}
    assert listing['rows'][0]['active'] is True and listing['total'] == 1
    image = upload(client, op, 'POPUP', 'IMAGE', 'p.png').json()
    updated = client.put(f'{path}/{pid}', json=popup_body(bodyHtml='', imageFileId=image['id'], linkUrl='/plus/programs'), headers=op['h'])
    assert updated.status_code == 200 and updated.json()['imageUrl'] == image['downloadUrl']
    home = client.get(f'{API}/home').json()
    assert [p['id'] for p in home['popups']] == [pid] and set(home['popups'][0]) == {'id', 'title', 'bodyHtml', 'imageUrl', 'linkUrl', 'posX', 'posY', 'width', 'height'}
    assert client.get(image['downloadUrl']).status_code == 200
    # 기간 밖·비활성이면 홈에서 빠지고 이미지도 404.
    client.put(f'{path}/{pid}', json=popup_body(bodyHtml='', imageFileId=image['id'], showStart=str(kst_today() + timedelta(days=2)),
                                                 showEnd=str(kst_today() + timedelta(days=3))), headers=op['h'])
    assert client.get(f'{API}/home').json()['popups'] == [] and client.get(image['downloadUrl']).status_code == 404
    assert client.get(image['downloadUrl'], headers=op['h']).status_code == 200
    assert client.get(path, headers=op['h']).json()['rows'][0]['active'] is False
    client.put(f'{path}/{pid}', json=popup_body(bodyHtml='', imageFileId=image['id'], enabled=False), headers=op['h'])
    assert client.get(f'{API}/home').json()['popups'] == []
    assert client.get(f'{path}/{pid}', headers=op['h']).json()['enabled'] is False
    assert client.delete(f'{path}/{pid}', headers=op['h']).status_code == 204
    assert client.get(f'{path}/{pid}', headers=op['h']).status_code == 404
    assert db_one('SELECT state FROM dc.plus_file WHERE id=%s', image['id'])['state'] == 'DELETED'


# ── 회원 관리 ────────────────────────────────────────────────────────────

def test_member_list_and_operator_grants(client):
    op = member('op@example.com', operator=True, name='운영자')
    a = member('alpha@example.com', name='김알파', phone='01099998888')
    b = member('beta@example.com', name='이베타')
    with pool.connection() as conn:
        conn.execute("UPDATE dc.plus_member SET sex_code='F' WHERE id=%s", (b['id'],))
    assert client.get(f'{API}/admin/members', headers=a['h']).status_code == 403
    assert client.get(f'{API}/admin/members').status_code == 401
    listing = client.get(f'{API}/admin/members', headers=op['h']).json()
    assert listing['total'] == 3 and listing['size'] == 10
    assert set(listing['rows'][0]) == {'id', 'no', 'loginId', 'name', 'sexCode', 'birthDate', 'phone', 'affiliation', 'createdAt', 'isOperator', 'status'}
    assert 'password' not in client.get(f'{API}/admin/members', headers=op['h']).text and 'version' not in listing['rows'][0]
    q = lambda **p: [r['loginId'] for r in client.get(f'{API}/admin/members', params=p, headers=op['h']).json()['rows']]
    assert q(type='id', word='alpha') == ['alpha@example.com'] and q(type='name', word='베타') == ['beta@example.com']
    assert q(type='phone', word='010-9999-8888') == ['alpha@example.com'] and q(sex='F') == ['beta@example.com']
    assert q(type='id', word='%') == [] and q(type='phone', word='abc') == []
    # 지정 → 해제.
    granted = client.put(f'{API}/admin/members/{a["id"]}/operator', json={'value': True}, headers=op['h'])
    assert granted.status_code == 200 and granted.json()['isOperator'] is True and 'version' not in granted.json()
    assert client.get(f'{API}/admin/members', headers=a['h']).status_code == 200            # 즉시 반영
    assert client.put(f'{API}/admin/members/{op["id"]}/operator', json={'value': False}, headers=op['h']).status_code == 409   # 본인 해제 거부
    assert client.put(f'{API}/admin/members/{uuid4()}/operator', json={'value': True}, headers=op['h']).status_code == 404
    assert client.put(f'{API}/admin/members/{a["id"]}/operator', json={'value': False}, headers=op['h']).json()['isOperator'] is False
    assert client.get(f'{API}/admin/members', headers=a['h']).status_code == 403            # 해제도 즉시
    with pool.connection() as conn:
        conn.execute("UPDATE dc.plus_member SET status='WITHDRAWN',withdrawn_at=now() WHERE id=%s", (b['id'],))
    assert client.put(f'{API}/admin/members/{b["id"]}/operator', json={'value': True}, headers=op['h']).status_code == 409
    actions = [r['action'] for r in db_all("SELECT action FROM dc.plus_admin_event WHERE entity='MEMBER' ORDER BY id")]
    assert actions == ['OPERATOR_GRANT', 'OPERATOR_REVOKE']


def test_two_operators_cannot_revoke_each_other_concurrently(client):
    a, b = member(operator=True), member(operator=True)
    for _ in range(3):
        with ThreadPoolExecutor(max_workers=2) as pool_:
            codes = list(pool_.map(lambda args: client.put(f'{API}/admin/members/{args[0]["id"]}/operator', json={'value': False},
                                                          headers=args[1]['h']).status_code, [(b, a), (a, b)]))
        assert db_one("SELECT count(*) AS n FROM dc.plus_member WHERE is_operator AND status='ACTIVE'")['n'] >= 1
        assert codes.count(200) == 1
        with pool.connection() as conn:   # 다음 반복을 위해 둘 다 운영자로 되돌린다.
            conn.execute('UPDATE dc.plus_member SET is_operator=true')

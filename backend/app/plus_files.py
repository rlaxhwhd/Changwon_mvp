"""대학일자리플러스센터(/plus) 파일 — 업로드·귀속·스트리밍(0038).

dc.file_object·files.store/claim 은 CARE 용(owner_kind/slot CHECK, uploaded_by=intg_uid)이라 호출하지 않는다.
재사용하는 것은 바이트 보관 위치·이름 정리·본문 한도 읽기·확장자 집합·내용 검증뿐이다.
바이트는 웹루트 밖 볼륨에 두고(files.location), 다운로드는 API 가 가시성을 확인한 뒤 스트리밍한다.
"""
import hashlib
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool

from . import files
from .company_members import same_site
from .db import connection
from .plus_auth import plus_member, plus_member_optional
from .plus_common import IMAGE_REFERENCE, TODAY, file_url
from .upload_security import validate_content

router = APIRouter(prefix='/plus')
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
ORPHAN_LIMIT = 20
NOT_FOUND = '파일을 찾을 수 없습니다.'


def file_dto(row):
    return {'id': str(row['id']), 'name': row['original_name'], 'size': row['byte_size'],
            'contentType': row['content_type'], 'downloadUrl': file_url(row['id'])}


def _store(conn, member, kind: str, purpose: str, name: str, data: bytes):
    if not data:
        raise HTTPException(422, '빈 파일은 올릴 수 없습니다.')
    original = files.safe_name(name)
    ext = files.extension(original)
    allowed = IMAGE_EXTENSIONS if purpose == 'IMAGE' else files.ALLOWED['ATTACHMENT']
    if ext not in allowed:
        raise HTTPException(422, '허용되지 않는 파일 형식입니다. (' + ', '.join(sorted(allowed)) + ')')
    data = validate_content(original, data)   # 이미지는 다시 그려진 바이트가 돌아온다.
    if len(data) > files.settings.file_max_bytes:
        raise files.too_large()
    file_id = uuid4()
    path = files.location(str(file_id))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    try:
        # 같은 회원의 동시 업로드가 상한을 함께 넘지 못하게 회원 단위로 직렬화한다(IP throttle 은 프록시 뒤에서 부적합).
        conn.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', ('plus_upload:' + str(member['id']),))
        orphans = conn.execute("SELECT count(*) AS n FROM dc.plus_file WHERE uploaded_by=%s AND owner_id IS NULL AND state='READY'",
                               (member['id'],)).fetchone()['n']
        if orphans >= ORPHAN_LIMIT:
            raise HTTPException(429, f'게시글에 연결되지 않은 파일이 너무 많습니다. (최대 {ORPHAN_LIMIT}개)')
        return conn.execute('''INSERT INTO dc.plus_file(id,owner_kind,purpose,original_name,content_type,byte_size,checksum,uploaded_by)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''',
          (file_id, kind, purpose, original, files.CONTENT_TYPES.get(ext, 'application/octet-stream'),
           len(data), hashlib.sha256(data).hexdigest(), member['id'])).fetchone()
    except BaseException:
        path.unlink(missing_ok=True)
        raise


@router.post('/files', status_code=201, dependencies=[Depends(same_site)])
async def upload(request: Request, kind: str = Query(pattern='^(POST|PROGRAM|BANNER|POPUP)$'),
                 purpose: str = Query(pattern='^(ATTACHMENT|IMAGE)$'),
                 name: str = Query(min_length=1, max_length=300),
                 member=Depends(plus_member, scope='function'), conn=Depends(connection, scope='function')):
    """바이트를 그대로 받는다(jobs.py·growth.py 업로드와 같은 방식: 본문=원시 바이트, 파일명=name 쿼리).
    소유자는 글·프로그램·배너·팝업 저장 때 확정한다."""
    if not member['is_operator'] and kind != 'POST':
        raise HTTPException(403, '운영자만 올릴 수 있는 파일입니다.')
    if kind in ('BANNER', 'POPUP') and purpose != 'IMAGE':
        raise HTTPException(422, '배너·팝업에는 이미지만 올릴 수 있습니다.')
    data = await files.read_body(request)
    # 이미지 재인코딩·문서 검증은 CPU 작업이다 — 이벤트 루프를 막지 않게 스레드풀에서 돌린다.
    return file_dto(await run_in_threadpool(_store, conn, member, kind, purpose, name, data))


def _public_owner(conn, row) -> bool:
    """소유자가 비회원에게도 공개 상태인가."""
    kind, owner = row['owner_kind'], row['owner_id']
    if owner is None:
        return False
    if kind == 'POST':
        post = conn.execute('SELECT board_code,state,review_state FROM dc.plus_post WHERE id=%s', (owner,)).fetchone()
        return bool(post and post['state'] == 'ACTIVE' and (post['board_code'] != 'REVIEW' or post['review_state'] == 'APPROVED'))
    if kind == 'PROGRAM':
        return bool(conn.execute("SELECT 1 FROM dc.plus_program WHERE id=%s AND state='ACTIVE' AND operating", (owner,)).fetchone())
    if kind == 'BANNER':
        return bool(conn.execute('SELECT 1 FROM dc.plus_banner WHERE id=%s', (owner,)).fetchone())
    return bool(conn.execute(f'SELECT 1 FROM dc.plus_popup WHERE id=%s AND enabled AND {TODAY} BETWEEN show_start AND show_end',
                             (owner,)).fetchone())


def _own_post(conn, row, member) -> bool:
    post = conn.execute("SELECT writer_id FROM dc.plus_post WHERE id=%s AND state='ACTIVE'", (row['owner_id'],)).fetchone()
    return bool(post and post['writer_id'] == member['id'])


@router.get('/files/{file_id}')
def download(file_id: str, member=Depends(plus_member_optional, scope='function'),
             conn=Depends(connection, scope='function')):
    try:
        key = str(UUID(file_id))
    except ValueError:
        raise HTTPException(404, NOT_FOUND) from None
    row = conn.execute("SELECT * FROM dc.plus_file WHERE id=%s AND state='READY'", (key,)).fetchone()
    if not row:
        raise HTTPException(404, NOT_FOUND)
    public = _public_owner(conn, row)
    if not public:
        # 비공개: 운영자, 아직 귀속되지 않은 파일의 업로더, 글 작성자(미승인 후기의 첨부)만.
        allowed = bool(member) and (member['is_operator'] or row['uploaded_by'] == member['id']
                                    or (row['owner_kind'] == 'POST' and row['owner_id'] is not None and _own_post(conn, row, member)))
        if not allowed:
            raise HTTPException(404, NOT_FOUND)
    path = files.location(key)
    if not path.is_file():
        raise HTTPException(404, '파일 본문이 없습니다.')
    headers = {'X-Content-Type-Options': 'nosniff'}
    if public and row['purpose'] == 'IMAGE':
        # 업로드 때 Pillow 로 다시 그려진 이미지 — 인라인으로 보여 주고 공개 캐시를 허용한다.
        headers['Content-Disposition'] = 'inline'
        headers['Cache-Control'] = 'public, max-age=3600'
    else:
        headers['Cache-Control'] = 'private, no-store'
        headers['Content-Disposition'] = "attachment; filename*=UTF-8''" + quote(files.safe_name(row['original_name']))
    return Response(path.read_bytes(), media_type=row['content_type'], headers=headers)


# ── 귀속 ────────────────────────────────────────────────────────────────

def reserve(conn, member, ids, kind: str, purpose: str, owner_id=None):
    """명시한 파일을 잠그고 귀속 가능한지 확인한다. 남의 파일·다른 용도 403, 이미 다른 곳에 붙은 파일 409, 없는 파일 404."""
    keys = list(dict.fromkeys(str(i) for i in ids))
    if not keys:
        return []
    rows = conn.execute("SELECT * FROM dc.plus_file WHERE id=ANY(%s::uuid[]) AND state='READY' ORDER BY id FOR UPDATE",
                        (keys,)).fetchall()
    if len(rows) != len(keys):
        raise HTTPException(404, NOT_FOUND)
    for row in rows:
        if row['owner_kind'] != kind or row['purpose'] != purpose:
            raise HTTPException(403, '이 파일을 사용할 권한이 없습니다.')
        if row['owner_id'] is not None:
            # 이미 이 소유자의 파일이면(다른 운영자가 올린 기존 첨부·썸네일) 그대로 유지, 다른 곳의 파일이면 재귀속 거부.
            if row['owner_id'] != owner_id:
                raise HTTPException(409, '이미 다른 곳에 사용된 파일입니다.')
        elif row['uploaded_by'] != member['id']:
            raise HTTPException(403, '이 파일을 사용할 권한이 없습니다.')
    return keys


def bind(conn, member, kind: str, owner_id: int, keep_ids, html: str = ''):
    """저장 트랜잭션에서 소유자를 확정한다. keep_ids(이미 reserve 로 검증됨)와 본문이 참조하는 내 이미지는 귀속하고,
    이 소유자에 붙어 있던 나머지 파일은 논리삭제한다(바이트 정리는 별도 작업)."""
    keep = {str(i) for i in keep_ids}
    refs = sorted({m for m in IMAGE_REFERENCE.findall(html or '')})
    if refs:
        # 본문 참조는 관대하게 — 내가 올린 미귀속 이미지거나 이미 이 소유자의 이미지일 때만 붙이고, 나머지는 건드리지 않는다.
        keep |= {str(r['id']) for r in conn.execute('''SELECT id FROM dc.plus_file WHERE id=ANY(%s::uuid[]) AND state='READY'
          AND purpose='IMAGE' AND owner_kind=%s AND (owner_id=%s OR (owner_id IS NULL AND uploaded_by=%s)) ORDER BY id FOR UPDATE''',
          (refs, kind, owner_id, member['id'])).fetchall()}
    ids = sorted(keep)
    if ids:
        conn.execute('UPDATE dc.plus_file SET owner_id=%s WHERE id=ANY(%s::uuid[]) AND owner_id IS NULL', (owner_id, ids))
    conn.execute('''UPDATE dc.plus_file SET state='DELETED',deleted_at=now()
      WHERE owner_kind=%s AND owner_id=%s AND state='READY' AND NOT (id=ANY(%s::uuid[]))''', (kind, owner_id, ids))


def discard_owned(conn, kind: str, owner_id: int):
    conn.execute("UPDATE dc.plus_file SET state='DELETED',deleted_at=now() WHERE owner_kind=%s AND owner_id=%s AND state='READY'",
                 (kind, owner_id))

"""Student portal popups. Plus uses its own operator and storage.

2026-12-21: 학생 메인 「학교 소식」(게시판·홍보게시판·배너)을 화면·API 에서 뺐다. 팝업만 남는다.
dc.portal_post·dc.main_banner 테이블과 그 이력은 데이터 보존을 위해 남겨 두었다(삭제는 별도 결정).
"""
import re
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi.responses import FileResponse
from . import files
from fastapi import Request, APIRouter, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .administration import administrator
from .db import connection
from .jobs import idempotent, remember

router = APIRouter()
Kind = Literal['popup']
TABLE = 'dc.main_popup'
TODAY = "(now() AT TIME ZONE 'Asia/Seoul')::date"
LIVE = f"active AND (starts_at IS NULL OR starts_at <= {TODAY}) AND (ends_at IS NULL OR ends_at >= {TODAY})"


class Content(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=150)
    image: str = Field(default='', max_length=500)
    href: str = Field(default='', max_length=500)
    active: bool
    sortOrder: int = Field(ge=-2147483648, le=2147483647)
    startsAt: date | None = None
    endsAt: date | None = None
    posX: int = Field(default=5000, ge=0, le=10000, strict=True)
    posY: int = Field(default=5000, ge=0, le=10000, strict=True)
    widthPx: int = Field(default=340, ge=180, le=1200, strict=True)
    expectedVersion: int = Field(ge=0)

    @model_validator(mode='after')
    def dates(self):
        if self.startsAt and self.endsAt and self.startsAt > self.endsAt:
            raise ValueError('게시 종료일을 확인해 주세요.')
        return self

    def fields(self):
        common = dict(active=self.active, sort_order=self.sortOrder, starts_at=self.startsAt, ends_at=self.endsAt)
        for name, column in [('posX', 'pos_x'), ('posY', 'pos_y'), ('widthPx', 'width_px')]:
            if name in self.model_fields_set:
                common[column] = getattr(self, name)
        for path in (self.image, self.href):
            if (not re.fullmatch(r'/[\w./-]+', path) or '//' in path
                    or any(x in ('.', '..') for x in path.split('/'))):
                raise HTTPException(422, '내부 경로만 입력해 주세요.')
        if not self.image.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.gif')):
            raise HTTPException(422, '이미지 경로를 확인해 주세요.')
        if self.image.startswith('/api/') and not IMAGE.fullmatch(self.image):
            raise HTTPException(422, '팝업 이미지 경로를 확인해 주세요.')
        return dict(**common, alt=self.title, image_path=self.image, href=self.href)


def listing(conn, page):
    total = conn.execute(f'SELECT count(*) AS n FROM {TABLE}').fetchone()['n']
    rows = conn.execute(f'SELECT * FROM {TABLE} ORDER BY sort_order,id LIMIT 20 OFFSET %s', ((page-1)*20,)).fetchall()
    items = [dict(id=r['id'], title=r['alt'], image=r['image_path'], href=r['href'], active=r['active'],
                  sortOrder=r['sort_order'], startsAt=r['starts_at'], endsAt=r['ends_at'], expectedVersion=r['version'],
                  posX=r['pos_x'], posY=r['pos_y'], widthPx=r['width_px']) for r in rows]
    return dict(items=items, totalCount=total)


@router.get('/system/content/{kind}')
def managed(kind: Kind, page: int = Query(1, ge=1, le=1000000),
            user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return listing(conn, page)


def event(conn, user, before, after):
    if not before or before['image_path'] != after['image_path']:
        match = IMAGE.fullmatch(after['image_path'])
        if match:
            files.claim(conn, user, match[1], 'MAIN_POPUP', after['id'], 'POPUP_IMAGE')
    conn.execute('''INSERT INTO dc.portal_content_event
        (actor_uid,popup_id,action,before_value,after_value) VALUES (%s,%s,%s,%s,%s)''',
        (user['intg_uid'], after['id'], 'UPDATE' if before else 'CREATE',
         Jsonb(jsonable_encoder(before)) if before else None, Jsonb(jsonable_encoder(after))))


@router.post('/system/content/{kind}')
def create(kind: Kind, body: Content, idempotency_key: str = Header(min_length=8, max_length=200),
           user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    if body.expectedVersion:
        raise HTTPException(409, '새 게시물만 등록할 수 있습니다.')
    route = '/system/content/' + kind
    digest, saved = idempotent(conn, user, route, idempotency_key, body.model_dump_json())
    if saved:
        return saved
    fields = body.fields()
    fields['id'] = str(uuid4())
    columns = ','.join(fields)
    slots = ','.join(['%s'] * len(fields))
    row = conn.execute(f'INSERT INTO {TABLE} ({columns}) VALUES ({slots}) RETURNING *',
                       tuple(fields.values())).fetchone()
    event(conn, user, None, row)
    return remember(conn, user, route, idempotency_key, digest, {'id': str(row['id'])})


@router.put('/system/content/{kind}/{identity}')
def update(kind: Kind, identity: str, body: Content, user=Depends(administrator, scope='function'),
           conn=Depends(connection, scope='function')):
    fields = body.fields()
    before = conn.execute(f'SELECT * FROM {TABLE} WHERE id=%s FOR UPDATE', (identity,)).fetchone()
    if not before:
        raise HTTPException(404, '게시물을 찾을 수 없습니다.')
    assignments = ','.join(f'{key}=%s' for key in fields)
    row = conn.execute(f'''UPDATE {TABLE} SET {assignments},version=version+1,updated_at=now()
                           WHERE id=%s AND version=%s RETURNING *''',
                       (*fields.values(), identity, body.expectedVersion)).fetchone()
    if not row:
        raise HTTPException(409, '다른 관리자가 수정했습니다. 목록을 새로 조회해 주세요.')
    event(conn, user, before, row)
    return {'id': row['id'], 'version': row['version']}


PREFIX = '/api/v1/popup-images/'
IMAGE = re.compile(re.escape(PREFIX) + r'([a-f0-9]{32})\.(png|jpg|gif|webp)')


@router.post('/system/popup-images')
async def upload_popup(request: Request, user=Depends(administrator, scope='function'),
                       conn=Depends(connection, scope='function')):
    ext = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/gif': 'gif',
           'image/webp': 'webp'}.get(request.headers.get('content-type'))
    if not ext:
        raise HTTPException(422, 'PNG, JPG, GIF, WebP 이미지만 사용할 수 있습니다.')
    row = files.store(conn, user, 'POPUP_IMAGE', 'popup.' + ext, await files.read_body(request))
    return {'image': PREFIX + row['id'] + '.' + ext}


def popup_file(conn, name, admin=None):
    match = IMAGE.fullmatch(PREFIX + name)
    if not match:
        raise HTTPException(404)
    row = files.get_file(conn, match[1])
    if (row['slot'] != 'POPUP_IMAGE' or row['owner_kind'] != 'MAIN_POPUP'
            or files.extension(row['original_name']) != match[2]):
        raise HTTPException(404)
    if admin is None:
        if not conn.execute(f'SELECT 1 FROM dc.main_popup WHERE id=%s AND image_path=%s AND {LIVE}',
                            (row['owner_id'], PREFIX + name)).fetchone():
            raise HTTPException(404)
    elif row['owner_id'] is None and row['uploaded_by'] != admin['intg_uid']:
        raise HTTPException(404)
    path = files.popup_location(row['id'])
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type=row['content_type'],
                        headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})


@router.get('/system/popup-images/{name}')
def preview_popup(name: str, user=Depends(administrator, scope='function'),
                  conn=Depends(connection, scope='function')):
    return popup_file(conn, name, user)


@router.get('/popup-images/{name}')
def live_popup(name: str, conn=Depends(connection, scope='function')):
    return popup_file(conn, name)

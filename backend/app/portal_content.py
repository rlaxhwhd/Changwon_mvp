"""Student portal editorial content. Plus uses its own operator and storage."""
import re
from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .administration import administrator
from .auth import principal
from .db import connection
from .jobs import idempotent, remember

router = APIRouter()
Kind = Literal['board', 'promotion', 'banner', 'popup']
MEDIA = {'banner': 'dc.main_banner', 'popup': 'dc.main_popup'}
TODAY = "(now() AT TIME ZONE 'Asia/Seoul')::date"
LIVE = f"active AND (starts_at IS NULL OR starts_at <= {TODAY}) AND (ends_at IS NULL OR ends_at >= {TODAY})"


class Content(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=150)
    body: str = Field(default='', max_length=5000)
    image: str = Field(default='', max_length=500)
    href: str = Field(default='', max_length=500)
    active: bool
    sortOrder: int = Field(ge=-2147483648, le=2147483647)
    startsAt: date | None = None
    endsAt: date | None = None
    expectedVersion: int = Field(ge=0)

    @model_validator(mode='after')
    def dates(self):
        if self.startsAt and self.endsAt and self.startsAt > self.endsAt:
            raise ValueError('게시 종료일을 확인해 주세요.')
        return self

    def fields(self, kind):
        common = dict(active=self.active, sort_order=self.sortOrder, starts_at=self.startsAt, ends_at=self.endsAt)
        if kind in MEDIA:
            for path in (self.image, self.href):
                if (not re.fullmatch(r'/[\w./-]+', path) or '//' in path
                        or any(x in ('.', '..') for x in path.split('/'))):
                    raise HTTPException(422, '내부 경로만 입력해 주세요.')
            if not self.image.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.gif')):
                raise HTTPException(422, '이미지 경로를 확인해 주세요.')
            return dict(**common, alt=self.title, image_path=self.image, href=self.href)
        if not self.body:
            raise HTTPException(422, '본문을 입력해 주세요.')
        return dict(**common, title=self.title, body=self.body)


def listing(conn, kind, page, public=False):
    table = MEDIA.get(kind, 'dc.portal_post')
    where, params = ('TRUE', ()) if kind in MEDIA else ('kind=%s', (kind,))
    if public:
        where += ' AND ' + LIVE
    total = conn.execute(f'SELECT count(*) AS n FROM {table} WHERE {where}', params).fetchone()['n']
    rows = conn.execute(f'SELECT * FROM {table} WHERE {where} ORDER BY sort_order,id LIMIT 20 OFFSET %s',
                        (*params, (page-1)*20)).fetchall()
    if public:
        items = [dict(id=r['id'], title=r['title'], body=r['body']) for r in rows]
    else:
        items = [dict(id=r['id'], title=r.get('alt', r.get('title')), body=r.get('body', ''),
                      image=r.get('image_path', ''), href=r.get('href', ''), active=r['active'],
                      sortOrder=r['sort_order'], startsAt=r['starts_at'], endsAt=r['ends_at'],
                      expectedVersion=r['version']) for r in rows]
    return dict(items=items, totalCount=total)


@router.get('/portal-posts/{kind}')
def public_posts(kind: Literal['board', 'promotion'], page: int = Query(1, ge=1, le=1000000),
                 user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 전용입니다.')
    return listing(conn, kind, page, True)


@router.get('/system/content/{kind}')
def managed(kind: Kind, page: int = Query(1, ge=1, le=1000000),
            user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return listing(conn, kind, page)


def event(conn, user, kind, before, after):
    column = kind + '_id' if kind in MEDIA else 'post_id'
    conn.execute(f'''INSERT INTO dc.portal_content_event
        (actor_uid,{column},action,before_value,after_value) VALUES (%s,%s,%s,%s,%s)''',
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
    fields = body.fields(kind)
    fields['id'] = str(uuid4())
    if kind not in MEDIA:
        fields['kind'] = kind
    table = MEDIA.get(kind, 'dc.portal_post')
    columns = ','.join(fields)
    slots = ','.join(['%s'] * len(fields))
    row = conn.execute(f'INSERT INTO {table} ({columns}) VALUES ({slots}) RETURNING *',
                       tuple(fields.values())).fetchone()
    event(conn, user, kind, None, row)
    return remember(conn, user, route, idempotency_key, digest, {'id': str(row['id'])})


@router.put('/system/content/{kind}/{identity}')
def update(kind: Kind, identity: str, body: Content, user=Depends(administrator, scope='function'),
           conn=Depends(connection, scope='function')):
    fields = body.fields(kind)
    table = MEDIA.get(kind, 'dc.portal_post')
    where, params = 'id=%s', (identity,)
    if kind not in MEDIA:
        try:
            params = (UUID(identity), kind)
        except ValueError:
            raise HTTPException(404, '게시물을 찾을 수 없습니다.')
        where += ' AND kind=%s'
    before = conn.execute(f'SELECT * FROM {table} WHERE {where} FOR UPDATE', params).fetchone()
    if not before:
        raise HTTPException(404, '게시물을 찾을 수 없습니다.')
    assignments = ','.join(f'{key}=%s' for key in fields)
    row = conn.execute(f'''UPDATE {table} SET {assignments},version=version+1,updated_at=now()
                           WHERE {where} AND version=%s RETURNING *''',
                       (*fields.values(), *params, body.expectedVersion)).fetchone()
    if not row:
        raise HTTPException(409, '다른 관리자가 수정했습니다. 목록을 새로 조회해 주세요.')
    event(conn, user, kind, before, row)
    return {'id': row['id'], 'version': row['version']}

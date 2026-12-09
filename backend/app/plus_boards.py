"""대학일자리플러스센터(/plus) 게시판 — 공지사항·홍보게시판·채용정보·프로그램 참여후기(0038).
네 게시판은 dc.plus_post 한 테이블이다. 상세 GET 은 읽기 전용이고 조회수는 POST …/hit 로만 올린다."""
import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator

from .company_members import same_site
from .db import connection
from .plus_auth import plus_member, plus_member_optional
from .plus_common import (MASK_REVIEW_WRITER, OPERATOR_WRITER, PAGE_SIZE, clamp_page, clean_body, iso,
                          like_pattern, mask_name, record_event)
from .plus_files import bind, discard_owned, file_dto, reserve

router = APIRouter(prefix='/plus')
BOARDS = ('NOTICE', 'PROMO', 'JOBS', 'REVIEW')
EXTERNAL_URL = re.compile(r'https?://\S+')
MAX_ATTACHMENTS = 10
NOT_FOUND = '게시글을 찾을 수 없습니다.'
SEARCH_COLUMN = {'T': 'title', 'R': 'writer_name', 'C': 'body_html'}


def board(code: str) -> str:
    if code not in BOARDS:
        raise HTTPException(404, '게시판을 찾을 수 없습니다.')
    return code


def public_where(code: str) -> str:
    return "board_code=%s AND state='ACTIVE'" + (" AND review_state='APPROVED'" if code == 'REVIEW' else '')


def search_clause(code: str, member, kind: str, word: str):
    """(SQL 조각, 값). 후기 작성자 검색은 마스킹된 이름을 우회하지 못하게 운영자에게만 허용한다."""
    word = word.strip()
    if not word:
        return '', []
    column = SEARCH_COLUMN.get(kind or 'T')
    if column == 'writer_name' and code == 'REVIEW' and MASK_REVIEW_WRITER and not (member and member['is_operator']):
        return ' AND false', []
    return f" AND {column} ILIKE %s ESCAPE '\\'", [like_pattern(word)]


def writer_label(row, member) -> str:
    if row['board_code'] == 'REVIEW' and MASK_REVIEW_WRITER and not (
            member and (member['is_operator'] or row['writer_id'] == member['id'])):
        return mask_name(row['writer_name'])
    return row['writer_name']


def page_dto(conn, rows, page: int, count_sql: str, count_values, row_dto):
    """count(*) OVER() 한 쿼리로 total 을 얻고, 마지막 쪽 너머(0행)일 때만 count 를 따로 센다."""
    if rows:
        total = rows[0]['total']
    elif page > 1:
        total = conn.execute(count_sql, count_values).fetchone()['n']
    else:
        total = 0
    offset = (page - 1) * PAGE_SIZE
    return {'total': total, 'page': page, 'size': PAGE_SIZE,
            'rows': [row_dto(row, total - offset - index) for index, row in enumerate(rows)]}


@router.get('/boards/{code}')
def list_posts(code: str, type: str = Query('T', pattern='^[TRC]?$'), word: str = Query('', max_length=50),
               page: int = Query(1), member=Depends(plus_member_optional, scope='function'),
               conn=Depends(connection, scope='function')):
    code = board(code)
    page = clamp_page(page)
    extra, values = search_clause(code, member, type, word)
    where = public_where(code) + extra
    args = [code, *values]
    rows = conn.execute(f'''SELECT id,board_code,title,writer_id,writer_name,created_at,hits,count(*) OVER() AS total
      FROM dc.plus_post WHERE {where} ORDER BY id DESC LIMIT {PAGE_SIZE} OFFSET %s''',
      [*args, (page - 1) * PAGE_SIZE]).fetchall()
    return page_dto(conn, rows, page, f'SELECT count(*) AS n FROM dc.plus_post WHERE {where}', args,
                    lambda row, no: {'id': row['id'], 'no': no, 'title': row['title'], 'writer': writer_label(row, member),
                                     'createdAt': iso(row['created_at']), 'hits': row['hits']})


# 리터럴 경로는 {code}/{post_id} 보다 먼저 등록해야 'mine' 이 post_id 로 해석되지 않는다.
@router.get('/boards/REVIEW/mine')
def my_reviews(page: int = Query(1), member=Depends(plus_member, scope='function'),
               conn=Depends(connection, scope='function')):
    page = clamp_page(page)
    where = "writer_id=%s AND board_code='REVIEW' AND state='ACTIVE'"
    rows = conn.execute(f'''SELECT id,board_code,title,writer_id,writer_name,created_at,hits,review_state,count(*) OVER() AS total
      FROM dc.plus_post WHERE {where} ORDER BY id DESC LIMIT {PAGE_SIZE} OFFSET %s''',
      (member['id'], (page - 1) * PAGE_SIZE)).fetchall()
    return page_dto(conn, rows, page, f'SELECT count(*) AS n FROM dc.plus_post WHERE {where}', (member['id'],),
                    lambda row, no: {'id': row['id'], 'no': no, 'title': row['title'], 'writer': row['writer_name'],
                                     'createdAt': iso(row['created_at']), 'hits': row['hits'],
                                     'reviewState': row['review_state']})


def visible(row, member) -> bool:
    if row['state'] != 'ACTIVE':
        return False
    if row['board_code'] != 'REVIEW' or row['review_state'] == 'APPROVED':
        return True
    return bool(member) and (member['is_operator'] or row['writer_id'] == member['id'])


def detail_dto(conn, row, member):
    code = row['board_code']
    neighbours = conn.execute(f'''SELECT
      (SELECT jsonb_build_object('id',id,'title',title) FROM dc.plus_post WHERE {public_where(code)} AND id<%s ORDER BY id DESC LIMIT 1) AS prev,
      (SELECT jsonb_build_object('id',id,'title',title) FROM dc.plus_post WHERE {public_where(code)} AND id>%s ORDER BY id LIMIT 1) AS next''',
      (code, row['id'], code, row['id'])).fetchone()
    attachments = conn.execute('''SELECT * FROM dc.plus_file WHERE owner_kind='POST' AND owner_id=%s AND purpose='ATTACHMENT'
      AND state='READY' ORDER BY created_at,id''', (row['id'],)).fetchall()
    is_operator = bool(member and member['is_operator'])
    own = bool(member and code == 'REVIEW' and row['writer_id'] == member['id'])
    return {'id': row['id'], 'board': code, 'title': row['title'], 'bodyHtml': row['body_html'],
            'writer': writer_label(row, member), 'createdAt': iso(row['created_at']), 'hits': row['hits'],
            'programName': row['program_name'], 'reviewState': row['review_state'], 'externalUrl': row['external_url'],
            'version': row['version'], 'canEdit': is_operator or own,
            'attachments': [file_dto(a) for a in attachments], 'prev': neighbours['prev'], 'next': neighbours['next']}


def load_post(conn, code: str, post_id: int, member):
    row = conn.execute('SELECT * FROM dc.plus_post WHERE id=%s AND board_code=%s', (post_id, code)).fetchone()
    if not row or not visible(row, member):
        raise HTTPException(404, NOT_FOUND)
    return row


@router.get('/boards/{code}/{post_id}')
def post_detail(code: str, post_id: int, response: Response, member=Depends(plus_member_optional, scope='function'),
                conn=Depends(connection, scope='function')):
    response.headers['Cache-Control'] = 'no-store'
    return detail_dto(conn, load_post(conn, board(code), post_id, member), member)


@router.post('/boards/{code}/{post_id}/hit', dependencies=[Depends(same_site)])
def hit(code: str, post_id: int, response: Response, member=Depends(plus_member_optional, scope='function'),
        conn=Depends(connection, scope='function')):
    response.headers['Cache-Control'] = 'no-store'
    row = load_post(conn, board(code), post_id, member)
    if member and (member['is_operator'] or row['writer_id'] == member['id']):
        return {'hits': row['hits']}   # 운영자·작성자 본인은 올리지 않는다.
    # version·updated_at 은 건드리지 않는다 — 편집기의 낙관적 잠금과 충돌하지 않게.
    updated = conn.execute('''UPDATE dc.plus_post SET hits=hits+1 WHERE id=%s AND state='ACTIVE'
      AND (board_code<>'REVIEW' OR review_state='APPROVED') RETURNING hits''', (post_id,)).fetchone()
    if not updated:
        raise HTTPException(404, NOT_FOUND)
    return {'hits': updated['hits']}


class PostBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    bodyHtml: str = Field(default='', max_length=3_000_000)
    programName: str | None = Field(default=None, max_length=200)
    externalUrl: str | None = Field(default=None, max_length=500)
    attachmentIds: list[UUID] = Field(default_factory=list, max_length=MAX_ATTACHMENTS)
    version: int | None = Field(default=None, ge=1)

    @field_validator('title')
    @classmethod
    def title_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('제목을 입력해 주세요.')
        return value

    @field_validator('programName', 'externalUrl')
    @classmethod
    def blank_is_none(cls, value):
        value = (value or '').strip()
        return value or None

    @field_validator('externalUrl')
    @classmethod
    def external_url(cls, value):
        if value and not EXTERNAL_URL.fullmatch(value):
            raise ValueError('http:// 또는 https:// 로 시작하는 주소를 입력해 주세요.')
        return value


def fields_for(code: str, body: PostBody):
    if body.programName and code != 'REVIEW':
        raise HTTPException(422, '프로그램명은 참여후기에만 입력할 수 있습니다.')
    if body.externalUrl and code != 'JOBS':
        raise HTTPException(422, '외부 링크는 채용정보에만 입력할 수 있습니다.')
    return body.programName, body.externalUrl


@router.post('/boards/{code}', status_code=201, dependencies=[Depends(same_site)])
def create_post(code: str, body: PostBody, member=Depends(plus_member, scope='function'),
                conn=Depends(connection, scope='function')):
    code = board(code)
    if code != 'REVIEW' and not member['is_operator']:
        raise HTTPException(403, '운영자 권한이 필요합니다.')
    program_name, external_url = fields_for(code, body)
    html = clean_body(body.bodyHtml, internal_images_only=not member['is_operator'])
    attachments = reserve(conn, member, body.attachmentIds, 'POST', 'ATTACHMENT')
    row = conn.execute('''INSERT INTO dc.plus_post(board_code,title,body_html,writer_id,writer_name,program_name,external_url,review_state)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''',
      (code, body.title, html, member['id'], member['name'] if code == 'REVIEW' else OPERATOR_WRITER,
       program_name, external_url, 'REQUESTED' if code == 'REVIEW' else None)).fetchone()
    bind(conn, member, 'POST', row['id'], attachments, html)
    if member['is_operator']:
        record_event(conn, member, 'POST', row['id'], 'CREATE', {'board': code})
    return detail_dto(conn, row, member)


@router.put('/boards/{code}/{post_id}', dependencies=[Depends(same_site)])
def update_post(code: str, post_id: int, body: PostBody, member=Depends(plus_member, scope='function'),
                conn=Depends(connection, scope='function')):
    code = board(code)
    if code != 'REVIEW' and not member['is_operator']:
        raise HTTPException(403, '운영자 권한이 필요합니다.')
    if body.version is None:
        raise HTTPException(422, '수정하려면 version 이 필요합니다.')
    program_name, external_url = fields_for(code, body)
    row = conn.execute("SELECT * FROM dc.plus_post WHERE id=%s AND board_code=%s AND state='ACTIVE' FOR UPDATE",
                       (post_id, code)).fetchone()
    if not row:
        raise HTTPException(404, NOT_FOUND)
    operator = bool(member['is_operator'])
    own = row['writer_id'] == member['id']
    if not operator and not own:
        raise HTTPException(403, '본인이 쓴 후기만 수정할 수 있습니다.')
    if not operator and row['review_state'] == 'APPROVED':
        raise HTTPException(409, '승인된 후기는 수정할 수 없습니다.')
    if row['version'] != body.version:
        raise HTTPException(409, '다른 곳에서 먼저 수정되었습니다. 새로 고침 후 다시 시도해 주세요.')
    html = clean_body(body.bodyHtml, internal_images_only=not operator)
    attachments = reserve(conn, member, body.attachmentIds, 'POST', 'ATTACHMENT', post_id)
    # 작성자가 반려된 후기를 고쳐 다시 올리면 신청 상태로 되돌린다. 운영자의 수정은 상태를 바꾸지 않는다.
    reset = code == 'REVIEW' and not operator
    row = conn.execute('''UPDATE dc.plus_post SET title=%s,body_html=%s,program_name=%s,external_url=%s,
      review_state=CASE WHEN %s THEN 'REQUESTED' ELSE review_state END,version=version+1,updated_at=now()
      WHERE id=%s AND version=%s RETURNING *''',
      (body.title, html, program_name, external_url, reset, post_id, body.version)).fetchone()
    bind(conn, member, 'POST', post_id, attachments, html)
    if operator:
        record_event(conn, member, 'POST', post_id, 'UPDATE', {'board': code})
    return detail_dto(conn, row, member)


@router.delete('/boards/{code}/{post_id}', status_code=204, dependencies=[Depends(same_site)])
def delete_post(code: str, post_id: int, member=Depends(plus_member, scope='function'),
                conn=Depends(connection, scope='function')):
    code = board(code)
    if code != 'REVIEW' and not member['is_operator']:
        raise HTTPException(403, '운영자 권한이 필요합니다.')
    row = conn.execute("SELECT id,writer_id FROM dc.plus_post WHERE id=%s AND board_code=%s AND state='ACTIVE' FOR UPDATE",
                       (post_id, code)).fetchone()
    if not row:
        raise HTTPException(404, NOT_FOUND)
    if not member['is_operator'] and row['writer_id'] != member['id']:
        raise HTTPException(403, '본인이 쓴 후기만 삭제할 수 있습니다.')
    conn.execute("UPDATE dc.plus_post SET state='DELETED',deleted_at=now(),updated_at=now(),version=version+1 WHERE id=%s", (post_id,))
    discard_owned(conn, 'POST', post_id)
    if member['is_operator']:
        record_event(conn, member, 'POST', post_id, 'DELETE', {'board': code})

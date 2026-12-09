"""대학일자리플러스센터(/plus) 운영자 API — 후기 관리·프로그램·배너·팝업·회원(0038).
판정은 요청마다 dc.plus_member.is_operator 를 DB 에서 다시 읽으므로 해제는 즉시 반영된다.
특권 행위(운영자 지정·후기 승인·수료·삭제)는 dc.plus_admin_event 에 append-only 로 남긴다.
락 순서: 프로그램 저장은 program → rounds(ORDER BY id), 일괄 후기는 id 정렬 잠금, 배너·운영자는 advisory lock."""
from datetime import date
import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator, model_validator

from .company_members import same_site
from .db import connection
from .plus_auth import require_operator
from .plus_boards import page_dto
from .plus_common import PAGE_SIZE, TODAY, clamp_page, clean_body, file_url, iso, like_pattern, record_event, record_events
from .plus_files import bind, discard_owned, reserve
from .plus_programs import CATEGORIES, METHODS, round_rows

router = APIRouter(prefix='/plus')
LINK = re.compile(r'https?://\S+|/[^/\s]\S*')
MAX_BANNERS = 5


def operator():
    return Depends(require_operator, scope='function')


def db():
    return Depends(connection, scope='function')


def stripped(value: str, message: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(message)
    return value


def link_value(value: str | None, message='링크는 http(s):// 주소 또는 / 로 시작하는 사이트 내부 경로여야 합니다.'):
    value = (value or '').strip() or None
    if value and (len(value) > 500 or not LINK.fullmatch(value)):
        raise ValueError(message)
    return value


# ── 후기 관리 ────────────────────────────────────────────────────────────

@router.get('/admin/reviews')
def admin_reviews(state: str = Query('', pattern='^(REQUESTED|APPROVED|REJECTED)?$'),
                  type: str = Query('T', pattern='^[TRC]?$'), word: str = Query('', max_length=50),
                  page: int = Query(1), member=operator(), conn=db()):
    page = clamp_page(page)
    where, values = "board_code='REVIEW' AND state='ACTIVE'", []
    if state:
        where += ' AND review_state=%s'
        values.append(state)
    if word.strip():
        column = {'T': 'title', 'R': 'writer_name', 'C': 'body_html'}[type or 'T']
        where += f" AND {column} ILIKE %s ESCAPE '\\'"
        values.append(like_pattern(word))
    rows = conn.execute(f'''SELECT id,title,review_state,writer_name,created_at,hits,count(*) OVER() AS total
      FROM dc.plus_post WHERE {where} ORDER BY id DESC LIMIT {PAGE_SIZE} OFFSET %s''', [*values, (page - 1) * PAGE_SIZE]).fetchall()
    return page_dto(conn, rows, page, f'SELECT count(*) AS n FROM dc.plus_post WHERE {where}', values,
                    lambda row, no: {'id': row['id'], 'no': no, 'title': row['title'], 'reviewState': row['review_state'],
                                     'writer': row['writer_name'], 'createdAt': iso(row['created_at']), 'hits': row['hits']})


class ReviewIds(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)


class ReviewState(ReviewIds):
    state: Literal['APPROVED', 'REJECTED']


def lock_reviews(conn, ids):
    return conn.execute("""SELECT id,review_state FROM dc.plus_post WHERE id=ANY(%s) AND board_code='REVIEW' AND state='ACTIVE'
      ORDER BY id FOR UPDATE""", (sorted(set(ids)),)).fetchall()


@router.post('/admin/reviews/state', dependencies=[Depends(same_site)])
def set_review_state(body: ReviewState, member=operator(), conn=db()):
    rows = lock_reviews(conn, body.ids)
    changed = [row['id'] for row in rows if row['review_state'] != body.state]
    if changed:
        conn.execute('UPDATE dc.plus_post SET review_state=%s,version=version+1,updated_at=now() WHERE id=ANY(%s)',
                     (body.state, changed))
        record_events(conn, member, 'POST', changed, 'REVIEW_' + ('APPROVE' if body.state == 'APPROVED' else 'REJECT'),
                      {'state': body.state})
    return {'updated': len(changed)}


@router.post('/admin/reviews/delete', dependencies=[Depends(same_site)])
def delete_reviews(body: ReviewIds, member=operator(), conn=db()):
    ids = [row['id'] for row in lock_reviews(conn, body.ids)]
    if ids:
        conn.execute("UPDATE dc.plus_post SET state='DELETED',deleted_at=now(),updated_at=now(),version=version+1 WHERE id=ANY(%s)", (ids,))
        conn.execute("UPDATE dc.plus_file SET state='DELETED',deleted_at=now() WHERE owner_kind='POST' AND owner_id=ANY(%s) AND state='READY'", (ids,))
        record_events(conn, member, 'POST', ids, 'DELETE', {'board': 'REVIEW'})
    return {'deleted': len(ids)}


# ── 프로그램 ─────────────────────────────────────────────────────────────

class RoundBody(BaseModel):
    id: int | None = None
    roundNo: int = Field(ge=1, le=999)
    applyStart: date
    applyEnd: date
    runStart: date
    runEnd: date
    capacity: int = Field(ge=1, le=100000)

    @model_validator(mode='after')
    def periods(self):
        if self.applyEnd < self.applyStart or self.runEnd < self.runStart:
            raise ValueError('종료일은 시작일보다 빠를 수 없습니다.')
        return self


class ProgramBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    categoryCode: Literal['01', '02', '03', '04', '05']
    eduMethodCode: Literal['01', '02']
    operating: bool = True
    place: str | None = Field(default=None, max_length=200)
    bodyHtml: str = Field(default='', max_length=3_000_000)
    thumbFileId: UUID | None = None
    rounds: list[RoundBody] = Field(min_length=1, max_length=50)
    version: int | None = Field(default=None, ge=1)

    @field_validator('title')
    @classmethod
    def title_text(cls, value):
        return stripped(value, '모집제목을 입력해 주세요.')

    @field_validator('place')
    @classmethod
    def place_text(cls, value):
        return (value or '').strip() or None

    @model_validator(mode='after')
    def unique_rounds(self):
        numbers = [r.roundNo for r in self.rounds]
        ids = [r.id for r in self.rounds if r.id is not None]
        if len(set(numbers)) != len(numbers) or len(set(ids)) != len(ids):
            raise ValueError('회차 번호와 회차 id 는 중복될 수 없습니다.')
        return self


def program_dto(conn, program):
    rounds = round_rows(conn, program['id'])
    return {'id': program['id'], 'title': program['title'], 'categoryCode': program['category_code'],
            'eduMethodCode': program['edu_method_code'], 'operating': program['operating'], 'place': program['place'],
            'bodyHtml': program['body_html'], 'thumbFileId': str(program['thumb_file_id']) if program['thumb_file_id'] else None,
            'thumbUrl': file_url(program['thumb_file_id']), 'version': program['version'],
            'rounds': [{'id': r['id'], 'roundNo': r['round_no'], 'applyStart': r['apply_start'], 'applyEnd': r['apply_end'],
                        'runStart': r['run_start'], 'runEnd': r['run_end'], 'capacity': r['capacity'], 'applied': r['applied']}
                       for r in rounds]}


def active_program(conn, program_id: int, lock=False):
    row = conn.execute("SELECT * FROM dc.plus_program WHERE id=%s AND state='ACTIVE'" + (' FOR UPDATE' if lock else ''),
                       (program_id,)).fetchone()
    if not row:
        raise HTTPException(404, '프로그램을 찾을 수 없습니다.')
    return row


@router.get('/admin/programs')
def admin_programs(method: str = Query('', pattern='^(01|02)?$'), operating: str = Query('', pattern='^(true|false)?$'),
                   title: str = Query('', max_length=50), content: str = Query('', max_length=50),
                   page: int = Query(1), member=operator(), conn=db()):
    page = clamp_page(page)
    where, values = "state='ACTIVE'", []
    if method:
        where += ' AND edu_method_code=%s'
        values.append(method)
    if operating:
        where += ' AND operating=%s'
        values.append(operating == 'true')
    if title.strip():
        where += " AND title ILIKE %s ESCAPE '\\'"
        values.append(like_pattern(title))
    if content.strip():
        where += " AND body_html ILIKE %s ESCAPE '\\'"
        values.append(like_pattern(content))
    rows = conn.execute(f'''SELECT id,edu_method_code,title,operating,created_at,count(*) OVER() AS total
      FROM dc.plus_program WHERE {where} ORDER BY id DESC LIMIT {PAGE_SIZE} OFFSET %s''', [*values, (page - 1) * PAGE_SIZE]).fetchall()
    # 페이지의 program_id 배열로 회차·정원·신청·수료 수를 한 번의 GROUP BY 로 집계한다.
    stats = {r['program_id']: r for r in conn.execute('''SELECT r.program_id,count(*)::int AS round_count,sum(r.capacity)::int AS capacity,
        coalesce(sum(x.applied),0)::int AS applied,coalesce(sum(x.completed),0)::int AS completed
      FROM dc.plus_program_round r LEFT JOIN LATERAL (
        SELECT count(*) FILTER (WHERE a.status<>'CANCELED') AS applied,count(*) FILTER (WHERE a.status='COMPLETED') AS completed
        FROM dc.plus_program_apply a WHERE a.round_id=r.id) x ON true
      WHERE r.program_id=ANY(%s) GROUP BY r.program_id''', ([r['id'] for r in rows],)).fetchall()} if rows else {}
    def dto(row, no):
        s = stats.get(row['id'], {})
        return {'id': row['id'], 'no': no, 'eduMethodCode': row['edu_method_code'],
                'eduMethodName': METHODS[row['edu_method_code']], 'title': row['title'],
                'roundCount': s.get('round_count', 0), 'capacity': s.get('capacity', 0), 'applied': s.get('applied', 0),
                'completed': s.get('completed', 0), 'operating': row['operating'], 'createdAt': iso(row['created_at'])}
    return page_dto(conn, rows, page, f'SELECT count(*) AS n FROM dc.plus_program WHERE {where}', values, dto)


@router.get('/admin/programs/{program_id}')
def admin_program(program_id: int, response: Response, member=operator(), conn=db()):
    response.headers['Cache-Control'] = 'no-store'
    return program_dto(conn, active_program(conn, program_id))


def insert_round(conn, program_id: int, r: RoundBody):
    conn.execute('''INSERT INTO dc.plus_program_round(program_id,round_no,apply_start,apply_end,run_start,run_end,capacity)
      VALUES(%s,%s,%s,%s,%s,%s,%s)''', (program_id, r.roundNo, r.applyStart, r.applyEnd, r.runStart, r.runEnd, r.capacity))


@router.post('/admin/programs', status_code=201, dependencies=[Depends(same_site)])
def create_program(body: ProgramBody, member=operator(), conn=db()):
    html = clean_body(body.bodyHtml, internal_images_only=False)
    thumb = reserve(conn, member, [body.thumbFileId] if body.thumbFileId else [], 'PROGRAM', 'IMAGE')
    program = conn.execute('''INSERT INTO dc.plus_program(title,category_code,edu_method_code,operating,place,body_html,thumb_file_id,created_by)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''', (body.title, body.categoryCode, body.eduMethodCode, body.operating,
      body.place, html, thumb[0] if thumb else None, member['id'])).fetchone()
    for r in body.rounds:
        insert_round(conn, program['id'], r)
    bind(conn, member, 'PROGRAM', program['id'], thumb, html)
    record_event(conn, member, 'PROGRAM', program['id'], 'CREATE', {'rounds': len(body.rounds)})
    return program_dto(conn, program)


@router.put('/admin/programs/{program_id}', dependencies=[Depends(same_site)])
def update_program(program_id: int, body: ProgramBody, member=operator(), conn=db()):
    if body.version is None:
        raise HTTPException(422, '수정하려면 version 이 필요합니다.')
    html = clean_body(body.bodyHtml, internal_images_only=False)
    # ① program 행 → ② 회차 행(ORDER BY id) 순으로 잠근다. 신청 경로는 회차 행만 잠그므로 순환 대기가 없다.
    program = active_program(conn, program_id, lock=True)
    if program['version'] != body.version:
        raise HTTPException(409, '다른 운영자가 먼저 수정했습니다. 새로 고침 후 다시 시도해 주세요.')
    existing = {r['id']: r for r in conn.execute(
        'SELECT * FROM dc.plus_program_round WHERE program_id=%s ORDER BY id FOR UPDATE', (program_id,)).fetchall()}
    counts = {r['round_id']: r for r in conn.execute('''SELECT round_id,count(*)::int AS total,
        (count(*) FILTER (WHERE status<>'CANCELED'))::int AS live FROM dc.plus_program_apply
      WHERE round_id=ANY(%s) GROUP BY round_id''', (list(existing),)).fetchall()}
    kept = {r.id for r in body.rounds if r.id is not None}
    if kept - set(existing):
        raise HTTPException(422, '이 프로그램의 회차가 아닙니다.')
    protected = sorted(existing[i]['round_no'] for i in set(existing) - kept if counts.get(i, {}).get('total'))
    if protected:
        raise HTTPException(409, '신청 내역이 있는 회차는 삭제할 수 없습니다. (회차 ' + ', '.join(map(str, protected)) + ')')
    for r in body.rounds:
        if r.id is not None and r.capacity < counts.get(r.id, {}).get('live', 0):
            raise HTTPException(409, f'회차 {existing[r.id]["round_no"]} 의 모집인원은 현재 신청 수 {counts[r.id]["live"]}명보다 줄일 수 없습니다.')
    thumb = reserve(conn, member, [body.thumbFileId] if body.thumbFileId else [], 'PROGRAM', 'IMAGE', program_id)
    for i in set(existing) - kept:
        conn.execute('DELETE FROM dc.plus_program_round WHERE id=%s', (i,))
    for r in body.rounds:
        if r.id is None:
            insert_round(conn, program_id, r)
        else:   # round_no 는 DEFERRABLE unique 라 같은 트랜잭션에서 맞바꿀 수 있다.
            conn.execute('''UPDATE dc.plus_program_round SET round_no=%s,apply_start=%s,apply_end=%s,run_start=%s,run_end=%s,capacity=%s
              WHERE id=%s''', (r.roundNo, r.applyStart, r.applyEnd, r.runStart, r.runEnd, r.capacity, r.id))
    program = conn.execute('''UPDATE dc.plus_program SET title=%s,category_code=%s,edu_method_code=%s,operating=%s,place=%s,body_html=%s,
      thumb_file_id=%s,version=version+1,updated_at=now() WHERE id=%s AND version=%s RETURNING *''',
      (body.title, body.categoryCode, body.eduMethodCode, body.operating, body.place, html, thumb[0] if thumb else None,
       program_id, body.version)).fetchone()
    bind(conn, member, 'PROGRAM', program_id, thumb, html)
    record_event(conn, member, 'PROGRAM', program_id, 'UPDATE', {'rounds': len(body.rounds)})
    return program_dto(conn, program)


@router.delete('/admin/programs/{program_id}', status_code=204, dependencies=[Depends(same_site)])
def delete_program(program_id: int, member=operator(), conn=db()):
    active_program(conn, program_id, lock=True)
    conn.execute("UPDATE dc.plus_program SET state='DELETED',deleted_at=now(),updated_at=now(),version=version+1 WHERE id=%s", (program_id,))
    discard_owned(conn, 'PROGRAM', program_id)
    record_event(conn, member, 'PROGRAM', program_id, 'DELETE')


@router.get('/admin/programs/{program_id}/applicants')
def applicants(program_id: int, response: Response, member=operator(), conn=db()):
    response.headers['Cache-Control'] = 'no-store'
    active_program(conn, program_id)
    rows = conn.execute('''SELECT a.id,r.round_no,a.applicant,a.status,a.created_at FROM dc.plus_program_apply a
      JOIN dc.plus_program_round r ON r.id=a.round_id WHERE r.program_id=%s AND a.status<>'CANCELED'
      ORDER BY r.round_no,a.created_at,a.id''', (program_id,)).fetchall()
    return {'rows': [{'applyId': row['id'], 'roundNo': row['round_no'], 'name': row['applicant'].get('name'),
                      'phone': row['applicant'].get('phone'), 'affiliation': row['applicant'].get('affiliation'),
                      'status': row['status'], 'appliedAt': iso(row['created_at'])} for row in rows]}


class CompleteBody(BaseModel):
    value: bool


@router.post('/admin/programs/{program_id}/applicants/{apply_id}/complete', dependencies=[Depends(same_site)])
def complete(program_id: int, apply_id: int, body: CompleteBody, member=operator(), conn=db()):
    row = conn.execute('''SELECT a.id,a.status FROM dc.plus_program_apply a JOIN dc.plus_program_round r ON r.id=a.round_id
      WHERE a.id=%s AND r.program_id=%s FOR UPDATE OF a''', (apply_id, program_id)).fetchone()
    if not row:
        raise HTTPException(404, '신청 내역을 찾을 수 없습니다.')
    if row['status'] == 'CANCELED':
        raise HTTPException(409, '취소된 신청은 수료 처리할 수 없습니다.')
    target = 'COMPLETED' if body.value else 'APPLIED'
    if row['status'] != target:
        conn.execute('''UPDATE dc.plus_program_apply SET status=%s,completed_at=CASE WHEN %s THEN now() END,
          completed_by=CASE WHEN %s THEN %s::uuid END,updated_at=now() WHERE id=%s''',
          (target, body.value, body.value, member['id'], apply_id))
        record_event(conn, member, 'APPLY', apply_id, 'COMPLETE' if body.value else 'UNCOMPLETE', {'programId': program_id})
    return {'status': target}


# ── 배너 ─────────────────────────────────────────────────────────────────

class BannerItem(BaseModel):
    id: int | None = None
    sortOrder: int = Field(ge=1, le=20)
    title: str = Field(min_length=1, max_length=100)
    linkUrl: str = Field(max_length=500)
    imageFileId: UUID

    @field_validator('title')
    @classmethod
    def title_text(cls, value):
        return stripped(value, '제목을 입력해 주세요.')

    @field_validator('linkUrl')
    @classmethod
    def link(cls, value):
        value = link_value(value)
        if not value:
            raise ValueError('링크를 입력해 주세요.')
        return value


class BannerBody(BaseModel):
    items: list[BannerItem] = Field(max_length=MAX_BANNERS)

    @model_validator(mode='after')
    def unique(self):
        orders = [i.sortOrder for i in self.items]
        ids = [i.id for i in self.items if i.id is not None]
        images = [i.imageFileId for i in self.items]
        if len(set(orders)) != len(orders) or len(set(ids)) != len(ids) or len(set(images)) != len(images):
            raise ValueError('배너 순서·id·이미지는 중복될 수 없습니다.')
        return self


def banner_items(conn):
    rows = conn.execute('SELECT * FROM dc.plus_banner ORDER BY sort_order,id').fetchall()
    return {'items': [{'id': r['id'], 'sortOrder': r['sort_order'], 'title': r['title'], 'linkUrl': r['link_url'],
                       'imageFileId': str(r['image_file_id']), 'imageUrl': file_url(r['image_file_id'])} for r in rows]}


@router.get('/admin/banners')
def get_banners(response: Response, member=operator(), conn=db()):
    response.headers['Cache-Control'] = 'no-store'
    return banner_items(conn)


@router.put('/admin/banners', dependencies=[Depends(same_site)])
def put_banners(body: BannerBody, member=operator(), conn=db()):
    # 전체 목록 저장 — 동시에 두 운영자가 저장해도 한 쪽이 끝난 뒤 다른 쪽이 읽도록 직렬화한다.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('plus_banner'))")
    existing = {r['id']: r for r in conn.execute('SELECT * FROM dc.plus_banner ORDER BY id FOR UPDATE').fetchall()}
    kept = {i.id for i in body.items if i.id is not None}
    if kept - set(existing):
        raise HTTPException(404, '존재하지 않는 배너입니다. 새로 고침 후 다시 시도해 주세요.')
    images = {i.imageFileId: reserve(conn, member, [i.imageFileId], 'BANNER', 'IMAGE', i.id) for i in body.items}
    for removed in set(existing) - kept:
        conn.execute('DELETE FROM dc.plus_banner WHERE id=%s', (removed,))
        discard_owned(conn, 'BANNER', removed)
        record_event(conn, member, 'BANNER', removed, 'DELETE')
    for item in body.items:
        if item.id is None:
            banner_id = conn.execute('''INSERT INTO dc.plus_banner(sort_order,title,link_url,image_file_id) VALUES(%s,%s,%s,%s) RETURNING id''',
                                     (item.sortOrder, item.title, item.linkUrl, item.imageFileId)).fetchone()['id']
            record_event(conn, member, 'BANNER', banner_id, 'CREATE')
        else:   # 순서 unique 는 DEFERRABLE 이라 맞바꿈이 가능하다.
            banner_id = item.id
            conn.execute('''UPDATE dc.plus_banner SET sort_order=%s,title=%s,link_url=%s,image_file_id=%s,updated_at=now() WHERE id=%s''',
                         (item.sortOrder, item.title, item.linkUrl, item.imageFileId, banner_id))
        bind(conn, member, 'BANNER', banner_id, images[item.imageFileId])
    if body.items:
        record_event(conn, member, 'BANNER', 'all', 'SAVE', {'count': len(body.items)})
    return banner_items(conn)


# ── 팝업 ─────────────────────────────────────────────────────────────────

class PopupBody(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    bodyHtml: str = Field(default='', max_length=600_000)
    imageFileId: UUID | None = None
    linkUrl: str | None = Field(default=None, max_length=500)
    posX: int = Field(default=0, ge=0, le=4000)
    posY: int = Field(default=0, ge=0, le=4000)
    width: int = Field(default=400, ge=100, le=1600)
    height: int = Field(default=500, ge=100, le=1600)
    showStart: date
    showEnd: date
    enabled: bool = True

    @field_validator('title')
    @classmethod
    def title_text(cls, value):
        return stripped(value, '제목을 입력해 주세요.')

    @field_validator('linkUrl')
    @classmethod
    def link(cls, value):
        return link_value(value)

    @model_validator(mode='after')
    def period(self):
        if self.showEnd < self.showStart:
            raise ValueError('노출 종료일은 시작일보다 빠를 수 없습니다.')
        return self


def popup_dto(row):
    return {'id': row['id'], 'title': row['title'], 'bodyHtml': row['body_html'],
            'imageFileId': str(row['image_file_id']) if row['image_file_id'] else None, 'imageUrl': file_url(row['image_file_id']),
            'linkUrl': row['link_url'], 'posX': row['pos_x'], 'posY': row['pos_y'], 'width': row['width'], 'height': row['height'],
            'showStart': row['show_start'], 'showEnd': row['show_end'], 'enabled': row['enabled']}


def get_popup(conn, popup_id: int, lock=False):
    row = conn.execute('SELECT * FROM dc.plus_popup WHERE id=%s' + (' FOR UPDATE' if lock else ''), (popup_id,)).fetchone()
    if not row:
        raise HTTPException(404, '팝업을 찾을 수 없습니다.')
    return row


@router.get('/admin/popups')
def admin_popups(page: int = Query(1), member=operator(), conn=db()):
    page = clamp_page(page)
    rows = conn.execute(f'''SELECT id,title,pos_x,pos_y,width,height,enabled,show_start,show_end,created_at,
        (enabled AND {TODAY} BETWEEN show_start AND show_end) AS active,count(*) OVER() AS total
      FROM dc.plus_popup ORDER BY id DESC LIMIT {PAGE_SIZE} OFFSET %s''', ((page - 1) * PAGE_SIZE,)).fetchall()
    return page_dto(conn, rows, page, 'SELECT count(*) AS n FROM dc.plus_popup', [],
                    lambda r, no: {'id': r['id'], 'no': no, 'title': r['title'], 'posX': r['pos_x'], 'posY': r['pos_y'],
                                   'width': r['width'], 'height': r['height'], 'enabled': r['enabled'],
                                   'showStart': r['show_start'], 'showEnd': r['show_end'],
                                   'createdAt': iso(r['created_at']), 'active': r['active']})


@router.get('/admin/popups/{popup_id}')
def admin_popup(popup_id: int, response: Response, member=operator(), conn=db()):
    response.headers['Cache-Control'] = 'no-store'
    return popup_dto(get_popup(conn, popup_id))


def popup_values(conn, member, body: PopupBody, popup_id=None):
    html = clean_body(body.bodyHtml, internal_images_only=False, limit=200_000)
    image = reserve(conn, member, [body.imageFileId] if body.imageFileId else [], 'POPUP', 'IMAGE', popup_id)
    if not html and not image:
        raise HTTPException(422, '팝업 본문 또는 이미지를 입력해 주세요.')
    return html, image


@router.post('/admin/popups', status_code=201, dependencies=[Depends(same_site)])
def create_popup(body: PopupBody, member=operator(), conn=db()):
    html, image = popup_values(conn, member, body)
    row = conn.execute('''INSERT INTO dc.plus_popup(title,body_html,image_file_id,link_url,pos_x,pos_y,width,height,show_start,show_end,enabled)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''', (body.title, html, image[0] if image else None, body.linkUrl,
      body.posX, body.posY, body.width, body.height, body.showStart, body.showEnd, body.enabled)).fetchone()
    bind(conn, member, 'POPUP', row['id'], image, html)
    record_event(conn, member, 'POPUP', row['id'], 'CREATE')
    return popup_dto(row)


@router.put('/admin/popups/{popup_id}', dependencies=[Depends(same_site)])
def update_popup(popup_id: int, body: PopupBody, member=operator(), conn=db()):
    get_popup(conn, popup_id, lock=True)
    html, image = popup_values(conn, member, body, popup_id)
    row = conn.execute('''UPDATE dc.plus_popup SET title=%s,body_html=%s,image_file_id=%s,link_url=%s,pos_x=%s,pos_y=%s,width=%s,height=%s,
      show_start=%s,show_end=%s,enabled=%s,updated_at=now() WHERE id=%s RETURNING *''', (body.title, html, image[0] if image else None,
      body.linkUrl, body.posX, body.posY, body.width, body.height, body.showStart, body.showEnd, body.enabled, popup_id)).fetchone()
    bind(conn, member, 'POPUP', popup_id, image, html)
    record_event(conn, member, 'POPUP', popup_id, 'UPDATE')
    return popup_dto(row)


@router.delete('/admin/popups/{popup_id}', status_code=204, dependencies=[Depends(same_site)])
def delete_popup(popup_id: int, member=operator(), conn=db()):
    get_popup(conn, popup_id, lock=True)
    conn.execute('DELETE FROM dc.plus_popup WHERE id=%s', (popup_id,))
    discard_owned(conn, 'POPUP', popup_id)
    record_event(conn, member, 'POPUP', popup_id, 'DELETE')


# ── 홈(공개) ─────────────────────────────────────────────────────────────

@router.get('/home')
def home(response: Response, conn=db()):
    response.headers['Cache-Control'] = 'public, max-age=60'
    banners = conn.execute(f'SELECT id,title,link_url,image_file_id FROM dc.plus_banner ORDER BY sort_order,id LIMIT {MAX_BANNERS}').fetchall()
    popups = conn.execute(f'''SELECT * FROM dc.plus_popup WHERE enabled AND {TODAY} BETWEEN show_start AND show_end ORDER BY id DESC''').fetchall()
    return {'banners': [{'id': b['id'], 'title': b['title'], 'linkUrl': b['link_url'], 'imageUrl': file_url(b['image_file_id'])}
                        for b in banners],
            'popups': [{'id': p['id'], 'title': p['title'], 'bodyHtml': p['body_html'], 'imageUrl': file_url(p['image_file_id']),
                        'linkUrl': p['link_url'], 'posX': p['pos_x'], 'posY': p['pos_y'], 'width': p['width'], 'height': p['height']}
                       for p in popups]}


# ── 회원 ─────────────────────────────────────────────────────────────────

def member_dto(row):
    return {'id': str(row['id']), 'loginId': row['login_id'], 'name': row['name'], 'sexCode': row['sex_code'],
            'birthDate': row['birth_date'], 'phone': row['phone'], 'affiliation': row['affiliation'],
            'createdAt': iso(row['created_at']), 'isOperator': row['is_operator'], 'status': row['status']}


MEMBER_COLUMNS = 'id,login_id,name,sex_code,birth_date,phone,affiliation,created_at,is_operator,status'   # password_hash·version 제외


@router.get('/admin/members')
def admin_members(type: str = Query('', pattern='^(id|name|phone)?$'), word: str = Query('', max_length=50),
                  sex: str = Query('', pattern='^[MF]?$'), page: int = Query(1), member=operator(), conn=db()):
    page = clamp_page(page)
    where, values = 'true', []
    if word.strip():
        if (type or 'id') == 'phone':
            digits = re.sub(r'\D', '', word)
            where += " AND phone LIKE %s ESCAPE '\\'" if digits else ' AND false'
            if digits:
                values.append(like_pattern(digits))
        else:
            where += f" AND {'name' if type == 'name' else 'login_id'} ILIKE %s ESCAPE '\\'"
            values.append(like_pattern(word))
    if sex:
        where += ' AND sex_code=%s'
        values.append(sex)
    rows = conn.execute(f'''SELECT {MEMBER_COLUMNS},count(*) OVER() AS total FROM dc.plus_member WHERE {where}
      ORDER BY created_at DESC,id DESC LIMIT {PAGE_SIZE} OFFSET %s''', [*values, (page - 1) * PAGE_SIZE]).fetchall()
    return page_dto(conn, rows, page, f'SELECT count(*) AS n FROM dc.plus_member WHERE {where}', values,
                    lambda row, no: {**member_dto(row), 'no': no})


class OperatorBody(BaseModel):
    value: bool


@router.put('/admin/members/{member_id}/operator', dependencies=[Depends(same_site)])
def set_operator(member_id: UUID, body: OperatorBody, member=operator(), conn=db()):
    # 두 운영자가 서로를 동시에 해제해도 최소 1명이 남도록 직렬화한다.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('plus_operator'))")
    actor = conn.execute("SELECT is_operator FROM dc.plus_member WHERE id=%s AND status='ACTIVE'", (member['id'],)).fetchone()
    if not actor or not actor['is_operator']:
        raise HTTPException(403, '운영자 권한이 필요합니다.')
    target = conn.execute(f'SELECT {MEMBER_COLUMNS} FROM dc.plus_member WHERE id=%s FOR UPDATE', (member_id,)).fetchone()
    if not target:
        raise HTTPException(404, '회원을 찾을 수 없습니다.')
    if target['is_operator'] == body.value:
        return member_dto(target)
    if body.value:
        if target['status'] != 'ACTIVE':
            raise HTTPException(409, '탈퇴한 회원은 운영자로 지정할 수 없습니다.')
    else:
        if target['id'] == member['id']:
            raise HTTPException(409, '본인의 운영자 권한은 해제할 수 없습니다.')
        remaining = conn.execute("SELECT count(*) AS n FROM dc.plus_member WHERE is_operator AND status='ACTIVE' AND id<>%s",
                                 (member_id,)).fetchone()['n']
        if remaining < 1:
            raise HTTPException(409, '마지막 운영자는 해제할 수 없습니다.')
    row = conn.execute(f'''UPDATE dc.plus_member SET is_operator=%s,version=version+1,updated_at=now() WHERE id=%s
      RETURNING {MEMBER_COLUMNS}''', (body.value, member_id)).fetchone()
    record_event(conn, member, 'MEMBER', member_id, 'OPERATOR_GRANT' if body.value else 'OPERATOR_REVOKE')
    return member_dto(row)

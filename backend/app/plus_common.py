"""대학일자리플러스센터(/plus) 게시판·프로그램·관리자 API 가 함께 쓰는 작은 도구들(0038).
날짜 판정은 전부 KST 이고, 검색어는 LIKE 이스케이프를 거치며, 특권 행위는 append-only 이벤트로 남긴다."""
from datetime import timedelta, timezone
import re

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from .html_security import clean_html

KST = timezone(timedelta(hours=9))   # 한국은 서머타임이 없다 — 고정 오프셋으로 충분하다.
# CURRENT_DATE·date.today() 는 DB·컨테이너 시간대에 따라 달라지므로 쓰지 않는다.
TODAY = "(now() AT TIME ZONE 'Asia/Seoul')::date"
FILE_URL = '/api/v1/plus/files/'
UUID_RE = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
INTERNAL_IMAGE = re.compile(re.escape(FILE_URL) + UUID_RE)
IMAGE_REFERENCE = re.compile(re.escape(FILE_URL) + '(' + UUID_RE + ')')
# 운영자가 쓴 공지·홍보·채용 글의 작성자 표기. 운영자 실명을 공개 게시판에 노출하지 않는다.
OPERATOR_WRITER = '관리자'
# 후기 작성자명을 비작성자·비운영자에게 가린다. 현행이 전체 노출이면 이 값만 False 로 바꾼다.
MASK_REVIEW_WRITER = True
PAGE_SIZE = 10


def iso(value):
    return value.astimezone(KST).isoformat() if value else None


def clamp_page(page: int) -> int:
    return max(1, min(page, 10000))


def like_pattern(word: str) -> str:
    """사용자가 넣은 %·_·\\ 는 글자 그대로 찾는다(ESCAPE '\\' 와 함께 쓴다)."""
    return '%' + word.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def mask_name(name: str) -> str:
    if len(name) <= 1:
        return name
    if len(name) == 2:
        return name[0] + '*'
    return name[0] + '*' * (len(name) - 2) + name[-1]


def file_url(file_id) -> str | None:
    return FILE_URL + str(file_id) if file_id else None


def clean_body(html: str, *, internal_images_only: bool, limit: int = 1_000_000) -> str:
    """서버에서 정제해 저장한다. 비운영자 본문의 <img src> 는 /plus/files 내부 경로만 남긴다."""
    cleaned = clean_html(html or '', INTERNAL_IMAGE if internal_images_only else None)
    if len(cleaned) > limit:
        raise HTTPException(422, '본문이 너무 깁니다. 이미지는 파일로 올려서 넣어 주세요.')
    return cleaned


def record_event(conn, actor, entity: str, entity_id, action: str, detail: dict | None = None):
    conn.execute('INSERT INTO dc.plus_admin_event(actor_id,entity,entity_id,action,detail) VALUES(%s,%s,%s,%s,%s)',
                 (actor['id'], entity, str(entity_id), action, Jsonb(detail or {})))


def record_events(conn, actor, entity: str, entity_ids, action: str, detail: dict | None = None):
    ids = [str(i) for i in entity_ids]
    if ids:
        conn.execute('INSERT INTO dc.plus_admin_event(actor_id,entity,entity_id,action,detail) SELECT %s,%s,x,%s,%s FROM unnest(%s::text[]) AS x',
                     (actor['id'], entity, action, Jsonb(detail or {}), ids))

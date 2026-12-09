"""고용24 채용정보(210L01) 목록 — 대학일자리플러스센터 SPA(/plus)의 「공채속보」.

키는 서버에만 둔다(DC_WORK24_JOB_KEY_FILE). 브라우저가 고용24를 직접 부르면 키가 드러난다.
DB 에 저장하지 않는다 — 고용24가 정본이고 우리는 목록을 보여 주고 상세는 고용24 링크로 보낸다.
같은 조건의 반복 조회는 짧게 캐시해 외부 호출을 줄인다.
"""
from pathlib import Path
import threading
import time

from defusedxml import ElementTree
from fastapi import APIRouter, Header, HTTPException, Query
import httpx

from .auth import validate_development_token
from .settings import settings

router = APIRouter(prefix='/plus/work24')

LIST_URL = 'https://www.work24.go.kr/cm/openApi/call/wk/callOpenApiSvcInfo210L01.do'
# 고용24 지역 코드. 빈 값 = 전국.
REGIONS = {'': '전국', '48000': '경남', '26000': '부산', '31000': '울산'}
CACHE_SECONDS = 300
CACHE_MAX = 200
_cache: dict[tuple, tuple[float, dict]] = {}
_lock = threading.Lock()


def _key() -> str:
    path = settings.work24_job_key_file
    key = Path(path).read_text().strip() if path and Path(path).is_file() else ''
    if not key:
        raise HTTPException(503, '고용24 채용정보 키가 설정되지 않았습니다.')
    return key


def _text(node, tag: str) -> str:
    return (node.findtext(tag) or '').strip()


def _parse(body: str) -> dict:
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as error:
        raise HTTPException(502, '고용24 응답을 읽을 수 없습니다.') from error
    if root.tag != 'wantedRoot':
        raise HTTPException(502, _text(root, 'error') or '고용24 채용정보를 불러오지 못했습니다.')
    items = [{
        'id': _text(w, 'wantedAuthNo'),
        'company': _text(w, 'company'),
        'title': _text(w, 'title'),
        'industry': _text(w, 'indTpNm'),
        'salaryType': _text(w, 'salTpNm'),
        'salary': _text(w, 'sal'),
        'region': _text(w, 'region'),
        'education': _text(w, 'minEdubg'),
        'career': _text(w, 'career'),
        'registeredAt': _text(w, 'regDt'),
        'closesAt': _text(w, 'closeDt'),
        'url': _text(w, 'wantedInfoUrl'),
    } for w in root.findall('wanted')]
    total = _text(root, 'total')
    return {'total': int(total) if total.isdigit() else 0, 'items': items}


@router.get('/jobs')
def list_jobs(
    page: int = Query(1, ge=1, le=1000),
    size: int = Query(10, ge=1, le=50),
    region: str = Query('48000'),
    keyword: str = Query('', max_length=50),
    x_dc_token: str = Header(default=''),
):
    validate_development_token(x_dc_token)
    if region not in REGIONS:
        raise HTTPException(422, '지원하지 않는 지역입니다.')
    keyword = keyword.strip()
    cache_key = (page, size, region, keyword)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(cache_key)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    params = {'authKey': _key(), 'callTp': 'L', 'returnType': 'XML', 'startPage': page, 'display': size}
    if region:
        params['region'] = region
    if keyword:
        params['keyword'] = keyword
    try:
        response = httpx.get(LIST_URL, params=params, timeout=10)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(502, '고용24에 연결할 수 없습니다.') from error
    result = {**_parse(response.text), 'page': page, 'size': size}
    with _lock:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(min(_cache, key=lambda k: _cache[k][0]))
        _cache[cache_key] = (now, result)
    return result

"""고용24 공채속보(210L21 목록 · 210D21 상세) — 대학일자리플러스센터 SPA(/plus)의 「공채속보」.

현행 대플센터(work24.njob.net dhsOpenEmpInfoAPI iframe)와 같은 API·같은 공고다.
키는 서버에만 둔다(DC_WORK24_JOB_KEY_FILE). 브라우저가 고용24를 직접 부르면 키가 드러난다.
DB 에 저장하지 않는다 — 고용24가 정본이다. 같은 조건의 반복 조회는 짧게 캐시해 외부 호출을 줄인다.
"""
from pathlib import Path
import threading
import time

from defusedxml import ElementTree
from fastapi import APIRouter, Header, HTTPException, Path as PathParam, Query
import httpx

from .auth import validate_development_token
from .settings import settings

router = APIRouter(prefix='/plus/work24')

LIST_URL = 'https://www.work24.go.kr/cm/openApi/call/wk/callOpenApiSvcInfo210L21.do'
DETAIL_URL = 'https://www.work24.go.kr/cm/openApi/call/wk/callOpenApiSvcInfo210D21.do'
# 현행 검색 선택지 그대로(값 = 고용24 coClcd · empWantedTypeCd). 빈 값 = 전체.
COMPANY_TYPES = {'', '10', '20', '30', '40', '50'}
WANTED_TYPES = {'', '10', '20', '30', '40'}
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
    return (node.findtext(tag) or '').replace('\r', '').strip()


def _https(url: str) -> str:
    """로고는 http 주소로 오지만 같은 주소가 https 로도 열린다 — 혼합 콘텐츠 차단을 피한다."""
    return 'https://' + url[len('http://'):] if url.startswith('http://') else url


def _root(body: str, expected: str):
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as error:
        raise HTTPException(502, '고용24 응답을 읽을 수 없습니다.') from error
    if root.tag != expected:
        raise HTTPException(502, _text(root, 'error') or _text(root, 'errMsg') or '고용24 공채속보를 불러오지 못했습니다.')
    return root


def _summary(node) -> dict:
    return {
        'id': _text(node, 'empSeqno'),
        'title': _text(node, 'empWantedTitle'),
        'company': _text(node, 'empBusiNm'),
        'companyType': _text(node, 'coClcdNm'),
        'startsAt': _text(node, 'empWantedStdt'),
        'endsAt': _text(node, 'empWantedEndt'),
        'employmentType': _text(node, 'empWantedTypeNm'),
        'logoUrl': _https(_text(node, 'regLogImgNm')),
        'applyUrl': _text(node, 'empWantedHomepgDetail'),
        'mobileApplyUrl': _text(node, 'empWantedMobileUrl'),
    }


def _parse_list(body: str) -> dict:
    root = _root(body, 'dhsOpenEmpInfoList')
    total = _text(root, 'total')
    return {'total': int(total) if total.isdigit() else 0, 'items': [_summary(n) for n in root.findall('dhsOpenEmpInfo')]}


def _parse_detail(body: str) -> dict:
    root = _root(body, 'dhsOpenEmpInfoDetailRoot')
    if not _text(root, 'empSeqno'):
        raise HTTPException(404, '공고를 찾을 수 없습니다.')
    return {
        **_summary(root),
        'homepage': _text(root, 'empWantedHomepg'),
        'submitDocs': _text(root, 'empSubmitDocCont'),
        'receiptMethod': _text(root, 'empRcptMthdCont'),
        'announcement': _text(root, 'empAcptPsnAnncCont'),
        'inquiry': _text(root, 'inqryCont'),
        'etc': _text(root, 'empnEtcCont'),
        'summary': _text(root, 'empnRecrSummaryCont'),
        'common': _text(root, 'recrCommCont'),
        'questions': [q for q in (_text(n, 'selfintroQstCont') for n in root.findall('empSelfintroList/empSelsListInfo')) if q],
        'steps': [{'name': _text(n, 'selsNm'), 'schedule': _text(n, 'selsSchdCont'), 'content': _text(n, 'selsCont'),
                   'memo': _text(n, 'selsMemoCont')} for n in root.findall('empSelsList/empSelsListInfo')],
        'jobs': [_text(n, 'jobsCdKorNm') + (f'({_text(n, "jobsCd")})' if _text(n, 'jobsCd') else '')
                 for n in root.findall('empJobsList/empJobsListInfo')],
        'recruits': [{
            'name': _text(n, 'empRecrNm'), 'duty': _text(n, 'jobCont'), 'career': _text(n, 'empWantedCareerNm'),
            'education': _text(n, 'empWantedEduNm'), 'qualification': _text(n, 'sptCertEtc'),
            'headcount': _text(n, 'recrPsncnt'), 'memo': _text(n, 'empRecrMemoCont'), 'region': _text(n, 'workRegionNm'),
        } for n in root.findall('empRecrList/empRecrListInfo')],
    }


def _fetch(cache_key: tuple, url: str, params: dict, parse) -> dict:
    now = time.monotonic()
    with _lock:
        hit = _cache.get(cache_key)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        response = httpx.get(url, params={'authKey': _key(), 'returnType': 'XML', **params}, timeout=10)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(502, '고용24에 연결할 수 없습니다.') from error
    result = parse(response.text)
    with _lock:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(min(_cache, key=lambda k: _cache[k][0]))
        _cache[cache_key] = (now, result)
    return result


@router.get('/jobs')
def list_jobs(
    page: int = Query(1, ge=1, le=1000),
    size: int = Query(10, ge=1, le=50),
    companyType: str = Query(''),
    wantedType: str = Query(''),
    keyword: str = Query('', max_length=50),
    x_dc_token: str = Header(default=''),
):
    validate_development_token(x_dc_token)
    if companyType not in COMPANY_TYPES or wantedType not in WANTED_TYPES:
        raise HTTPException(422, '지원하지 않는 검색 조건입니다.')
    keyword = keyword.strip()
    params = {'callTp': 'L', 'startPage': page, 'display': size}
    if companyType:
        params['coClcd'] = companyType
    if wantedType:
        params['empWantedTypeCd'] = wantedType
    if keyword:
        params['empWantedTitle'] = keyword
    result = _fetch(('L', page, size, companyType, wantedType, keyword), LIST_URL, params, _parse_list)
    return {**result, 'page': page, 'size': size}


@router.get('/jobs/{seq}')
def job_detail(seq: str = PathParam(pattern=r'^\d{1,12}$'), x_dc_token: str = Header(default='')):
    validate_development_token(x_dc_token)
    return _fetch(('D', seq), DETAIL_URL, {'callTp': 'D', 'empSeqno': seq}, _parse_detail)


# ── 채용행사(210L11 목록 · 210D11 상세) — 현행 work24.njob.net empEventApi iframe 과 같은 API. 상세는 지역코드가 있어야 열린다.
EVENT_LIST_URL = 'https://www.work24.go.kr/cm/openApi/call/wk/callOpenApiSvcInfo210L11.do'
EVENT_DETAIL_URL = 'https://www.work24.go.kr/cm/openApi/call/wk/callOpenApiSvcInfo210D11.do'
EVENT_AREAS = {'', '51', '52', '53', '54', '55', '56'}


def _parse_events(body: str) -> dict:
    root = _root(body, 'empEvList')
    total = _text(root, 'total')
    return {'total': int(total) if total.isdigit() else 0, 'items': [{
        'id': _text(n, 'eventNo'), 'areaCode': _text(n, 'areaCd'), 'area': _text(n, 'area'),
        'title': _text(n, 'eventNm'), 'term': _text(n, 'eventTerm'), 'startsAt': _text(n, 'startDt'),
    } for n in root.findall('empEvent')]}


def _parse_event(body: str) -> dict:
    root = _root(body, 'empEventDtl')
    if not _text(root, 'eventNm'):
        raise HTTPException(404, _text(root, 'message') or '행사를 찾을 수 없습니다.')
    fields = {'title': 'eventNm', 'term': 'eventTerm', 'place': 'eventPlc', 'companies': 'joinCoWantedInfo',
              'extra': 'subMatter', 'phone': 'inqTelNo', 'fax': 'fax', 'manager': 'charger', 'email': 'email', 'directions': 'visitPath'}
    return {name: _text(root, tag) for name, tag in fields.items()}


@router.get('/events')
def list_events(
    page: int = Query(1, ge=1, le=1000),
    size: int = Query(10, ge=1, le=50),
    area: str = Query(''),
    x_dc_token: str = Header(default=''),
):
    validate_development_token(x_dc_token)
    if area not in EVENT_AREAS:
        raise HTTPException(422, '지원하지 않는 지역입니다.')
    params = {'callTp': 'L', 'startPage': page, 'display': size}
    if area:
        params['areaCd'] = area
    result = _fetch(('EL', page, size, area), EVENT_LIST_URL, params, _parse_events)
    return {**result, 'page': page, 'size': size}


@router.get('/events/{area}/{no}')
def event_detail(area: str = PathParam(pattern=r'^5[1-6]$'), no: str = PathParam(pattern=r'^\d{1,12}$'),
                 x_dc_token: str = Header(default='')):
    validate_development_token(x_dc_token)
    return _fetch(('ED', area, no), EVENT_DETAIL_URL, {'callTp': 'D', 'eventNo': no, 'areaCd': area}, _parse_event)

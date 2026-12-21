"""AI 맞춤채용 — 외부 추천 API(wsu.deepi.kr /v1/recommendations, 2026-12-21 사용자 제공)를 서버가 대신 부른다.

키는 서버에만 둔다(DC_JOB_RECO_KEY_FILE). 외부로 보내는 값은 학과·희망 직무·지역 세 가지뿐이다 — 학번·이름은 보내지 않는다.
학과는 학사 유래 값(dc.student.major_label)을 서버가 넣는다. 희망 직무를 고르지 않으면 로드맵 목표 직무를 쓴다.
DB 에 저장하지 않는다 — 추천 결과는 외부 서비스가 정본이다. 같은 조건의 반복 조회는 짧게 캐시한다(work24.py 와 같은 방식).
"""
import json
from pathlib import Path
import re
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Query
import httpx

from .auth import principal
from .db import pool
from .gates import employment_gate
from .settings import settings

router = APIRouter()

QUALITY = {'높음': 'HIGH', '보통': 'MEDIUM', '낮음': 'LOW'}
JOB_CODE = re.compile(r'\s*\(\d{6}\)$')   # 고용24 직종코드 꼬리 「(028502)」
CACHE_SECONDS = 600
CACHE_MAX = 200
_cache: dict[tuple, tuple[float, list]] = {}
_lock = threading.Lock()


def _key() -> str:
    path = settings.job_reco_key_file
    key = Path(path).read_text().strip() if path and Path(path).is_file() else ''
    if not key:
        raise HTTPException(503, 'AI 맞춤채용 연동 키가 설정되지 않았습니다.')
    return key


def _roles(raw) -> list[str]:
    """role 은 JSON 배열을 담은 문자열로 온다. 괄호 안의 쉼표로 잘린 조각(「생산관리 사무원(기계」「자동차」「금속)」)은 다시 잇는다."""
    try:
        parts = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        parts = [raw]
    if not isinstance(parts, list):
        parts = [parts]
    roles, pending = [], ''
    for part in (str(p).strip() for p in parts if p):
        pending = f'{pending}, {part}' if pending else part
        if pending.count('(') <= pending.count(')'):
            roles.append(JOB_CODE.sub('', pending))
            pending = ''
    if pending:
        roles.append(pending)
    return [r for r in dict.fromkeys(roles) if r][:8]


def _item(row) -> dict | None:
    url = str(row.get('url') or '')
    if not url.startswith(('https://', 'http://')):
        return None          # 화면에서 링크로 열 수 없는 값은 버린다(javascript: 등)
    return {'title': str(row.get('title') or '').strip(), 'company': str(row.get('company') or '').strip(),
            'roles': _roles(row.get('role')), 'location': str(row.get('location') or '').strip(),
            'url': url, 'quality': QUALITY.get(str(row.get('match_quality') or '').strip(), '')}


def _fetch(department: str, hope: str, region: str) -> list:
    cache_key = (department, hope, region)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(cache_key)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        response = httpx.post(settings.job_reco_api_url, headers={'X-API-Key': _key()}, timeout=httpx.Timeout(20, connect=5),
                              json={'department': department, 'hope': hope, 'region': region}, trust_env=False)
    except httpx.HTTPError as error:
        raise HTTPException(502, 'AI 맞춤채용 서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.') from error
    if response.status_code in (401, 403):
        raise HTTPException(503, 'AI 맞춤채용 연동 설정을 확인해 주세요.')
    if response.status_code == 429:
        raise HTTPException(429, '추천 요청이 많습니다. 잠시 후 다시 시도해 주세요.')
    try:
        response.raise_for_status()
        rows = response.json().get('items') or []
    except (httpx.HTTPError, ValueError, AttributeError) as error:
        raise HTTPException(502, 'AI 맞춤채용 결과를 받지 못했습니다. 잠시 후 다시 시도해 주세요.') from error
    items = [item for item in (_item(row) for row in rows if isinstance(row, dict)) if item]
    with _lock:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(min(_cache, key=lambda k: _cache[k][0]))
        _cache[cache_key] = (now, items)
    return items


@router.get('/job-recommendations')
def recommendations(hope: str | None = Query(None, max_length=50), region: str = Query('', max_length=30),
                    user=Depends(principal, scope='function')):
    """hope 를 생략하면 로드맵 목표 직무를 쓴다. 빈 문자열은 「희망 직무 없음」으로 보낸다."""
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 본인만 AI 맞춤채용을 볼 수 있습니다.')
    uid = user['intg_uid']
    # 외부 호출(최대 20초) 동안 DB 연결을 잡고 있지 않도록 조회를 먼저 끝내고 연결을 돌려준다.
    with pool.connection() as conn:
        if not employment_gate(conn, uid)['eligible']:
            raise HTTPException(403, '로드맵이 확정되면 AI 맞춤채용을 이용할 수 있습니다.')
        row = conn.execute('''SELECT s.major_label,r.target_role FROM dc.student s
          LEFT JOIN dc.roadmap r ON r.student_uid=s.intg_uid WHERE s.intg_uid=%s''', (uid,)).fetchone() or {}
    department = (row.get('major_label') or '').strip()
    if not department or department == '소속 미등록':
        raise HTTPException(422, '학과 정보가 없어 추천을 받을 수 없습니다.')
    target_role = (row.get('target_role') or '').strip()[:50]
    hope = target_role if hope is None else hope.strip()
    return {'department': department, 'hope': hope, 'region': region.strip(), 'targetRole': target_role,
            'items': _fetch(department, hope, region.strip())}

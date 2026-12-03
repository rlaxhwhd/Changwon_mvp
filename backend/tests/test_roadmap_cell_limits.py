"""코드관리 「로드맵 추천 칸 수」(ROADMAP_CELL_LIMIT, 198) — 저장 검증과 생성 스키마·검증 반영."""
from psycopg.types.json import Jsonb

from app import roadmap
from app import roadmap_generator as generator
from app.db import pool
from test_api import headers
from test_roadmap_generation_links import RESEARCH, SNAPSHOT, candidates, pick

BASE = '/api/v1/system/code-groups/ROADMAP_CELL_LIMIT/items/'


def limits(**changes):
    out = roadmap.default_cell_limits()
    for code, (lo, hi) in changes.items():
        out[code] = {'min': lo, 'max': hi}
    return out


def test_schema_and_prompt_follow_code_limits():
    custom = limits(IAP_TOTAL=(3, 4), IAP_UPCOMING=(1, 1), CORE_TOTAL=(4, 6), CORE_MAJOR=(2, 3),
                    CORE_LIBERAL=(1, 2), CORE_ECO=(1, 1))
    content, issued, web_keys, _ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [], custom)
    assert '[칸 수 기준]' in content and '교양(liberal): 최소 1 · 최대 2' in content
    props = generator.output_schema(issued, web_keys, None, custom)['properties']
    arr = lambda block, name: (props[block]['properties'][name]['minItems'], props[block]['properties'][name]['maxItems'])
    assert arr('iap', 'open') == (2, 2), 'open 최소 = 합계 3 - 예정 1, 후보 2개라 최대 2'
    assert arr('iap', 'upcoming') == (1, 1)
    assert arr('core', 'major') == (2, 3) and arr('core', 'liberal') == (1, 2) and arr('core', 'eco') == (1, 1)
    # 후보가 최소보다 적으면 있는 만큼(빈 후보면 0).
    empty = generator.output_schema({}, [], None, custom)['properties']
    assert empty['core']['properties']['major']['minItems'] == 0


def test_validation_trims_to_code_maxima():
    custom = limits(IAP_TOTAL=(0, 3), CORE_TOTAL=(0, 4), CORE_ECO=(0, 1), CORE_LIBERAL=(0, 1))
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [], custom)
    g = generator.groups(issued)
    answer = {'targetRole': '백엔드 개발자', 'targetCompany': '',
              'iap': {'headline': 'h', 'rationale': 'r', 'open': pick(g['open'], 2), 'upcoming': pick(g['upcoming'], 2)},
              'core': {'headline': 'h', 'rationale': 'r', 'enrolled': [], 'major': pick(g['major'], 3),
                       'liberal': pick(g['liberal'], 3), 'eco': pick(g['eco'], 3)},
              'growth': {'headline': 'h', 'rationale': 'r', 'cells': [
                  {'title': '정보처리기사', 'why': '필수', 'priority': 'P0', 'importance': 'REQUIRED', 'sources': []}]}}
    axes = {a['axis']: a['cells'] for a in generator.validate_outcome(answer, issued, web_keys, RESEARCH,
                                                                       '백엔드 개발자', custom)['axes']}
    assert len(axes['IAP']) == 3 and len(axes['CORE']) == 4
    assert sum(c['link']['kind'] == 'ECO_PROGRAM' for c in axes['CORE']) <= 1
    assert sum((c['link'].get('meta') or {}).get('scope') == 'LIBERAL' for c in axes['CORE']) <= 1


def test_admin_saves_limits_with_range_and_sum_checks(client):
    with pool.connection() as conn:
        saved = {r['code']: r['payload'] for r in conn.execute(
            "SELECT code,payload FROM dc.code_item WHERE group_code='ROADMAP_CELL_LIMIT'").fetchall()}
    try:
        items = client.get('/api/v1/system/code-groups/ROADMAP_CELL_LIMIT/items', headers=headers('system-admin')).json()['items']
        assert {i['code'] for i in items} == set(roadmap.CELL_LIMIT_DEFAULTS)
        item = next(i for i in items if i['code'] == 'CORE_ECO')
        body = dict(expectedVersion=item['version'], label=item['label'], sortOrder=item['sort_order'], isActive=True,
                    payload={'min': 1, 'max': 4}, reason='추천 칸 수 조정')
        put = lambda code, payload, b=body: client.put(BASE + code, headers=headers('system-admin'), json={**b, 'payload': payload})
        for bad in ({'min': 3, 'max': 2}, {'min': 0, 'max': 9}, {'min': -1, 'max': 2}, {'min': 1.5, 'max': 2}, {'min': 0}):
            assert put('CORE_ECO', bad).status_code == 422
        assert put('CORE_ECO', body['payload']).status_code == 200
        with pool.connection() as conn:
            assert roadmap.cell_limits(conn)['CORE_ECO'] == {'min': 1, 'max': 4}
        # 세부 최소 합(전공 8 + 이뤄드림 1)이 전체 최대 8을 넘으면 거부.
        major = next(i for i in items if i['code'] == 'CORE_MAJOR')
        mbody = {**body, 'expectedVersion': major['version'], 'label': major['label'], 'sortOrder': major['sort_order']}
        assert put('CORE_MAJOR', {'min': 8, 'max': 8}, mbody).status_code == 422
    finally:
        with pool.connection() as conn:
            for code, payload in saved.items():
                conn.execute("UPDATE dc.code_item SET payload=%s WHERE group_code='ROADMAP_CELL_LIMIT' AND code=%s",
                             (Jsonb(payload), code))

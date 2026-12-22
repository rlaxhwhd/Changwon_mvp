"""로드맵 생성 provider 계약(0034 rev2 §5) — API 경로. 모델·웹은 가짜, 후보는 실제 DB.

생성 산출물은 서버가 발급한 짧은 키로만 연결 칸을 고르고, 규칙 위반은 502 + 기존 계획 불변이다.
함수 단위(입력 투영·스키마·검증·저장·웹조사·잠금 순서)는 test_roadmap_generation_links.py.
"""
import copy
import hashlib
import json

import httpx
import pytest
from pydantic import SecretStr

from app import roadmap_generator as generator
from app import roadmap_web
from app.db import pool
from app.settings import settings
from test_api import headers
from test_programs import new_program
from test_roadmap import care7_request, KEY

RESEARCH = {'queries': 2, 'failedQueries': 0, 'page': None,
            'items': [{'key': 'W1', 'url': 'https://www.q-net.or.kr/info', 'title': '큐넷 시험 일정', 'snippet': '일정'}]}


def outcome(role='Backend engineer'):
    """저장 형식의 산출물(generate_outcome 의 반환 모양). 연결 후보가 없는 학생도 만들 수 있는 최소 계획 —
    IAP·핵심역량 0칸, 성장활동 글 3칸(§3-4 범위 안). 생성 경로를 가짜로 바꾸는 시험이 함께 쓴다."""
    return {'targetRole': role, 'targetCompany': 'Technology', 'axes': [
        {'axis': 'IAP', 'headline': 'IAP plan', 'rationale': 'No open programs', 'cells': []},
        {'axis': 'CORE', 'headline': 'CORE plan', 'rationale': 'No candidates', 'cells': []},
        {'axis': 'GROWTH', 'headline': 'GROWTH plan', 'rationale': 'Based on counseling', 'cells': [
            {'title': f'Growth task {i}', 'priority': 'P1', 'importance': 'IMPORTANT',
             'why': 'Develop skills identified in counseling', 'link': None, 'sources': []} for i in range(3)]}]}


def answer(schema, role='Backend engineer'):
    """요청에 실린 strict 스키마의 enum 에서만 키를 고른 모델 답 — 실제 모델이 스키마를 지킬 때의 모양."""
    props = schema['properties']

    def refs(block, name, n):
        keys = props[block]['properties'][name]['items']['properties']['ref'].get('enum', [])
        return [{'ref': k, 'why': '학생 근거에 맞는 추천', 'priority': 'P1', 'importance': 'IMPORTANT'}
                for k in keys[:min(n, props[block]['properties'][name]['maxItems'])]]
    sources = props['growth']['properties']['cells']['items']['properties']['sources']['items'].get('enum', [])
    return {'targetRole': role, 'targetCompany': '',
            'iap': {'headline': 'IAP', 'rationale': '근거', 'open': refs('iap', 'open', 2), 'upcoming': refs('iap', 'upcoming', 1)},
            'core': {'headline': 'CORE', 'rationale': '근거', 'enrolled': refs('core', 'enrolled', 2),
                     'major': refs('core', 'major', 2), 'liberal': refs('core', 'liberal', 0), 'eco': refs('core', 'eco', 1)},
            'growth': {'headline': 'GROWTH', 'rationale': '근거', 'cells': [
                {'title': '정보처리기사 취득', 'why': '직무 필수 자격', 'priority': 'P0', 'importance': 'REQUIRED',
                 'sources': sources[:1]}]}}


def reply(content):
    return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(content)}}],
                                     'usage': {'prompt_tokens': 1000, 'completion_tokens': 200}})


@pytest.fixture
def web(monkeypatch):
    queries = []

    def research(role, company, dept, grade, year):
        queries.append(roadmap_web.queries(role, company, dept, grade, year))
        return copy.deepcopy(RESEARCH)
    monkeypatch.setattr(generator.roadmap_web, 'research_sync', research)
    return queries


@pytest.fixture
def open_program(client):
    # 마감이 먼 공개 비교과 — 누구에게나 IAP 「신청가능」 후보다(test_programs 와 같은 방식, 정리하지 않는다).
    return new_program(client, title='생성 연결 검증 비교과')


def test_local_rag_sends_reviewed_knowledge_and_records_sources(client, monkeypatch, web, open_program):
    monkeypatch.setattr(settings, 'roadmap_provider', 'local-rag')
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    evidence = [{'id': 'R1', 'title': 'Reviewed policy', 'snippet': 'Three axes', 'version': 'test'}]
    monkeypatch.setattr(generator.rag, 'retrieve_sync', lambda query, kind: evidence)
    real_client = httpx.Client
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        return reply(answer(body['response_format']['json_schema']['schema'], 'Backend engineer'))
    monkeypatch.setattr(generator.httpx, 'Client', lambda **kw: real_client(transport=httpx.MockTransport(handler)))
    assert generator.provider_name() == 'local-rag'
    # chaewon — changwon 은 전체 회귀에서 앞선 시험이 재진단 주기를 열어 둬 생성이 409 로 막힌다(기준선 실패와 같은 원인).
    plan = generate(client, 'chaewon', 'Backend engineer')
    assert plan.status_code in (200, 201), plan.text
    body = calls[0]
    assert len(calls) == 1 and body['reasoning_effort'] == 'none' and body['max_tokens'] == generator.MAX_TOKENS
    assert body['response_format']['json_schema']['strict'] is True
    assert '[검토된 지식]' in body['messages'][1]['content'] and 'R1 Reviewed policy' in body['messages'][1]['content']
    with pool.connection() as conn:
        run = conn.execute('SELECT * FROM dc.ai_run WHERE id=%s', (plan.json()['aiRunId'],)).fetchone()
    assert run['source_ref']['ragUsed'] is True and run['input_snapshot']['ragSources'] == [{'id': 'R1', 'title': 'Reviewed policy'}]
    # 검토된 지식이 없으면 생성하지 않는다(기존 local-rag 계약).
    monkeypatch.setattr(generator.rag, 'retrieve_sync', lambda query, kind: [])
    assert generate(client, 'chaewon', 'Backend engineer').status_code == 502


def generate(client, alias, role, company=None):
    current = client.get(f'/api/v1/students/{alias}/roadmap', headers=headers('career_kim')).json()['roadmap']
    route = 'regenerate' if current else 'generate'
    body = {'counselRequestId': care7_request(alias), 'targetRole': role,
            'expectedRoadmapVersion': current['roadmapVersion'] if current else 0,
            'expectedVersion': current['version'] if current else 0}
    if company:
        body['targetCompany'] = company
    return client.post(f'/api/v1/students/{alias}/roadmap/{route}', headers=KEY('career_kim'), json=body)


def test_job_recommendations_rank_by_fit_without_identity(client, monkeypatch):
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    monkeypatch.setattr(generator.rag, 'retrieve_sync', lambda query, kind: [{'id': 'R1', 'title': 'Criteria', 'snippet': 'fit'}])
    jobs = [{'title': f'Job {i}', 'fit': fit, 'reasons': ['Course evidence', 'Project evidence']}
            for i, fit in enumerate((40, 90, 65, 72, 81))]
    real_client = httpx.Client
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({'jobs': jobs})}}]})
    monkeypatch.setattr(generator.httpx, 'Client', lambda **kw: real_client(transport=httpx.MockTransport(handler)))
    counsel_id = care7_request('changwon')
    with pool.connection() as conn:
        uid = conn.execute("SELECT intg_uid FROM dc.person WHERE alias='changwon'").fetchone()['intg_uid']
        conn.execute('''INSERT INTO dc.growth_entry(id,student_uid,kind_code,title,content) VALUES
          ('test_job_rec_project',%s,'PROJECT','Sensor dashboard','{"role":"backend","stack":"FastAPI"}'),
          ('test_job_rec_cert',%s,'CERTIFICATE','Engineer cert','{"certificateNumber":"SECRET-123"}')''', (uid, uid))
    try:
        path = '/api/v1/students/changwon/roadmap/job-recommendations'
        response = client.post(path, headers=headers('career_kim'), json={'counselRequestId': counsel_id})
        assert response.status_code == 200, response.text
        assert [job['fit'] for job in response.json()['jobs']] == [90, 81, 72, 65, 40]
        sent = calls[0]['messages'][1]['content']
        evidence = json.loads(sent)['studentEvidence']
        assert {row['title'] for row in evidence['growthRecords']} >= {'Sensor dashboard', 'Engineer cert'}
        assert 'SECRET-123' not in sent and uid not in sent and 'changwon' not in sent
        assert calls[0]['response_format']['json_schema']['name'] == 'job_recommendation'
        # 직무 4개만 오면 502 — 형식이 틀린 추천을 화면에 내지 않는다.
        jobs.pop()
        assert client.post(path, headers=headers('career_kim'), json={'counselRequestId': counsel_id}).status_code == 502
        assert client.post(path, headers=headers('chaewon'), json={'counselRequestId': counsel_id}).status_code in (403, 404)
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM dc.growth_entry WHERE id IN ('test_job_rec_project','test_job_rec_cert')")


@pytest.fixture
def provider(monkeypatch, web):
    monkeypatch.setattr(settings, 'roadmap_provider', 'openai-compatible')
    monkeypatch.setattr(settings, 'roadmap_model', 'test-model')
    monkeypatch.setattr(settings, 'roadmap_api_key', SecretStr('test-key'))
    monkeypatch.setattr(settings, 'roadmap_api_key_file', None)
    calls = []
    response = {'edit': None}

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if isinstance(response['edit'], Exception):
            raise response['edit']
        content = answer(body['response_format']['json_schema']['schema'])
        if response['edit']:
            response['edit'](content, body['response_format']['json_schema']['schema'])
        return reply(content)
    monkeypatch.setattr(generator, 'provider_client', lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return calls, response


def test_live_provider_creates_without_fixture_and_records_actual_inputs(client, provider, open_program):
    calls, _ = provider
    # changwon has no roadmapOutcome. Configured provider must work without one.
    capability = client.get('/api/v1/students/changwon/roadmap/generation-capability', headers=headers('career_kim'))
    assert capability.json()['providerSource'] == 'openai-compatible'
    # 앞선 시험이 changwon 로드맵을 50% 넘게 이행시키면 C-CORE 재진단이 자동 승인되고(ensure_progress), 그동안
    # 생성은 RETEST_COUNSEL_REQUIRED 로 막힌다 — 정상 규칙이다. 이 시험의 대상은 공급자라 열린 재진단을 상담사 취소와
    # 같은 값으로 닫고 시작한다.
    with pool.connection() as conn:
        conn.execute('''UPDATE dc.diagnosis_retake SET status='CANCELLED',cancelled_at=clock_timestamp(),
          cancelled_by=(SELECT intg_uid FROM dc.person WHERE alias='career_kim')
          WHERE student_uid=(SELECT intg_uid FROM dc.person WHERE alias='changwon')
            AND (status='APPROVED' OR (status='PENDING' AND source='STUDENT'))''')
    counsel_id = care7_request('changwon')
    current = client.get('/api/v1/students/changwon/roadmap', headers=headers('career_kim')).json()['roadmap']
    route = 'regenerate' if current else 'generate'
    body = {'counselRequestId': counsel_id, 'targetRole': 'Backend engineer',
            'expectedRoadmapVersion': current['roadmapVersion'] if current else 0,
            'expectedVersion': current['version'] if current else 0}
    request_headers = KEY('career_kim')
    path = f'/api/v1/students/changwon/roadmap/{route}'
    response = client.post(path, headers=request_headers, json=body)
    assert response.status_code in (200, 201), response.text
    plan = response.json()
    assert plan['status'] == 'DRAFT'
    cells = {a['axis']: a['cells'] for a in plan['axes']}
    # 0034: IAP·핵심역량은 원천 연결, 성장활동은 글 + 웹 출처. 칸 수는 후보·모델 선택에 따라 가변(§3-4).
    assert 1 <= len(cells['IAP']) <= 5 and len(cells['CORE']) <= 8 and len(cells['GROWTH']) == 1
    assert all(c['link'] and c['link']['kind'] == 'PROGRAM' for c in cells['IAP'])
    with pool.connection() as conn:
        titles = {r['id']: r['title'] for r in conn.execute('SELECT id,title FROM dc.program WHERE id=ANY(%s)',
                                                           ([c['link']['programId'] for c in cells['IAP']],)).fetchall()}
    assert all(c['title'] == titles[c['link']['programId']] for c in cells['IAP']), '연결 칸 제목은 원천 값이다'
    assert cells['GROWTH'][0]['sources'] == [{'url': 'https://www.q-net.or.kr/info', 'title': '큐넷 시험 일정'}]
    assert all(c['status'] == 'TODO' for a in plan['axes'] for c in a['cells'])
    assert len(calls) == 1
    content = calls[0]['messages'][1]['content']
    assert '[IAP 후보 — 드림캐치 비교과 (신청가능/예정)]' in content and 'P01 ' in content
    assert 'roadmapOutcome' not in content and 'studentNo' not in content and 'cert_no' not in content
    with pool.connection() as conn:
        uid = conn.execute("SELECT intg_uid FROM dc.person WHERE alias='changwon'").fetchone()['intg_uid']
        run = conn.execute('SELECT * FROM dc.ai_run WHERE id=%s', (plan['aiRunId'],)).fetchone()
    assert uid not in content
    assert run['model'] == 'test-model' and run['source_ref']['kind'] == 'LLM'
    assert run['source_ref']['promptVersion'] == 'roadmap-v4-cell-limits' and run['source_ref']['promptTokens'] == 1000
    assert set(run['source_ref']['ms']) == {'collect', 'web', 'llm'} and run['source_ref']['web']['results'] == 1
    sent = run['input_snapshot']
    assert sent['keys']['P01']['kind'] == 'PROGRAM' and sent['webSources'][0]['key'] == 'W1'
    assert run['input_hash'] == hashlib.sha256(json.dumps(sent, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    retry = client.post(path, headers=request_headers, json=body)
    assert retry.json() == plan and len(calls) == 1


def bad(kind):
    """모델이 스키마를 어기고 보낸 답(실제 서버가 strict 를 못 지킬 때) — 서버 검증이 막아야 한다."""
    def edit(content, schema):
        props = schema['properties']
        enum = lambda block, name: props[block]['properties'][name]['items']['properties']['ref'].get('enum', [])
        item = lambda ref: {'ref': ref, 'why': '근거', 'priority': 'P1', 'importance': 'IMPORTANT'}
        if kind == 'forged': content['iap']['open'] = [item('P99')]
        if kind == 'upcoming3': content['iap']['upcoming'] = [item(f'P{90 + i}') for i in range(3)]
        if kind == 'enrolled3': content['core']['enrolled'] = [item(f'C{90 + i}') for i in range(3)]
        if kind == 'eco4': content['core']['eco'] = [item(f'E{90 + i}') for i in range(4)]
        if kind == 'core9': content['core']['major'] = [item(f'C{80 + i}') for i in range(9)]
        if kind == 'duplicate': content['iap']['open'] = [item(enum('iap', 'open')[0])] * 2
        if kind == 'role': content['targetRole'] = 'Unrequested role'
        if kind == 'growth0': content['growth']['cells'] = []
    return edit


@pytest.mark.parametrize('invalid', ['forged', 'upcoming3', 'enrolled3', 'eco4', 'core9', 'duplicate'])
def test_out_of_rule_cells_are_dropped_not_failed(client, provider, open_program, invalid):
    # 2026-12-03 사용자 확정: 후보 밖·중복·한도 초과 칸은 그 칸만 버리고 생성은 성공한다(다시 묻지 않는다).
    calls, result = provider
    result['edit'] = bad(invalid)
    response = generate(client, 'chaewon', 'Backend engineer')
    assert response.status_code in (200, 201), response.text
    cells = {a['axis']: a['cells'] for a in response.json()['axes']}
    assert len(cells['IAP']) <= 5 and len(cells['CORE']) <= 8 and 1 <= len(cells['GROWTH']) <= 5
    assert all(c['link'] and c['link']['kind'] == 'PROGRAM' for c in cells['IAP'])
    ids = [c['link']['programId'] for c in cells['IAP']]
    assert len(set(ids)) == len(ids)
    assert len(calls) == 1


@pytest.mark.parametrize('invalid', ['role', 'growth0', 'timeout'])
def test_provider_failure_preserves_existing_plan(client, provider, open_program, invalid):
    calls, result = provider
    result['edit'] = httpx.ReadTimeout('test timeout') if invalid == 'timeout' else bad(invalid)
    before = client.get('/api/v1/students/chaewon/roadmap', headers=headers('career_kim')).json()['roadmap']
    response = generate(client, 'chaewon', 'Backend engineer')
    assert response.status_code == (504 if invalid == 'timeout' else 502), response.text
    after = client.get('/api/v1/students/chaewon/roadmap', headers=headers('career_kim')).json()['roadmap']
    assert (after or {}).get('version') == (before or {}).get('version')
    assert (after or {}).get('axes') == (before or {}).get('axes')
    # 규칙 위반은 위반을 알려 한 번 다시 묻는다(같은 위반이면 둘째도 거부 → 502). 시간 초과는 다시 묻지 않는다.
    assert len(calls) == (1 if invalid == 'timeout' else 2)
    if invalid != 'timeout':
        assert '[재요청]' in calls[1]['messages'][1]['content']


def test_all_web_queries_failing_is_a_whole_failure(client, provider, monkeypatch, open_program):
    calls, _ = provider

    def broken(*args):
        raise roadmap_web.WebResearchFailed('all queries failed')
    monkeypatch.setattr(generator.roadmap_web, 'research_sync', broken)
    before = client.get('/api/v1/students/chaewon/roadmap', headers=headers('career_kim')).json()['roadmap']
    response = generate(client, 'chaewon', 'Backend engineer')
    assert response.status_code == 502 and response.json()['detail']['code'] == 'ROADMAP_WEB_RESEARCH_FAILED'
    after = client.get('/api/v1/students/chaewon/roadmap', headers=headers('career_kim')).json()['roadmap']
    assert (after or {}).get('axes') == (before or {}).get('axes') and calls == []


def test_web_queries_carry_role_and_company_only(client, provider, web, open_program):
    response = generate(client, 'chaewon', 'Backend engineer', company='LG CNS')
    assert response.status_code in (200, 201), response.text
    with pool.connection() as conn:
        person = conn.execute('''SELECT p.intg_uid,p.name,s.student_no FROM dc.person p JOIN dc.student s USING(intg_uid)
          WHERE p.alias='chaewon' ''').fetchone()
    sent = ' '.join(web[-1])
    assert 'Backend engineer' in sent and 'LG CNS' in sent
    assert all(value and value not in sent for value in (person['intg_uid'], person['name'], person['student_no']))


def test_disabled_provider_does_not_adopt_fixture(client, monkeypatch):
    monkeypatch.setattr(settings, 'roadmap_provider', 'disabled')
    capability = client.get('/api/v1/students/jiwoo/roadmap/generation-capability', headers=headers('career_kim'))
    assert capability.json()['canGenerate'] is False


def test_explicit_fixture_provider_is_disabled_in_production(monkeypatch):
    monkeypatch.setattr(settings, 'roadmap_provider', 'fixture')
    monkeypatch.setattr(settings, 'environment', 'production')
    assert generator.provider_name() is None


def test_llm_wait_has_no_open_database_transaction(client, provider, monkeypatch, open_program):
    from psycopg.pq import TransactionStatus
    captured = {}
    original = generator.generation_input
    def inputs(conn, *args):
        captured['conn'] = conn
        return original(conn, *args)
    monkeypatch.setattr(generator, 'generation_input', inputs)
    def handler(request):
        assert captured['conn'].info.transaction_status == TransactionStatus.IDLE
        return reply(answer(json.loads(request.content)['response_format']['json_schema']['schema']))
    monkeypatch.setattr(generator, 'provider_client', lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    response = generate(client, 'chaewon', 'Backend engineer')
    assert response.status_code in (200, 201), response.text

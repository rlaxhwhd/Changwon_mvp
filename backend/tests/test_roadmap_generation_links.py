"""0034 Phase 1-A — 생성 파이프라인(work-order rev2 §5): 입력 투영·발급 키·스키마·서버 검증·저장·웹조사·잠금 순서.

DB 를 쓰는 시험은 한 연결의 트랜잭션 안에서 만들고 끝에 롤백한다. 잠금 순서 시험만 두 연결이 필요해
자기가 만든 학생·비교과를 끝에 지운다. LLM·웹은 모두 가짜다. 학생은 이 시험이 만든 가짜 식별자뿐이다.
"""
import asyncio
from datetime import date, datetime, timedelta
import re
import threading
import uuid
from zoneinfo import ZoneInfo

from fastapi import HTTPException
import psycopg
from psycopg.rows import dict_row
import pytest

from app import chatbot_web, roadmap, roadmap_web
from app import roadmap_candidates as rc
from app import roadmap_generator as generator
from app.settings import settings
from test_roadmap_candidates import eco_topic, insert, lecture, student as academic_student, subject, sugang
from test_roadmap_links_schema import new_program, new_student

SEOUL = ZoneInfo('Asia/Seoul')
NOW = datetime(2031, 4, 15, 12, 0, tzinfo=SEOUL)


@pytest.fixture
def db():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


# ── 순수 입력: 후보·웹조사·학생 근거 ────────────────────────────────────────

def program_c(ref, upcoming=False, title=None):
    return {'kind': 'PROGRAM', 'ref': ref, 'title': title or '비교과 ' + ref, 'rank': 1,
            'meta': {'category': 'CAREER', 'careMatch': False, 'upcoming': upcoming,
                     'applyStart': date(2031, 5 if upcoming else 4, 1), 'applyEnd': date(2031, 5, 30)}}


def course_c(ref, state='OPEN', scope='MAJOR', goal='데이터 구조를 설계하고 구현하는 능력을 기른다', name=None):
    return {'kind': 'COURSE', 'ref': ref, 'title': name or '과목 ' + ref, 'rank': 1,
            'meta': {'curiNum': ref, 'term': '2031-1' if state == 'ENROLLED' else '2031-2', 'courseState': state,
                     'scope': scope, 'comdivCode': 'I1' if scope != 'LIBERAL' else '10',
                     'comdivLabel': '전공필수' if scope != 'LIBERAL' else '교양', 'credits': 3.0,
                     'openDeptCode': 'D1', 'required': scope == 'MAJOR', 'goal': goal if scope != 'LIBERAL' else None}}


def eco_c(program_id, topic_id=0):
    return {'kind': 'ECO_PROGRAM', 'ref': f'{program_id}:{topic_id}', 'title': f'이뤄드림 {program_id}', 'rank': 1,
            'meta': {'programId': program_id, 'topicId': topic_id, 'programName': f'이뤄드림 {program_id}',
                     'topicName': f'이뤄드림 {program_id}', 'category1': '취업', 'category2': '캠프',
                     'signinStart': datetime(2031, 4, 1), 'signinEnd': datetime(2031, 4, 20, 18),
                     'url': None, 'essentialSkills': '협업 · 문제해결'}}


def candidates():
    return {'PROGRAM': [program_c('p1'), program_c('p2'), program_c('p3', True), program_c('p4', True),
                        program_c('p5', True)],
            'COURSE': [course_c('E1', 'ENROLLED'), course_c('E2', 'ENROLLED'), course_c('E3', 'ENROLLED'),
                       *[course_c(f'M{i}') for i in range(10)],
                       *[course_c(f'L{i}', scope='LIBERAL') for i in range(5)]],
            'ECO_PROGRAM': [eco_c(900 + i) for i in range(5)]}


RESEARCH = {'queries': 2, 'failedQueries': 0, 'page': {'key': 'W1', 'url': 'https://www.q-net.or.kr/a', 'text': '시험 일정 본문'},
            'items': [{'key': 'W1', 'url': 'https://www.q-net.or.kr/a', 'title': '큐넷 시험 일정', 'snippet': '정보처리기사'},
                      {'key': 'W2', 'url': 'https://example.com/b', 'title': '채용 요건', 'snippet': '백엔드 신입 요건'}]}

SNAPSHOT = {'student': {'major': '컴퓨터공학과', 'secondMajor': None, 'grade': 3, 'gpa': 3.5},
            'targetRole': '백엔드 개발자', 'targetCompany': '', 'typeContext': {}, 'counsel': {'topic': '상담', 'record': None},
            'certificates': [], 'jobInterests': [], 'diagnosisComments': [], 'diagnoses': [],
            'courses': [{'name': '자료구조', 'term': '2030-2', 'comdiv': '전공필수', 'state': 'PASSED'}]}


def pick(keys, n):
    return [{'ref': k, 'why': f'{k} 학생 근거에 맞는 추천', 'priority': 'P1', 'importance': 'IMPORTANT'} for k in keys[:n]]


def good_answer(issued, web_keys, role='백엔드 개발자'):
    g = generator.groups(issued)
    return {'targetRole': role, 'targetCompany': '',
            'iap': {'headline': 'IAP', 'rationale': '근거', 'open': pick(g['open'], 2), 'upcoming': pick(g['upcoming'], 2)},
            'core': {'headline': 'CORE', 'rationale': '근거', 'enrolled': pick(g['enrolled'], 2),
                     'major': pick(g['major'], 3), 'liberal': [], 'eco': pick(g['eco'], 3)},
            'growth': {'headline': 'GROWTH', 'rationale': '근거', 'cells': [
                {'title': '정보처리기사 취득', 'why': '직무 필수 자격', 'priority': 'P0', 'importance': 'REQUIRED',
                 'sources': web_keys[:1]},
                {'title': '포트폴리오 정리', 'why': '실무 근거', 'priority': 'P1', 'importance': 'IMPORTANT', 'sources': []}]}}


def test_input_issues_short_keys_and_projects_lines():
    content, issued, web_keys, sizing = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [])
    assert [k for k in issued if k[0] == 'P'] == ['P01', 'P02', 'P03', 'P04', 'P05']
    assert [k for k in issued if k[0] == 'E'] == ['E01', 'E02', 'E03', 'E04', 'E05']
    assert len([k for k in issued if k[0] == 'C']) == 18 and web_keys == ['W1', 'W2']
    assert 'P01 비교과 p1 · CAREER · 신청 04-01~05-30 · 신청가능' in content
    assert 'P03 비교과 p3 · CAREER · 신청 05-01~05-30 · 예정' in content
    assert 'E01 이뤄드림 900 · 취업/캠프 · 마감 04-20 · 필수역량 협업 · 문제해결' in content
    major = next(line for line in content.splitlines() if line.startswith('C04 '))
    assert '학습목표' in major and '수강 중' not in major
    liberal = next(line for line in content.splitlines() if '교양' in line and line.startswith('C1'))
    assert '학습목표' not in liberal, '교양은 이름만 보낸다(§5-3)'
    assert '[W1 공식 페이지 본문]' in content and 'https://example.com/b' in content
    # 서버 원천 id(p1·900:0)는 모델에 보내지 않는다 — 짧은 키만.
    assert '900:0' not in content and sizing['chars'] == len(content) <= generator.INPUT_LIMIT
    assert sizing['trimmed'] == []


def test_input_is_trimmed_in_order_and_never_rejected():
    many = candidates()
    many['COURSE'] = ([course_c(f'M{i}', goal='목표' * 40) for i in range(40)]
                      + [course_c(f'L{i}', scope='LIBERAL', name='교양 과목 이름 ' + 'ㄱ' * 120) for i in range(120)])
    evidence = [{'id': 'R1', 'title': '검토 지식', 'snippet': 'ㄴ' * 3000}]
    content, issued, _, sizing = generator.build_input(SNAPSHOT, many, RESEARCH, evidence)
    assert len(content) <= generator.INPUT_LIMIT
    # 교양 꼬리가 먼저다. 검토된 지식·전공 학습목표·공식 페이지는 아직 남는다.
    assert sizing['trimmed'] == ['liberal']
    assert '[검토된 지식]' in content and '학습목표' in content and '공식 페이지 본문' in content
    kept = sum(1 for k in issued if k[0] == 'C')
    assert generator.MAJOR_KEYS < kept < generator.MAJOR_KEYS + generator.LIBERAL_KEYS, '보낸 교양만 발급표에 남는다'
    # 전공 줄만으로도 넘치면 학습목표·공식 페이지까지 덜어 내고, 그래도 422 를 내지 않는다.
    many['COURSE'] = [course_c(f'M{i}', name='전공 ' + 'ㄷ' * 600) for i in range(40)]
    content, issued, _, sizing = generator.build_input(SNAPSHOT, many, RESEARCH, evidence)
    assert {'rag', 'goals', 'page'} <= set(sizing['trimmed']) and '공식 페이지 본문' not in content
    assert len([k for k in issued if k[0] == 'C']) == generator.MAJOR_KEYS


def test_schema_allows_only_issued_keys():
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [])
    schema = generator.output_schema(issued, web_keys)
    props = schema['properties']
    ref = lambda block, name: props[block]['properties'][name]
    assert ref('iap', 'open')['items']['properties']['ref']['enum'] == ['P01', 'P02']
    assert ref('iap', 'upcoming')['items']['properties']['ref']['enum'] == ['P03', 'P04', 'P05']
    # 상한 = min(축 한도, 후보 수) — 후보보다 큰 상한은 같은 키 되풀이를 부른다.
    cap = lambda block, name, limit: min(limit, len(ref(block, name)['items']['properties']['ref']['enum']))
    assert (ref('iap', 'open')['maxItems'], ref('iap', 'upcoming')['maxItems']) == (2, 2)
    assert ref('core', 'enrolled')['items']['properties']['ref']['enum'] == ['C01', 'C02', 'C03']
    assert (ref('core', 'enrolled')['maxItems'], ref('core', 'major')['maxItems'], ref('core', 'liberal')['maxItems'],
            ref('core', 'eco')['maxItems']) == (2, cap('core', 'major', 8), cap('core', 'liberal', 8), cap('core', 'eco', 3))
    cells = ref('growth', 'cells')
    assert (cells['minItems'], cells['maxItems']) == (1, 5)
    assert cells['items']['properties']['sources']['items']['enum'] == ['W1', 'W2']
    assert schema['additionalProperties'] is False and 'title' not in ref('iap', 'open')['items']['properties']
    # 후보가 없는 배열은 maxItems 0 — 빈 enum 은 만들지 않는다.
    empty = generator.output_schema({}, [])
    for block, name in (('iap', 'open'), ('iap', 'upcoming'), ('core', 'enrolled'), ('core', 'major'), ('core', 'liberal'), ('core', 'eco')):
        assert empty['properties'][block]['properties'][name]['maxItems'] == 0
        assert 'enum' not in empty['properties'][block]['properties'][name]['items']['properties']['ref']
    assert empty['properties']['growth']['properties']['cells']['items']['properties']['sources']['maxItems'] == 0
    # 목표 직무는 상담사 입력값 하나만 허용 — 모델이 띄어쓰기를 바꿔 쓰면 전체가 502 였다(로컬 검증 2026-12-03).
    assert generator.output_schema(issued, web_keys, '반도체 소재 연구원')['properties']['targetRole']['enum'] == ['반도체 소재 연구원']
    assert 'enum' not in schema['properties']['targetRole']


def test_valid_answer_maps_keys_back_to_candidates_and_sources():
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [])
    outcome = generator.validate_outcome(good_answer(issued, web_keys), issued, web_keys, RESEARCH, '백엔드 개발자')
    axes = {a['axis']: a['cells'] for a in outcome['axes']}
    assert [c['link']['ref'] for c in axes['IAP']] == ['p1', 'p2', 'p3', 'p4']
    assert [c['link']['ref'] for c in axes['CORE']][:2] == ['E1', 'E2'] and len(axes['CORE']) == 8
    assert axes['GROWTH'][0]['sources'] == [{'url': 'https://www.q-net.or.kr/a', 'title': '큐넷 시험 일정'}]
    assert axes['GROWTH'][0]['link'] is None and axes['GROWTH'][1]['sources'] == []


def mutate(kind, answer, issued):
    g = generator.groups(issued)
    if kind == 'forged': answer['iap']['open'][0]['ref'] = 'P99'
    if kind == 'upcoming3': answer['iap']['upcoming'] = pick(g['upcoming'], 3)
    if kind == 'enrolled3': answer['core']['enrolled'] = pick(g['enrolled'], 3)
    if kind == 'eco4': answer['core']['eco'] = pick(g['eco'], 4)
    if kind == 'courses9': answer['core']['major'] = pick(g['major'], 9)
    if kind == 'core9': answer['core'].update(enrolled=pick(g['enrolled'], 2), major=pick(g['major'], 4),
                                              eco=pick(g['eco'], 3))
    if kind == 'duplicate': answer['iap']['open'] = pick(g['open'], 1) * 2
    if kind == 'cross': answer['iap']['open'] = pick(g['upcoming'], 1)
    if kind == 'role': answer['targetRole'] = '요청하지 않은 직무'
    if kind == 'growth0': answer['growth']['cells'] = []
    if kind == 'growth6': answer['growth']['cells'] = answer['growth']['cells'] * 3
    if kind == 'source': answer['growth']['cells'][0]['sources'] = ['W9']
    if kind == 'long': answer['growth']['cells'][0]['title'] = '가' * (generator.GROWTH_TITLE_MAX + 1)
    if kind == 'extra': answer['iap']['open'][0]['title'] = '모델이 만든 제목'
    return answer


@pytest.mark.parametrize('kind', ['role', 'growth0', 'long', 'extra'])
def test_broken_answers_are_rejected(kind):
    # 응답 형식이 깨졌거나(키·길이·목표 직무) 성장활동이 0칸이면 전체 실패(Q9).
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [])
    answer = mutate(kind, good_answer(issued, web_keys), issued)
    with pytest.raises(ValueError):
        generator.validate_outcome(answer, issued, web_keys, RESEARCH, '백엔드 개발자')


@pytest.mark.parametrize('kind', ['forged', 'upcoming3', 'enrolled3', 'eco4', 'courses9', 'core9', 'duplicate',
                                  'cross', 'growth6', 'source'])
def test_out_of_rule_cells_are_dropped(kind):
    # 2026-12-03 사용자 확정: 후보 밖·중복·한도 초과는 실패가 아니라 그 칸만 버리고, 넘치면 우선순위 높은 칸부터 남긴다.
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [])
    answer = mutate(kind, good_answer(issued, web_keys), issued)
    outcome = generator.validate_outcome(answer, issued, web_keys, RESEARCH, '백엔드 개발자')
    axes = {a['axis']: a['cells'] for a in outcome['axes']}
    refs = lambda axis: [c['link']['ref'] for c in axes[axis]]
    meta = lambda axis: [c['link'].get('meta') or {} for c in axes[axis]]
    issued_refs = {str(c['ref']) for c in issued.values()}
    # 남은 칸은 모두 발급 후보이고, 같은 실물은 한 번만, 한도 안이다.
    for axis in ('IAP', 'CORE'):
        assert all(str(r) in issued_refs for r in refs(axis)) and len(set(refs(axis))) == len(refs(axis))
    assert len(axes['IAP']) <= 5 and sum(1 for m in meta('IAP') if m.get('upcoming')) <= 2
    assert len(axes['CORE']) <= 8 and sum(1 for m in meta('CORE') if m.get('courseState') == 'ENROLLED') <= 2
    assert sum(1 for c in axes['CORE'] if c['link']['kind'] == 'ECO_PROGRAM') <= 3
    assert 1 <= len(axes['GROWTH']) <= 5 and len({c['title'] for c in axes['GROWTH']}) == len(axes['GROWTH'])
    if kind == 'forged':       # 발급하지 않은 키(P99)는 그 칸만 빠진다
        assert len(axes['IAP']) == len(good_answer(issued, web_keys)['iap']['open']) - 1 + \
            len(good_answer(issued, web_keys)['iap']['upcoming'])
    if kind == 'source':       # 웹조사 밖 출처는 버린다
        assert all(s['url'] != 'W9' for c in axes['GROWTH'] for s in c['sources'])


# ── 저장(write_plan_body): 원천 제목·연결 열·스냅샷·만료·보류 ────────────────────

def draft(db, uid):
    db.execute('''INSERT INTO dc.roadmap(student_uid,target_role,target_company,status_code)
      VALUES(%s,'백엔드 개발자','{}','DRAFT')''', (uid,))


def source(iap=(), core=(), growth=None):
    def cells(rows):
        return [generator.linked_cell(c, '추천 이유') for c in rows]
    return {'axes': [{'axis': 'IAP', 'headline': 'h', 'rationale': 'r', 'cells': cells(iap)},
                     {'axis': 'CORE', 'headline': 'h', 'rationale': 'r', 'cells': cells(core)},
                     {'axis': 'GROWTH', 'headline': 'h', 'rationale': 'r', 'cells': growth if growth is not None else [
                         {'title': '정보처리기사', 'priority': 'P0', 'importance': 'REQUIRED', 'why': '필수 자격',
                          'link': None, 'sources': [{'url': 'https://www.q-net.or.kr/a', 'title': '큐넷'}]}]}]}


def test_write_plan_body_stores_source_titles_links_and_hold(db):
    uid = new_student(db)
    draft(db, uid)
    plain = new_program(db, apply_start=date(2031, 4, 1), apply_end=date(2031, 4, 30), title='원천 비교과')
    held = new_program(db, apply_start=date(2031, 4, 1), apply_end=date(2031, 4, 30))
    db.execute("INSERT INTO dc.program_apply(program_id,student_uid,applied_at,snapshot) VALUES(%s,%s,now(),'{}')",
               (held, uid))
    curi = 'RG' + uuid.uuid4().hex[:6].upper()
    subject(db, curi, '원천 과목명')
    eco_id = 600000000 + int(uuid.uuid4().int % 1000000) * 10
    eco_topic(db, eco_id, application_url='https://apply.test/eco', signin_end_date=datetime(2031, 4, 20, 18))
    llm_titled = [{**program_c(plain), 'title': '모델이 바꾼 제목'}, program_c(held)]
    course = {**course_c(curi), 'title': '모델이 바꾼 과목'}
    roadmap.write_plan_body(db, source(llm_titled, [course, eco_c(eco_id)]), uid, {}, NOW)
    rows = {r['program_id'] or r['course_curi_num'] or r['eco_program_id'] or r['axis']: r for r in db.execute(
        'SELECT * FROM dc.roadmap_item WHERE student_uid=%s ORDER BY axis,position', (uid,)).fetchall()}
    first = rows[plain]
    assert first['title'] == '원천 비교과' and first['link_kind'] == 'PROGRAM' and first['entry'] == 'RECOMMEND'
    assert first['expires_at'] == datetime(2031, 5, 1, tzinfo=SEOUL), '마지막 신청 마감 다음 날 00:00 KST'
    assert first['link_snapshot']['title'] == '원천 비교과' and first['origin_code'] == 'BASE'
    assert rows[held]['expires_at'] is None, '활성 신청이 있으면 만료를 보류한다'
    assert rows[curi]['title'] == '원천 과목명' and rows[curi]['entry'] == 'NONE' and rows[curi]['expires_at'] is None
    assert (rows[curi]['course_term'], rows[curi]['course_state']) == ('2031-2', 'OPEN')
    assert rows[curi]['link_snapshot']['comdivLabel'] == '전공필수'
    eco = rows[eco_id]
    assert eco['link_url'] == 'https://apply.test/eco' and eco['eco_topic_id'] == 0
    assert eco['expires_at'] == datetime(2031, 4, 21, tzinfo=SEOUL)
    growth = rows['GROWTH']
    assert growth['link_kind'] is None and growth['source_refs'] == [{'url': 'https://www.q-net.or.kr/a', 'title': '큐넷'}]
    assert all(r['status'] == 'TODO' for r in rows.values())
    assert [r['position'] for r in db.execute('''SELECT position FROM dc.roadmap_item
      WHERE student_uid=%s AND axis='IAP' ORDER BY position''', (uid,)).fetchall()] == [1, 2]


def test_write_plan_body_refuses_text_links_counts_and_missing_targets(db):
    uid = new_student(db)
    draft(db, uid)
    pid = new_program(db, apply_end=date(2031, 4, 30))
    text_iap = source()
    text_iap['axes'][0]['cells'] = [{'title': '글 칸', 'priority': 'P1', 'importance': 'IMPORTANT', 'why': 'x',
                                     'link': None, 'sources': []}]
    cases = [(text_iap, 'LINK_REQUIRED'), (source(growth=[]), 'INVALID_AXIS_COUNT'),
             (source([program_c(pid)] * 6), 'INVALID_AXIS_COUNT'),
             (source([program_c('rlp_does_not_exist')]), 'LINK_TARGET_GONE')]
    for body, code in cases:
        with pytest.raises(HTTPException) as error:
            with db.transaction():
                roadmap.write_plan_body(db, body, uid, {}, NOW)
        assert error.value.detail['code'] == code, code


# ── 웹조사: 검색어·부분 실패·전체 실패 ─────────────────────────────────────

def test_web_queries_carry_only_role_company_and_department():
    texts = roadmap_web.queries('백엔드 개발자', 'LG CNS', '컴퓨터공학과', 3, 2031)
    assert texts == ['백엔드 개발자 신입 채용 필수 역량 자격증', '백엔드 개발자 관련 자격증 시험 일정 2031',
                     'LG CNS 백엔드 개발자 채용 요건']
    assert roadmap_web.queries('', '', '컴퓨터공학과', 3, 2031)[0].startswith('컴퓨터공학과 전공')
    # 학번·전화 같은 숫자열이 섞이면 그 질의는 외부로 나가지 않는다 — 남는 질의가 없으면 실패.
    leaked = roadmap_web.queries('백엔드 개발자', '20262324 회사', '', 3, 2031)
    assert not any(re.search(r'\d{8}', q) for q in leaked) and len(leaked) == 2
    with pytest.raises(roadmap_web.WebResearchFailed):
        roadmap_web.queries('개발자 010-1234-5678', '', '', 3, 2031)
    with pytest.raises(roadmap_web.WebResearchFailed):
        roadmap_web.queries('', '', '', 3, 2031)


def fake_web(monkeypatch, fail=(), delay=0.0):
    sent = []

    async def search(query):
        sent.append(query)
        n = len(sent)
        await asyncio.sleep(delay)
        if any(word in query for word in fail):
            raise chatbot_web.WebToolError('검색 결과 없음')
        return [{'url': f'https://www.q-net.or.kr/{n}', 'title': '큐넷', 'snippet': '일정 ' * 200},
                {'url': f'https://example.com/{n}', 'title': '채용', 'snippet': '요건'}]

    async def fetch(url):
        return '본문' * 2000
    monkeypatch.setattr(chatbot_web, 'search_web', search)
    monkeypatch.setattr(chatbot_web, 'fetch_public_page', fetch)
    return sent


def test_research_allows_partial_failure_and_reads_one_official_page(monkeypatch):
    sent = fake_web(monkeypatch, fail=('일정',))
    result = roadmap_web.research_sync('백엔드 개발자', 'LG CNS', '컴퓨터공학과', 3, 2031)
    assert len(sent) == 3 and result['queries'] == 3 and result['failedQueries'] == 1
    assert [i['key'] for i in result['items']] == ['W1', 'W2', 'W3', 'W4']
    assert all(len(i['snippet']) <= 250 for i in result['items'])
    assert result['page']['key'] == 'W1' and len(result['page']['text']) == roadmap_web.PAGE_CHARS


def test_research_fails_when_every_query_fails_or_times_out(monkeypatch):
    fake_web(monkeypatch, fail=('채용', '일정'))
    with pytest.raises(roadmap_web.WebResearchFailed):
        roadmap_web.research_sync('백엔드 개발자', '', '컴퓨터공학과', 3, 2031)
    fake_web(monkeypatch, delay=5)
    with pytest.raises(roadmap_web.WebResearchFailed):
        roadmap_web.research_sync('백엔드 개발자', '', '컴퓨터공학과', 3, 2031, wall=0.2)


# ── 학생 근거: 과목별 성적·평점을 보내지 않는다 ─────────────────────────────

def test_course_history_has_no_grades(db):
    uid = academic_student(db, grade='3')
    tag = 'RH' + uuid.uuid4().hex[:4].upper()
    for name, title in (('P', '이수 과목'), ('E', '수강 중 과목'), ('F', '재수강 과목')):
        subject(db, tag + name, title)
    sugang(db, uid, tag + 'P', '2030', '2', 'Y', grade='1')
    sugang(db, uid, tag + 'E', '2031', '1', None)
    sugang(db, uid, tag + 'F', '2030', '1', 'N', grade='9')
    rows = generator.academic_courses(db, uid, NOW)
    assert {r['name']: r['state'] for r in rows} == {'이수 과목': 'PASSED', '수강 중 과목': 'ENROLLED'}
    assert all(set(r) == {'name', 'term', 'comdiv', 'state'} for r in rows)


# ── 생성 산출물 한 벌(가짜 LLM·웹, 같은 연결) ──────────────────────────────

def test_generate_outcome_issues_keys_calls_model_once_and_records_no_personal_values(db, monkeypatch):
    now = db.execute('SELECT now() AS t').fetchone()['t']
    (cy, cs), (ny, ns) = rc.terms(now)
    uid = academic_student(db, grade='3')
    person = db.execute('''SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid)
      WHERE s.intg_uid=%s''', (uid,)).fetchone()
    tag = 'RO' + uuid.uuid4().hex[:4].upper()
    subject(db, tag + 'A', '생성 전공 과목')
    lecture(db, tag + 'A', str(ny), str(ns), 'I1', 'RLD1')
    subject(db, tag + 'E', '생성 수강 과목')
    lecture(db, tag + 'E', str(cy), str(cs), 'J1', 'RLD1')
    sugang(db, uid, tag + 'E', str(cy), str(cs), None, comdiv='J1')
    today = now.astimezone(SEOUL).date()
    # 유형 일치·이른 시작일 = 후보 1순위 — 다른 시험이 만든 공개 비교과가 많아도 상위 20개 발급 안에 든다.
    pid = new_program(db, apply_start=date(2001, 1, 1), apply_end=today + timedelta(days=10),
                      status_code='RECRUITING', title='생성 비교과', care_types=['T2'])
    eco_id = 500000000 + int(uuid.uuid4().int % 1000000) * 10
    eco_topic(db, eco_id, signin_start_date=datetime.now(), signin_end_date=datetime.now() + timedelta(days=5))
    monkeypatch.setattr(generator, 'provider_name', lambda: 'openai-compatible')
    monkeypatch.setattr(generator, 'available', lambda student: True)
    monkeypatch.setattr(generator.roadmap_web, 'research_sync', lambda *args: RESEARCH)
    calls = []

    def model(provider, content, schema, timeout=None):
        calls.append((content, schema))
        props = schema['properties']
        refs = lambda block, name: props[block]['properties'][name]['items']['properties']['ref'].get('enum', [])
        issued = dict(open=refs('iap', 'open'), enrolled=refs('core', 'enrolled'), major=refs('core', 'major'),
                      eco=refs('core', 'eco'))
        names = ('생성 전공 과목', '생성 수강 과목', '생성 비교과', f'이뤄드림 {eco_id}')
        mine = {line.split(' ', 1)[0] for line in content.splitlines() if any(name in line for name in names)}
        return ({'targetRole': '백엔드 개발자', 'targetCompany': '',
                 'iap': {'headline': 'h', 'rationale': 'r', 'upcoming': [],
                         'open': pick([k for k in issued['open'] if k in mine], 1)},
                 'core': {'headline': 'h', 'rationale': 'r', 'enrolled': pick([k for k in issued['enrolled'] if k in mine], 1),
                          'major': pick([k for k in issued['major'] if k in mine], 1), 'liberal': [],
                          'eco': pick([k for k in issued['eco'] if k in mine], 1)},
                 'growth': {'headline': 'h', 'rationale': 'r', 'cells': [
                     {'title': '정보처리기사', 'why': '필수', 'priority': 'P0', 'importance': 'REQUIRED', 'sources': ['W1']}]}},
                {'promptTokens': 1200, 'completionTokens': 300})
    monkeypatch.setattr(generator, 'call_model', model)
    out = generator.generate_outcome(db, person, {'id': 'no-counsel', 'topic': '상담'}, '백엔드 개발자')
    assert len(calls) == 1
    content = calls[0][0]
    assert uid not in content and 'Candidate test' not in content
    assert '"gpa":' in content, '학사 누적 평점 1개만 보낸다'
    assert not re.search(r'"(grade|gpa|score)":', content.split('"courses"', 1)[1].split(']', 1)[0]), \
        '수강 이력에 과목별 성적·평점이 없다'
    picked = {c['link']['ref'] if c['link'] else c['title'] for a in out['axes'] for c in a['cells']}
    assert picked == {pid, tag + 'A', tag + 'E', f'{eco_id}:0', '정보처리기사'}
    assert out['_source']['promptVersion'] == 'roadmap-v5-skill-gap' and out['_source']['webUsed'] is True
    assert set(out['_source']['ms']) == {'collect', 'web', 'llm'} and out['_source']['promptTokens'] == 1200
    assert out['_source']['candidates']['PROGRAM'] >= 1
    assert out['_input']['keys'] and all(set(v) == {'kind', 'ref'} for v in out['_input']['keys'].values())
    assert out['_input']['cellLimits'] == roadmap.default_cell_limits()
    assert out['_input']['webSources'][0]['url'] == 'https://www.q-net.or.kr/a'
    # _source 에는 건수·토큰·ms 만 — 학생 값·검색어·URL 이 없다.
    assert uid not in str(out['_source']) and 'q-net' not in str(out['_source'])
    # 같은 산출물이 그대로 저장된다(원천 제목).
    draft(db, uid)
    roadmap.write_plan_body(db, out, uid, {}, out['_asOf'])
    titles = {r['title'] for r in db.execute('SELECT title FROM dc.roadmap_item WHERE student_uid=%s', (uid,)).fetchall()}
    assert {'생성 비교과', '생성 전공 과목', '생성 수강 과목', '정보처리기사'} <= titles


def growth_only(cells, why='근거 {n}'):
    empty = {'headline': 'h', 'rationale': 'r'}
    return ({'targetRole': '백엔드 개발자', 'targetCompany': '',
             'iap': {**empty, 'open': [], 'upcoming': []},
             'core': {**empty, 'enrolled': [], 'major': [], 'liberal': [], 'eco': []},
             'growth': {**empty, 'cells': [{'title': f'역량 {n}', 'why': why.format(n=n), 'priority': 'P1',
                                            'importance': 'IMPORTANT', 'sources': []} for n in range(cells)]}},
            {'promptTokens': 100, 'completionTokens': 50})


@pytest.mark.parametrize('second_cells, ok', [(2, True), (0, False)])
def test_rule_violation_is_asked_again_once(db, monkeypatch, second_cells, ok):
    # 버려서 해결할 수 없는 위반(성장활동 0칸 등)이면 위반을 알려 한 번만 다시 묻는다. 둘째도 어기면 전체 실패(Q9).
    uid = academic_student(db, grade='3')
    person = db.execute('''SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid)
      WHERE s.intg_uid=%s''', (uid,)).fetchone()
    monkeypatch.setattr(generator, 'provider_name', lambda: 'openai-compatible')
    monkeypatch.setattr(generator, 'available', lambda student: True)
    monkeypatch.setattr(generator.roadmap_web, 'research_sync', lambda *args: RESEARCH)
    calls = []

    def model(provider, content, schema, timeout=generator.LLM_TIMEOUT):
        calls.append(content)
        return growth_only(0 if len(calls) == 1 else second_cells)    # 성장활동 0칸 = 1~5 위반
    monkeypatch.setattr(generator, 'call_model', model)
    if ok:
        out = generator.generate_outcome(db, person, {'id': 'no-counsel', 'topic': '상담'}, '백엔드 개발자')
        growth = next(a for a in out['axes'] if a['axis'] == 'GROWTH')
        assert len(growth['cells']) == 2 and out['_source']['attempts'] == 2
        assert out['_source']['promptTokens'] == 200, '두 번의 토큰을 더해 남긴다'
    else:
        with pytest.raises(HTTPException) as error:
            generator.generate_outcome(db, person, {'id': 'no-counsel', 'topic': '상담'}, '백엔드 개발자')
        assert error.value.status_code == 502
    assert len(calls) == 2 and '[재요청]' not in calls[0] and '[재요청]' in calls[1]


@pytest.mark.parametrize('second_cells, whys', [(3, {'새 이유 0', '새 이유 1', '새 이유 2'}), (0, {'근거'})])
def test_repeated_reasons_are_asked_again_and_a_broken_retry_keeps_the_first(db, monkeypatch, second_cells, whys):
    uid = academic_student(db, grade='3')
    person = db.execute('''SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid)
      WHERE s.intg_uid=%s''', (uid,)).fetchone()
    monkeypatch.setattr(generator, 'provider_name', lambda: 'openai-compatible')
    monkeypatch.setattr(generator, 'available', lambda student: True)
    monkeypatch.setattr(generator.roadmap_web, 'research_sync', lambda *args: RESEARCH)
    calls = []

    def model(provider, content, schema, timeout=None):
        calls.append(content)
        data, usage = growth_only(2, '근거') if len(calls) == 1 else growth_only(second_cells, '새 이유 {n}')
        return data, usage
    monkeypatch.setattr(generator, 'call_model', model)
    out = generator.generate_outcome(db, person, {'id': 'no-counsel', 'topic': '상담'}, '백엔드 개발자')
    growth = next(a for a in out['axes'] if a['axis'] == 'GROWTH')
    assert len(calls) == 2 and {c['why'] for c in growth['cells']} == whys


def test_blocked_web_search_still_makes_a_marked_roadmap(db, monkeypatch):
    uid = academic_student(db, grade='3')
    person = db.execute('''SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid)
      WHERE s.intg_uid=%s''', (uid,)).fetchone()
    monkeypatch.setattr(generator, 'provider_name', lambda: 'openai-compatible')
    monkeypatch.setattr(generator, 'available', lambda student: True)

    def broken(*args):
        raise roadmap_web.WebResearchFailed('all queries failed')
    monkeypatch.setattr(generator.roadmap_web, 'research_sync', broken)
    asked = []

    def model(provider, content, schema, timeout=None):
        asked.append(content)
        data, usage = growth_only(2, '이유 {n}')
        data['growth']['cells'][0]['title'] = '정보처리기사 자격증'
        return data, usage
    monkeypatch.setattr(generator, 'call_model', model)
    out = generator.generate_outcome(db, person, {'id': 'no-counsel', 'topic': '상담'}, '백엔드 개발자')
    growth = next(a for a in out['axes'] if a['axis'] == 'GROWTH')
    assert '[웹조사 없음]' in asked[0] and out['_source']['webUsed'] is False and out['_input']['webSources'] == []
    assert growth['headline'].startswith('웹 검색 없이 작성')
    assert [c['why'] for c in growth['cells']] == ['[확인 필요] 이유 0', '이유 1'] and all(c['sources'] == [] for c in growth['cells'])


# ── 잠금 순서: 신청이 program 행을 쥐고 있으면 생성은 기다렸다가 보류를 반영한다 ────────────

def test_generation_waits_for_inflight_application_and_records_hold():
    kwargs = dict(settings.connection_kwargs(), row_factory=dict_row)
    with psycopg.connect(**kwargs, autocommit=True) as setup:
        uid = new_student(setup)
        pid = new_program(setup, apply_start=date(2031, 4, 1), apply_end=date(2031, 4, 30), title='경쟁 비교과')
    result = {}
    try:
        with psycopg.connect(**kwargs) as applier, psycopg.connect(**kwargs) as writer:
            applier.execute('SELECT id FROM dc.program WHERE id=%s FOR UPDATE', (pid,))
            applier.execute('''INSERT INTO dc.program_apply(program_id,student_uid,applied_at,snapshot)
              VALUES(%s,%s,now(),'{}')''', (pid, uid))

            def generate():
                try:
                    roadmap.lock_link_parents(writer, [pid])          # generate()·regenerate() 와 같은 순서
                    draft(writer, uid)
                    roadmap.write_plan_body(writer, source([program_c(pid)]), uid, {}, NOW)
                    result['expires'] = writer.execute('''SELECT expires_at FROM dc.roadmap_item
                      WHERE student_uid=%s AND program_id=%s''', (uid, pid)).fetchone()['expires_at']
                except Exception as error:      # noqa: BLE001 — 스레드 오류를 본 시험으로 넘긴다
                    result['error'] = error

            thread = threading.Thread(target=generate)
            thread.start()
            thread.join(1.0)
            assert thread.is_alive(), '생성은 신청이 쥔 program 행 잠금을 기다려야 한다'
            applier.commit()
            thread.join(15)
            writer.rollback()
        assert 'error' not in result, result.get('error')
        assert result['expires'] is None, '먼저 커밋된 신청을 보고 만료를 보류한다'
    finally:
        with psycopg.connect(**kwargs, autocommit=True) as cleanup:
            cleanup.execute('DELETE FROM dc.program_apply WHERE program_id=%s', (pid,))
            cleanup.execute('DELETE FROM dc.program WHERE id=%s', (pid,))
            cleanup.execute('DELETE FROM dc.student WHERE intg_uid=%s', (uid,))
            cleanup.execute('DELETE FROM dc.person WHERE intg_uid=%s', (uid,))

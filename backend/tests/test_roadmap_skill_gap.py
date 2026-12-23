"""로드맵은 목표 직무의 부족 역량을 채우는 강의를 먼저 고른다 (2026-12-23). DB·모델 없이 순수 함수만 본다."""
import pytest

from app import roadmap, roadmap_generator as generator
from test_roadmap_generation_links import RESEARCH, SNAPSHOT, candidates, course_c, good_answer

FOCUS = {'covers': {}, 'skills': {
    'a': {'name': 'API 설계', 'required': True, 'source': None},
    'b': {'name': 'SQL', 'required': True, 'source': '데이터베이스'},
    'c': {'name': '클라우드', 'required': False, 'source': None}}}


def tag(name, gap, required=True, level=3, excerpt=None):
    return {'name': name, 'gap': gap, 'required': required, 'level': level, 'excerpt': excerpt}


TAGS = {'M7': [tag('API 설계', True, excerpt='REST API 를 설계하고 만든다.')], 'M3': [tag('SQL', False)],
        'L2': [tag('클라우드', True, required=False, level=2)]}


def focused(limits=None):
    limits = limits or roadmap.default_cell_limits()
    courses = [*candidates()['COURSE'], course_c('THESIS', name='졸업논문')]
    return generator.focus_courses(courses, TAGS, limits), limits


def test_gap_courses_come_first_and_unrelated_courses_leave():
    courses, limits = focused()
    assert [c['ref'] for c in courses] == ['E1', 'E2', 'E3', 'M7', 'L2', 'M3']
    assert generator.gap_limits(limits, courses)['CORE_MAJOR'] == {'min': 1, 'max': 8}
    assert limits['CORE_MAJOR']['min'] == 0, '관리자 값은 그대로다'
    # 관리자가 정한 분류별 최소는 관련 없는 강의로라도 지킬 수 있게 남긴다.
    custom = {**limits, 'CORE_MAJOR': {'min': 4, 'max': 8}}
    assert sum(c['meta']['scope'] == 'MAJOR' and c['meta']['courseState'] != 'ENROLLED' for c in focused(custom)[0]) == 4
    # 관련 강의가 거의 없으면 후보를 좁히지 않는다.
    assert len(generator.focus_courses(candidates()['COURSE'], {'M7': TAGS['M7']}, limits)) == 18


def test_model_sees_required_skills_and_what_each_course_teaches():
    courses, limits = focused()
    content, issued, _, _ = generator.build_input(SNAPSHOT, {**candidates(), 'COURSE': courses}, RESEARCH, [], limits, FOCUS)
    assert '확인됨: SQL(데이터베이스)' in content
    assert '부족: API 설계 — 배우는 강의 있음 / 클라우드(우대) — 배우는 강의 있음' in content
    line = next(line for line in content.splitlines() if '과목 M7' in line)
    assert '배우는 역량 API 설계(부족)' in line and '졸업논문' not in content
    plain, *_ = generator.build_input(SNAPSHOT, candidates(), RESEARCH, [])
    assert '[목표 직무 요구 역량]' not in plain, '그래프에 없는 직무는 예전 입력 그대로다'


def test_server_writes_course_reasons_and_limits_top_priority():
    courses, limits = focused()
    options = {**candidates(), 'COURSE': courses}
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, options, RESEARCH, [], limits, FOCUS)
    answer = good_answer(issued, web_keys)
    for block in ('iap', 'core'):
        for cells in answer[block].values():
            for cell in cells if isinstance(cells, list) else []:
                cell['priority'] = 'P0'
    outcome = generator.validate_outcome(answer, issued, web_keys, RESEARCH, SNAPSHOT['targetRole'], limits)
    generator.settle(outcome)
    cells = {c['title']: c for axis in outcome['axes'] for c in axis['cells']}
    assert cells['과목 M7']['why'] == '목표 직무에 부족한 역량 「API 설계」을(를) 채우는 과목입니다. 강의계획서: REST API 를 설계하고 만든다.'
    assert 'SQL' in cells['과목 M3']['why'] and '더 깊게' in cells['과목 M3']['why']
    assert cells['과목 M7']['priority'] == 'P0' and sum(c['priority'] == 'P0' for c in cells.values()) == 3
    assert all(len(c['why']) <= generator.WHY_MAX for c in cells.values())
    core = next(axis for axis in outcome['axes'] if axis['axis'] == 'CORE')
    assert core['cells'][0]['title'] == '과목 M7'


def test_long_syllabus_sentence_is_clipped_to_the_reason_limit():
    link = {'meta': {'skills': [tag('역량' * 10, True, excerpt='가' * 120)]}}
    assert len(generator.course_reason(link)) == generator.WHY_MAX
    assert generator.course_reason({'meta': {}}) is None and generator.course_reason(None) is None


def test_broken_model_text_is_refused():
    courses, limits = focused()
    _, issued, web_keys, _ = generator.build_input(SNAPSHOT, {**candidates(), 'COURSE': courses}, RESEARCH, [], limits, FOCUS)
    answer = good_answer(issued, web_keys)
    answer['growth']['cells'][0]['why'] = 'videos, videos, videos'
    with pytest.raises(ValueError):
        generator.validate_outcome(answer, issued, web_keys, RESEARCH, SNAPSHOT['targetRole'], limits)

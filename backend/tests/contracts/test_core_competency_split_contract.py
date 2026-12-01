"""0029 — 핵심역량 교과·비교과 분리(187) 계약.

교과 = 이수 완료(finish_yn='Y') 수강마다 학점 × 평점(S=4.5, U=0) × 강의계획서 CORE 반영비율(cap_point × 0.01) 합
(학교 산출식, 189 · amendment-189 rev2 §4), 비교과 = 이뤄드림 지급 합.
환산·정규화·반올림·두 원천 합산 없음. API 는 courseCompetencyScores·programCompetencyScores 로 따로 내린다.
같은 과목(학생, grad_div, curi_num) 반복 이수는 마지막 이수만(188, amendment-188 rev2 §4).
add_enrollment 기본 이수 = 3학점 B0(3.0) → 배정 1점당 0.09. 188 까지의 배정 원값 단언은 × 0.09 로 바꿨다.
work-order rev2 §4 · architecture-review §6 · 조건 C1~C4.
모든 행은 롤백 전용 트랜잭션(db) 안의 합성값이다(실학생·업체 접속 없음).
"""
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from academic_test_support import add_academic_dept, add_academic_user, add_enrollment, add_lecture_allocation
from test_academic_profile_display import service_student
from test_api import headers
from contracts.test_core_competency_contract import application
from test_psych_referrals import db  # noqa: F401

VIEWS = ('student_core_competency_course', 'student_core_competency_program')
VIEW_COLUMNS = ['student_uid', 'competency_code', 'score']
CODES = ('LOCAL_LEADER', 'CREATIVE', 'CONVERGENCE', 'COMMUNICATION', 'GLOBAL')
SCORE_KEYS = ('courseCompetencyScores', 'programCompetencyScores', 'coreCompetencyScores')
ALLOC_A = [('ACE1', 10), ('ACE2', 20), ('ACE3', 30), ('ACE4', 15), ('ACE5', 25)]
ALLOC_B = [('ACE1', 50), ('ACE2', 0), ('ACE3', 0), ('ACE4', 0), ('ACE5', 50)]
EVEN = [(f'ACE{i}', 20) for i in range(1, 6)]
ZERO = [(f'ACE{i}', 0) for i in range(1, 6)]


@pytest.fixture
def w(db):
    x = uuid4().hex[:6]
    k = dict(x=x, college='S' + x[0], dept='S' + x + '1')
    names = ('c1', 'crep', 'cnon', 'cun', 'czero', 'cb', 'p1', 'pnone', 'local', 'over', 'fix', 'staff', 'dev')
    for name in names:
        k[name] = f'sp{name}-{x}'
    k['ghost'] = 'spghost-' + x
    c, d = k['college'], k['dept']
    db.execute("INSERT INTO dc.department VALUES(%s,%s,%s,%s,'test')", (c, d, 'Split College ' + x, 'Split Dept ' + x))
    add_academic_dept(db, c, 'Split College ' + x, d, 'Split Dept ' + x)
    base = dict(usr_nm='Split Test', hofc_sta_cd='0001', univ_cd='00', stu_schgr='3', daehak_cd=c, hakbu_cd=d)
    for name in names:
        if name == 'local':
            add_academic_user(db, k[name], local=True, **base)            # 테스트 계정 ① origin='local'
        elif name == 'staff':
            add_academic_user(db, k[name], **{**base, 'user_ty_cd': '0002'})   # 학생이 아닌 학사 인원
        elif name != 'dev':
            add_academic_user(db, k[name], **base)
        service_student(db, k[name], c, d)
    db.execute('''INSERT INTO dc.student_login_override(intg_uid,name,college_code,dept_code,college_name,dept_name)
      VALUES(%s,'Override Test',%s,%s,'Split College','Split Dept')''', (k['over'], c, d))
    db.execute('INSERT INTO dc.fixture_student_login(student_no,student_uid) VALUES(%s,%s)', ('spfxno-' + x, k['fix']))
    # 개발 fixture 학생(person.source='fixture' + 5행) — development 환경에서만 0~100 개발 경로.
    for code, score in zip(CODES, (70, 84, 63, 77, 56)):
        db.execute('INSERT INTO dc.development_core_competency_score(student_uid,competency_code,score) VALUES(%s,%s,%s)',
                   (k['dev'], code, score))

    def course(tag, year='2024', smt='10'):
        return (year, smt, 'UG', ('Q' + x + tag)[:14], '01')
    k['A'], k['B'], k['N'], k['M'], k['U'], k['Z'] = (course(t) for t in 'ABNMUZ')
    k['R1'], k['R2'] = course('R', '2023', '10'), course('R', '2024', '20')     # 같은 강좌번호, 다른 학기
    add_lecture_allocation(db, k['A'], ALLOC_A)
    add_lecture_allocation(db, k['B'], ALLOC_B)
    add_lecture_allocation(db, k['N'], EVEN)
    add_lecture_allocation(db, k['M'], EVEN)
    add_lecture_allocation(db, k['R1'], EVEN)
    add_lecture_allocation(db, k['R2'], EVEN)
    add_lecture_allocation(db, k['Z'], ZERO)
    # 무시해야 할 배정 행: CORE 가 아닌 분류 · ACE 밖 코드 · NULL 점수
    add_lecture_allocation(db, k['A'], [('ACE1', 999)], cap_div='MAJOR', dept_cd='D1')
    add_lecture_allocation(db, k['A'], [('MAJ01', 999)])
    add_lecture_allocation(db, k['B'], [('ACE3', None)])
    # c1: A·B 이수(Y) + N·NULL 수강 + 배정 없는 강좌 이수
    add_enrollment(db, k['c1'], k['A'])
    add_enrollment(db, k['c1'], k['B'])
    add_enrollment(db, k['c1'], k['N'], 'N')
    add_enrollment(db, k['c1'], k['M'], None)
    add_enrollment(db, k['c1'], k['U'])
    # crep: 같은 강좌번호를 두 학기에 이수 → 마지막(2024) 이수만 더한다(188, DB.md §9 #55)
    add_enrollment(db, k['crep'], k['R1'])
    add_enrollment(db, k['crep'], k['R2'])
    # cnon: N·NULL 만 / cun: 배정 없는 강좌만 / czero: 배정 전부 0 강좌만
    add_enrollment(db, k['cnon'], k['N'], 'N')
    add_enrollment(db, k['cnon'], k['R1'], None)
    add_enrollment(db, k['cun'], k['U'])
    add_enrollment(db, k['czero'], k['Z'])
    # cb: 교과 + 비교과 / 대상 제외 계정: 둘 다 넣는다
    for name in ('cb', 'local', 'over', 'fix', 'staff', 'ghost'):
        add_enrollment(db, k[name], k['A'])
    run = db.execute('''INSERT INTO eco.sync_run(id,started_at,status,report)
      VALUES(%s,now(),'PUBLISHED','{}') RETURNING id''', (uuid4(),)).fetchone()['id']
    application(db, run, k['p1'], [(1, '0.1'), (1, '0.2'), (3, 16)])
    application(db, run, k['pnone'], [])
    application(db, run, k['cb'], [(2, '1.5'), (5, 10)])
    for name in ('local', 'over', 'fix', 'staff', 'ghost'):
        application(db, run, k[name], [(1, 2), (4, '0.25')])
    return k


def rows(db, view, uid):
    return {r['competency_code']: r['score'] for r in db.execute(
        f'SELECT competency_code,score FROM dc.{view} WHERE student_uid=%s', (uid,)).fetchall()}


def scores(values):
    return dict(zip(CODES, map(Decimal, map(str, values))))


def floats(values):
    """API 기대값 — API 는 float(score) 를 낸다. Decimal('0.9') == 0.9 는 False 이므로 float(Decimal) 로 만든다."""
    return {k: float(v) for k, v in values.items()}


FACTOR = Decimal('0.09')                               # 기본 이수 3학점 × B0 3.0 × 0.01 (189)
C1 = scores(['5.4', '1.8', '2.7', '1.35', '6.75'])     # 188 의 [60, 20, 30, 15, 75] × 0.09
CB = scores(['0.9', '1.8', '2.7', '1.35', '2.25'])     # 188 의 [10, 20, 30, 15, 25] × 0.09


def get(client, path, who):
    response = client.get('/api/v1' + path, headers=headers(who))
    assert response.status_code == 200, response.text
    return response.json()


# §6-12 · §6-11 · C1
def test_columns_privileges_and_deprecated_views_kept(db, w):
    for view in VIEWS:
        columns = [r['column_name'] for r in db.execute('''SELECT column_name FROM information_schema.columns
          WHERE table_schema='dc' AND table_name=%s ORDER BY ordinal_position''', (view,)).fetchall()]
        assert columns == VIEW_COLUMNS, view
    # 180·183 은 지우지 않고 DEPRECATED 표시만 했다.
    for view in ('student_core_competency_combined', 'academic_student_core_competency'):
        comment = db.execute("SELECT obj_description(('dc.' || %s)::regclass) AS c", (view,)).fetchone()['c']
        assert comment.startswith('DEPRECATED (0029'), view
    index = db.execute("SELECT indexdef FROM pg_indexes WHERE schemaname='academic' AND indexname='ix_dc_v_lect_cap_inf_course'").fetchone()
    assert index and 'UNIQUE' not in index['indexdef'] and 'INCLUDE (cap_div, cap_cd, cap_point)' in index['indexdef']
    db.execute('SET LOCAL ROLE dc_app')
    assert rows(db, VIEWS[0], w['c1']) and rows(db, VIEWS[1], w['p1'])
    for table, schema in (('academic.dc_v_lect_cap_inf', 'academic'), ('academic.dc_v_stu_sugang_inf', 'academic'),
                          ('eco.roadmap_application_skill_point', 'eco')):
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match='schema ' + schema):
            with db.transaction():
                db.execute(f'SELECT 1 FROM {table} LIMIT 1')


# §4 교과 뷰 · C3
def test_course_view_sums_completed_allocations_only(db, w):
    # A + B. N·NULL 수강 제외, 배정 없는 강좌 0 기여, MAJOR·ACE 밖·NULL 배정 행 무시. 기본 이수 3학점 B0 → × 0.09(189).
    assert rows(db, VIEWS[0], w['c1']) == C1
    assert sum(rows(db, VIEWS[0], w['c1']).values()) == 100 * 2 * FACTOR   # 강좌 합 100 × 이수 강좌 2 × 0.09 = 18
    assert rows(db, VIEWS[0], w['crep']) == scores(['1.8'] * 5)            # 같은 강좌번호 두 학기 → 마지막만(188)
    assert rows(db, VIEWS[0], w['czero']) == scores([0, 0, 0, 0, 0])       # 배정 0 강좌만 → 5행 0(빈 상태 아님)
    for name in ('cnon', 'cun', 'p1', 'pnone'):
        assert rows(db, VIEWS[0], w[name]) == {}, name
    # 학사 원본에 없는 학번·대상 제외 계정의 수강 행은 아무 영향이 없다.
    for name in ('local', 'over', 'fix', 'staff', 'ghost'):
        assert rows(db, VIEWS[0], w[name]) == {}, name
    assert rows(db, VIEWS[0], w['cb']) == CB


# §4 비교과 뷰 · C3
def test_program_view_sums_vendor_points_exactly(db, w):
    assert rows(db, VIEWS[1], w['p1']) == {**scores([0, 0, 16, 0, 0]), 'LOCAL_LEADER': Decimal('0.3')}
    assert rows(db, VIEWS[1], w['cb']) == scores([0, '1.5', 0, 0, 10])
    for name in ('pnone', 'c1', 'local', 'over', 'fix', 'staff', 'ghost'):
        assert rows(db, VIEWS[1], w[name]) == {}, name


# 188 마지막 이수 케이스. 학기는 실제 코드 '1' 1학기 · '2' 2학기 · '3' 하계 · '4' 동계(시간순 1 → 3 → 2 → 4).
# (태그, 연도, 학기, 배정, 분반, grad_div, finish_yn) — 한 학생 안의 같은 태그 = 같은 강좌번호(같은 과목).
LAST_CASES = {
    't13': ([('S', '2024', '1', ALLOC_A), ('S', '2024', '3', EVEN)], EVEN),           # 하계가 1학기 뒤
    't32': ([('S', '2024', '3', ALLOC_A), ('S', '2024', '2', EVEN)], EVEN),           # 2학기가 하계 뒤
    't24': ([('S', '2024', '2', ALLOC_A), ('S', '2024', '4', EVEN)], EVEN),           # 동계가 같은 해 마지막
    't3x': ([('S', '2023', '1', ALLOC_A), ('S', '2023', '2', ALLOC_B), ('S', '2024', '1', EVEN)], EVEN),   # 3회 이수
    'tcls': ([('S', '2023', '1', ALLOC_A, '01'), ('S', '2024', '1', None, '02')], None),   # 마지막 분반 배정 없음 → 0 기여
    'tcls2': ([('S', '2023', '1', ALLOC_A, '01'), ('S', '2024', '1', None, '02'), ('T', '2024', '2', EVEN)], EVEN),
    'tlate': ([('S', '2023', '1', ALLOC_A), ('S', '2024', '1', EVEN, '01', 'UG', 'N'),
               ('S', '2024', '2', ALLOC_B, '01', 'UG', None)], ALLOC_A),              # 더 늦은 N·NULL 은 이수가 아니다
    'tnull1': ([('S', '2024', None, None), ('S', '2024', '1', ALLOC_A)], ALLOC_A),      # 같은 해 학기 NULL 은 가장 이른 것
    'tunk': ([('S', '2024', '10', EVEN), ('S', '2024', '1', ALLOC_A)], ALLOC_A),        # 모르는 학기 코드도 같은 해 가장 이른 것
    'tnull2': ([('S', '2025', None, None), ('S', '2024', '2', ALLOC_A)], None),        # 더 늦은 해 학기 NULL 이수가 마지막 → 0 기여
    'tgd': ([('S', '2023', '1', ALLOC_A, '01', 'UG'), ('S', '2024', '1', ALLOC_B, '01', 'GR')],
            [('ACE1', 60), ('ACE2', 20), ('ACE3', 30), ('ACE4', 15), ('ACE5', 75)]),   # grad_div 가 다르면 다른 과목
    'ttie': ([('S', '2024', '1', ALLOC_A, '01'), ('S', '2024', '1', EVEN, '02')], EVEN),   # 같은 학기 동률 → 분반 큰 쪽(결정적)
}


@pytest.fixture
def last(db, w):
    base = dict(usr_nm='Split Test', hofc_sta_cd='0001', univ_cd='00', stu_schgr='3',
                daehak_cd=w['college'], hakbu_cd=w['dept'])
    uids = {}
    for name, (takes, _) in LAST_CASES.items():
        uids[name] = uid = f'sl{name}-{w["x"]}'
        add_academic_user(db, uid, **base)
        for tag, year, smt, alloc, *rest in takes:
            cls, grad, finish = rest + ['01', 'UG', 'Y'][len(rest):]          # 기본 분반 01 · UG · 이수 Y
            course = (year, smt, grad, ('L' + w['x'] + name + tag)[:14], cls)
            if alloc is not None:
                add_lecture_allocation(db, course, alloc)
            add_enrollment(db, uid, course, finish)
    return uids


# amendment-188 §4: 같은 과목 반복 이수는 마지막 이수 1행의 배정만.
def test_course_view_counts_only_the_last_completion_of_each_course(db, w, last):
    for name, (_, expected) in LAST_CASES.items():
        want = {} if expected is None else scores([p * FACTOR for _, p in expected])   # 기본 이수 계수 0.09(189)
        assert rows(db, VIEWS[0], last[name]) == want, name
    # 반복 없는 학생은 마지막 이수 규칙의 영향이 없다(c1·cb 는 위 테스트가 단언한다).
    assert rows(db, VIEWS[0], w['c1']) == C1


# amendment-188 §4 · amendment-189 §4: 뷰 정의 — DISTINCT ON 모양 + 학점·평점, 열·권한·COMMENT 유지.
def test_course_view_definition_is_last_completion(db):
    r = db.execute('''SELECT pg_get_viewdef('dc.student_core_competency_course'::regclass) AS d,
        obj_description('dc.student_core_competency_course'::regclass) AS c,
        has_table_privilege('dc_app', 'dc.student_core_competency_course', 'SELECT') AS g''').fetchone()
    assert 'DISTINCT ON' in r['d'] and 'get_cdt' in r['d'] and 'gpa' in r['d']
    assert 'LAST completion' in r['c'] and 'credit' in r['c']
    assert r['g']
    columns = [x['column_name'] for x in db.execute('''SELECT column_name FROM information_schema.columns
      WHERE table_schema='dc' AND table_name='student_core_competency_course' ORDER BY ordinal_position''').fetchall()]
    assert columns == VIEW_COLUMNS


# 189 산출식 케이스. (태그, 연도, 학기, 배정, 수강 인자) — 한 학생 = 한 케이스, 같은 태그 = 같은 과목.
# 평점 코드: '1' A+ 4.5 · '3' B+ 3.5 · '4' B0 3.0(기본) · '6' C0 2.0 · '9' F 0 · S(gpa 없음 → 4.5) · U(→ 0).
D = Decimal
A_PLUS, C_ZERO = dict(grade='1', gpa=D('4.50')), dict(grade='6', gpa=D('2.00'))
FORMULA_CASES = {
    # 3학점 A+ × 30 = 4.05, 2학점 B0 × 50 = 3.0 → 같은 축 합 7.05
    'f1': ([('A', '2024', '1', [('ACE1', 30), ('ACE2', 70)], A_PLUS),
            ('B', '2024', '1', [('ACE1', 50), ('ACE5', 50)], dict(get_cdt=D('2.0')))], ['7.05', '9.45', 0, 0, '3.0']),
    'fs': ([('A', '2024', '1', EVEN, dict(grade='S'))], ['2.7'] * 5),                        # S = 4.5
    'fs0': ([('A', '2024', '1', EVEN, dict(get_cdt=D('0.0'), grade='S'))], [0] * 5),         # 0학점 S → 5행 0
    'fre': ([('S', '2023', '1', ALLOC_A, C_ZERO), ('S', '2024', '1', EVEN, A_PLUS)], ['2.7'] * 5),   # 재수강 C0 → A+
    'frev': ([('S', '2023', '1', ALLOC_A, A_PLUS), ('S', '2024', '1', EVEN, C_ZERO)], ['1.2'] * 5),  # A+ → C0: 마지막 = C0
    # 학점 NULL · (S 아님 + gpa NULL) 이수는 0 기여, 같은 축의 정상 과목 값은 그대로
    'fnull': ([('A', '2024', '1', [('ACE1', 100)], dict(get_cdt=None)),
               ('B', '2024', '1', [('ACE1', 100)], dict(gpa=None)),
               ('C', '2024', '1', [('ACE1', 40), ('ACE2', 60)], {})], ['3.6', '5.4', 0, 0, 0]),
    'fu': ([('A', '2024', '1', EVEN, dict(grade='U'))], [0] * 5),           # 합성 U + 이수 Y(gpa 있어도) → U 분기 0
    'fnu': ([('A', '2024', '1', EVEN, dict(finish_yn='N', grade='9', gpa=D('0.00'))),
             ('B', '2024', '1', EVEN, dict(finish_yn='N', grade='U', gpa=None))], None),   # 미이수 F·U → 행 없음
    'fhalf': ([('A', '2024', '1', [('ACE1', 15)], dict(get_cdt=D('0.5'), grade='3', gpa=D('3.50')))],
              ['0.2625', 0, 0, 0, 0]),                                     # 반올림 없음
    'fpad': ([('A', '2024', '1', EVEN, dict(grade='S '))], ['2.7'] * 5),    # Oracle CHAR 패딩 'S ' → btrim → S
}


@pytest.fixture
def formula(db, w):
    base = dict(usr_nm='Split Test', hofc_sta_cd='0001', univ_cd='00', stu_schgr='3',
                daehak_cd=w['college'], hakbu_cd=w['dept'])
    uids = {}
    for name, (takes, _) in FORMULA_CASES.items():
        uids[name] = uid = f'sf{name}-{w["x"]}'
        add_academic_user(db, uid, **base)
        service_student(db, uid, w['college'], w['dept'])
        for tag, year, smt, alloc, kwargs in takes:
            course = (year, smt, 'UG', ('F' + w['x'] + name + tag)[:14], '01')
            add_lecture_allocation(db, course, alloc)
            add_enrollment(db, uid, course, **kwargs)
    return uids


# amendment-189 §4: 학점 × 평점(S 4.5 · U 0) × 반영비율, 마지막 이수의 성적, NULL 0 기여, 반올림 없음.
def test_course_view_applies_credit_grade_point_and_ratio(client, db, w, formula):
    assert db.execute("SELECT grade FROM academic.dc_v_stu_sugang_inf WHERE intg_uid=%s",
                      (formula['fpad'],)).fetchone()['grade'] == 'S '          # 패딩이 실제로 저장됐다
    for name, (_, expected) in FORMULA_CASES.items():
        want = {} if expected is None else scores(expected)
        assert rows(db, VIEWS[0], formula[name]) == want, name
    scale = db.execute('SELECT max(scale(score)) AS s FROM dc.student_core_competency_course WHERE student_uid = ANY(%s)',
                       (list(formula.values()),)).fetchone()['s']
    assert scale <= 5                                                      # × 0.01 — 나눗셈 꼬리 없음
    db.execute('SET LOCAL ROLE dc_app')
    for name, want in (('f1', floats(scores(FORMULA_CASES['f1'][1]))), ('fhalf', {**dict.fromkeys(CODES, 0.0), 'LOCAL_LEADER': 0.2625}),
                       ('fs0', dict.fromkeys(CODES, 0.0)), ('fnu', None)):
        data = get(client, f'/students/{formula[name]}', formula[name])
        assert data['courseCompetencyScores'] == want, name
        assert want is None or all(type(v) is float for v in data['courseCompetencyScores'].values()), name


def plan_nodes(plan):
    yield plan
    for child in plan.get('Plans', []):
        yield from plan_nodes(child)


# §4 인덱스 경로. 격리 DB 는 표가 작아 비용 기준으로는 Seq Scan 이 고를 수 있으므로 seq/bitmap 을 끄고
# 「인덱스로 갈 수 있는 모양인지」만 본다. 실데이터 계획(C6)은 로컬 DB 에서 따로 측정해 구현 기록에 남긴다.
def test_point_lookups_can_use_the_indexes_custom_and_generic(db, w):
    db.execute('SET LOCAL enable_seqscan=off')
    db.execute('SET LOCAL enable_bitmapscan=off')
    expected = {
        VIEWS[0]: {('Index Only Scan', 'ix_dc_v_lect_cap_inf_course'), ('Index Scan', 'ix_dc_v_stu_sugang_inf_intg_uid'),
                   ('Index Scan', 'ix_dc_v_usr_inf_intg_uid')},
        VIEWS[1]: {('Index Only Scan', 'ix_eco_skill_point_student'), ('Index Scan', 'ix_dc_v_usr_inf_intg_uid')},
    }
    watched = {'dc_v_lect_cap_inf', 'dc_v_stu_sugang_inf', 'dc_v_usr_inf', 'roadmap_application_skill_point'}
    for i, (view, must) in enumerate(expected.items()):
        name = f'split_{w["x"]}_{i}'
        db.execute(f'PREPARE {name}(text) AS SELECT competency_code,score FROM dc.{view} WHERE student_uid=$1')
        for mode in ('force_custom_plan', 'force_generic_plan'):
            db.execute(f'SET LOCAL plan_cache_mode={mode}')
            plan = db.execute(sql.SQL('EXPLAIN (FORMAT JSON) EXECUTE {}({})').format(
                sql.Identifier(name), sql.Literal(w['c1']))).fetchone()
            nodes = list(plan_nodes(next(iter(plan.values()))[0]['Plan']))
            used = {(n['Node Type'], n.get('Index Name')) for n in nodes}
            assert must <= used, (view, mode, used)
            assert not [n for n in nodes if n.get('Relation Name') in watched and n['Node Type'] == 'Seq Scan'], (view, mode)
        db.execute(f'DEALLOCATE {name}')


# §6-1~3 · §6-5 · C4
def test_api_returns_both_kinds_separately(client, db, w):
    db.execute('SET LOCAL ROLE dc_app')
    expected = {
        'c1': (floats(C1), None),
        'czero': (dict.fromkeys(CODES, 0.0), None),
        'p1': (None, {'LOCAL_LEADER': 0.3, 'CREATIVE': 0.0, 'CONVERGENCE': 16.0, 'COMMUNICATION': 0.0, 'GLOBAL': 0.0}),
        'cb': (floats(CB),
               {'LOCAL_LEADER': 0.0, 'CREATIVE': 1.5, 'CONVERGENCE': 0.0, 'COMMUNICATION': 0.0, 'GLOBAL': 10.0}),
        'cnon': (None, None), 'cun': (None, None), 'pnone': (None, None),
    }
    for name, (course, program) in expected.items():
        data = get(client, f'/students/{w[name]}', w[name])
        assert (data['courseCompetencyScores'], data['programCompetencyScores']) == (course, program), name
        assert (data['coreCompetencyScores'], data['coreCompetencySource']) == (None, None), name
        for values in (course, program):
            assert values is None or all(type(v) is float for v in values.values()), name
    for name in ('local', 'over', 'fix'):
        data = get(client, f'/students/{w[name]}', 'career_kim')
        assert [data[k] for k in SCORE_KEYS] == [None, None, None], name


# §6-8 · §6-9 · C4
def test_key_set_is_the_same_for_every_student_and_bootstrap_matches(client, db, w):
    db.execute('SET LOCAL ROLE dc_app')
    shapes = {name: get(client, f'/students/{w[name]}', 'career_kim') for name in ('c1', 'pnone', 'local', 'dev', 'cb')}
    assert len({frozenset(s) for s in shapes.values()}) == 1
    dev = shapes['dev']
    assert dev['coreCompetencySource'] == 'DEVELOPMENT_CARE7_TEST'
    assert (dev['courseCompetencyScores'], dev['programCompetencyScores']) == (None, None)
    boot = get(client, '/bootstrap/profiles', 'career_kim')
    listed = {r['id']: r for r in boot['students'] + boot['counselOwners']}
    for name in ('c1', 'p1', 'cb', 'pnone', 'over', 'dev'):
        detail = get(client, f'/students/{w[name]}', 'career_kim')
        keys = (*SCORE_KEYS, 'coreCompetencySource')
        assert [listed[w[name]][k] for k in keys] == [detail[k] for k in keys], name
    assert {r['coreCompetencySource'] for r in listed.values()} <= {None, 'DEVELOPMENT_CARE7_TEST'}

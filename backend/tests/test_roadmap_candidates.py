"""0034 Phase 0 — 로드맵 연결 칸 후보(roadmap_candidates, work-order rev2 §4).

모든 원천 행(학사 사본·이뤄드림 사본·비교과)을 한 연결의 트랜잭션 안에서 만들고 끝에 롤백한다.
판정 시각은 미래(2031)로 고정해 다른 시험·시드 자료와 겹치지 않게 한다. 학생은 이 시험이 만든 가짜 식별자뿐이다.
"""
from datetime import datetime
import uuid
from zoneinfo import ZoneInfo

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
import pytest

from app import roadmap_candidates as rc
from app.settings import settings
from test_roadmap_links_schema import cell, new_plan

SEOUL = ZoneInfo('Asia/Seoul')
APRIL = datetime(2031, 4, 15, 12, 0, tzinfo=SEOUL)       # 이번 2031-1 · 다음 2031-2
SEPTEMBER = datetime(2031, 9, 15, 12, 0, tzinfo=SEOUL)   # 이번 2031-2 · 다음 2032-1(자료 없음)


@pytest.fixture
def db():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


def insert(db, table, **values):
    db.execute(sql.SQL('INSERT INTO {}({}) VALUES({})').format(
        sql.Identifier(*table.split('.')), sql.SQL(',').join(map(sql.Identifier, values)),
        sql.SQL(',').join(sql.Placeholder() * len(values))), list(values.values()))


def student(db, *, academic=True, grade='2', hofc='0001', univ='00', student_type='T2'):
    uid = 'rc-' + uuid.uuid4().hex[:12]
    db.execute("INSERT INTO dc.person VALUES(%s,%s,'Candidate test','STUDENT','local','{}',1)", (uid, uid))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade) VALUES(%s,%s,'test',3)", (uid, uid))
    if academic:
        # grade 열은 학사 평점(GPA)이다 — 학년(stu_schgr)과 다른 값을 넣어 학년으로 쓰지 않는지 본다.
        insert(db, 'academic.dc_v_usr_inf', intg_uid=uid, user_ty_cd='0001', usr_nm='Candidate test', stu_schgr=grade,
               hofc_sta_cd=hofc, univ_cd=univ, hakbu_cd='RLD1', major_cd='RLM1', curri_year='2030', grade=3.9)
        insert(db, 'academic.dc_v_usr_major_inf', intg_uid=uid, major_type='1', major_cd='RLS1', major_stat='02')
        insert(db, 'academic.dc_v_usr_major_inf', intg_uid=uid, major_type='2', major_cd='RLX1', major_stat='04')
    if student_type:
        db.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source) VALUES(%s,%s,'fixture:test')",
                   (uid, student_type))
    return uid


def context(db, uid):
    return rc.student_context(db, uid)


# ── 학생 문맥 ─────────────────────────────────────────────────────────────

def test_context_uses_academic_grade_status_and_active_majors(db):
    uid = student(db, grade='2')
    ctx = context(db, uid)
    assert ctx['academic'] is True and ctx['grade'] == 2, 'stu_schgr 가 아니라 평점을 학년으로 읽었다'
    assert ctx['programStatus'] == 'ENROLLED' and ctx['ecoStatus'] == 'ENROLLEE'
    assert ctx['gradDiv'] == '00' and ctx['graduate'] is False
    assert ctx['ownCodes'] == ['RLD1', 'RLM1'] and ctx['secondCodes'] == ['RLS1'] and ctx['curriYear'] == '2030'
    assert ctx['studentType'] == 'T2'
    leave = context(db, student(db, hofc='0002', univ='01'))
    assert (leave['programStatus'], leave['ecoStatus'], leave['graduate'], leave['gradDiv']) == \
        ('LEAVE', 'ABSENCE', True, '01')


def test_fixture_student_without_academic_row_falls_back(db):
    uid = student(db, academic=False)
    ctx = context(db, uid)
    assert ctx['academic'] is False and ctx['grade'] == 3 and ctx['programStatus'] == 'ENROLLED'
    assert rc.course_candidates(db, ctx, APRIL) == []


# ── A. 비교과 ─────────────────────────────────────────────────────────────

def program(db, key, start, end, **columns):
    pid = f'rcp_{key}_' + uuid.uuid4().hex[:6]
    insert(db, 'dc.program', **{'id': pid, 'title': '후보 ' + key, 'capacity': 10, 'category_code': 'CAREER',
                                'status_code': 'RECRUITING', 'apply_start': start, 'apply_end': end, **columns})
    return pid


def ids(candidates, mine):
    return [c['ref'] for c in candidates if c['ref'] in mine]


def test_program_candidates_filters_and_order(db):
    uid = student(db, grade='2')
    staff = db.execute("SELECT intg_uid FROM dc.person WHERE alias='career_kim'").fetchone()['intg_uid']
    p = {
        'care': program(db, 'care', '2031-04-01', '2031-04-30', care_types=['T2'], roadmap_entry='RECOMMEND'),
        'open': program(db, 'open', '2031-04-01', '2031-04-30'),
        'grade_ok': program(db, 'gradeok', '2031-04-01', '2031-04-30', target_grades=['2']),
        'no_start': program(db, 'nostart', None, '2031-04-30'),          # 시작일 없음 = 이미 열린 창
        'upcoming': program(db, 'upcoming', '2031-05-01', '2031-05-10'),
        'round': program(db, 'round', '2031-03-01', '2031-03-31'),
        'closed': program(db, 'closed', '2031-03-01', '2031-03-31'),
        'notice': program(db, 'notice', '2031-04-01', '2031-04-30', notice_at=datetime(2031, 5, 1, tzinfo=SEOUL)),
        'grade_no': program(db, 'gradeno', '2031-04-01', '2031-04-30', target_grades=['4']),
        'status_no': program(db, 'statusno', '2031-04-01', '2031-04-30', target_statuses=['LEAVE']),
        'ended': program(db, 'ended', '2031-04-01', '2031-04-30', status_code='CLOSED'),
        'applied': program(db, 'applied', '2031-04-01', '2031-04-30'),
    }
    insert(db, 'dc.program_round', program_id=p['round'], round_no=2, apply_start='2031-04-20', apply_end='2031-04-25',
           capacity=5, created_by=staff)
    # 취소한 신청도 행이 남아 재신청할 수 없다(PK) → 후보가 아니다.
    insert(db, 'dc.program_apply', program_id=p['applied'], student_uid=uid, applied_at=datetime(2031, 4, 2, tzinfo=SEOUL),
           snapshot='{}', cancelled_at=datetime(2031, 4, 3, tzinfo=SEOUL), selection_code='CANCELLED')
    found = rc.program_candidates(db, context(db, uid), APRIL)
    mine = set(p.values())
    order = ids(found, mine)
    assert set(order) == {p['care'], p['open'], p['grade_ok'], p['no_start'], p['upcoming'], p['round']}
    assert order[0] == p['care'], '진단유형이 맞는 비교과가 먼저다'
    assert order.index(p['round']) < order.index(p['upcoming']) and order.index(p['open']) < order.index(p['round'])
    by_ref = {c['ref']: c for c in found}
    assert by_ref[p['care']]['meta']['upcoming'] is False and by_ref[p['care']]['meta']['careMatch'] is True
    assert by_ref[p['upcoming']]['meta']['upcoming'] is True
    assert by_ref[p['no_start']]['meta']['upcoming'] is False and by_ref[p['no_start']]['meta']['applyStart'] is None
    assert str(by_ref[p['upcoming']]['meta']['applyStart']) == '2031-05-01'
    # 공고는 마감, 2차가 남은 프로그램 = 다음 창 기준 예정, 마감은 마지막 창.
    assert by_ref[p['round']]['meta']['upcoming'] is True
    assert str(by_ref[p['round']]['meta']['applyEnd']) == '2031-04-25'
    assert all(c['kind'] == 'PROGRAM' and c['title'] for c in found)
    assert [c['rank'] for c in found] == list(range(1, len(found) + 1))
    # 현재 계획에 연결된 실물은 exclude_plan 에서 빠진다.
    new_plan(db, uid, base=(0, 0, 1))
    cell(db, uid, 'IAP', 'gen-open', 1, link_kind='PROGRAM', program_id=p['open'], entry='RECOMMEND')
    assert p['open'] in ids(rc.program_candidates(db, context(db, uid), APRIL), mine)
    assert p['open'] not in ids(rc.program_candidates(db, context(db, uid), APRIL, exclude_plan=True), mine)


# ── B. 강의 ───────────────────────────────────────────────────────────────

def lecture(db, curi, year, smt, comdiv, open_dept, target=None, grade_bits=None, grad_div='00', open_stat='01'):
    insert(db, 'academic.dc_v_lect_open_inf', year=year, smt=smt, grad_div=grad_div, curi_num=curi, course_cls='01',
           open_dept_cd=open_dept, comdiv_cd=comdiv, target_dept_cd=target, target_grade=grade_bits, open_stat=open_stat)


def subject(db, curi, name, credits=3):
    insert(db, 'academic.dc_v_subj_inf', grad_div='00', curi_num=curi, curi_nm=name, cdt_num=credits, use_yn='Y')


def sugang(db, uid, curi, year, smt, finish_yn, grade=None, comdiv='I1'):
    insert(db, 'academic.dc_v_stu_sugang_inf', intg_uid=uid, year=year, smt=smt, grad_div='00', curi_num=curi,
           course_cls='01', comdiv_cd=comdiv, finish_yn=finish_yn, grade=grade)


def courses(db, uid, tag):
    """이 시험의 과목만(과목번호 접두사)."""
    def run(now, **kwargs):
        return [c for c in rc.course_candidates(db, context(db, uid), now, **kwargs) if c['ref'].startswith(tag)]
    return run


def test_course_candidates_scope_exclusions_grouping_and_rank(db):
    uid = student(db, grade='2')
    tag = 'RT' + uuid.uuid4().hex[:4].upper()
    c = lambda name: tag + name
    for name, title in (('A', 'A전공'), ('B', 'B전공'), ('E', 'E수강중'), ('F', 'F재수강'), ('H', 'H복수전공'),
                        ('C', 'Z교양'), ('C2', 'A교양')):
        subject(db, c(name), title)
    lecture(db, c('A'), '2031', '1', 'I1', 'RLD1')                       # 이번 학기 + 다음 학기 → 다음 학기 한 후보
    lecture(db, c('A'), '2031', '2', 'I1', 'RLD1')
    lecture(db, c('B'), '2031', '2', 'J1', 'OTHER', target='X1, RLM1')   # 대상학과 목록으로 소속 매칭
    insert(db, 'academic.dc_v_curri_inf', curri_year='2030', dept_cd='RLM1', grad_div='00', curi_num=c('B'),
           comdiv_cd='J1', rec_grade=2, req_yn='Y')
    lecture(db, c('C'), '2031', '2', '10', 'LIB')                          # 교양(숫자 코드)
    lecture(db, c('C2'), '2031', '2', '10', 'LIB', grade_bits='1000')     # 1학년 대상 교양 → 뒤로
    lecture(db, c('E'), '2031', '1', 'J1', 'RLD1')
    sugang(db, uid, c('E'), '2031', '1', None, comdiv='J1')               # 수강 중
    lecture(db, c('F'), '2031', '2', 'I1', 'RLD1')
    sugang(db, uid, c('F'), '2030', '2', 'N', grade='9')                  # F 는 이수가 아니다
    lecture(db, c('H'), '2031', '2', 'M1', 'RLS1')                        # 복수전공(승인 02)
    # 빠져야 하는 것
    lecture(db, c('Q'), '2031', '2', 'Q1', 'RLD1')                        # 교직
    lecture(db, c('S'), '2031', '3', 'I1', 'RLD1')                        # 계절학기
    lecture(db, c('P'), '2031', '2', 'I1', 'RLD1')
    sugang(db, uid, c('P'), '2030', '2', 'Y', grade='4')                  # 이미 이수
    lecture(db, c('G'), '2031', '2', 'I1', 'ZZZ', target='ZZZ')           # 다른 학과 전공
    lecture(db, c('X'), '2031', '2', 'M1', 'RLX1')                        # 취소된 복수전공(04)
    lecture(db, c('Z'), '2031', '2', 'I1', 'RLD1', open_stat='03')        # 폐강
    lecture(db, c('GD'), '2031', '2', 'I1', 'RLD1', grad_div='01')        # 대학원 개설
    found = courses(db, uid, tag)(APRIL)
    assert [x['ref'] for x in found] == [c('E'), c('B'), c('A'), c('F'), c('H'), c('C'), c('C2')]
    by_ref = {x['ref']: x for x in found}
    assert by_ref[c('E')]['meta'].items() >= {'courseState': 'ENROLLED', 'term': '2031-1'}.items()
    assert by_ref[c('A')]['meta']['courseState'] == 'OPEN' and by_ref[c('A')]['meta']['term'] == '2031-2'
    assert by_ref[c('A')]['meta']['scope'] == 'MAJOR' and by_ref[c('H')]['meta']['scope'] == 'SECOND'
    assert by_ref[c('C')]['meta']['scope'] == 'LIBERAL' and by_ref[c('B')]['meta']['required'] is True
    assert by_ref[c('A')]['title'] == 'A전공' and by_ref[c('A')]['meta']['credits'] == 3.0
    assert all(set(x['meta']) >= {'curiNum', 'term', 'courseState', 'comdivCode', 'openDeptCode'} for x in found)
    # 다음 학기 자료가 없으면 작년 같은 학기 개설 = 개설 예정(term 은 다음 학기).
    planned = {x['ref']: x['meta'] for x in courses(db, uid, tag)(SEPTEMBER)}
    assert planned[c('A')]['courseState'] == 'PLANNED' and planned[c('A')]['term'] == '2032-1'
    assert planned[c('E')]['courseState'] == 'PLANNED', '지난 학기 수강 중이던 과목은 수강 중이 아니다'
    # 현재 계획의 강의 칸은 exclude_plan 에서 빠진다.
    new_plan(db, uid, base=(0, 0, 1))
    cell(db, uid, 'CORE', 'gen-a', 1, link_kind='COURSE', course_curi_num=c('A'), course_term='2031-2',
         course_state='OPEN')
    assert c('A') not in [x['ref'] for x in courses(db, uid, tag)(APRIL, exclude_plan=True)]


def test_final_semester_drops_next_term_courses(db):
    """4학년 2학기(학부 마지막 학기)는 수강 중 강의만 — 다음 학기·이번 학기 미수강 강의를 추천하지 않는다.
    1학기·5년제 학과 4학년은 그대로(2026-12-23)."""
    tag = 'RT' + uuid.uuid4().hex[:4].upper()
    c = lambda name: tag + name
    for name in ('N', 'O', 'E'):
        subject(db, c(name), name + '전공')
    lecture(db, c('O'), '2031', '2', 'I1', 'RLD1')     # 이번 학기(2031-2) 개설
    lecture(db, c('N'), '2032', '1', 'I1', 'RLD1')     # 다음 학기(2032-1) 개설
    lecture(db, c('E'), '2031', '2', 'I1', 'RLD1')
    senior = student(db, grade='4')
    sugang(db, senior, c('E'), '2031', '2', None)       # 수강 중은 그대로 남는다
    found = courses(db, senior, tag)(SEPTEMBER)
    assert [x['ref'] for x in found] == [c('E')], '마지막 학기에 수강 중이 아닌 강의가 후보에 들어갔다'
    # 1학기에는 다음(2) 학기 강의를 계속 추천한다.
    lecture(db, c('N'), '2031', '2', 'J1', 'RLD1')
    lecture(db, c('O'), '2031', '1', 'I1', 'RLD1')
    spring = {x['ref']: x['meta']['term'] for x in courses(db, student(db, grade='4'), tag)(APRIL)}
    assert spring[c('N')] == '2031-2'
    # N 은 이제 이번 학기에도 열린다 — 다음 학기 개설이 후보에 있으면 다음 학기(2032-1)로, 없으면 이번 학기로 잡힌다.
    term_of_n = lambda grade: {x['ref']: x['meta']['term'] for x in
                               courses(db, student(db, grade=grade), tag)(SEPTEMBER)}.get(c('N'))
    assert term_of_n('4') is None, '마지막 학기에 이번 학기 미수강 강의가 남았다'
    assert term_of_n('3') == '2032-1', '3학년 2학기는 다음 학기 강의가 남아야 한다'
    # 5년제 학과(교과과정 권장학년 5)의 4학년 2학기는 마지막 학기가 아니다.
    insert(db, 'academic.dc_v_curri_inf', curri_year='2030', dept_cd='RLM1', grad_div='00', curi_num=c('O'),
           comdiv_cd='I1', rec_grade=5, req_yn='N')
    assert term_of_n('4') == '2032-1'


def test_terms_follow_kst_calendar():
    assert rc.terms(datetime(2031, 3, 1, 0, 30, tzinfo=SEOUL)) == ((2031, 1), (2031, 2))
    assert rc.terms(datetime(2031, 12, 31, tzinfo=SEOUL)) == ((2031, 2), (2032, 1))
    assert rc.terms(datetime(2031, 2, 28, tzinfo=SEOUL)) == ((2030, 2), (2031, 1))
    # 2월 28일 15:30 UTC = 3월 1일 00:30 KST
    assert rc.terms(datetime(2031, 2, 28, 15, 30, tzinfo=ZoneInfo('UTC'))) == ((2031, 1), (2031, 2))


# ── C. 이뤄드림 ───────────────────────────────────────────────────────────

def eco_topic(db, program_id, topic_id=0, **columns):
    values = dict(program_id=program_id, topic_id=topic_id, program_name='이뤄드림 ' + str(program_id),
                  topic_name='이뤄드림 ' + str(program_id), status='접수중', is_public='TRUE', is_deleted='FALSE',
                  signin_start_date=datetime(2031, 4, 1), signin_end_date=datetime(2031, 4, 30, 18),
                  target_grade='*', target_status='*', target_role=None)
    values.update(columns)
    insert(db, 'eco.vw_eco_roadmap_program_topic', **values)
    return f'{program_id}:{topic_id}'


def test_eco_candidates_filters_role_and_url(db):
    uid = student(db, grade='2')
    base = 800000000 + int(uuid.uuid4().int % 1000000) * 20
    ok = {
        eco_topic(db, base + 1, application_url='https://apply.test/1', signin_end_date=datetime(2031, 4, 20)),
        eco_topic(db, base + 2, status='신청/운영중', application_url='ftp://bad', target_role=''),
        eco_topic(db, base + 3, target_grade='1,2', target_status='ENROLLEE,ABSENCE', target_role='*'),
        eco_topic(db, base + 4, topic_id=7, topic_name='진로 캠프'),
    }
    out = {
        eco_topic(db, base + 5, status='마감완료'),
        eco_topic(db, base + 6, is_public='FALSE'),
        eco_topic(db, base + 7, is_deleted='TRUE'),
        eco_topic(db, base + 8, signin_end_date=datetime(2031, 4, 14, 23)),
        eco_topic(db, base + 9, target_grade='3,4'),
        eco_topic(db, base + 10, target_status='ABSENCE'),
        eco_topic(db, base + 11, target_role='PROFESSOR,EMPLOYEE'),
        eco_topic(db, base + 12, target_role='GRADUATE_ENROLLEE'),
        eco_topic(db, base + 13),
    }
    insert(db, 'eco.vw_eco_roadmap_application', application_id=base + 13, student_id=uid, program_id=base + 13,
           topic_id=0, is_completed='FALSE')
    mine = ok | out
    found = [x for x in rc.eco_candidates(db, context(db, uid), APRIL) if x['ref'] in mine]
    assert {x['ref'] for x in found} == ok
    assert found[0]['ref'] == f'{base + 1}:0', '신청 마감이 빠른 것이 먼저다'
    by_ref = {x['ref']: x for x in found}
    assert by_ref[f'{base + 1}:0']['meta']['url'] == 'https://apply.test/1'
    assert by_ref[f'{base + 2}:0']['meta']['url'] is None
    assert by_ref[f'{base + 4}:7']['title'] == f'이뤄드림 {base + 4} · 진로 캠프'
    assert by_ref[f'{base + 1}:0']['title'] == f'이뤄드림 {base + 1}'
    # 대학원생은 GRADUATE_ENROLLEE·* 토픽만.
    graduate = student(db, grade='1', univ='01')
    seen = {x['ref'] for x in rc.eco_candidates(db, context(db, graduate), APRIL) if x['ref'] in mine}
    assert seen == {f'{base + 3}:0', f'{base + 12}:0'}
    # 현재 계획의 토픽은 exclude_plan 에서 빠진다.
    new_plan(db, uid, base=(0, 0, 1))
    cell(db, uid, 'CORE', 'gen-e', 1, link_kind='ECO_PROGRAM', eco_program_id=base + 1, eco_topic_id=0)
    assert f'{base + 1}:0' not in {x['ref'] for x in rc.eco_candidates(db, context(db, uid), APRIL, exclude_plan=True)}


def test_candidates_and_link_values_run_as_the_api_role(db):
    """API 는 dc_app 으로 돈다 — academic·eco 스키마 권한이 없다. 후보·연결 값이 196 ⑨ 의 dc 뷰만 읽는지
    실제 역할로 확인한다(postgres 로만 돌면 권한 결함이 보이지 않는다)."""
    from app import roadmap
    uid = student(db, grade='2')
    tag = 'RR' + uuid.uuid4().hex[:4].upper()
    subject(db, tag + 'A', '권한 검증 과목')
    lecture(db, tag + 'A', '2031', '2', 'I1', 'RLD1')
    insert(db, 'academic.dc_v_curri_inf', curri_year='2030', dept_cd='RLD1', grad_div='00', curi_num=tag + 'A',
           comdiv_cd='I1', rec_grade=2, req_yn='Y')
    insert(db, 'academic.dc_v_code_inf', code_grp='COMDIV_CD', code='I1', code_nm='전공필수', use_yn='Y', sort_no=1)
    sugang(db, uid, tag + 'P', '2030', '2', 'Y', grade='4')
    pid = program(db, 'role', '2031-04-01', '2031-04-30')
    base = 700000000 + int(uuid.uuid4().int % 1000000) * 10
    eco_topic(db, base, application_url='https://apply.test/r')
    insert(db, 'eco.vw_eco_roadmap_application', application_id=base + 1, student_id=uid, program_id=base + 9,
           topic_id=0, is_completed='FALSE')
    db.execute('SET LOCAL ROLE dc_app')
    try:
        ctx = context(db, uid)
        assert ctx['academic'] is True and ctx['ownCodes'] == ['RLD1', 'RLM1'] and ctx['curriYear'] == '2030'
        assert pid in [c['ref'] for c in rc.program_candidates(db, ctx, APRIL, exclude_plan=True)]
        [course] = [c for c in rc.course_candidates(db, ctx, APRIL, exclude_plan=True) if c['ref'].startswith(tag)]
        assert course['meta']['comdivLabel'] == '전공필수' and course['meta']['required'] is True
        [eco] = [c for c in rc.eco_candidates(db, ctx, APRIL, exclude_plan=True) if c['ref'] == f'{base}:0']
        assert roadmap.link_values(db, uid, {'kind': 'PROGRAM', 'ref': pid}, APRIL)['program_id'] == pid
        assert roadmap.link_values(db, uid, course, APRIL)['title'] == '권한 검증 과목'
        assert roadmap.link_values(db, uid, eco, APRIL)['link_url'] == 'https://apply.test/r'
        # 뷰는 성적·평점 값을 내보내지 않는다(이수 여부만).
        columns = {r['column_name'] for r in db.execute('''SELECT column_name FROM information_schema.columns
          WHERE table_schema='dc' AND table_name='roadmap_student_course' ''').fetchall()}
        assert columns == {'intg_uid', 'year', 'smt', 'curi_num', 'comdiv_cd', 'finish_yn', 'passed'}
    finally:
        db.execute('RESET ROLE')


def test_feature_code_reads_academic_and_eco_only_through_dc_views():
    import inspect
    from pathlib import Path
    from app import roadmap
    source = (Path(rc.__file__)).read_text(encoding='utf-8') + inspect.getsource(roadmap.link_values)
    for schema in ('academic.', 'eco.'):
        assert f'FROM {schema}' not in source and f'JOIN {schema}' not in source, schema


def test_program_open_sql_is_shared_with_the_student_filter():
    from app import programs
    import inspect
    assert 'PROGRAM_OPEN_SQL.format' in inspect.getsource(programs.programs)

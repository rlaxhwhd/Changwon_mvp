"""0034 Phase 0 — 마이그레이션 196(연결 칸 열·제약·UNIQUE·shape 범위·사건 행위자·요청 열·정합 함수).

격리 *_test DB 에서만 돈다. 제약·정합 시험은 한 연결의 트랜잭션 안에서 만들고 끝에 롤백한다(다른 시험과 상태를 나누지 않는다).
196 적용·재실행 시험만 새 DB 를 만들고 지운다(test_source_sync_migrations 와 같은 방식).
"""
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import uuid

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
import pytest

from app.settings import settings

ROOT = Path(__file__).resolve().parents[2]
SECRET = ROOT / 'deploy/secrets/postgres_password_local'
MIGRATIONS = ROOT / 'backend/migrations'
AXES = ('IAP', 'CORE', 'GROWTH')
SHAPE = 'dc.roadmap_shape, dc.roadmap_axis_shape, dc.roadmap_item_shape'


@pytest.fixture
def db():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


def new_student(db, grade=2):
    uid = 'rl-' + uuid.uuid4().hex[:12]
    db.execute("INSERT INTO dc.person VALUES(%s,%s,'Roadmap link test','STUDENT','local','{}',1)", (uid, uid))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade) VALUES(%s,%s,'test',%s)", (uid, uid, grade))
    return uid


def cell(db, uid, axis, cid, position, **columns):
    values = {'student_uid': uid, 'axis': axis, 'id': cid, 'position': position, 'title': cid, 'priority': 'P1',
              'importance': 'RECOMMENDED', 'why': '', 'status': 'TODO', 'entry': 'NONE', 'origin_code': 'BASE',
              **{k: Jsonb(v) if isinstance(v, (dict, list)) else v for k, v in columns.items()}}
    db.execute(sql.SQL('INSERT INTO dc.roadmap_item({}) VALUES({})').format(
        sql.SQL(',').join(map(sql.Identifier, values)), sql.SQL(',').join(sql.Placeholder() * len(values))),
        list(values.values()))


def new_plan(db, uid, status='DRAFT', base=(5, 5, 5)):
    db.execute('''INSERT INTO dc.roadmap(student_uid,target_role,target_company,status_code)
      VALUES(%s,'백엔드 개발자','{}',%s)''', (uid, status))
    for axis, count in zip(AXES, base):
        db.execute("INSERT INTO dc.roadmap_axis(student_uid,axis,headline,rationale) VALUES(%s,%s,'h','r')", (uid, axis))
        for position in range(1, count + 1):
            cell(db, uid, axis, f'base-{axis.lower()}-{position}', position)


def new_program(db, **columns):
    pid = 'rlp_' + uuid.uuid4().hex[:10]
    values = {'id': pid, 'title': '연결 검증 ' + pid, 'capacity': 10, 'category_code': 'CAREER', **columns}
    db.execute(sql.SQL('INSERT INTO dc.program({}) VALUES({})').format(
        sql.SQL(',').join(map(sql.Identifier, values)), sql.SQL(',').join(sql.Placeholder() * len(values))),
        list(values.values()))
    return pid


def check_shape(db):
    db.execute(f'SET CONSTRAINTS {SHAPE} IMMEDIATE')
    db.execute(f'SET CONSTRAINTS {SHAPE} DEFERRED')


def refused(db, error, statement, params=()):
    with pytest.raises(error):
        with db.transaction():
            db.execute(statement, params)


# ── 코드·제약 ─────────────────────────────────────────────────────────────

def test_codes_are_registered(db):
    rows = db.execute('''SELECT group_code,code FROM dc.code_item WHERE group_code IN
      ('ROADMAP_LINK_KIND','ROADMAP_COURSE_STATE','ROADMAP_REQUEST_OP','ROADMAP_COMPLETION_SOURCE')''').fetchall()
    codes = {(r['group_code'], r['code']) for r in rows}
    assert {('ROADMAP_LINK_KIND', c) for c in ('PROGRAM', 'COURSE', 'ECO_PROGRAM')} <= codes
    assert {('ROADMAP_COURSE_STATE', c) for c in ('ENROLLED', 'OPEN', 'PLANNED')} <= codes
    assert {('ROADMAP_REQUEST_OP', c) for c in ('ADD', 'REPLACE', 'REMOVE', 'TEXT')} <= codes
    assert {('ROADMAP_COMPLETION_SOURCE', c) for c in ('COURSE_PASSED', 'ECO_COMPLETED', 'STUDENT_CHECK')} <= codes


def test_link_keys_axis_course_entry_and_sources(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    pid = new_program(db)
    ok = [('IAP', 'p1', dict(link_kind='PROGRAM', program_id=pid, entry='RECOMMEND', link_snapshot={'title': 't'})),
          ('CORE', 'c1', dict(link_kind='COURSE', course_curi_num='CS101', course_term='2027-1', course_state='PLANNED')),
          ('CORE', 'e1', dict(link_kind='ECO_PROGRAM', eco_program_id=1, eco_topic_id=0, link_url='https://x.test/a',
                             entry='RECOMMEND')),
          ('GROWTH', 'g1', dict(source_refs=[{'url': 'https://q-net.or.kr', 'title': 'q'}]))]
    for position, (axis, cid, columns) in enumerate(ok, start=10):
        cell(db, uid, axis, cid, position, **columns)
    bad = [('IAP', dict(link_kind='PROGRAM')),                                   # program_id 없음
           ('IAP', dict(program_id=pid)),                                         # program_id 인데 종류 없음
           ('CORE', dict(link_kind='COURSE', course_curi_num='X', course_state='OPEN')),           # 학기 없음
           ('CORE', dict(link_kind='COURSE', course_curi_num='X', course_term='2027-3', course_state='OPEN')),
           ('CORE', dict(link_kind='COURSE', course_curi_num='X', course_term='2027-1', course_state='BOGUS')),
           ('CORE', dict(link_kind='ECO_PROGRAM', eco_program_id=1, eco_topic_id=9, link_url='ftp://x')),
           ('CORE', dict(link_kind='ECO_PROGRAM', eco_program_id=1)),            # 토픽 없음
           ('IAP', dict(link_snapshot={'title': 't'})),                           # 글 칸에 스냅샷
           ('CORE', dict(link_kind='PROGRAM', program_id=pid)),                   # 축 위반
           ('IAP', dict(link_kind='COURSE', course_curi_num='Y', course_term='2027-1', course_state='OPEN')),
           ('CORE', dict(link_kind='COURSE', course_curi_num='Z', course_term='2027-1', course_state='OPEN',
                         entry='RECOMMEND')),                                     # 강의 칸 만료·추천 금지
           ('IAP', dict(source_refs=[{'url': 'https://a', 'title': 'a'}])),       # 출처는 성장활동만
           ('GROWTH', dict(source_refs=[{'url': 'u', 'title': str(i)} for i in range(4)])),
           ('GROWTH', dict(link_snapshot=['x']))]
    for index, (axis, columns) in enumerate(bad):
        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.ForeignKeyViolation)):
            with db.transaction():
                cell(db, uid, axis, f'bad-{index}', 50 + index, **columns)


def test_unique_link_per_student_including_auto(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    pid = new_program(db)
    cell(db, uid, 'IAP', 'auto-x', 7, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND',
         expires_at=datetime(2031, 1, 1, tzinfo=timezone.utc), origin_code='AUTO_PROGRAM')
    with pytest.raises(psycopg.errors.UniqueViolation):
        with db.transaction():
            cell(db, uid, 'IAP', 'gen-x', 1, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND')
    cell(db, uid, 'CORE', 'c1', 1, link_kind='COURSE', course_curi_num='CS1', course_term='2027-1', course_state='OPEN')
    with pytest.raises(psycopg.errors.UniqueViolation):
        with db.transaction():
            cell(db, uid, 'CORE', 'c2', 2, link_kind='COURSE', course_curi_num='CS1', course_term='2027-2',
                 course_state='OPEN')
    cell(db, uid, 'CORE', 'e1', 3, link_kind='ECO_PROGRAM', eco_program_id=5, eco_topic_id=6)
    with pytest.raises(psycopg.errors.UniqueViolation):
        with db.transaction():
            cell(db, uid, 'CORE', 'e2', 4, link_kind='ECO_PROGRAM', eco_program_id=5, eco_topic_id=6)
    # 다른 학생은 같은 실물을 가질 수 있다.
    other = new_student(db)
    new_plan(db, other, base=(0, 0, 1))
    cell(db, other, 'CORE', 'c1', 1, link_kind='COURSE', course_curi_num='CS1', course_term='2027-1', course_state='OPEN')


def test_confirmed_shape_ranges(db):
    old = new_student(db)
    new_plan(db, old, status='CONFIRMED')                  # 옛 5·5·5 계획은 범위 안
    check_shape(db)
    uid = new_student(db)
    new_plan(db, uid, status='CONFIRMED', base=(0, 8, 1))  # IAP 0 · CORE 8 · GROWTH 1
    check_shape(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        with db.transaction():
            db.execute("DELETE FROM dc.roadmap_item WHERE student_uid=%s AND axis='GROWTH'", (uid,))
            check_shape(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        with db.transaction():
            cell(db, uid, 'CORE', 'ninth', 9)
            check_shape(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        with db.transaction():
            for position in range(6, 7):
                cell(db, old, 'GROWTH', f'sixth-{position}', position)
            check_shape(db)
    # AUTO 칸은 범위 밖이다(Q15).
    pid = new_program(db)
    cell(db, uid, 'IAP', 'auto-y', 1, link_kind='PROGRAM', program_id=pid, entry='REQUIRED', origin_code='AUTO_PROGRAM')
    for position in range(1, 6):
        cell(db, old, 'IAP', f'auto-o{position}', 10 + position, link_kind='PROGRAM', program_id=new_program(db),
             entry='REQUIRED', origin_code='AUTO_PROGRAM')
    check_shape(db)


def test_item_event_system_actor_requires_sync_cause(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    insert = '''INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,schema_version,
      roadmap_version,action_code,cause_kind,cause_id,transaction_id) VALUES(%s,'base-growth-1',%s,'{}','{}',2,1,
      'COMPLETE',%s,%s,gen_random_uuid())'''
    db.execute(insert, (uid, None, 'ACADEMIC_SYNC', 'run-1'))
    db.execute(insert, (uid, None, 'ECO_SYNC', 'run-2'))
    refused(db, psycopg.errors.CheckViolation, insert, (uid, None, None, None))
    refused(db, psycopg.errors.CheckViolation, insert, (uid, None, 'ACADEMIC_SYNC', None))
    refused(db, psycopg.errors.CheckViolation, insert, (uid, None, 'PROGRAM', 'p1'))
    actor = db.execute("SELECT intg_uid FROM dc.person WHERE alias='career_kim'").fetchone()['intg_uid']
    db.execute(insert, (uid, actor, None, None))


def test_request_change_shape(db):
    uid = new_student(db)
    insert = '''INSERT INTO dc.roadmap_request(id,student_uid,axis,title,reason,status_code,requested_at,payload,
      target_item_id,change_op,change_link) VALUES(%s,%s,%s,'t','r','REQ',now(),'{}',%s,%s,%s)'''
    link = Jsonb({'kind': 'COURSE', 'ref': 'CS1'})
    for args in ((None, None, None, None), ('CORE', None, 'ADD', link), ('CORE', 'item', 'REPLACE', link),
                 (None, 'item', 'REMOVE', None), ('GROWTH', None, 'TEXT', None)):
        db.execute(insert, ('rq_' + uuid.uuid4().hex[:8], uid, *args))
    for args in ((None, None, 'ADD', link), ('CORE', 'item', 'ADD', link), ('CORE', None, 'REPLACE', link),
                 (None, 'item', 'REMOVE', link), (None, None, 'TEXT', link), (None, None, 'BOGUS', None),
                 ('CORE', None, 'ADD', Jsonb({'kind': 'OTHER'})), ('CORE', None, 'ADD', Jsonb(['x']))):
        refused(db, (psycopg.errors.CheckViolation, psycopg.errors.ForeignKeyViolation), insert,
                ('rq_' + uuid.uuid4().hex[:8], uid, *args))


def test_candidate_term_index_exists(db):
    row = db.execute("SELECT indexdef FROM pg_indexes WHERE indexname='ix_dc_v_lect_open_inf_term'").fetchone()
    assert row and '(year, smt, grad_div)' in row['indexdef']


def test_candidate_lookup_indexes_exist(db):
    # 197 — 후보 과목마다 교과목명·교육과정을 점조회한다(architecture-review §10-3).
    rows = {r['indexname']: r['indexdef'] for r in db.execute(
        "SELECT indexname,indexdef FROM pg_indexes WHERE indexname IN "
        "('ix_dc_v_subj_inf_curi_num','ix_dc_v_curri_inf_course')").fetchall()}
    assert '(curi_num)' in rows.get('ix_dc_v_subj_inf_curi_num', '')
    assert '(curri_year, curi_num, dept_cd)' in rows.get('ix_dc_v_curri_inf_course', '')


# ── 정합 함수(§5-1) ───────────────────────────────────────────────────────

def item(db, uid, cid):
    return db.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s', (uid, cid)).fetchone()


def events(db, uid, run_id):
    return db.execute('''SELECT * FROM dc.roadmap_item_event WHERE student_uid=%s AND cause_id=%s
      ORDER BY created_at,id''', (uid, run_id)).fetchall()


def sugang(db, uid, curi_num, finish_yn='Y', grade='4', year='2026', smt='1'):
    db.execute('''INSERT INTO academic.dc_v_stu_sugang_inf(intg_uid,year,smt,grad_div,curi_num,course_cls,finish_yn,grade)
      VALUES(%s,%s,%s,'00',%s,'01',%s,%s)''', (uid, year, smt, curi_num, finish_yn, grade))


def reconcile(db, source, run_id):
    return db.execute('SELECT dc.reconcile_roadmap_links(%s,%s) AS r', (source, run_id)).fetchone()['r']


def test_academic_reconcile_completes_reopens_and_is_idempotent(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    course = 'RLC' + uuid.uuid4().hex[:6]
    failed = 'RLF' + uuid.uuid4().hex[:6]
    cell(db, uid, 'CORE', 'c-pass', 1, link_kind='COURSE', course_curi_num=course, course_term='2026-1',
         course_state='ENROLLED')
    cell(db, uid, 'CORE', 'c-fail', 2, link_kind='COURSE', course_curi_num=failed, course_term='2026-1',
         course_state='OPEN')
    sugang(db, uid, course, year='2025', smt='2')
    sugang(db, uid, course, year='2026', smt='1')
    sugang(db, uid, failed, finish_yn='N', grade='9')
    assert reconcile(db, 'ACADEMIC', 'run-a1') == {'completed': 1, 'reopened': 0, 'held': 0, 'released': 0}
    done = item(db, uid, 'c-pass')
    assert done['status'] == 'DONE' and done['completion_source_code'] == 'COURSE_PASSED' and done['completed_at']
    assert done['completion_ref'] == {'curiNum': course, 'year': '2026', 'smt': '1'}
    assert done['version'] == 2 and item(db, uid, 'c-fail')['status'] == 'TODO'
    [event] = events(db, uid, 'run-a1')
    assert event['actor_uid'] is None and event['cause_kind'] == 'ACADEMIC_SYNC' and event['action_code'] == 'COMPLETE'
    assert event['item_version_before'] == 1 and event['item_version_after'] == 2 and event['roadmap_version'] == 1
    assert 'grade' not in event['after_value']['completion_ref']
    # 멱등: 두 번째 실행은 사건이 없다.
    assert reconcile(db, 'ACADEMIC', 'run-a2') == {'completed': 0, 'reopened': 0, 'held': 0, 'released': 0}
    assert events(db, uid, 'run-a2') == []
    # 근거가 사라지면 되돌린다.
    db.execute('DELETE FROM academic.dc_v_stu_sugang_inf WHERE intg_uid=%s AND curi_num=%s', (uid, course))
    assert reconcile(db, 'ACADEMIC', 'run-a3')['reopened'] == 1
    reopened = item(db, uid, 'c-pass')
    assert (reopened['status'], reopened['completion_source_code'], reopened['completed_at'],
            reopened['completion_ref']) == ('TODO', None, None, None)
    assert [e['action_code'] for e in events(db, uid, 'run-a3')] == ['REOPEN']
    # 계획 lock_version 은 그대로다(상담사 편집 세션을 깨지 않는다).
    assert db.execute('SELECT lock_version FROM dc.roadmap WHERE student_uid=%s', (uid,)).fetchone()['lock_version'] == 1


def test_mass_reopen_guard_rolls_back(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    now = datetime.now(timezone.utc)
    for index in range(21):
        cell(db, uid, 'CORE', f'done-{index}', index + 1, link_kind='COURSE', course_curi_num=f'RLM{index:03d}',
             course_term='2026-1', course_state='OPEN', status='DONE', completion_source_code='COURSE_PASSED',
             completed_at=now)
    with pytest.raises(psycopg.errors.RaiseException):
        with db.transaction():
            reconcile(db, 'ACADEMIC', 'run-guard')
    assert db.execute('''SELECT count(*) AS n FROM dc.roadmap_item WHERE student_uid=%s AND status='DONE' ''',
                      (uid,)).fetchone()['n'] == 21


def topic(db, program_id, topic_id, end):
    db.execute('''INSERT INTO eco.vw_eco_roadmap_program_topic(program_id,topic_id,program_name,topic_name,signin_end_date,
      status,is_public,is_deleted) VALUES(%s,%s,'이뤄드림 검증','주제',%s,'접수중','TRUE','FALSE')''',
      (program_id, topic_id, end))


def application(db, app_id, uid, program_id, topic_id, completed='FALSE'):
    db.execute('''INSERT INTO eco.vw_eco_roadmap_application(application_id,student_id,program_id,topic_id,is_completed,
      completion_date) VALUES(%s,%s,%s,%s,%s,CASE WHEN %s='TRUE' THEN now()::timestamp END)''',
      (app_id, uid, program_id, topic_id, completed, completed))


def test_eco_reconcile_complete_hold_release_reopen(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    base = 900000000 + int(uuid.uuid4().int % 1000000) * 10
    end = datetime(2031, 5, 20, 18, 0)
    expiry = datetime(2031, 5, 21, 0, 0) - timedelta(hours=9)          # 다음 날 00:00 KST (UTC 표기)
    topic(db, base, 1, end)
    cell(db, uid, 'CORE', 'e-hold', 1, link_kind='ECO_PROGRAM', eco_program_id=base, eco_topic_id=1,
         entry='RECOMMEND', expires_at=expiry.replace(tzinfo=timezone.utc))
    cell(db, uid, 'CORE', 'e-snap', 2, link_kind='ECO_PROGRAM', eco_program_id=base, eco_topic_id=2,
         entry='RECOMMEND', link_snapshot={'signinEnd': '2031-06-30T18:00:00'})
    cell(db, uid, 'CORE', 'e-done', 3, link_kind='ECO_PROGRAM', eco_program_id=base + 1, eco_topic_id=0,
         entry='RECOMMEND', expires_at=expiry.replace(tzinfo=timezone.utc))
    application(db, base + 7, uid, base, 1)                       # 신청 → 보류
    application(db, base + 8, uid, base + 1, 0, completed='TRUE')  # 이수 → 완료
    result = reconcile(db, 'ECO', 'run-e1')
    assert result == {'completed': 1, 'reopened': 0, 'held': 1, 'released': 1}
    assert item(db, uid, 'e-hold')['expires_at'] is None
    snap = item(db, uid, 'e-snap')['expires_at']                  # 토픽 행이 없으면 스냅샷 마감 기준
    assert snap == datetime(2031, 6, 30, 15, 0, tzinfo=timezone.utc)
    done = item(db, uid, 'e-done')
    assert done['status'] == 'DONE' and done['completion_source_code'] == 'ECO_COMPLETED'
    assert done['completion_ref']['applicationId'] == base + 8 and done['completion_ref']['topicId'] == 0
    assert {e['cause_kind'] for e in events(db, uid, 'run-e1')} == {'ECO_SYNC'}
    assert reconcile(db, 'ECO', 'run-e2') == {'completed': 0, 'reopened': 0, 'held': 0, 'released': 0}
    # 신청이 사라지면 마감 기준으로 되돌리고, 이수 근거가 사라지면 TODO 로.
    db.execute('DELETE FROM eco.vw_eco_roadmap_application WHERE application_id IN (%s,%s)', (base + 7, base + 8))
    result = reconcile(db, 'ECO', 'run-e3')
    assert result['reopened'] == 1 and result['released'] == 1
    assert item(db, uid, 'e-hold')['expires_at'] == datetime(2031, 5, 20, 15, 0, tzinfo=timezone.utc)
    assert item(db, uid, 'e-done')['status'] == 'TODO'


def test_reconcile_rejects_bad_input_and_app_role(db):
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        with db.transaction():
            reconcile(db, 'OTHER', 'run')
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        with db.transaction():
            reconcile(db, 'ECO', ' ')
    assert db.execute('''SELECT has_function_privilege('dc_app','dc.reconcile_roadmap_links(text,text)','EXECUTE')
      AS ok''').fetchone()['ok'] is False


# ── 적용·재실행(새 DB) ─────────────────────────────────────────────────────

def owner_kwargs():
    if not SECRET.exists():
        pytest.skip('Local owner secret unavailable')
    return dict(host='127.0.0.1', port=15432, user='postgres', password=SECRET.read_text().strip())


def run_migrate(db):
    env = {**os.environ, 'DC_DB_NAME': db['dbname'], 'DC_DB_USER': 'postgres', 'DC_DB_HOST': '127.0.0.1',
           'DC_DB_PORT': '15432', 'DC_DB_PASSWORD_FILE': str(SECRET), 'PYTHONUTF8': '1'}
    return subprocess.run([sys.executable, '-m', 'app.migrate'], cwd=ROOT / 'backend', env=env, check=True,
                          capture_output=True, text=True, encoding='utf-8').stdout


def test_196_applies_over_existing_program_cells_and_reruns_noop():
    kwargs = owner_kwargs()
    name = 'rl196_' + uuid.uuid4().hex[:10] + '_test'
    with psycopg.connect(dbname='postgres', autocommit=True, **kwargs) as owner:
        owner.execute(sql.SQL('CREATE DATABASE {} OWNER dc_owner').format(sql.Identifier(name)))
    db = dict(dbname=name, **kwargs)
    try:
        with psycopg.connect(autocommit=True, **db) as conn:
            conn.execute('CREATE SCHEMA dc AUTHORIZATION dc_owner; GRANT USAGE ON SCHEMA dc TO dc_app')
        with psycopg.connect(row_factory=dict_row, **db) as conn:
            for path in sorted(MIGRATIONS.glob('*.sql')):
                if path.name >= '196':
                    break
                body = path.read_text(encoding='utf-8')
                conn.execute(body)
                conn.execute('INSERT INTO dc.schema_migration(version,checksum) VALUES (%s,%s)',
                             (path.name, hashlib.sha256(body.encode()).hexdigest()))
            uid = new_student(conn)
            new_plan(conn, uid, status='CONFIRMED')
            pid = new_program(conn, roadmap_entry='REQUIRED', care_types=['T1'])
            cell(conn, uid, 'IAP', 'auto-' + pid, 6, program_id=pid, entry='REQUIRED', origin_code='AUTO_PROGRAM')
        out = run_migrate(db)
        # 196 뒤 번호(197 인덱스 등)도 같은 실행에서 적용된다 — 196 이 들어갔는지만 본다.
        assert out.strip().splitlines()[0] == 'Applied 196_roadmap_linked_cells.sql'
        with psycopg.connect(row_factory=dict_row, **db) as conn:
            rows = conn.execute('SELECT program_id,link_kind FROM dc.roadmap_item WHERE program_id IS NOT NULL').fetchall()
            assert rows == [{'program_id': pid, 'link_kind': 'PROGRAM'}]
            # 확정 계획의 모양은 그대로 유효하고, 백필은 사건을 남기지 않는다.
            assert conn.execute('SELECT count(*) AS n FROM dc.roadmap_item_event').fetchone()['n'] == 0
        assert run_migrate(db).strip() == ''
    finally:
        with psycopg.connect(dbname='postgres', autocommit=True, **kwargs) as owner:
            owner.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))

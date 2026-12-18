"""Standalone tests: never connect to Oracle; integration uses a disposable local DB."""
import importlib.util
from collections import Counter
from decimal import Decimal
from datetime import datetime
from pathlib import Path
import unittest
import uuid

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('sync_academic', ROOT / 'backend/scripts/sync_academic.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class AcademicSyncTest(unittest.TestCase):
    def test_source_rejects_any_non_allowlisted_statement_before_connection_access(self):
        source = object.__new__(sync.Source)
        for statement in ['DELETE FROM V_USR_INF', 'SELECT * FROM V_USR_INF FOR UPDATE',
                          'BEGIN NULL; END;', 'SELECT malicious_function() FROM dual']:
            with self.assertRaises(ValueError):
                next(source.rows(statement))

    def test_student_address_is_never_read_from_the_source(self):
        # 2026-12-18(212): 주소·우편번호는 원천에서 읽지 않고 NULL 로 채운다. 열 순서는 그대로다.
        query = sync.DC_DATA_SQL[('INTRANET', 'DC_V_USR_INF')]
        self.assertIn('NULL AS "POST"', query)
        self.assertIn('NULL AS "ADDR1"', query)
        self.assertNotIn(',"POST"', query)
        self.assertNotIn(',"ADDR1"', query)
        self.assertIn('"HP"', query)
        self.assertIn('"EMAIL"', query)

    def test_exact_values_and_duplicate_counts(self):
        row = ('0001', '한글  ', None, Decimal('123456789012345678901234567890.123400'))
        equal = (*row[:3], Decimal('123456789012345678901234567890.1234'))
        self.assertEqual(sync.fingerprint(row), sync.fingerprint(equal))
        self.assertNotEqual(sync.fingerprint(row), sync.fingerprint(('0001', '한글', None, row[3])))
        self.assertNotEqual(sync.digest(Counter([sync.fingerprint(row)])),
                            sync.digest(Counter([sync.fingerprint(row)] * 2)))
        self.assertEqual(sync.fingerprint((datetime(2026, 9, 11, 1, 2, 3),)),
                         sync.fingerprint((datetime.fromisoformat('2026-09-11T01:02:03'),)))

    def test_local_publish_and_failure_rollback(self):
        secret = ROOT / 'deploy/secrets/postgres_password_local'
        if not secret.exists():
            self.skipTest('Local owner secret unavailable')
        kwargs = dict(host='127.0.0.1', port=15432, user='postgres',
                      password=secret.read_text().strip())
        database = 'academic_copy_test_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dbname='postgres', autocommit=True, **kwargs) as owner:
            owner.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
            try:
                with psycopg.connect(dbname=database, **kwargs) as target:
                    target.execute((ROOT / 'backend/migrations/053_academic_mirror.sql').read_text())
                class FakeSource:
                    def __init__(self, fail=False):
                        self.fail = fail

                    def rows(self, query, numeric_columns=()):
                        if query == sync.METADATA_SQL:
                            yield from map(tuple, sync.COLUMNS)
                            return
                        table = next(t for t, q in sync.DATA_SQL.items() if q == query)
                        if self.fail and table == 'V_USR_INF':
                            raise RuntimeError('Simulated late source disconnect')
                        columns = [r for r in sync.COLUMNS if r[0] == table]
                        row = tuple(Decimal('1') if r[3] == 'NUMBER' else
                                    '1' if r[7] == 'N' else None for r in columns)
                        # Duplicate preservation must survive COPY and publication.
                        yield row
                        yield row
                with psycopg.connect(dbname=database, **kwargs) as target:
                    report = sync.copy_tables(FakeSource(), target)
                    self.assertTrue(all(r['rows'] == 2 and r['verified'] for r in report.values()))
                with self.assertRaises(RuntimeError):
                    with psycopg.connect(dbname=database, **kwargs) as target:
                        sync.copy_tables(FakeSource(fail=True), target)
                with psycopg.connect(dbname=database, **kwargs) as target:
                    for table in sync.TABLES:
                        count = target.execute(sql.SQL('SELECT count(*) FROM {}').format(
                            sql.Identifier('academic', table.lower()))).fetchone()[0]
                        self.assertEqual(count, 2)
            finally:
                owner.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(database)))


# ── 0021 전산원 DC_V_* 뷰 동기화(--source dc-views). Oracle 에 붙지 않고 빈 DB 에 전체 마이그레이션 후 가짜 원본으로 검증한다.
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

dc = importlib.util.module_from_spec(importlib.util.spec_from_file_location('sync_dc', ROOT / 'backend/scripts/sync_academic.py'))
dc.__spec__.loader.exec_module(dc)
dc.configure_dc_views()
ARGS = SimpleNamespace(query_timeout=1, long_query_timeout=1, fetch_size=10)
SECRET = ROOT / 'deploy/secrets/postgres_password_local'


def spec_of(view):
    return [r for r in dc.DC_COLUMNS if r[1] == view]


def make_row(view, **values):
    row = []
    for r in spec_of(view):
        value = values.get(r[3].lower())
        if r[4] == 'NUMBER' and value is not None:
            value = Decimal(str(value))
        row.append(value)
    return tuple(row)


def dept(code, college, name, univ='00', use_flag='1'):
    return make_row('DC_V_DEPT_INF', dept_code=code, col_code=college, dept_name=name, class3='1',
                    univ_code=univ, day_flag='1', use_flag=use_flag, degree_code='1', gubun_code='0')


def base_rows():
    return {
        'DC_V_COL_INF': [make_row('DC_V_COL_INF', col_code='5', col_name='공과대학', col_short_name='공대', use_flag='1', listorder=1),
                         make_row('DC_V_COL_INF', col_code='8', col_name='경영대학', col_short_name='경영', use_flag='1', listorder=2)],
        # 20% 감소 거부 규칙에 걸리지 않게 학과·코드는 여러 행으로 둔다.
        'DC_V_DEPT_INF': [dept('414', '5', '컴퓨터공학과'), dept('205', '8', '경영학과'), dept('206', '8', '회계학과'),
                          dept('212', '8', '국제무역학과', use_flag=None), dept('5414', '5', '컴퓨터공학과', univ='01')],
        'DC_V_MAJOR_INF': [make_row('DC_V_MAJOR_INF', major_code='414', major_name='컴퓨터공학', dept_code='414', use_flag='1', gubun_code='0')],
        'DC_V_CODE_INF': [make_row('DC_V_CODE_INF', code_grp='UNIV_CD', code=c, code_nm=n, use_yn='Y')
                          for c, n in (('00', '학부'), ('01', '석사'), ('02', '박사'), ('90', '전문학사'), ('91', '석박통합'))],
        'DC_V_USR_INF': [make_row('DC_V_USR_INF', intg_uid='29990001', user_ty_cd='0001', hofc_sta_cd='0001', usr_nm='가짜학생',
                                  hakbu_cd='414', daehak_cd='5', univ_cd='00', sex='1', stu_schgr='3', grade=3.5,
                                  upd_dt=datetime(2026, 11, 25, 1, 2, 3)),
                         make_row('DC_V_USR_INF', intg_uid='prof01', emp_no='P001', user_ty_cd='0002', hofc_sta_cd='0006', usr_nm='교수')],
    }


class FakeDcSource:
    def __init__(self, rows, present=None, metadata=None):
        self.rows_by_view, self.present, self.metadata = rows, present, metadata or {}
        self.queries = []

    def rows(self, query, numeric_columns=(), timeout=120, fetch_size=500):
        if query not in dc.ALLOWED_SQL:
            raise ValueError('not allowlisted')
        self.queries.append(query)
        if query == dc.DC_METADATA_SQL:
            for o, v in dc.DC_VIEWS:
                if self.present is None or v in self.present:
                    yield from map(tuple, self.metadata.get(v, spec_of(v)))
            return
        view = next(k for k, q in dc.DC_DATA_SQL.items() if q == query)[1]
        yield from self.rows_by_view.get(view, [])


ALL_BUT_LECT = {v for _, v in dc.DC_VIEWS} - {'DC_V_LECT_OPEN_INF', 'DC_V_LECT_CAP_INF'}


@pytest.fixture(scope='module')
def migrated():
    if not SECRET.exists():
        pytest.skip('Local owner secret unavailable')
    kwargs = dict(host='127.0.0.1', port=15432, user='postgres', password=SECRET.read_text().strip())
    name = 'dc_view_sync_' + uuid.uuid4().hex[:10] + '_test'
    with psycopg.connect(dbname='postgres', autocommit=True, **kwargs) as owner:
        owner.execute(sql.SQL('CREATE DATABASE {} OWNER dc_owner').format(sql.Identifier(name)))
    try:
        with psycopg.connect(dbname=name, autocommit=True, **kwargs) as conn:
            conn.execute('CREATE SCHEMA dc AUTHORIZATION dc_owner; GRANT USAGE ON SCHEMA dc TO dc_app')
        env = {**os.environ, 'DC_DB_NAME': name, 'DC_DB_USER': 'postgres', 'DC_DB_HOST': '127.0.0.1',
               'DC_DB_PORT': '15432', 'DC_DB_PASSWORD_FILE': str(SECRET), 'PYTHONUTF8': '1'}
        subprocess.run([sys.executable, '-m', 'app.migrate'], cwd=ROOT / 'backend', env=env, check=True,
                       stdout=subprocess.DEVNULL)
        yield dict(dbname=name, **kwargs)
    finally:
        with psycopg.connect(dbname='postgres', autocommit=True, **kwargs) as owner:
            owner.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))


def run(migrated, source):
    with psycopg.connect(autocommit=True, **migrated) as target:
        return dc.sync_dc_views(source, target, ARGS, log=lambda *_: None)


def scalar(migrated, query, *params):
    with psycopg.connect(**migrated) as conn:
        return conn.execute(query, params).fetchone()[0]


def test_dc_views_publish_rerun_unchanged_and_department_projection(migrated):
    first = run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT))
    views = first['views']
    assert views['REQUEST.DC_V_LECT_OPEN_INF'] == {'status': 'missing'}
    assert views['INTRANET.DC_V_USR_INF']['status'] == 'published' and views['INTRANET.DC_V_USR_INF']['rows'] == 2
    assert first['checks']['studentIntgUidDuplicates'] == 0 and first['refresh']['upserted'] == 5
    assert scalar(migrated, "SELECT course FROM dc.department WHERE dept_code='414'") == '학부'
    assert scalar(migrated, "SELECT course||'/'||univ_code FROM dc.department WHERE dept_code='5414'") == '석사/01'
    # 원본 USE_FLAG 는 NULL 일 수 있다 — '1' 이 아니면 비활성(NOT NULL 열에 NULL 을 넣지 않는다).
    assert scalar(migrated, "SELECT is_active FROM dc.department WHERE dept_code='212'") is False
    assert scalar(migrated, "SELECT count(*) FROM dc.student_login_source WHERE intg_uid='29990001' AND dept_code='414' AND college_code='5'") == 1
    # 같은 데이터로 다시 돌리면 모든 뷰가 공개를 생략한다.
    again = run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT))
    assert {v['status'] for v in again['views'].values()} == {'unchanged', 'missing'}
    assert scalar(migrated, "SELECT count(*) FROM academic.sync_run WHERE source_label='DC_VIEWS'") == 2
    # 가산 해시는 중복 행을 센다(같은 행 두 번 ≠ 한 번).
    doubled = base_rows()
    doubled['DC_V_CODE_INF'] = doubled['DC_V_CODE_INF'] + doubled['DC_V_CODE_INF'][:1]
    third = run(migrated, FakeDcSource(doubled, present=ALL_BUT_LECT))
    assert third['views']['REQUEST.DC_V_CODE_INF']['status'] == 'published'
    assert third['checks']['codeKeyDuplicates'] == 1
    run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT))


def test_local_identity_collision_blocks_whole_publish(migrated):
    with psycopg.connect(**migrated) as conn:
        conn.execute("INSERT INTO academic.local_usr_inf(intg_uid,user_ty_cd,usr_nm) VALUES('29990001','0001','로컬')")
    try:
        rows = base_rows()
        rows['DC_V_CODE_INF'] = rows['DC_V_CODE_INF'] + [make_row('DC_V_CODE_INF', code_grp='UNIV_CD', code='92', code_nm='석박통합')]
        before = scalar(migrated, 'SELECT count(*) FROM academic.sync_run')
        with pytest.raises(RuntimeError, match='localIntgUidCollisions'):
            run(migrated, FakeDcSource(rows, present=ALL_BUT_LECT))
        assert scalar(migrated, 'SELECT count(*) FROM academic.sync_run') == before
        assert scalar(migrated, 'SELECT count(*) FROM academic.dc_v_code_inf') == 5
    finally:
        with psycopg.connect(**migrated) as conn:
            conn.execute("DELETE FROM academic.local_usr_inf WHERE intg_uid='29990001'")


def test_missing_view_with_rows_and_drift_abort_but_new_view_drift_is_skipped(migrated):
    with pytest.raises(RuntimeError, match='missing'):
        run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT - {'DC_V_CODE_INF'}))
    drifted = [list(r) for r in spec_of('DC_V_COL_INF')]
    drifted[1][7] = '80'
    with pytest.raises(RuntimeError, match='drift'):
        run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT, metadata={'DC_V_COL_INF': drifted}))
    # 지난 실행에서 missing 이던 뷰가 처음 나타났는데 명세와 다르면 그 뷰만 건너뛰고 나머지는 공개한다.
    # (2026-11-30 LECT 두 뷰는 실측으로 명세를 고정했다 — 여기서는 길이를 바꿔 드리프트를 만든다.)
    drifted_new = [list(r) for r in spec_of('DC_V_LECT_OPEN_INF')]
    drifted_new[0][7] = '8'
    result = run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT | {'DC_V_LECT_OPEN_INF'},
                                        metadata={'DC_V_LECT_OPEN_INF': drifted_new}))
    assert result['views']['REQUEST.DC_V_LECT_OPEN_INF'] == {'status': 'drift_new'}
    # 실측과 같은 메타로 나타나면 받아들인다(가짜 원천은 이 뷰에 행이 없어 빈 사본 그대로 = unchanged).
    result = run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT | {'DC_V_LECT_OPEN_INF'}))
    assert result['views']['REQUEST.DC_V_LECT_OPEN_INF']['status'] in {'published', 'unchanged'}


def test_duplicate_department_code_blocks_publish(migrated):
    rows = base_rows()
    rows['DC_V_DEPT_INF'] = rows['DC_V_DEPT_INF'] + [rows['DC_V_DEPT_INF'][0]]
    with pytest.raises(RuntimeError, match='deptCodeDuplicates'):
        run(migrated, FakeDcSource(rows, present=ALL_BUT_LECT))


def test_refresh_moves_college_in_place_logs_and_deactivates(migrated):
    run(migrated, FakeDcSource(base_rows(), present=ALL_BUT_LECT))
    with psycopg.connect(**migrated) as conn:
        conn.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES('29990001','29990001','가짜학생','STUDENT','academic') ON CONFLICT DO NOTHING")
        conn.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,college_code,dept_code) VALUES('29990001','29990001','컴퓨터공학과','5','414') ON CONFLICT DO NOTHING")
        conn.execute("INSERT INTO dc.department_staff_assignment(college_code,dept_code,major_code,staff_uid,role_code) VALUES('5','414','414','P001','professor')")
    rows = base_rows()
    rows['DC_V_COL_INF'] = rows['DC_V_COL_INF'] + [make_row('DC_V_COL_INF', col_code='9', col_name='새단대', col_short_name='새', use_flag='1')]
    rows['DC_V_DEPT_INF'] = [dept('414', '9', '컴퓨터공학과')] + rows['DC_V_DEPT_INF'][2:]
    result = run(migrated, FakeDcSource(rows, present=ALL_BUT_LECT))
    assert result['refresh']['moved'] == 1 and result['refresh']['deactivated'] == 1
    with psycopg.connect(**migrated) as conn:
        assert conn.execute("SELECT college_code FROM dc.student WHERE intg_uid='29990001'").fetchone()[0] == '9'
        assert conn.execute("SELECT college_code FROM dc.department_staff_assignment WHERE staff_uid='P001'").fetchone()[0] == '9'
        assert conn.execute("SELECT is_active FROM dc.department WHERE dept_code='205'").fetchone()[0] is False
        logged = {r[0] for r in conn.execute("SELECT table_name FROM dc.org_code_remap WHERE reason='college_move'")}
        assert logged == {'department', 'student', 'department_staff_assignment'}
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
            conn.execute('DELETE FROM dc.org_code_remap')
    # 빈 원본으로는 학과 투영을 전부 비활성화하지 않는다.
    with psycopg.connect(**migrated) as conn:
        conn.execute('DELETE FROM academic.dc_v_dept_inf')
        with pytest.raises(psycopg.errors.RaiseException, match='empty'):
            conn.execute('SELECT dc.refresh_department_from_academic()')


def test_app_role_cannot_run_refresh_or_read_academic(migrated):
    with psycopg.connect(**migrated) as conn:
        assert not conn.execute("SELECT has_function_privilege('dc_app','dc.refresh_department_from_academic()','EXECUTE')").fetchone()[0]
        assert not conn.execute("SELECT has_function_privilege('public','dc.refresh_department_from_academic()','EXECUTE')").fetchone()[0]
        assert not conn.execute("SELECT has_schema_privilege('dc_app','academic','USAGE')").fetchone()[0]
        assert not conn.execute("SELECT has_table_privilege('dc_app','dc.org_code_remap','SELECT')").fetchone()[0]
        assert conn.execute("SELECT has_table_privilege('dc_app','dc.staff_student_scope','SELECT')").fetchone()[0]
        conn.execute('SET ROLE dc_app')
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute('SELECT 1 FROM academic.dc_v_usr_inf')


def test_app_role_can_run_the_student_login_lookup(migrated):
    # API 는 dc_app 으로 로그인 조회를 한다. 소유자 계정 테스트만으로는 fixture 번호 서브쿼리 권한 누락을 못 잡는다(178).
    with psycopg.connect(**migrated) as conn:
        conn.execute('SET ROLE dc_app')
        conn.execute('''SELECT * FROM dc.student_login_source
          WHERE intg_uid=COALESCE((SELECT student_uid FROM dc.fixture_student_login WHERE student_no=%s),%s)
          LIMIT 2''', ('20990001', '20990001')).fetchall()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE dc.fixture_student_login SET student_uid = student_uid WHERE false")


# ── 0028 T3 — 바뀐 행만 반영(행 해시 다중집합 diff) · daily/weekly 계획. 아래 시험은 이 파일의 끝에 순서대로 둔다:
#    SUBJ 1,000행을 한 번 넣은 뒤로는 매 실행이 같은 1,000행(±소수)을 보내야 20% 감소 규칙에 걸리지 않는다.
SUGANG = ('REQUEST', 'DC_V_STU_SUGANG_INF')
SUBJ = [make_row('DC_V_SUBJ_INF', grad_div='1', curi_num=f'T3{i:05d}', curi_nm=f'과목{i}', cdt_num=Decimal('3.0'),
                 use_yn='Y') for i in range(1000)]
SUGANG_ROWS = [make_row('DC_V_STU_SUGANG_INF', intg_uid='29990001', year='2026', smt='10', grad_div='1',
                        curi_num=f'T3{i:05d}', gpa=Decimal('4.50'), finish_yn='Y') for i in range(3)]


def t3_rows(subj=None, sugang=None):
    # 앞 시험(test_refresh_moves_college…)이 끝낸 사본 상태에서 출발한다(단대 3·학과 4 — 20% 감소 규칙).
    rows = base_rows()
    rows['DC_V_COL_INF'] = rows['DC_V_COL_INF'] + [make_row('DC_V_COL_INF', col_code='9', col_name='새단대',
                                                            col_short_name='새', use_flag='1')]
    rows['DC_V_DEPT_INF'] = [dept('414', '9', '컴퓨터공학과')] + rows['DC_V_DEPT_INF'][2:]
    rows['DC_V_SUBJ_INF'] = list(SUBJ if subj is None else subj)
    rows['DC_V_STU_SUGANG_INF'] = list(SUGANG_ROWS if sugang is None else sugang)
    return rows


def run_plan(migrated, source, plan='weekly', on_publish=None):
    args = SimpleNamespace(plan=plan, **vars(ARGS))
    with psycopg.connect(autocommit=True, **migrated) as target:
        return dc.sync_dc_views(source, target, args, log=lambda *_: None, on_publish=on_publish)


def physical(migrated):
    """(ctid, xmin) of every copy row — identical before/after means no row was inserted, deleted or updated."""
    with psycopg.connect(**migrated) as conn:
        return {v: set(conn.execute(sql.SQL('SELECT ctid::text, xmin::text FROM {}').format(
            sql.Identifier('academic', v.lower()))).fetchall()) for _, v in dc.DC_VIEWS}


def copy_multiset(migrated, view):
    with psycopg.connect(**migrated) as conn:
        return Counter(dc.fingerprint(r) for r in conn.execute(sql.SQL('SELECT * FROM {}').format(
            sql.Identifier('academic', view.lower()))))


def source_multiset(rows):
    return Counter(dc.fingerprint(r) for r in rows)


def changed_subj(index, **values):
    row = dict(zip([r[3].lower() for r in spec_of('DC_V_SUBJ_INF')], SUBJ[index]))
    row.update(values)
    return make_row('DC_V_SUBJ_INF', **row)


def subj_report(result):
    return result['views']['REQUEST.DC_V_SUBJ_INF']


def test_t3_a_i_unchanged_rerun_writes_nothing_and_skips_refresh(migrated):
    first = run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))
    assert first['refresh'] is not None and subj_report(first)['inserted'] == 1000
    before = physical(migrated)
    hooked = []
    again = run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT), on_publish=lambda t, r: hooked.append(r))
    assert {v['status'] for v in again['views'].values()} == {'unchanged', 'missing'}
    assert again['refresh'] is None and physical(migrated) == before
    assert hooked and hooked[0]['views'] == again['views']          # 훅은 공개 트랜잭션 안에서 1회


def test_t3_b_one_changed_row_is_one_delete_one_insert(migrated):
    subj = [*SUBJ[:500], changed_subj(500, curi_nm='바뀐 과목'), *SUBJ[501:]]
    before = physical(migrated)
    result = run_plan(migrated, FakeDcSource(t3_rows(subj), present=ALL_BUT_LECT))
    assert (subj_report(result)['deleted'], subj_report(result)['inserted']) == (1, 1)
    assert copy_multiset(migrated, 'DC_V_SUBJ_INF') == source_multiset(subj)
    after = physical(migrated)
    assert len(before['DC_V_SUBJ_INF'] - after['DC_V_SUBJ_INF']) == 1 == len(after['DC_V_SUBJ_INF'] - before['DC_V_SUBJ_INF'])
    assert all(before[v] == after[v] for v in before if v != 'DC_V_SUBJ_INF')
    assert result['refresh'] is not None                                     # 바뀐 뷰가 있으면 1회
    run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))


def test_t3_c_duplicate_counts_and_d_null_vs_empty(migrated):
    three = [*SUBJ[:997], SUBJ[0], SUBJ[0]]                                  # SUBJ[0] 3개
    run_plan(migrated, FakeDcSource(t3_rows(three), present=ALL_BUT_LECT))
    two = [*SUBJ[:997], SUBJ[0]]                                             # 3 → 2
    result = run_plan(migrated, FakeDcSource(t3_rows(two), present=ALL_BUT_LECT))
    assert (subj_report(result)['deleted'], subj_report(result)['inserted']) == (1, 0)
    assert copy_multiset(migrated, 'DC_V_SUBJ_INF') == source_multiset(two)
    four = [*SUBJ[:997], SUBJ[0], SUBJ[0], SUBJ[0]]                          # 2 → 4
    result = run_plan(migrated, FakeDcSource(t3_rows(four), present=ALL_BUT_LECT))
    assert (subj_report(result)['deleted'], subj_report(result)['inserted']) == (0, 2)
    assert copy_multiset(migrated, 'DC_V_SUBJ_INF') == source_multiset(four)
    # NULL ↔ '' 는 다른 값이다.
    empty = [changed_subj(0, own_dept_cd=''), *SUBJ[1:]]
    run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))
    result = run_plan(migrated, FakeDcSource(t3_rows(empty), present=ALL_BUT_LECT))
    assert (subj_report(result)['deleted'], subj_report(result)['inserted']) == (1, 1)
    result = run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))
    assert (subj_report(result)['deleted'], subj_report(result)['inserted']) == (1, 1)


def test_t3_e_numeric_scale_is_not_a_change(migrated):
    # numeric(3,1) 에 3.00 → 사본 3.0. 다른 1행만 바뀌면 그 1행만 쓴다(자릿수 표기 차이는 변경이 아니다).
    scaled = [changed_subj(i, cdt_num=Decimal('3.00')) for i in range(999)] + [changed_subj(999, curi_nm='e')]
    result = run_plan(migrated, FakeDcSource(t3_rows(scaled), present=ALL_BUT_LECT))
    assert (subj_report(result)['deleted'], subj_report(result)['inserted']) == (1, 1)
    run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))


def test_t3_f_failure_after_delete_or_post_verify_keeps_previous_copy(migrated, monkeypatch):
    before, runs = copy_multiset(migrated, 'DC_V_SUBJ_INF'), scalar(migrated, 'SELECT count(*) FROM academic.sync_run')
    subj = [changed_subj(0, curi_nm='f'), *SUBJ[1:]]
    real_delete, real_insert = dc._delete_rows, dc._insert_rows

    def delete_then_fail(target, item):
        real_delete(target, item)
        target.execute('SELECT 1/0')
    monkeypatch.setattr(dc, '_delete_rows', delete_then_fail)
    with pytest.raises(psycopg.errors.DivisionByZero):
        run_plan(migrated, FakeDcSource(t3_rows(subj), present=ALL_BUT_LECT))
    monkeypatch.setattr(dc, '_delete_rows', real_delete)

    def insert_extra(target, item):
        real_insert(target, item)
        target.execute(sql.SQL('INSERT INTO {} SELECT * FROM {} LIMIT 1').format(item['dest'], item['stage']))
    monkeypatch.setattr(dc, '_insert_rows', insert_extra)
    with pytest.raises(dc.SyncAbort) as caught:
        run_plan(migrated, FakeDcSource(t3_rows(subj), present=ALL_BUT_LECT))
    assert (caught.value.failure, caught.value.code) == ('VERIFY_MISMATCH', 'POST_VERIFY')
    assert copy_multiset(migrated, 'DC_V_SUBJ_INF') == before
    assert scalar(migrated, 'SELECT count(*) FROM academic.sync_run') == runs


def test_t3_g_h_daily_leaves_sugang_out_and_weekly_judges_it(migrated):
    weekly = run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))
    before = weekly['views']['REQUEST.DC_V_STU_SUGANG_INF']
    source = FakeDcSource(t3_rows(sugang=SUGANG_ROWS[:1]), present=ALL_BUT_LECT)     # 원천 수강이 바뀌어도 daily 는 안 본다
    sugang_physical = physical(migrated)['DC_V_STU_SUGANG_INF']
    daily = run_plan(migrated, source, plan='daily')
    assert dc.DC_DATA_SQL[SUGANG] not in source.queries and dc.DC_METADATA_SQL in source.queries
    assert daily['views']['REQUEST.DC_V_STU_SUGANG_INF'] == dict(before, plan='not_in_plan') and daily['plan'] == 'daily'
    assert physical(migrated)['DC_V_STU_SUGANG_INF'] == sugang_physical
    again = run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT))
    assert again['views']['REQUEST.DC_V_STU_SUGANG_INF']['status'] == 'unchanged'
    # 수강 메타만 드리프트 → daily 성공, weekly SCHEMA_DRIFT
    drifted = [list(r) for r in spec_of('DC_V_STU_SUGANG_INF')]
    drifted[0][7] = '41'
    run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT, metadata={'DC_V_STU_SUGANG_INF': drifted}),
             plan='daily')
    with pytest.raises(dc.SyncAbort) as caught:
        run_plan(migrated, FakeDcSource(t3_rows(), present=ALL_BUT_LECT, metadata={'DC_V_STU_SUGANG_INF': drifted}))
    assert caught.value.failure == 'SCHEMA_DRIFT'


# ── 0032 학사 코호트(2014학번 이후 + 재학·휴학). 규칙 = academic.outside_student_cohort(193). 이 파일의 끝에 둔다:
#    첫 코호트 시험부터는 매 실행이 같은 사람·수강 집합(±1)을 보내야 20% 감소 규칙에 걸리지 않는다.
C_NEW, C_OLD_ENROLLED, C_OUT, C_PROTECTED = '29991601', '29991301', '29991302', '29991201'
COHORT_193 = (ROOT / 'backend/migrations/193_academic_student_cohort.sql').read_text(encoding='utf-8')


def cohort_person(uid, enter, status, **values):
    return make_row('DC_V_USR_INF', intg_uid=uid, user_ty_cd='0001', hofc_sta_cd=status, enter_dt=enter,
                    usr_nm='코호트', hakbu_cd='414', stu_schgr='3', **values)


def cohort_rows(old_status='0001'):
    """t3 상태 + 2016 재학(남김) · 2013 입학(old_status) · 2013 졸업(제외, 같은 uid 교원 행은 남김) · 2012 졸업 + dc.student(보호)."""
    rows = t3_rows()
    rows['DC_V_USR_INF'] = rows['DC_V_USR_INF'] + [
        cohort_person(C_NEW, '20160301', '0001'), cohort_person(C_OLD_ENROLLED, '20130301', old_status),
        cohort_person(C_OUT, '20130301', '0005'), cohort_person(C_PROTECTED, '20120301', '0005'),
        make_row('DC_V_USR_INF', intg_uid=C_OUT, emp_no='P932', user_ty_cd='0002', hofc_sta_cd='0006', usr_nm='교원')]
    sugang = lambda uid, i: make_row('DC_V_STU_SUGANG_INF', intg_uid=uid, year='2026', smt='10', grad_div='1',
                                     curi_num=f'T3{i:05d}', finish_yn='Y')
    rows['DC_V_STU_SUGANG_INF'] = rows['DC_V_STU_SUGANG_INF'] + [sugang(C_NEW, i) for i in range(3)] + [
        sugang(C_OLD_ENROLLED, 0), sugang(C_OUT, 0), sugang(C_OUT, 1), sugang(C_PROTECTED, 0)]
    rows['DC_V_STU_CAP_INF'] = [make_row('DC_V_STU_CAP_INF', intg_uid=uid, cap_div='CORE', dept_cd='ALL', cap_cd='C1',
                                         cap_score=Decimal('1')) for uid in (C_NEW, C_OUT)]
    rows['DC_V_USR_MAJOR_INF'] = [make_row('DC_V_USR_MAJOR_INF', intg_uid=uid, major_type='1', major_seq=Decimal('1'),
                                           major_cd='414') for uid in (C_NEW, C_OUT)]
    return rows


def copy_uids(migrated, view, student_only=False):
    with psycopg.connect(**migrated) as conn:
        where = " WHERE user_ty_cd='0001'" if student_only else ''
        return Counter(r[0] for r in conn.execute(sql.SQL('SELECT intg_uid FROM {}' + where).format(
            sql.Identifier('academic', view.lower()))))


def test_cohort_rule_boundaries(migrated):
    with psycopg.connect(**migrated) as conn:
        def outside(user_ty, enter, status):
            return conn.execute('SELECT academic.outside_student_cohort(%s,%s,%s)', (user_ty, enter, status)).fetchone()[0]
        assert outside('0001', '20131231', '0005') is True
        assert outside('0001', '20140101', '0005') is False
        assert outside('0001', '20130301', '0001') is False and outside('0001', '20130301', '0002') is False
        assert outside('0001', '20130301', None) is True
        assert outside('0002', '20000301', None) is False
        for enter in (None, '', '2013', '2013030a'):
            assert outside('0001', enter, '0005') is False
        assert outside(None, None, None) is False                       # never NULL


def test_cohort_migration_body_deletes_only_out_of_cohort_and_reruns_to_zero(migrated):
    # 마이그레이션 적용 후 행을 넣고 193 본문을 다시 실행한다(롤백 — 이 모듈의 사본 상태는 바꾸지 않는다).
    with psycopg.connect(**migrated) as conn:
        def insert(table, **values):
            conn.execute(sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(
                sql.Identifier('academic', table), sql.SQL(',').join(map(sql.Identifier, values)),
                sql.SQL(',').join(sql.Placeholder() * len(values))), list(values.values()))
        people = {C_NEW: ('20160301', '0001'), C_OLD_ENROLLED: ('20130301', '0002'),
                  C_OUT: ('20130301', '0005'), C_PROTECTED: ('20120301', '0005'), '29991303': ('20130301', None)}
        for uid, (enter, status) in people.items():
            insert('dc_v_usr_inf', intg_uid=uid, user_ty_cd='0001', enter_dt=enter, hofc_sta_cd=status, usr_nm='코호트')
            insert('dc_v_stu_sugang_inf', intg_uid=uid, year='2026', smt='10', grad_div='1', curi_num='C0')
            insert('dc_v_stu_cap_inf', intg_uid=uid, cap_div='CORE', dept_cd='ALL', cap_cd='C1')
            insert('dc_v_usr_major_inf', intg_uid=uid, major_type='1', major_cd='414')
        insert('dc_v_usr_inf', intg_uid=C_OUT, user_ty_cd='0002', emp_no='P932', hofc_sta_cd='0006', usr_nm='교원')
        conn.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'보호','STUDENT','academic')",
                     (C_PROTECTED, C_PROTECTED))
        conn.execute("INSERT INTO dc.student(intg_uid,student_no,major_label) VALUES(%s,%s,'보호')", (C_PROTECTED, C_PROTECTED))
        conn.execute(COHORT_193)
        gone = {C_OUT, '29991303'}
        for table in ('dc_v_stu_sugang_inf', 'dc_v_stu_cap_inf', 'dc_v_usr_major_inf'):
            left = {r[0] for r in conn.execute(sql.SQL('SELECT intg_uid FROM {} WHERE intg_uid = ANY(%s)').format(
                sql.Identifier('academic', table)), (list(people),))}
            assert left == set(people) - gone, table
        usr = Counter((r[0], r[1]) for r in conn.execute(
            'SELECT intg_uid,user_ty_cd FROM academic.dc_v_usr_inf WHERE intg_uid = ANY(%s)', (list(people),)))
        assert usr == Counter({(C_NEW, '0001'): 1, (C_OLD_ENROLLED, '0001'): 1, (C_PROTECTED, '0001'): 1,
                               (C_OUT, '0002'): 1})
        # 두 번째 재실행은 0행 삭제
        before = conn.execute('''SELECT (SELECT count(*) FROM academic.dc_v_usr_inf)+(SELECT count(*) FROM academic.dc_v_stu_sugang_inf)
          +(SELECT count(*) FROM academic.dc_v_stu_cap_inf)+(SELECT count(*) FROM academic.dc_v_usr_major_inf)''').fetchone()[0]
        conn.execute(COHORT_193)
        after = conn.execute('''SELECT (SELECT count(*) FROM academic.dc_v_usr_inf)+(SELECT count(*) FROM academic.dc_v_stu_sugang_inf)
          +(SELECT count(*) FROM academic.dc_v_stu_cap_inf)+(SELECT count(*) FROM academic.dc_v_usr_major_inf)''').fetchone()[0]
        assert before == after
        conn.rollback()


def test_cohort_migration_refuses_while_sync_lock_is_held(migrated):
    with psycopg.connect(autocommit=True, **migrated) as holder, psycopg.connect(**migrated) as conn:
        holder.execute('SELECT pg_advisory_lock(480093)')
        try:
            with pytest.raises(psycopg.errors.RaiseException, match='sync is running'):
                conn.execute(COHORT_193)
        finally:
            holder.execute('SELECT pg_advisory_unlock(480093)')


def test_cohort_a_b_e_sync_publishes_only_the_cohort_and_reruns_unchanged(migrated):
    with psycopg.connect(**migrated) as conn:
        conn.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'보호','STUDENT','academic')",
                     (C_PROTECTED, C_PROTECTED))
        conn.execute("INSERT INTO dc.student(intg_uid,student_no,major_label) VALUES(%s,%s,'보호')", (C_PROTECTED, C_PROTECTED))
    # --dry-run 도 같은 거르기·보고를 하고 아무것도 쓰지 않는다.
    before = physical(migrated)
    args = SimpleNamespace(plan='weekly', dry_run=True, **vars(ARGS))
    with psycopg.connect(autocommit=True, **migrated) as target:
        dry = dc.sync_dc_views(FakeDcSource(cohort_rows(), present=ALL_BUT_LECT), target, args, log=lambda *_: None)
    assert dry['dry_run'] and dry['views']['INTRANET.DC_V_USR_INF']['cohortExcluded'] == 1
    assert physical(migrated) == before
    first = run_plan(migrated, FakeDcSource(cohort_rows(), present=ALL_BUT_LECT))
    views = first['views']
    usr, sugang = views['INTRANET.DC_V_USR_INF'], views['REQUEST.DC_V_STU_SUGANG_INF']
    assert (usr['sourceRows'], usr['cohortExcluded'], usr['rows']) == (7, 1, 6)
    assert (sugang['sourceRows'], sugang['cohortExcluded'], sugang['rows']) == (10, 2, 8)
    for key in ('REQUEST.DC_V_STU_CAP_INF', 'REQUEST.DC_V_USR_MAJOR_INF'):
        assert (views[key]['sourceRows'], views[key]['cohortExcluded'], views[key]['rows']) == (2, 1, 1)
    assert 'cohortExcluded' not in views['REQUEST.DC_V_SUBJ_INF']
    assert first['checks']['cohortEnterDtMalformed'] == 1               # 기존 가짜 학생(enter_dt NULL)은 남는다
    students = copy_uids(migrated, 'DC_V_USR_INF', student_only=True)
    assert C_OUT not in students and {C_NEW, C_OLD_ENROLLED, C_PROTECTED} <= set(students)   # (e) dc.student 보호
    assert copy_uids(migrated, 'DC_V_USR_INF')[C_OUT] == 1              # 같은 uid 의 교원 행은 남는다
    assert C_OUT not in copy_uids(migrated, 'DC_V_STU_SUGANG_INF') and C_OUT not in copy_uids(migrated, 'DC_V_STU_CAP_INF')
    assert C_OUT not in copy_uids(migrated, 'DC_V_USR_MAJOR_INF')
    # (b) 같은 원천으로 다시 → 쓰기 0, 상태 unchanged
    before = physical(migrated)
    again = run_plan(migrated, FakeDcSource(cohort_rows(), present=ALL_BUT_LECT))
    assert {v['status'] for v in again['views'].values()} == {'unchanged', 'missing'}
    assert again['refresh'] is None and physical(migrated) == before


def test_cohort_c_d_status_change_reaches_sugang_with_the_source_unchanged(migrated):
    # (c) 2013 입학 재학생이 졸업 — 수강 원천은 그대로인데 그 학생의 수강 행이 빠진다(지름길 미사용).
    graduated = run_plan(migrated, FakeDcSource(cohort_rows(old_status='0005'), present=ALL_BUT_LECT))
    assert graduated['views']['REQUEST.DC_V_STU_SUGANG_INF']['deleted'] == 1
    assert C_OLD_ENROLLED not in copy_uids(migrated, 'DC_V_STU_SUGANG_INF')
    assert C_OLD_ENROLLED not in copy_uids(migrated, 'DC_V_USR_INF')
    # (d) 반대 — 재입학하면 다시 들어온다.
    back = run_plan(migrated, FakeDcSource(cohort_rows(), present=ALL_BUT_LECT))
    assert back['views']['REQUEST.DC_V_STU_SUGANG_INF']['inserted'] == 1
    assert copy_uids(migrated, 'DC_V_STU_SUGANG_INF')[C_OLD_ENROLLED] == 1


def test_cohort_f_student_view_without_the_cohort_source_aborts(migrated, monkeypatch):
    # 사람 표가 한 번도 없던 것처럼(직전 보고 없음) 빠지면 학생 단위 표를 거를 수 없다 → 전체 미공개.
    monkeypatch.setattr(dc, 'previous_dc_report', lambda target: {})
    before, runs = physical(migrated), scalar(migrated, 'SELECT count(*) FROM academic.sync_run')
    with pytest.raises(dc.SyncAbort) as caught:
        run_plan(migrated, FakeDcSource(cohort_rows(), present=ALL_BUT_LECT - {'DC_V_USR_INF'}))
    assert (caught.value.failure, caught.value.code) == ('SCHEMA_DRIFT', 'COHORT_SOURCE_MISSING')
    assert physical(migrated) == before and scalar(migrated, 'SELECT count(*) FROM academic.sync_run') == runs


if __name__ == '__main__':
    unittest.main()

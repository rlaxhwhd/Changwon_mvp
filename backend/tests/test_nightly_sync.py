"""0028 T5 — nightly_sync 오케스트레이터: 인증 차단·분류·기록·잠금·민감값 비노출. 원천 접속 없음(가짜 Runner).

기록은 격리 테스트 DB 의 dc.source_sync_run 에 쌓인다. 두 표는 append-only(행 트리거)라 시험마다 소유자 TRUNCATE 로
비운다(TRUNCATE 는 행 트리거를 거치지 않는다 — 격리 DB 시험 전용).
"""
from collections import Counter
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest

from app.settings import settings

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('nightly_sync', ROOT / 'backend/scripts/nightly_sync.py')
nightly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nightly)

SECRET_PASSWORD, SECRET_HOST, STUDENT, NAME = 'pw-nt47-secret', 'host-nt47.example.test', 'stu-nt47', '이름nt47'
SENTINELS = (SECRET_PASSWORD, SECRET_HOST, STUDENT, NAME)


class OracleError(Exception):
    def __init__(self, code):
        super().__init__(f'ORA-{code:05d}: invalid username/password; user {STUDENT} host {SECRET_HOST} pw {SECRET_PASSWORD}')
        self.code_value = code

    def getErrorCode(self):
        return self.code_value


class OperationalError(Exception):
    pass


def mysql_error(code):
    return OperationalError(code, f"Access denied for user '{NAME}'@'{SECRET_HOST}' (password {SECRET_PASSWORD})")


class FakeVendor:
    def __init__(self, runner):
        self.runner, self.connected = runner, False

    def read(self):
        self.runner.attempts['ECO'] += 1
        if self.runner.eco_login_error:
            raise self.runner.eco_login_error
        self.connected = True
        if self.runner.eco_read_error:
            raise self.runner.eco_read_error

    def close(self):
        pass


REPORTS = {
    'ACADEMIC': dict(views={'INTRANET.DC_V_USR_INF': dict(status='published', rows=2, inserted=1, deleted=1,
                                                          sha256='a' * 64, previous_rows=2, studentId=STUDENT),
                            'REQUEST.DC_V_STU_SUGANG_INF': dict(status='published', rows=5, sha256='b' * 64,
                                                                plan='not_in_plan')},
                     checks={'usrIntgUidDuplicates': 0}),
    'ECO': dict(views={'VW_ECO_ROADMAP_APPLICATION': dict(status='unchanged', rows=3, inserted=0, updated=0, deleted=0),
                       'DERIVED.SKILL_POINT': dict(status='published', rows=6, inserted=1, updated=0, deleted=0)},
                students=1, sample=STUDENT),
}


class FakeRunner(nightly.Runner):
    def __init__(self, academic_login_error=None, academic_sync_error=None, eco_login_error=None, eco_read_error=None):
        self.attempts = Counter()
        self.academic_login_error, self.academic_sync_error = academic_login_error, academic_sync_error
        self.eco_login_error, self.eco_read_error = eco_login_error, eco_read_error

    def academic_source(self, args):
        self.attempts['ACADEMIC'] += 1
        if self.academic_login_error:
            raise self.academic_login_error
        return SimpleNamespace(close=lambda: None)

    def academic_sync(self, source, conn, args, hook):
        if self.academic_sync_error:
            raise self.academic_sync_error
        return self._publish(conn, 'ACADEMIC', hook)

    def eco_vendor(self, args):
        return FakeVendor(self)

    def eco_sync(self, vendor, conn, args, hook):
        vendor.read()
        return self._publish(conn, 'ECO', hook)

    @staticmethod
    def _publish(conn, source, hook):
        with conn.transaction():
            if hook:
                hook(conn, REPORTS[source])
        return REPORTS[source]


def args(**values):
    return SimpleNamespace(**{**dict(plan='daily', dry_run=False, only=None, rearm_auth=None,
                                     vendor_env_file=None, vendor_database='coursemos'), **values})


@pytest.fixture
def conn():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as c:
        c.execute('TRUNCATE dc.source_sync_run, dc.source_sync_alert_ack')
        yield c


def runs(conn):
    return conn.execute('''SELECT source, plan, status, failure_code, summary FROM dc.source_sync_run
                           ORDER BY finished_at, started_at''').fetchall()


def orchestrate(conn, runner, printed=None, **values):
    return nightly.orchestrate(conn, args(**values), runner, out=(printed if printed is not None else []).append)


def test_t5_a_auth_failure_blocks_until_rearm_oracle_and_mysql(conn):
    runner = FakeRunner(academic_login_error=OracleError(1017), eco_login_error=mysql_error(1045))
    assert orchestrate(conn, runner) == 1
    assert runner.attempts == Counter(ACADEMIC=1, ECO=1)
    assert [(r[0], r[2], r[3], r[4]) for r in runs(conn)] == [
        ('ACADEMIC', 'FAILED', 'SOURCE_AUTH', {'detail': 1017}), ('ECO', 'FAILED', 'SOURCE_AUTH', {'detail': 1045})]
    # 다음 실행(비밀을 고쳤어도): 접속 0, SOURCE_AUTH_BLOCKED
    runner = FakeRunner()
    assert orchestrate(conn, runner) == 1 and runner.attempts == Counter()
    assert [(r[0], r[3]) for r in runs(conn)[2:]] == [('ACADEMIC', 'SOURCE_AUTH_BLOCKED'), ('ECO', 'SOURCE_AUTH_BLOCKED')]
    # --rearm-auth ACADEMIC 1회: 그 원천만 접속, 또 실패하면 차단 유지
    runner = FakeRunner(academic_login_error=OracleError(1017))
    assert orchestrate(conn, runner, rearm_auth='ACADEMIC') == 1 and runner.attempts == Counter(ACADEMIC=1)
    assert runs(conn)[-1][:4] == ('ACADEMIC', 'manual', 'FAILED', 'SOURCE_AUTH')
    assert nightly.is_blocked(conn, 'ACADEMIC')
    # 성공하면 해제 → 다음 cron 실행은 정상 접속
    runner = FakeRunner()
    assert orchestrate(conn, runner, rearm_auth='ACADEMIC') == 0 and runner.attempts == Counter(ACADEMIC=1)
    assert runs(conn)[-1][:4] == ('ACADEMIC', 'manual', 'SUCCESS', None) and not nightly.is_blocked(conn, 'ACADEMIC')
    runner = FakeRunner()
    assert orchestrate(conn, runner) == 1                     # ECO 는 아직 차단
    assert runner.attempts == Counter(ACADEMIC=1)
    assert orchestrate(conn, FakeRunner(), rearm_auth='ECO') == 0 and not nightly.is_blocked(conn, 'ECO')


def test_t5_b_academic_failure_does_not_stop_eco(conn):
    runner = FakeRunner(academic_login_error=OracleError(12541))
    assert orchestrate(conn, runner, plan='weekly') == 1
    assert [r[:4] for r in runs(conn)] == [('ACADEMIC', 'weekly', 'FAILED', 'SOURCE_UNREACHABLE'),
                                          ('ECO', 'weekly', 'SUCCESS', None)]
    eco_summary = runs(conn)[1][4]
    assert eco_summary == {'VW_ECO_ROADMAP_APPLICATION': dict(status='unchanged', rows=3, inserted=0, updated=0, deleted=0),
                           'DERIVED.SKILL_POINT': dict(status='published', rows=6, inserted=1, updated=0, deleted=0)}


def test_t5_c_postgres_unavailable_contacts_no_source(tmp_path):
    secret = tmp_path / 'pg'
    secret.write_text('x', encoding='utf-8')
    runner, printed = FakeRunner(), []
    argv = ['--plan', 'daily', '--pg-host', '127.0.0.1', '--pg-port', '1', '--pg-password-file', str(secret),
            '--oracle-url', 'jdbc:oracle:thin:@//h:1/x', '--oracle-user', 'u', '--oracle-password-file', str(secret),
            '--jvm', 'jvm', '--jdbc', 'jdbc', '--vendor-env-file', str(secret)]
    assert nightly.main(argv, runner, out=printed.append) == 2
    assert runner.attempts == Counter() and 'no source was contacted' in printed[0]
    with pytest.raises(SystemExit):
        nightly.parser().parse_args([*argv[:2], '--pg-host', '10.0.0.5', *argv[4:]])   # 허용 밖 호스트 거부


def test_t5_d_lock_busy_is_skipped_without_source_contact(conn):
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as other:
        other.execute(nightly.ACADEMIC_TRY_LOCK)
        other.execute(nightly.eco.LOCK_SQL)

        class RealEcoGate(FakeRunner):
            def eco_sync(self, vendor, conn, args, hook):      # 실제 eco.run 의 try-lock 경로를 탄다
                return nightly.Runner.eco_sync(self, vendor, conn, args, hook)
        runner = RealEcoGate()
        assert orchestrate(conn, runner) == 0
        other.execute(nightly.ACADEMIC_UNLOCK)
        other.execute(nightly.eco.UNLOCK_SQL)
    assert runner.attempts == Counter()
    assert [r[2:4] for r in runs(conn)] == [('SKIPPED', 'LOCK_BUSY'), ('SKIPPED', 'LOCK_BUSY')]


def test_t5_e_f_no_sensitive_value_anywhere_and_summary_allowlist(conn):
    printed = []
    runner = FakeRunner(academic_login_error=OracleError(1017), eco_read_error=mysql_error(2013))
    orchestrate(conn, runner, printed)
    runner = FakeRunner()
    orchestrate(conn, runner, printed, rearm_auth='ACADEMIC')
    text = '\n'.join(printed) + json.dumps([r[4] for r in runs(conn)], ensure_ascii=False)
    assert not any(s in text for s in SENTINELS)
    assert runs(conn)[1][3] == 'SOURCE_TIMEOUT'                 # 2013 while reading = read timeout
    academic_summary = runs(conn)[-1][4]
    assert academic_summary == {'INTRANET.DC_V_USR_INF': dict(status='published', rows=2, inserted=1, deleted=1),
                                'REQUEST.DC_V_STU_SUGANG_INF': dict(status='not_in_plan')}
    dirty = {'INTRANET.DC_V_USR_INF': dict(status='published', rows=2, sha256='x', studentId=STUDENT, inserted=True),
             'detail': 'Access denied ' + SECRET_HOST, 'host': SECRET_HOST, 'error': SECRET_PASSWORD,
             'lower.case': {}, 'publishSeconds': 1.5, 'walBytes': 10, 'VW_X': dict(status='weird value')}
    assert nightly.clean_summary(dirty) == {'INTRANET.DC_V_USR_INF': dict(status='published', rows=2),
                                            'publishSeconds': 1.5, 'walBytes': 10, 'VW_X': {}}


def test_t3_f_publish_failures_are_recorded_as_failed(conn):
    abort = nightly.academic.SyncAbort('VERIFY_MISMATCH', 'POST_VERIFY', 'INTRANET.DC_V_USR_INF: differs')
    assert orchestrate(conn, FakeRunner(academic_sync_error=abort), only='ACADEMIC') == 1
    assert orchestrate(conn, FakeRunner(academic_sync_error=psycopg.errors.DivisionByZero()), only='ACADEMIC') == 1
    assert [(r[2], r[3], r[4]) for r in runs(conn)] == [('FAILED', 'VERIFY_MISMATCH', {'detail': 'POST_VERIFY'}),
                                                       ('FAILED', 'TARGET_ERROR', {'detail': '22012'})]


def test_dry_run_records_nothing_and_still_respects_the_block(conn):
    printed = []
    assert orchestrate(conn, FakeRunner(), printed, dry_run=True) == 0 and runs(conn) == []
    assert printed[0].startswith('ACADEMIC DRY-RUN')
    conn.execute('''INSERT INTO dc.source_sync_run(id,source,plan,started_at,status,failure_code)
      VALUES(gen_random_uuid(),'ECO','daily',now(),'FAILED','SOURCE_AUTH')''')
    runner = FakeRunner()
    assert orchestrate(conn, runner, dry_run=True, only='ECO') == 1 and runner.attempts == Counter()
    assert len(runs(conn)) == 1


@pytest.mark.parametrize('exc,source,connected,expected', [
    (OracleError(1017), 'ACADEMIC', False, ('SOURCE_AUTH', 1017)),
    (OracleError(28000), 'ACADEMIC', False, ('SOURCE_AUTH', 28000)),
    (OracleError(12170), 'ACADEMIC', False, ('SOURCE_UNREACHABLE', 12170)),
    (OracleError(17002), 'ACADEMIC', False, ('SOURCE_UNREACHABLE', 17002)),
    (OracleError(17002), 'ACADEMIC', True, ('SOURCE_TIMEOUT', 17002)),
    (OracleError(1013), 'ACADEMIC', True, ('SOURCE_TIMEOUT', 1013)),
    (mysql_error(1044), 'ECO', False, ('SOURCE_AUTH', 1044)),
    (mysql_error(2003), 'ECO', False, ('SOURCE_UNREACHABLE', 2003)),
    (mysql_error(2013), 'ECO', False, ('SOURCE_UNREACHABLE', 2013)),
    (mysql_error(3024), 'ECO', True, ('SOURCE_TIMEOUT', 3024)),
    (TimeoutError(), 'ECO', True, ('SOURCE_TIMEOUT', None)),
    (psycopg.errors.DivisionByZero(), 'ACADEMIC', True, ('TARGET_ERROR', '22012')),     # detail = SQLSTATE
    (KeyError(STUDENT), 'ECO', True, ('INTERNAL', 'KeyError')),
])
def test_classification_uses_codes_not_messages(exc, source, connected, expected):
    assert nightly.classify(exc, source, connected) == expected


def test_cohort_counts_pass_the_summary_allowlist_as_integers_only():
    # 0032: 뷰 보고의 sourceRows·cohortExcluded 는 정수만 남는다(값·문자열은 버린다).
    view = dict(status='published', rows=6, sourceRows=7, cohortExcluded=1, sha256='x')
    assert nightly.clean_summary({'INTRANET.DC_V_USR_INF': view}) == {
        'INTRANET.DC_V_USR_INF': dict(status='published', rows=6, sourceRows=7, cohortExcluded=1)}
    assert nightly.clean_summary({'INTRANET.DC_V_USR_INF': dict(sourceRows='7', cohortExcluded=True)}) == {
        'INTRANET.DC_V_USR_INF': {}}


def test_script_aborts_map_to_their_failure_codes():
    assert nightly.classify(nightly.academic.SyncAbort('ROW_DROP', 'ROW_DECREASE', 'x'), 'ACADEMIC', True) == \
        ('ROW_DROP', 'ROW_DECREASE')
    assert nightly.classify(nightly.eco.Abort('TITLE_MISMATCH', essential=1), 'ECO', True) == ('VALUE_INVALID', 'TITLE_MISMATCH')
    assert nightly.classify(nightly.eco.Abort('DRIFT_TYPE'), 'ECO', True) == ('SCHEMA_DRIFT', 'DRIFT_TYPE')

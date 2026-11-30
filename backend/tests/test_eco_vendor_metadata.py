"""0028 단계 1 — sync_eco_competency.py --inspect-metadata. 업체 접속 없음(가짜 pymysql), PostgreSQL 접속 없음.

고정문 1·2·3·6 순서·허용 목록, rev2 §3-3 타입 매핑(표 밖이면 중단), 스펙 파일 모양, 호스트·비밀 비노출, 재시도 없음.
"""
import importlib.util
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('sync_eco_competency_meta', ROOT / 'backend/scripts/sync_eco_competency.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

SECRET_HOST, SECRET_USER, SECRET_PASSWORD = 'vendor-host-mq47.example.test', 'vendor-user-mq47', 'pw-mq47-secret'
PT, APP = 'VW_ECO_ROADMAP_PROGRAM_TOPIC', 'VW_ECO_ROADMAP_APPLICATION'
# rev2 §3-3 원문 그대로(작업지시서에서 복사). 스크립트 상수가 이 글자와 한 글자라도 다르면 실패한다.
REV2_STATEMENTS = [
    'SET SESSION max_execution_time = 60000',
    'START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY',
    "SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE FROM "
    "information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN "
    "('VW_ECO_ROADMAP_PROGRAM_TOPIC','VW_ECO_ROADMAP_APPLICATION') ORDER BY TABLE_NAME, ORDINAL_POSITION",
    'COMMIT',
]


def meta(extra_app=()):
    return [(APP, 1, 'application_id', 'bigint', 'bigint unsigned', 'NO'),
            (APP, 2, 'student_id', 'varchar', 'varchar(40)', 'YES'),
            (APP, 3, 'skill_scores', 'json', 'json', 'YES'),
            (APP, 4, 'updated_at', 'datetime', 'datetime', 'YES'),
            *extra_app,
            (PT, 1, 'program_id', 'int', 'int', 'NO'),
            (PT, 2, 'topic_id', 'int', 'int unsigned', 'NO'),
            (PT, 3, 'program_detail', 'longtext', 'longtext', 'YES'),
            (PT, 4, 'point', 'decimal', 'decimal(10,2)', 'YES')]


class FakeMySql:
    """pymysql 대역: 접속 인자·시도 횟수·실행 문장을 기록하고 메타 행만 돌려준다."""

    def __init__(self, rows=None, fail=None):
        self.rows, self.fail, self.attempts, self.kwargs, self.executed = rows, fail, 0, None, []
        self.cursors = SimpleNamespace(SSCursor='ss')

    def connect(self, **kwargs):
        self.attempts += 1
        self.kwargs = kwargs
        if self.fail:
            raise self.fail(kwargs)
        fake = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, statement):
                fake.executed.append(statement)

            def fetchall(self):
                return list(fake.rows)
        return SimpleNamespace(cursor=Cursor, close=lambda: None)


@pytest.fixture
def no_postgres(monkeypatch):
    opened = []
    monkeypatch.setitem(sys.modules, 'psycopg', SimpleNamespace(connect=lambda *a, **k: opened.append(1)))
    return opened


@pytest.fixture
def env_file(tmp_path):
    path = tmp_path / 'vendor.env'
    path.write_text(f'pro_ip : {SECRET_HOST}:3307\npro_id : {SECRET_USER}\npro_pw : {SECRET_PASSWORD}\n',
                    encoding='utf-8')
    return path


@pytest.fixture
def spec_path(tmp_path, monkeypatch):
    path = tmp_path / 'eco' / 'vendor_view_columns.json'
    monkeypatch.setattr(sync, 'SPEC_PATH', path)
    return path


def test_metadata_runs_exactly_the_rev2_statements_in_order(monkeypatch):
    fake = FakeMySql(meta())
    monkeypatch.setitem(sys.modules, 'pymysql', fake)
    vendor = sync.Vendor(dict(host='h', port=1, user='u', password='p'), 'coursemos')
    assert vendor.inspect_metadata() == meta()
    assert fake.executed == REV2_STATEMENTS == list(sync.METADATA_STATEMENTS)
    assert (fake.kwargs['autocommit'], fake.kwargs['charset'], fake.kwargs['connect_timeout'],
            fake.kwargs['read_timeout'], fake.kwargs['write_timeout']) == (False, 'utf8mb4', 5, 120, 10)
    # 메타 문: 현재 DB 만, 받은 두 뷰 이름만. 다른 객체 나열·행 값 조회 없음.
    sql = sync.METADATA_SQL
    assert 'TABLE_SCHEMA = DATABASE()' in sql and re.findall(r"'([^']*)'", sql) == [PT, APP]
    assert 'SHOW' not in sql.upper() and 'information_schema.TABLES' not in sql
    assert not any(f'FROM {view}' in s for s in fake.executed for view in (PT, APP))


@pytest.mark.parametrize('statement', [
    'SHOW TABLES',
    'SELECT TABLE_NAME FROM information_schema.TABLES',
    f'SELECT * FROM {APP}',
    sync.SELECT_SQL[APP],                                   # 데이터 문(고정문 5)도 메타 모드에서는 거부
    ('SELECT application_id,student_id,program_id,topic_id,application_status_code,is_completed,'   # 0026 옛 문장
     'completion_date,skill_scores,updated_at FROM VW_ECO_ROADMAP_APPLICATION WHERE skill_scores IS NOT NULL'),
    'START TRANSACTION READ ONLY',                          # 기존 시작문(스냅숏 없음)
    sync.METADATA_SQL + ';',
    sync.METADATA_SQL.lower(),
    sync.METADATA_SQL.replace('TABLE_SCHEMA = DATABASE() AND ', ''),
])
def test_metadata_allowlist_rejects_anything_else(monkeypatch, statement):
    fake = FakeMySql(meta())
    monkeypatch.setitem(sys.modules, 'pymysql', fake)
    vendor = sync.Vendor(dict(host='h', port=1, user='u', password='p'), 'coursemos')
    cursor = vendor.connection.cursor()
    with pytest.raises(ValueError):
        vendor._execute(cursor, statement, sync.METADATA_STATEMENTS)
    assert fake.executed == []


@pytest.mark.parametrize('data_type,column_type,expected', [
    ('tinyint', 'tinyint(1)', 'bigint'),
    ('tinyint', 'tinyint unsigned', 'bigint'),
    ('smallint', 'smallint unsigned', 'bigint'),
    ('mediumint', 'mediumint', 'bigint'),
    ('int', 'int(11)', 'bigint'),
    ('int', 'int unsigned', 'bigint'),
    ('bigint', 'bigint', 'bigint'),
    ('bigint', 'bigint(20)', 'bigint'),
    ('bigint', 'bigint unsigned', 'numeric(20,0)'),
    ('bigint', 'bigint(20) unsigned zerofill', 'numeric(20,0)'),
    ('decimal', 'decimal(10,2)', 'numeric(10,2)'),
    ('decimal', 'decimal(5,0) unsigned', 'numeric(5,0)'),
    ('char', 'char(1)', 'text'),
    ('varchar', 'varchar(255)', 'text'),
    ('tinytext', 'tinytext', 'text'),
    ('text', 'text', 'text'),
    ('mediumtext', 'mediumtext', 'text'),
    ('longtext', 'longtext', 'text'),
    ('enum', "enum('A','B')", 'text'),
    ('set', "set('a','b')", 'text'),
    ('json', 'json', 'text'),
    ('datetime', 'datetime', 'timestamp(0) without time zone'),
    ('datetime', 'datetime(6)', 'timestamp(6) without time zone'),
    ('timestamp', 'timestamp', 'timestamp(0) without time zone'),
    ('timestamp', 'timestamp(3)', 'timestamp(3) without time zone'),
    ('date', 'date', 'date'),
    ('VARCHAR', 'VARCHAR(10)', 'text'),
    # 표 밖 → None(구현 중단·revision 요청)
    ('float', 'float', None), ('double', 'double', None), ('bit', 'bit(1)', None), ('binary', 'binary(16)', None),
    ('varbinary', 'varbinary(16)', None), ('blob', 'blob', None), ('longblob', 'longblob', None),
    ('time', 'time', None), ('year', 'year', None), ('geometry', 'geometry', None),
    ('decimal', 'decimal', None),                           # 정밀도를 읽을 수 없으면 추측하지 않는다
])
def test_type_mapping_table(data_type, column_type, expected):
    assert sync.map_pg_type(data_type, column_type) == expected


def test_write_spec_shape(spec_path):
    out, err = [], []
    rows = [tuple(v.encode() if isinstance(v, str) else v for v in r) for r in meta()]   # bytes 로 와도 같다
    assert sync.report_metadata(rows, True, out.append, err.append) == 0
    written = json.loads(spec_path.read_text(encoding='utf-8'))
    assert json.loads(out[0]) == written and err == ['WROTE vendor_view_columns.json']
    assert set(written) == {'source', 'typeMapping', 'inspectedAt', 'views'} and set(written['views']) == {PT, APP}
    assert written['views'][PT]['key'] == ['program_id', 'topic_id'] and written['views'][APP]['key'] == ['application_id']
    assert all(written['views'][v]['summary'] for v in (PT, APP))
    app_cols = written['views'][APP]['columns']
    assert [c['ORDINAL_POSITION'] for c in app_cols] == [1, 2, 3, 4]
    assert app_cols[0] == dict(ORDINAL_POSITION=1, COLUMN_NAME='application_id', DATA_TYPE='bigint',
                               COLUMN_TYPE='bigint unsigned', IS_NULLABLE='NO', pg_type='numeric(20,0)')
    assert [c['pg_type'] for c in app_cols[1:]] == ['text', 'text', 'timestamp(0) without time zone']
    assert [c['pg_type'] for c in written['views'][PT]['columns']] == ['bigint', 'bigint', 'text', 'numeric(10,2)']


def test_print_only_without_write_spec(spec_path):
    out = []
    assert sync.report_metadata(meta(), False, out.append, lambda _: None) == 0
    assert not spec_path.exists() and set(json.loads(out[0])['views']) == {PT, APP}


def test_unmapped_type_stops_and_names_the_column(spec_path):
    out, err = [], []
    rows = meta(extra_app=[(APP, 5, 'ratio', 'double', 'double', 'YES')])
    assert sync.report_metadata(rows, True, out.append, err.append) == 1
    assert 'PG_TYPE_UNMAPPED VW_ECO_ROADMAP_APPLICATION.ratio DATA_TYPE=double COLUMN_TYPE=double' in err
    assert any('METADATA STOP' in line for line in err) and not spec_path.exists()
    # 중단해도 메타 전체는 출력된다(같은 실행을 다시 하지 않도록).
    assert json.loads(out[0])['views'][APP]['columns'][4]['pg_type'] is None


def test_missing_view_key_or_name_case_stops(spec_path):
    err = []
    only_app = [r for r in meta() if r[0] == APP]
    assert sync.report_metadata(only_app, True, lambda _: None, err.append) == 1
    assert f'VIEW_MISSING {PT}' in err
    err.clear()
    no_key = [r for r in meta() if r[2] != 'topic_id']
    assert sync.report_metadata(no_key, True, lambda _: None, err.append) == 1
    assert f'KEY_COLUMN_MISSING {PT}.topic_id' in err
    err.clear()
    lower = [(r[0].lower(), *r[1:]) if r[0] == PT else r for r in meta()]
    assert sync.report_metadata(lower, True, lambda _: None, err.append) == 1
    assert f'VIEW_NAME_UNEXPECTED {PT.lower()}' in err and f'VIEW_MISSING {PT}' in err
    assert not spec_path.exists()
    err.clear()
    assert sync.report_metadata([], True, lambda _: None, err.append) == 1   # 다른 DB·권한 없음 → 0행
    assert {f'VIEW_MISSING {PT}', f'VIEW_MISSING {APP}'} <= set(err)


def test_main_reads_env_file_once_never_opens_postgres_and_leaks_nothing(monkeypatch, capsys, env_file, spec_path,
                                                                        no_postgres):
    fake = FakeMySql(meta())
    monkeypatch.setitem(sys.modules, 'pymysql', fake)
    assert sync.main(['--inspect-metadata', '--write-spec', '--vendor-env-file', str(env_file)]) == 0
    assert fake.attempts == 1 and no_postgres == []
    assert (fake.kwargs['host'], fake.kwargs['port'], fake.kwargs['user'], fake.kwargs['password'],
            fake.kwargs['database']) == (SECRET_HOST, 3307, SECRET_USER, SECRET_PASSWORD, 'coursemos')
    captured = capsys.readouterr()
    seen = captured.out + captured.err + spec_path.read_text(encoding='utf-8')
    assert not any(s in seen for s in (SECRET_HOST, SECRET_USER, SECRET_PASSWORD))


def test_login_failure_is_one_attempt_and_error_line_has_no_secrets(monkeypatch, capsys, env_file, spec_path,
                                                                   no_postgres):
    class OperationalError(Exception):
        pass

    def deny(kwargs):
        return OperationalError(1045, f"Access denied for user '{kwargs['user']}'@'{kwargs['host']}' "
                                      f"(password {kwargs['password']})")
    fake = FakeMySql(fail=deny)
    monkeypatch.setitem(sys.modules, 'pymysql', fake)
    with pytest.raises(OperationalError) as caught:
        sync.main(['--inspect-metadata', '--write-spec', '--vendor-env-file', str(env_file)])
    line = sync.error_line(caught.value)
    assert line == 'FAILED (OperationalError, errno 1045); existing copy unchanged.'
    assert fake.attempts == 1 and fake.executed == [] and no_postgres == [] and not spec_path.exists()
    captured = capsys.readouterr()
    assert not any(s in line + captured.out + captured.err for s in (SECRET_HOST, SECRET_USER, SECRET_PASSWORD))


@pytest.mark.parametrize('argv', [
    ['--write-spec'],                                       # 메타 모드 없이 스펙 쓰기 금지
    ['--inspect-metadata', '--publish'],
    ['--inspect-metadata', '--dry-run'],
    [],                                                     # 기존 경로는 여전히 PG 비밀 파일 필수
])
def test_argument_guards(argv, monkeypatch, no_postgres):
    fake = FakeMySql(meta())
    monkeypatch.setitem(sys.modules, 'pymysql', fake)
    with pytest.raises(SystemExit) as caught:
        sync.main(argv)
    assert caught.value.code == 2 and fake.attempts == 0 and no_postgres == []

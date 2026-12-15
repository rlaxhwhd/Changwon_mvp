"""0026 이뤄드림 수집기(sync_eco_competency.py) — 업체 접속 없음. 가짜 업체 행만 쓴다.

검증(전체 중단)·제외(행만)·공개(한 트랜잭션·하한·lock)·비밀/학번 비노출. 공개 시험은 격리 테스트 DB 의 eco 표를 실제로
교체하므로 각 시험 끝에 두 표를 비운다(eco.sync_run 은 append-only 라 시험 기록 행이 남는다 — 격리 DB 전용).
"""
import copy
from datetime import datetime
import importlib.util
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import random

import psycopg
import pytest

from app.settings import settings

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('sync_eco_competency', ROOT / 'backend/scripts/sync_eco_competency.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

TITLES = {1: 'T1', 2: 'T2', 3: 'T3', 4: 'T4', 5: 'T5'}
SECRET_HOST, SECRET_USER, SECRET_PASSWORD = 'vendor-host-zq81.example.test', 'vendor-user-zq81', 'pw-zq81-secret'


def element(essential=1, point='1', title=None, child=0):
    return f'{{"essential":{essential},"title":"{title or "T" + str(essential)}","child":{child},"point":{point}}}'


def row(app_id, student='ecoS0001', elements=None, status='CONFIRMED', completed=1):
    raw = '[' + ','.join(elements if elements is not None else [element()]) + ']'
    return (app_id, student, 7, 9, status, completed, None, raw, None)


def rows(n, start=1):
    return [row(i, f'ecoS{i:04d}', [element(1 + i % 5, '0.5'), element(2, '1')]) for i in range(start, start + n)]


def code(raw_rows, titles=TITLES):
    with pytest.raises(sync.Abort) as caught:
        sync.validate(raw_rows, titles)
    return caught.value.code


@pytest.mark.parametrize('raw,expected', [
    ('[{"essential":1,', 'SKILL_SCORES_JSON'),
    ('[{"essential":1,"title":"T1","child":0,"point":NaN}]', 'SKILL_SCORES_JSON'),
    ('[{"essential":1,"title":"T1","child":0,"point":Infinity}]', 'SKILL_SCORES_JSON'),
    ('[{"essential":1,"title":"T1","child":0,"point":true}]', 'POINT_VALUE'),
    ('[{"essential":1,"title":"T1","child":0,"point":"1"}]', 'POINT_VALUE'),
    ('[{"essential":1,"title":"T1","child":0,"point":-0.1}]', 'POINT_VALUE'),
    ('[{"essential":"1","title":"T1","child":0,"point":1}]', 'ESSENTIAL_VALUE'),
    ('[{"essential":true,"title":"T1","child":0,"point":1}]', 'ESSENTIAL_VALUE'),
    ('[{"essential":6,"title":"T6","child":0,"point":1}]', 'ESSENTIAL_VALUE'),
    ('[{"essential":1,"title":"T1","child":1,"point":1}]', 'CHILD_VALUE'),
    ('[{"essential":1,"title":"Other","child":0,"point":1}]', 'TITLE_MISMATCH'),
    ('[{"essential":1,"title":"T1","child":0,"point":1,"extra":1}]', 'SKILL_SCORES_KEYS'),
    ('[{"essential":1,"title":"T1","child":0}]', 'SKILL_SCORES_KEYS'),
    ('[{"essential":1,"essential":2,"title":"T1","child":0,"point":1}]', 'SKILL_SCORES_JSON'),
    ('{"essential":1}', 'SKILL_SCORES_NOT_ARRAY'),
    (b'[\xff]', 'SKILL_SCORES_ENCODING'),
])
def test_invalid_skill_scores_abort_everything(raw, expected):
    assert code([*rows(3), (99, 'ecoS0099', None, None, 'CONFIRMED', 1, None, raw, None)]) == expected


def test_duplicate_application_and_type_drift_abort():
    assert code([*rows(2), row(1)]) == 'APPLICATION_ID_DUPLICATE'
    assert code([(True, 'ecoS1', None, None, 'CONFIRMED', 1, None, '[]', None)]) == 'APPLICATION_ID_TYPE'
    assert code([(1, 'ecoS1', None, None, 'CONFIRMED', 2, None, '[]', None)]) == 'IS_COMPLETED_TYPE'
    assert code([(1, 'ecoS1', None, None, 'CONFIRMED', 'true', None, '[]', None)]) == 'IS_COMPLETED_TYPE'
    assert sync._completed('TRUE') is True and sync._completed('FALSE') is False   # 업체 명세 문자열


def test_valid_rows_decimal_sums_empty_arrays_and_excluded_student_numbers():
    raw_rows = [row(1, 'ecoS0001', [element(1, '0.1'), element(1, '0.2'), element(3, '16')]),
                row(2, 'ecoS0001', []),                                     # 빈 배열 — 원값만, 지급 행 0
                row(3, 'eco S0003', [element(2, '1')]),                     # 공백 포함 학번 — 행만 제외
                row(4, '', [element(2, '1')]), row(5, None, [element(2, '1')]),
                row(6, 'ecoS0006', [element(2, '1.25')], status='WAITING', completed=0)]
    apps, points, report, titles, students = sync.validate(raw_rows, TITLES)
    assert [a[0] for a in apps] == [1, 2, 6] and students == {'ecoS0001', 'ecoS0006'}
    assert len(points) == 4 and all(isinstance(p[5], (int, Decimal)) and not isinstance(p[5], float) for p in points)
    assert report['byEssential']['1'] == dict(elements=2, pointSum='0.3', min='0.1', max='0.2', maxScale=1)
    assert report['byEssential']['3']['pointSum'] == '16' and report['byEssential']['2']['maxScale'] == 2
    assert (report['excludedStudentIdRows'], report['emptyArrayRows'], report['duplicateEssentialApplications']) == (3, 1, 1)
    assert report['statusByCompleted'] == {'CONFIRMED|True': 2, 'WAITING|False': 1}
    assert report['notConfirmedOrIncompleteRows'] == 1
    assert titles == [dict(essential=1, title='T1', elements=2), dict(essential=2, title='T2', elements=1),
                      dict(essential=3, title='T3', elements=1)]
    # 집계에 학번이 없다.
    assert not any(s in json.dumps(report) for s in ('ecoS0001', 'ecoS0006', 'eco S0003'))
    # 제목 미고정(첫 dry-run)이면 제목은 검사하지 않고 보고만 한다.
    assert sync.validate([row(1, 'ecoS1', [element(1, '1', title='Anything')])], None)[2]['titlesPinned'] is False


def test_vendor_env_reads_three_keys_only_and_errors_carry_no_values(tmp_path, monkeypatch):
    env = tmp_path / 'vendor.env'
    env.write_text(f'# c\nOTHER_SECRET=keep-out\npro_ip={SECRET_HOST}:3307\npro_id={SECRET_USER}\n'
                   f'pro_pw="{SECRET_PASSWORD}"\n', encoding='utf-8')
    conf = sync.read_vendor_env(env)
    assert conf == dict(host=SECRET_HOST, port=3307, user=SECRET_USER, password=SECRET_PASSWORD)
    assert 'keep-out' not in json.dumps(conf) and 'OTHER_SECRET' not in __import__('os').environ
    # 실제 .env.local 형식 「key : value」(값 안의 ':' 와 '=' 는 보존).
    env.write_text(f'ip : 10.0.0.1:1521\npro_ip : {SECRET_HOST}:3307\npro_id : {SECRET_USER}\npro_pw : a=b:c\n',
                   encoding='utf-8')
    assert sync.read_vendor_env(env) == dict(host=SECRET_HOST, port=3307, user=SECRET_USER, password='a=b:c')
    env.write_text(f'pro_ip={SECRET_HOST}\n', encoding='utf-8')
    with pytest.raises(sync.Abort) as caught:
        sync.read_vendor_env(env)
    assert caught.value.counts == {'missing': ['pro_id', 'pro_pw']}
    assert SECRET_HOST not in sync.error_line(caught.value)

    class OperationalError(Exception):
        pass
    def refuse(**kwargs):
        raise OperationalError(2003, f"Can't connect to MySQL server on '{kwargs['host']}' as {kwargs['user']}")
    monkeypatch.setitem(__import__('sys').modules, 'pymysql', SimpleNamespace(connect=refuse))
    with pytest.raises(OperationalError) as caught:
        sync.Vendor(dict(host=SECRET_HOST, port=3306, user=SECRET_USER, password=SECRET_PASSWORD), 'coursemos')
    line = sync.error_line(caught.value)
    assert line == 'FAILED (OperationalError, errno 2003); existing copy unchanged.'
    assert not any(s in line for s in (SECRET_HOST, SECRET_USER, SECRET_PASSWORD))


# ── 0028 T4 — 업체 두 뷰 전체 사본 · 키 기반 diff · 지급 행 파생(격리 테스트 DB, 가짜 업체만) ─────────────────
PROGRAM, APPLICATION = sync.PROGRAM, sync.APPLICATION
P_COLS, A_COLS = sync.COPY_COLUMNS[PROGRAM], sync.COPY_COLUMNS[APPLICATION]
STAMP = datetime(2026, 3, 2, 9, 30)
TARGET_USER = 'tud-marker-zq81'


def meta(spec=None):
    spec = spec or sync.COPY_SPEC
    return [(view, c['ORDINAL_POSITION'], c['COLUMN_NAME'], c['DATA_TYPE'], c['COLUMN_TYPE'], c['IS_NULLABLE'])
            for view in sorted(sync.VENDOR_VIEWS) for c in spec[view]['columns']]


def drifted_spec(view, index, **changes):
    spec = copy.deepcopy(sync.COPY_SPEC)
    spec[view]['columns'][index].update(changes)
    return spec


def typed_default(view, name):
    pg_type = next(c['pg_type'] for c in sync.COPY_SPEC[view]['columns'] if c['COLUMN_NAME'] == name)
    if pg_type == 'bigint':
        return 1
    if pg_type.startswith('numeric'):
        return Decimal('1.500')
    if pg_type.startswith('timestamp'):
        return STAMP
    return f'{name}-v'


def program(pid, tid=1, **values):
    values = dict(dict(program_id=pid, topic_id=tid, essential_skills='[1,2]', target_course_data=None,
                       target_user_data=TARGET_USER), **values)
    return tuple(values[c] if c in values else typed_default(PROGRAM, c) for c in P_COLS)


def application(app_id, student='ecoS0001', elements=None, status='CONFIRMED', completed='TRUE', skill=True, **values):
    raw = ('[' + ','.join(elements if elements is not None else [element()]) + ']') if skill else None
    values = dict(dict(application_id=app_id, student_id=student, program_id=1, topic_id=1, applied_at=STAMP,
                       application_status_code=status, application_status='확정', is_completed=completed,
                       completion_date=None, skill_scores=raw, updated_at=STAMP), **values)
    return tuple(values[c] for c in A_COLS)


class FakeVendor:
    def __init__(self, programs, applications, metadata=None):
        self.programs, self.applications, self.metadata, self.calls = programs, applications, metadata, 0

    def read(self, sink):
        self.calls += 1
        sink.metadata(self.metadata if self.metadata is not None else meta())
        sink.rows(PROGRAM, iter(self.programs))
        sink.rows(APPLICATION, iter(self.applications))


TABLES = {PROGRAM: 'eco.vw_eco_roadmap_program_topic', APPLICATION: 'eco.vw_eco_roadmap_application',
          sync.POINTS: 'eco.roadmap_application_skill_point'}


def clean(conn):
    for table in (TABLES[sync.POINTS], TABLES[APPLICATION], TABLES[PROGRAM]):
        conn.execute(f'DELETE FROM {table}')


@pytest.fixture
def pg():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as conn:
        clean(conn)
        try:
            yield conn
        finally:
            clean(conn)


def last_run(pg):
    return pg.execute('SELECT status,report FROM eco.sync_run ORDER BY finished_at DESC, started_at DESC LIMIT 1').fetchone()


def physical(pg):
    return {n: set(pg.execute(f'SELECT ctid::text, xmin::text FROM {t}').fetchall()) for n, t in TABLES.items()}


def copy_rows(pg, view):
    cols = ','.join(sync.COPY_COLUMNS[view])
    key = ','.join(sync.COPY_KEYS[view])
    return pg.execute(f'SELECT {cols} FROM {TABLES[view]} ORDER BY {key}').fetchall()


def point_rows(pg):
    return pg.execute('SELECT application_id,seq,student_id,essential,child,point FROM '
                      'eco.roadmap_application_skill_point ORDER BY 1,2').fetchall()


def publish(pg, programs, applications, out=None, metadata=None, on_publish=None):
    return sync.run(SimpleNamespace(publish=True), FakeVendor(programs, applications, metadata), pg, TITLES,
                    out=out or (lambda *_: None), on_publish=on_publish)


def dataset(base):
    programs = [program(base + i, t) for i in range(3) for t in (1, 2)]
    apps = [application(base + i, f'ecoS{i:04d}', [element(1 + i % 5, '0.5'), element(2, '1')]) for i in range(8)]
    apps += [application(base + 8, 'ecoS0008', status='WRITING', completed='FALSE', skill=False),   # 작성 중·미지급
             application(base + 9, ' bad id', [element(3, '2')]),                                   # 학번 형식 이상
             application(base + 10, None, skill=False)]                                            # 학번 NULL
    return programs, apps


def expected_points(apps):
    projected = [tuple(r[A_COLS.index(c)] for c in sync.DERIVED_COLUMNS) for r in apps if r[A_COLS.index('skill_scores')]]
    return sorted((a, s, st, e, c, Decimal(p)) for a, s, st, e, c, p in sync.validate(projected, TITLES)[1])


def test_t4_a_d_all_columns_and_rows_and_points_equal_0026_derivation(pg):
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    printed, hooked = [], []
    result = publish(pg, programs, apps, printed.append, on_publish=lambda conn, report: hooked.append(report))
    assert [tuple(r) for r in copy_rows(pg, PROGRAM)] == sorted(programs, key=lambda r: (r[0], r[2]))
    assert [tuple(r) for r in copy_rows(pg, APPLICATION)] == sorted(apps, key=lambda r: r[0])   # WRITING·NULL·학번 이상 포함
    assert [tuple(r) for r in point_rows(pg)] == expected_points(apps)
    assert len(expected_points(apps)) == 16                                       # 학번 이상 행은 지급 행에서만 제외
    assert result['views'][APPLICATION] == dict(status='published', rows=11, inserted=11, updated=0, deleted=0)
    assert result['views'][sync.POINTS]['inserted'] == 16 and hooked and hooked[0]['views'] == result['views']
    status, stored = last_run(pg)
    assert status == 'PUBLISHED' and stored['excludedStudentIdRows'] == 1 and stored['viewRows'][PROGRAM] == 6
    # 학번·target_user_data 값은 출력·보고 어디에도 없다(건수만).
    text = json.dumps(stored, ensure_ascii=False) + '\n'.join(printed)
    assert not any(s in text for s in ('ecoS0001', 'ecoS0007', ' bad id', TARGET_USER))


def test_t4_b_c_rerun_writes_nothing_then_only_changed_rows(pg):
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    publish(pg, programs, apps)
    before = physical(pg)
    again = publish(pg, programs, apps)
    assert all(v['status'] == 'unchanged' and v['inserted'] == v['updated'] == v['deleted'] == 0
               for v in again['views'].values())
    assert physical(pg) == before
    # 신청서 1행 수정(상태만) · 1행 추가 · 1행 삭제, 프로그램 1행 수정
    changed_apps = [application(base, 'ecoS0000', [element(1, '0.5'), element(2, '1')], status='WAITING'),
                    *apps[1:7], *apps[8:], application(base + 99, 'ecoS0099', [element(4, '3')])]
    changed_programs = [program(base, 1, program_name='바뀐 이름'), *programs[1:]]
    result = publish(pg, changed_programs, changed_apps)
    assert {k: (v['inserted'], v['updated'], v['deleted']) for k, v in result['views'].items()} == {
        PROGRAM: (0, 1, 0), APPLICATION: (1, 1, 1), sync.POINTS: (1, 0, 2)}
    after = physical(pg)
    assert len(before[APPLICATION] - after[APPLICATION]) == 2                          # 수정 1 + 삭제 1
    assert [tuple(r) for r in point_rows(pg)] == expected_points(changed_apps)


def test_t4_e_i_invalid_values_abort_everything(pg):
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    publish(pg, programs, apps)
    before = {v: copy_rows(pg, v) for v in (PROGRAM, APPLICATION)}, point_rows(pg)
    bad_skill = [*apps[:-1], application(base + 50, 'ecoS0050', [element(child=1)])]
    with pytest.raises(sync.Abort) as caught:
        publish(pg, programs, bad_skill)
    assert (caught.value.failure, caught.value.code) == ('VALUE_INVALID', 'CHILD_VALUE')
    assert last_run(pg)[1]['code'] == 'CHILD_VALUE'
    bad_stamp = [*apps[:-1], application(base + 51, 'ecoS0051', updated_at='0000-00-00 00:00:00')]
    with pytest.raises(sync.Abort) as caught:
        publish(pg, programs, bad_stamp)
    assert (caught.value.failure, caught.value.code) == ('VALUE_INVALID', 'TIMESTAMP_VALUE')
    assert ({v: copy_rows(pg, v) for v in (PROGRAM, APPLICATION)}, point_rows(pg)) == before


@pytest.mark.parametrize('case,failure,code', [
    ('dup_key', 'KEY_DUPLICATE', 'KEY_DUPLICATE'),
    ('null_key', 'KEY_DUPLICATE', 'KEY_NULL'),
    ('zero', 'ROW_DROP', 'ZERO_ROWS'),
    ('drop', 'ROW_DROP', 'ROW_DECREASE'),
    ('added_column', 'SCHEMA_DRIFT', 'DRIFT_COLUMNS'),
    ('reordered', 'SCHEMA_DRIFT', 'DRIFT_COLUMNS'),
    ('data_type', 'SCHEMA_DRIFT', 'DRIFT_TYPE'),
    ('sign', 'SCHEMA_DRIFT', 'DRIFT_TYPE'),
    ('decimal_scale', 'SCHEMA_DRIFT', 'DRIFT_TYPE'),
    ('missing_view', 'SCHEMA_DRIFT', 'DRIFT_VIEW_MISSING'),
])
def test_t4_f_key_rowdrop_and_drift_abort(pg, case, failure, code):
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    publish(pg, programs, apps)
    before = physical(pg)
    metadata = None
    if case == 'dup_key':
        programs = [*programs, programs[0]]
    elif case == 'null_key':   # 프로그램 뷰 키 NULL 은 여전히 중단(신청 뷰는 건너뛰기 테스트 참고)
        programs = [*programs, (None, *programs[0][1:])]
    elif case == 'zero':
        apps = []
    elif case == 'drop':
        apps = apps[:8]
    elif case == 'added_column':
        metadata = meta() + [(PROGRAM, 55, 'extra', 'int', 'int(11)', 'YES')]
    elif case == 'reordered':
        rows = meta()
        i = next(n for n, r in enumerate(rows) if r[0] == APPLICATION and r[1] == 2)
        rows[i], rows[i + 1] = (APPLICATION, 2) + rows[i + 1][2:], (APPLICATION, 3) + rows[i][2:]
        metadata = rows
    elif case == 'data_type':
        metadata = meta(drifted_spec(APPLICATION, 1, DATA_TYPE='int', COLUMN_TYPE='int(11)'))
    elif case == 'sign':
        metadata = meta(drifted_spec(APPLICATION, 0, COLUMN_TYPE='int(11) unsigned'))
    elif case == 'decimal_scale':
        metadata = meta(drifted_spec(PROGRAM, P_COLS.index('mileage'), COLUMN_TYPE='decimal(12,2)'))
    elif case == 'missing_view':
        metadata = [r for r in meta() if r[0] != PROGRAM]
    with pytest.raises(sync.Abort) as caught:
        publish(pg, programs, apps, metadata=metadata)
    assert (caught.value.failure, caught.value.code) == (failure, code)
    assert physical(pg) == before and last_run(pg)[0] == 'ABORTED'


def test_t4_f_length_only_change_and_bad_json_are_reported_not_stopped(pg):
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    programs[0] = program(base, 1, essential_skills='{not json')
    spec = drifted_spec(APPLICATION, A_COLS.index('student_id'), COLUMN_TYPE='varchar(250)')
    result = publish(pg, programs, apps, metadata=meta(spec))
    assert result['published'] and result['columnTypeChanges'] == 1
    assert result['jsonUnparsable'] == {'essential_skills': 1}


def test_application_null_key_rows_get_stable_synthetic_keys_and_integer_widening_is_reported(pg):
    # 2026-12-15: 신청번호 없는 옛 적립 행은 학생·프로그램·주제로 만든 음수 키로 점수까지 싣는다.
    # 셋 중 하나가 없으면 건너뛴다. int→bigint 는 중단하지 않는다.
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    spec = drifted_spec(APPLICATION, A_COLS.index('program_id'), DATA_TYPE='bigint', COLUMN_TYPE='bigint(20)')
    legacy = application(None, 'ecoS0001', status=None, completed=None, applied_at=None, program_id=9, topic_id=9)
    no_topic = application(None, 'ecoS0001', skill=False, topic_id=None)
    for _ in range(2):   # 다시 받아도 같은 키 — 두 번째는 변경 0
        result = publish(pg, programs, [*apps, legacy, no_topic], metadata=meta(spec))
        assert result['published'] and result['syntheticApplicationIds'] == 1
        assert result['skippedApplicationIdNull'] == 1
        assert result['viewRows'][APPLICATION] == len(apps) + 1
    keys = pg.execute('SELECT application_id FROM eco.roadmap_application_skill_point WHERE application_id < 0').fetchall()
    assert len(keys) == 1


def test_t4_g_vendor_runs_exactly_the_six_statements(monkeypatch):
    executed = []

    class Cursor:
        def __init__(self, *args):
            self.pending = []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, statement):
            executed.append(statement)
            self.pending = (meta() if statement == sync.METADATA_SQL else [program(1)] if PROGRAM in statement
                            else [application(1)] if APPLICATION in statement else [])

        def fetchall(self):
            rows, self.pending = self.pending, []
            return rows

        def fetchone(self):
            return self.pending.pop(0) if self.pending else None

    fake = SimpleNamespace(connect=lambda **k: SimpleNamespace(cursor=Cursor, close=lambda: None),
                           cursors=SimpleNamespace(SSCursor='ss'))
    monkeypatch.setitem(__import__('sys').modules, 'pymysql', fake)
    vendor = sync.Vendor(dict(host='h', port=1, user='u', password='p'), 'coursemos')
    seen = {}

    class Sink:
        def metadata(self, rows):
            seen['meta'] = len(rows)

        def rows(self, view, rows):
            seen[view] = list(rows)
    vendor.read(Sink())
    assert executed == list(sync.VENDOR_STATEMENTS) and len(executed) == 6
    assert executed[1] == 'START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY'
    assert executed[3] == 'SELECT ' + ','.join(f'`{c}`' for c in P_COLS) + ' FROM VW_ECO_ROADMAP_PROGRAM_TOPIC'
    assert executed[4] == 'SELECT ' + ','.join(f'`{c}`' for c in A_COLS) + ' FROM VW_ECO_ROADMAP_APPLICATION'
    assert (len(P_COLS), len(A_COLS)) == (54, 11) and seen['meta'] == 65 and len(seen[PROGRAM]) == 1
    for statement in ('SHOW TABLES', f'SELECT * FROM {APPLICATION}', 'START TRANSACTION READ ONLY',
                      sync.VENDOR_STATEMENTS[3] + ' WHERE 1=1'):
        with pytest.raises(ValueError):
            vendor._execute(Cursor(), statement)


def test_t4_h_orphan_point_aborts_publication(pg, monkeypatch):
    base = random.randrange(10 ** 6, 10 ** 9)
    programs, apps = dataset(base)
    publish(pg, programs, apps)
    before = point_rows(pg)
    real = sync.validate

    def orphan(*args):
        a, points, report, titles, students = real(*args)
        return a, [*points, (base + 999, 1, 'ecoOrphan', 1, 0, Decimal(1))], report, titles, students
    monkeypatch.setattr(sync, 'validate', orphan)
    with pytest.raises(sync.Abort) as caught:
        publish(pg, programs, apps)
    assert (caught.value.failure, caught.value.code) == ('VERIFY_MISMATCH', 'ORPHAN_POINTS')
    assert point_rows(pg) == before


def test_lock_busy_and_unpinned_titles_stop_before_vendor_access(pg):
    vendor = FakeVendor(*dataset(1))
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as other:
        assert other.execute(sync.LOCK_SQL).fetchone()[0]
        with pytest.raises(sync.Abort, match='LOCK_BUSY') as caught:
            sync.run(SimpleNamespace(publish=True), vendor, pg, TITLES)
        assert caught.value.failure == 'LOCK_BUSY'
        other.execute(sync.UNLOCK_SQL)
    with pytest.raises(sync.Abort, match='TITLES_NOT_PINNED'):
        sync.run(SimpleNamespace(publish=True), vendor, pg, None)
    assert vendor.calls == 0 and last_run(pg)[1]['code'] == 'TITLES_NOT_PINNED'
    with psycopg.connect(**settings.connection_kwargs(), autocommit=True) as other:
        assert other.execute(sync.LOCK_SQL).fetchone()[0]


def test_dry_run_writes_nothing_and_prints_planned_counts_only(pg):
    runs = pg.execute('SELECT count(*) FROM eco.sync_run').fetchone()[0]
    printed = []
    programs, apps = dataset(random.randrange(10 ** 6, 10 ** 9))
    report = sync.run(SimpleNamespace(publish=False), FakeVendor(programs, apps), pg, None, out=printed.append)
    assert report['validRows'] == 8 and report['planned'][APPLICATION] == dict(deleted=0, updated=0, inserted=11)
    assert pg.execute('SELECT count(*) FROM eco.sync_run').fetchone()[0] == runs
    assert all(not rows for rows in physical(pg).values())
    text = '\n'.join(printed)
    assert '"title": "T2"' in text and 'DRY-RUN' in text
    assert not any(s in text for s in ('ecoS0001', TARGET_USER))

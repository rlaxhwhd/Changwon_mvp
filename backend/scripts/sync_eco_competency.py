"""Copy the two Iruodream (vendor) views into the PostgreSQL eco schema (183·186, handoffs 0026·0028).

eco.vw_eco_roadmap_program_topic / eco.vw_eco_roadmap_application = every column and row of the vendor views
(raw values, JSON/HTML as text). eco.roadmap_application_skill_point = skill_scores elements (0026 rules).
Default is --dry-run: read, stage in session temp tables, validate, print counts and the planned diff. No copy write.
--publish writes only the changed rows (DELETE / UPDATE … IS DISTINCT FROM / INSERT … NOT EXISTS) in one transaction.

Vendor side runs only the six fixed statements in VENDOR_STATEMENTS, in order, on one streaming cursor
(read-only consistent snapshot: both views at the same point in time).
Vendor connection values come from three keys of --vendor-env-file (pro_ip, pro_id, pro_pw). They are never
put in os.environ, argv, output, sync_run or exception text. Errors print the class name and integer errno only.
Output and eco.sync_run.report hold counts only: no student number, name or per-student score.

Dependency (once): backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-academic.txt
Dry-run (default; host, from the repo root):
  backend/.venv/Scripts/python.exe backend/scripts/sync_eco_competency.py --pg-password-file deploy/secrets/postgres_password_local
Publish (after the dry-run report was reviewed and EXPECTED_TITLES pinned):
  ... same command ... --publish
Vendor column metadata only (handoff 0028 rev2 §3-3; no PostgreSQL, no row values, one login attempt):
  backend/.venv/Scripts/python.exe backend/scripts/sync_eco_competency.py --inspect-metadata --vendor-env-file .env.local
  ... add --write-spec to write backend/eco/vendor_view_columns.json (only when every type maps).
"""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]

VENDOR_KEYS = ('pro_ip', 'pro_id', 'pro_pw')
# 0028 rev2 §3-3 fixed statements 1·2·3·6: column metadata of the two vendor views only, current database only.
VENDOR_VIEWS = ('VW_ECO_ROADMAP_PROGRAM_TOPIC', 'VW_ECO_ROADMAP_APPLICATION')
METADATA_SQL = ("SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE "
                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN "
                "('VW_ECO_ROADMAP_PROGRAM_TOPIC','VW_ECO_ROADMAP_APPLICATION') ORDER BY TABLE_NAME, ORDINAL_POSITION")
METADATA_STATEMENTS = ('SET SESSION max_execution_time = 60000',
                       'START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY', METADATA_SQL, 'COMMIT')
SPEC_PATH = ROOT / 'backend/eco/vendor_view_columns.json'
# Measured vendor metadata (team lead, 2026-11-30). Column lists below are generated from it, never typed by hand.
COPY_SPEC = json.loads(SPEC_PATH.read_text(encoding='utf-8'))['views']
COPY_COLUMNS = {view: [c['COLUMN_NAME'] for c in COPY_SPEC[view]['columns']] for view in VENDOR_VIEWS}
COPY_KEYS = {view: list(COPY_SPEC[view]['key']) for view in VENDOR_VIEWS}
SELECT_SQL = {view: 'SELECT ' + ','.join(f'`{c}`' for c in COPY_COLUMNS[view]) + f' FROM {view}' for view in VENDOR_VIEWS}
# rev2 §3-3 statements 1~6, in this order. Anything else is refused before it reaches the driver.
VENDOR_STATEMENTS = (*METADATA_STATEMENTS[:3], *(SELECT_SQL[v] for v in VENDOR_VIEWS), 'COMMIT')
PROGRAM, APPLICATION = VENDOR_VIEWS
POINTS = 'DERIVED.SKILL_POINT'          # report / summary key of eco.roadmap_application_skill_point
POINT_COLUMNS = ['application_id', 'seq', 'student_id', 'essential', 'child', 'point']
# 0026 derived-row input, by name from the full application row (old 9-column order).
DERIVED_COLUMNS = ('application_id', 'student_id', 'program_id', 'topic_id', 'application_status_code', 'is_completed',
                   'completion_date', 'skill_scores', 'updated_at')
TIMESTAMP_COLUMNS = {view: [i for i, c in enumerate(COPY_SPEC[view]['columns']) if c['pg_type'].startswith('timestamp')]
                     for view in VENDOR_VIEWS}
# JSON strings kept as text; publication reports how many do not parse (report only, never a stop). skill_scores is
# validated strictly by the 0026 rules instead.
JSON_REPORT_COLUMNS = {PROGRAM: ('essential_skills', 'target_course_data')}
# Keys and summaries come from work-order 0028 §2·§3-3 (vendor spec docs/program_view.xlsx, kept out of Git).
VIEW_SPEC = {
    'VW_ECO_ROADMAP_PROGRAM_TOPIC': dict(
        key=['program_id', 'topic_id'],
        summary='프로그램×주제 1행. 2026-01-01 이후 등록 프로그램, PREVIEW 제외. HTML 상세·JSON 문자열 컬럼 포함, '
                'target_user_data = 지정 회원 고유값. status·status_code 는 조회 시점 계산.'),
    'VW_ECO_ROADMAP_APPLICATION': dict(
        key=['application_id'],
        summary='신청서 1행(WRITING 포함 전체). skill_scores 는 미지급이면 NULL. status·status_code 는 조회 시점 계산.'),
}
# rev2 §3-3 MySQL DATA_TYPE -> PostgreSQL. Anything else stops the implementation (revision request).
INTEGER_TYPES = frozenset(('tinyint', 'smallint', 'mediumint', 'int', 'bigint'))
TEXT_TYPES = frozenset(('char', 'varchar', 'tinytext', 'text', 'mediumtext', 'longtext', 'enum', 'set', 'json'))
DECIMAL_COLUMN = re.compile(r'decimal\((\d+),(\d+)\)(?: unsigned)?(?: zerofill)?')
TIME_COLUMN = re.compile(r'(?:datetime|timestamp)(?:\(([0-6])\))?')
PG_HOSTS = ('127.0.0.1', 'db')   # loopback (host) or the compose service (sync container); nothing else
LOCK_SQL = "SELECT pg_try_advisory_lock(hashtextextended('eco-competency-sync', 0))"
UNLOCK_SQL = "SELECT pg_advisory_unlock(hashtextextended('eco-competency-sync', 0))"
ELEMENT_KEYS = frozenset(('essential', 'title', 'child', 'point'))
STUDENT_ID = re.compile(r'\S{1,40}')
# essential number -> exact vendor title. Names only validate; the mapping to ACE1~5 is by number (183 view).
# Pin these from the first dry-run report (printed titles), never by guess. --publish refuses while None.
EXPECTED_TITLES = {1: '지역형 리더역량', 2: '창의적 사고역량', 3: '실용적 융복합역량', 4: '의사소통역량', 5: '글로벌역량'}
# 2026-11-27 첫 dry-run 보고에서 고정(업체 essential 1~5 = ACE1~5 = 우리 5개 코드 순서).


# Abort code -> dc.source_sync_run failure_code (0028 §3-4). Codes not listed are value checks: VALUE_INVALID.
FAILURE = {
    'LOCK_BUSY': 'LOCK_BUSY',
    'DRIFT_VIEW_MISSING': 'SCHEMA_DRIFT', 'DRIFT_VIEW_UNEXPECTED': 'SCHEMA_DRIFT', 'DRIFT_COLUMNS': 'SCHEMA_DRIFT',
    'DRIFT_TYPE': 'SCHEMA_DRIFT',
    'KEY_NULL': 'KEY_DUPLICATE', 'KEY_DUPLICATE': 'KEY_DUPLICATE', 'APPLICATION_ID_DUPLICATE': 'KEY_DUPLICATE',
    'ZERO_ROWS': 'ROW_DROP', 'ROW_DECREASE': 'ROW_DROP',
    'STAGE_COUNT': 'VERIFY_MISMATCH', 'COUNT_MISMATCH': 'VERIFY_MISMATCH', 'ORPHAN_POINTS': 'VERIFY_MISMATCH',
    'TITLES_NOT_PINNED': 'INTERNAL', 'VENDOR_ENV_KEYS_MISSING': 'INTERNAL', 'VENDOR_ENV_HOST_FORMAT': 'INTERNAL',
}


class Abort(Exception):
    """Validation or safety stop. code is a fixed classification; counts are aggregates only."""

    def __init__(self, code, **counts):
        super().__init__(code)
        self.code = code
        self.counts = counts

    @property
    def failure(self):
        return FAILURE.get(self.code, 'VALUE_INVALID')


def read_vendor_env(path):
    """Parse only pro_ip/pro_id/pro_pw from a dotenv file. Other lines are skipped without being kept."""
    found = {}
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        # .env.local 은 「key=value」와 「key : value」가 섞여 있다. 키 바로 뒤 첫 구분자로 자른다
        # (pro_ip 값 자체에 ':' 가 있으므로 값 안의 구분자는 건드리지 않는다).
        seps = [i for i in (line.find('='), line.find(':')) if i > 0]
        if not line or line.startswith('#') or not seps:
            continue
        cut = min(seps)
        key, value = line[:cut], line[cut + 1:]
        key = key.strip()
        if key.startswith('export '):
            key = key[7:].strip()
        if key not in VENDOR_KEYS:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        found[key] = value
    missing = [k for k in VENDOR_KEYS if not found.get(k)]
    if missing:
        raise Abort('VENDOR_ENV_KEYS_MISSING', missing=missing)
    host, sep, port = found['pro_ip'].rpartition(':')
    if not sep:
        host, port = found['pro_ip'], '3306'
    if not host or not port.isdigit():
        raise Abort('VENDOR_ENV_HOST_FORMAT')
    return dict(host=host, port=int(port), user=found['pro_id'], password=found['pro_pw'])


class Vendor:
    """Read-only vendor session. Executes VENDOR_STATEMENTS or METADATA_STATEMENTS only, in order."""

    def __init__(self, conf, database):
        import pymysql  # offline importer dependency (requirements-academic.txt), not in the API image
        self.connection = pymysql.connect(host=conf['host'], port=conf['port'], user=conf['user'],
                                          password=conf['password'], database=database, charset='utf8mb4',
                                          autocommit=False, connect_timeout=5, read_timeout=120, write_timeout=10)
        self.streaming_cursor = pymysql.cursors.SSCursor

    def _execute(self, cursor, statement, allowed=VENDOR_STATEMENTS):
        if statement not in allowed:
            raise ValueError('Vendor statement is not allowlisted')
        cursor.execute(statement)

    def read(self, sink):
        """Statements 1~6 in order on one unbuffered cursor: rows stream to the sink, never held all at once."""
        with self.connection.cursor(self.streaming_cursor) as cursor:
            for statement in VENDOR_STATEMENTS[:3]:
                self._execute(cursor, statement)
            sink.metadata(list(cursor.fetchall()))
            for view, statement in zip(VENDOR_VIEWS, VENDOR_STATEMENTS[3:5]):
                self._execute(cursor, statement)
                sink.rows(view, iter(cursor.fetchone, None))
            self._execute(cursor, VENDOR_STATEMENTS[5])

    def inspect_metadata(self):
        """Column metadata rows of the two vendor views. No row value of either view is selected."""
        with self.connection.cursor() as cursor:
            for statement in METADATA_STATEMENTS[:3]:
                self._execute(cursor, statement, METADATA_STATEMENTS)
            rows = list(cursor.fetchall())
            self._execute(cursor, METADATA_STATEMENTS[3], METADATA_STATEMENTS)
        return rows

    def close(self):
        self.connection.close()


def _reject_constant(token):
    raise ValueError('non-finite JSON number')


def _unique_object(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError('duplicate JSON key')
    return dict(pairs)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _scale(value):
    if _is_int(value):
        return 0
    return max(0, -value.as_tuple().exponent)


def _timestamp(value, code):
    if value is None or (isinstance(value, datetime) and value.tzinfo is None):
        return value
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    raise Abort(code)


def _completed(value):
    if value is None or isinstance(value, bool):
        return value
    if _is_int(value) and value in (0, 1):
        return bool(value)
    if isinstance(value, (bytes, bytearray)) and len(value) == 1 and value[0] in (0, 1):
        return bool(value[0])
    # 업체 명세(docs/program_view.xlsx): is_completed = 문자열 「TRUE / FALSE」. 그 두 값만 받는다.
    if isinstance(value, str) and value in ('TRUE', 'FALSE'):
        return value == 'TRUE'
    raise Abort('IS_COMPLETED_TYPE')


def parse_skill_scores(raw):
    """Vendor skill_scores -> (raw text, element list). Abort on anything outside the agreed shape."""
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = bytes(raw).decode('utf-8')
        except UnicodeDecodeError:
            raise Abort('SKILL_SCORES_ENCODING') from None
    if not isinstance(raw, str):
        raise Abort('SKILL_SCORES_TYPE')
    try:
        parsed = json.loads(raw, parse_float=Decimal, parse_constant=_reject_constant,
                            object_pairs_hook=_unique_object)
    except ValueError:
        raise Abort('SKILL_SCORES_JSON') from None
    if not isinstance(parsed, list):
        raise Abort('SKILL_SCORES_NOT_ARRAY')
    for element in parsed:
        if not isinstance(element, dict) or set(element) != ELEMENT_KEYS:
            raise Abort('SKILL_SCORES_KEYS')
        essential, child, point = element['essential'], element['child'], element['point']
        if not _is_int(essential) or not 1 <= essential <= 5:
            raise Abort('ESSENTIAL_VALUE')
        if not _is_int(child) or child != 0:
            raise Abort('CHILD_VALUE')
        if not (_is_int(point) or isinstance(point, Decimal)) or (isinstance(point, Decimal) and not point.is_finite()) \
                or point < 0:
            raise Abort('POINT_VALUE')
        if not isinstance(element['title'], str):
            raise Abort('TITLE_TYPE')
    return raw, parsed


def validate(rows, expected_titles):
    """Vendor rows -> (application rows, point rows, aggregate report). Raises Abort; never partial."""
    apps, points, seen = [], [], set()
    excluded = empty = elements = duplicate_essential = 0
    students, titles, status = set(), Counter(), Counter()
    by_essential = {e: dict(elements=0, pointSum=Decimal(0), min=None, max=None, maxScale=0) for e in range(1, 6)}
    max_updated = None
    for row in rows:
        if len(row) != 9:
            raise Abort('VENDOR_COLUMNS')
        application_id, student_id, program_id, topic_id, status_code, completed, completion, raw, updated = row
        if not _is_int(application_id):
            raise Abort('APPLICATION_ID_TYPE')
        if application_id in seen:
            raise Abort('APPLICATION_ID_DUPLICATE')
        seen.add(application_id)
        for value in (program_id, topic_id):
            if value is not None and not _is_int(value):
                raise Abort('PROGRAM_TOPIC_ID_TYPE')
        if status_code is not None and not isinstance(status_code, str):
            raise Abort('STATUS_CODE_TYPE')
        completed = _completed(completed)
        completion = _timestamp(completion, 'COMPLETION_DATE_TYPE')
        updated = _timestamp(updated, 'UPDATED_AT_TYPE')
        if student_id is not None and not isinstance(student_id, str):
            raise Abort('STUDENT_ID_TYPE')
        text, parsed = parse_skill_scores(raw)
        for element in parsed:
            if expected_titles is not None and element['title'] != expected_titles.get(element['essential']):
                raise Abort('TITLE_MISMATCH', essential=element['essential'])
        # Malformed student numbers cannot match the academic copy; drop the row, never trim or cut.
        if student_id is None or not STUDENT_ID.fullmatch(student_id):
            excluded += 1
            continue
        students.add(student_id)
        status[f'{status_code}|{completed}'] += 1
        if updated is not None and (max_updated is None or updated > max_updated):
            max_updated = updated
        if not parsed:
            empty += 1
        if len({e['essential'] for e in parsed}) != len(parsed):
            duplicate_essential += 1
        apps.append((application_id, student_id, program_id, topic_id, status_code, completed, completion, text, updated))
        for seq, element in enumerate(parsed, 1):
            essential, point = element['essential'], element['point']
            points.append((application_id, seq, student_id, essential, 0, point))
            titles[(essential, element['title'])] += 1
            stat = by_essential[essential]
            stat['elements'] += 1
            stat['pointSum'] += point
            stat['min'] = point if stat['min'] is None else min(stat['min'], point)
            stat['max'] = point if stat['max'] is None else max(stat['max'], point)
            stat['maxScale'] = max(stat['maxScale'], _scale(point))
            elements += 1
    report = dict(
        vendorRows=len(seen), validRows=len(apps), students=len(students), excludedStudentIdRows=excluded,
        emptyArrayRows=empty, elements=elements, duplicateEssentialApplications=duplicate_essential,
        byEssential={str(e): {k: (None if v is None else str(v) if isinstance(v, Decimal) else v)
                              for k, v in s.items()} for e, s in by_essential.items()},
        titlePairs=len(titles), statusByCompleted=dict(sorted(status.items())),
        notConfirmedOrIncompleteRows=sum(n for k, n in status.items() if k != 'CONFIRMED|True'),
        maxSourceUpdatedAt=None if max_updated is None else max_updated.isoformat(),
        titlesPinned=expected_titles is not None)
    title_rows = [dict(essential=e, title=t, elements=n) for (e, t), n in sorted(titles.items())]
    return apps, points, report, title_rows, students


def academic_match(pg, students):
    """Counts only: how many vendor students the 183 view can show, and how many it excludes on purpose."""
    ids = sorted(students)
    row = pg.execute('''SELECT
        count(*) FILTER (WHERE m.matched) AS matched,
        count(*) FILTER (WHERE m.matched AND m.redefined) AS redefined
      FROM unnest(%s::text[]) AS s(id)
      CROSS JOIN LATERAL (SELECT
        EXISTS (SELECT 1 FROM academic.dc_v_usr_inf u WHERE u.intg_uid = s.id AND u.user_ty_cd = '0001') AS matched,
        (EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = s.id)
         OR EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = s.id)) AS redefined) m''',
                     (ids,)).fetchone()
    matched, redefined = row[0], row[1]
    return dict(academicMatchedStudents=matched, academicUnmatchedStudents=len(ids) - matched,
                overrideOrFixtureExcludedStudents=redefined)


def record(pg, started, status, report):
    from psycopg.types.json import Jsonb
    pg.execute('INSERT INTO eco.sync_run (id,started_at,status,report) VALUES (%s,%s,%s,%s)',
               (uuid.uuid4(), started, status, Jsonb(report)))


def _ident(*names):
    from psycopg import sql
    return sql.Identifier(*names)


COPY_TABLES = {view: ('eco', view.lower()) for view in VENDOR_VIEWS}
COPY_TABLES[POINTS] = ('eco', 'roadmap_application_skill_point')
STAGES = {PROGRAM: 'stage_eco_program_topic', APPLICATION: 'stage_eco_application', POINTS: 'stage_eco_skill_point'}
DIFF_KEYS = {**COPY_KEYS, POINTS: ['application_id', 'seq']}
DIFF_COLUMNS = {**COPY_COLUMNS, POINTS: POINT_COLUMNS}


def _unsigned(column_type):
    return 'unsigned' in column_type.lower().split()


def check_metadata(meta_rows):
    """Vendor metadata vs vendor_view_columns.json. Drift = view missing, columns added/removed/renamed/reordered,
    DATA_TYPE or mapped PG type (decimal precision/scale, datetime precision) or integer sign changed.
    Anything else in COLUMN_TYPE/IS_NULLABLE (e.g. varchar length, enum values) is reported only (PG side is text)."""
    found = {}
    for meta in meta_rows:
        table, position, column, data_type, column_type, nullable = (_meta_text(v) for v in meta)
        found.setdefault(table, []).append(dict(ORDINAL_POSITION=position, COLUMN_NAME=column, DATA_TYPE=data_type,
                                                COLUMN_TYPE=column_type, IS_NULLABLE=nullable))
    if set(found) - set(VENDOR_VIEWS):
        raise Abort('DRIFT_VIEW_UNEXPECTED')
    report_only = 0
    for view in VENDOR_VIEWS:
        if view not in found:
            raise Abort('DRIFT_VIEW_MISSING')
        expected, got = COPY_SPEC[view]['columns'], found[view]
        if [(c['ORDINAL_POSITION'], c['COLUMN_NAME']) for c in expected] != \
                [(c['ORDINAL_POSITION'], c['COLUMN_NAME']) for c in got]:
            raise Abort('DRIFT_COLUMNS')
        for want, have in zip(expected, got):
            # 2026-12-15: int→bigint 처럼 PG 매핑 타입이 같은 DATA_TYPE 변경은 사본에 영향이 없어 보고만 한다.
            if (map_pg_type(have['DATA_TYPE'], have['COLUMN_TYPE']) != want['pg_type']
                    or _unsigned(have['COLUMN_TYPE']) != _unsigned(want['COLUMN_TYPE'])):
                raise Abort('DRIFT_TYPE')
            if (have['COLUMN_TYPE'], have['IS_NULLABLE']) != (want['COLUMN_TYPE'], want['IS_NULLABLE']):
                report_only += 1
    return report_only


class Stager:
    """Vendor read sink: metadata check, then each view streamed into a session temp table (COPY)."""

    def __init__(self, pg):
        self.pg, self.streamed, self.derived, self.json_bad = pg, {}, [], Counter()
        self.column_type_changes = 0
        self.skipped_key_null = 0
        self.synthetic_keys = 0

    def metadata(self, meta_rows):
        self.column_type_changes = check_metadata(meta_rows)

    def rows(self, view, rows):
        from psycopg import sql
        stage, dest = _ident(STAGES[view]), _ident(*COPY_TABLES[view])
        self.pg.execute(sql.SQL('DROP TABLE IF EXISTS {}').format(stage))
        self.pg.execute(sql.SQL('CREATE TEMP TABLE {} (LIKE {} INCLUDING DEFAULTS) ON COMMIT PRESERVE ROWS')
                        .format(stage, dest))
        columns = COPY_COLUMNS[view]
        stamps = TIMESTAMP_COLUMNS[view]
        json_idx = [(c, columns.index(c)) for c in JSON_REPORT_COLUMNS.get(view, ())]
        derived_idx = [columns.index(c) for c in DERIVED_COLUMNS] if view == APPLICATION else None
        skill = columns.index('skill_scores') if view == APPLICATION else None
        keys = [columns.index(k) for k in COPY_KEYS[view]]
        count = 0
        with self.pg.cursor().copy(sql.SQL('COPY {} ({}) FROM STDIN').format(
                stage, sql.SQL(',').join(map(_ident, columns)))) as copy:
            for row in rows:
                if len(row) != len(columns):
                    raise Abort('VENDOR_COLUMNS')
                if any(row[i] is None for i in keys):     # the stage inherits the copy's PK NOT NULL
                    # 2026-12-15 사용자 결정: 신청번호 없는 옛 적립 행(신청서 없이 점수만)도 점수에 넣는다.
                    # 학생·프로그램·주제로 고정 음수 키를 만든다(실제 신청번호는 양수라 겹치지 않고, 매일 같은 값).
                    # 셋 중 하나라도 없으면 키를 만들 수 없어 건너뛴다. 합성 키끼리 겹치면 KEY_DUPLICATE 로 중단된다.
                    if view != APPLICATION:
                        raise Abort('KEY_NULL')
                    ident = tuple(row[columns.index(c)] for c in ('student_id', 'program_id', 'topic_id'))
                    if any(v is None for v in ident):
                        self.skipped_key_null += 1
                        continue
                    digest = hashlib.sha256('|'.join(map(str, ident)).encode()).hexdigest()
                    row = list(row)
                    row[keys[0]] = -(int(digest[:15], 16) + 1)
                    self.synthetic_keys += 1
                for i in stamps:
                    # pymysql returns invalid dates such as 0000-00-00 as strings: never coerce or guess.
                    if row[i] is not None and not isinstance(row[i], datetime):
                        raise Abort('TIMESTAMP_VALUE')
                for name, i in json_idx:
                    if row[i] is not None and not _parses(row[i]):
                        self.json_bad[name] += 1
                copy.write_row(row)
                count += 1
                if derived_idx is not None and row[skill] is not None:
                    self.derived.append(tuple(row[i] for i in derived_idx))
        self.streamed[view] = count


def _parses(text):
    try:
        json.loads(text)
        return True
    except (TypeError, ValueError):
        return False


def _diff_statements(table, stage, key, columns):
    """Key diff in three statements. ON CONFLICT DO UPDATE is not used: it locks (writes) unchanged conflict rows."""
    from psycopg import sql
    others = [c for c in columns if c not in key]
    on = sql.SQL(' AND ').join(sql.SQL('s.{0} = d.{0}').format(_ident(k)) for k in key)
    d_cols = sql.SQL(',').join(sql.SQL('d.{}').format(_ident(c)) for c in others)
    s_cols = sql.SQL(',').join(sql.SQL('s.{}').format(_ident(c)) for c in others)
    names = sql.SQL(',').join(map(_ident, others))
    all_names = sql.SQL(',').join(map(_ident, columns))
    all_s = sql.SQL(',').join(sql.SQL('s.{}').format(_ident(c)) for c in columns)
    delete = sql.SQL('DELETE FROM {} d WHERE NOT EXISTS (SELECT 1 FROM {} s WHERE {})').format(table, stage, on)
    update = sql.SQL('UPDATE {} d SET ({}) = ROW({}) FROM {} s WHERE {} AND ROW({}) IS DISTINCT FROM ROW({})').format(
        table, names, s_cols, stage, on, d_cols, s_cols)
    insert = sql.SQL('INSERT INTO {} ({}) SELECT {} FROM {} s WHERE NOT EXISTS (SELECT 1 FROM {} d WHERE {})').format(
        table, all_names, all_s, stage, table, on)
    return delete, update, insert


def _diff_plan_counts(pg, name):
    """Dry-run: what publication would write (counts only)."""
    from psycopg import sql
    table, stage, key, columns = _ident(*COPY_TABLES[name]), _ident(STAGES[name]), DIFF_KEYS[name], DIFF_COLUMNS[name]
    others = [c for c in columns if c not in key]
    on = sql.SQL(' AND ').join(sql.SQL('s.{0} = d.{0}').format(_ident(k)) for k in key)
    d_cols = sql.SQL(',').join(sql.SQL('d.{}').format(_ident(c)) for c in others)
    s_cols = sql.SQL(',').join(sql.SQL('s.{}').format(_ident(c)) for c in others)
    deleted, updated, inserted = pg.execute(sql.SQL('''SELECT
        (SELECT count(*) FROM {t} d WHERE NOT EXISTS (SELECT 1 FROM {s} s WHERE {on})),
        (SELECT count(*) FROM {t} d JOIN {s} s ON {on} WHERE ROW({dc}) IS DISTINCT FROM ROW({sc})),
        (SELECT count(*) FROM {s} s WHERE NOT EXISTS (SELECT 1 FROM {t} d WHERE {on}))''').format(
        t=table, s=stage, on=on, dc=d_cols, sc=s_cols)).fetchone()
    return dict(deleted=deleted, updated=updated, inserted=inserted)


def stage_and_check(pg, vendor, expected_titles, registry=None):
    """Read the vendor into temp tables and run every check that decides publication. Raises Abort; never partial."""
    from psycopg import sql
    from sync_test_students import validate_current, source_absent, source_count, merge
    validate_current(pg, registry)
    stager = Stager(pg)
    vendor.read(stager)
    if set(stager.streamed) != set(VENDOR_VIEWS):
        raise Abort('STAGE_COUNT')
    rows = {}
    for view in VENDOR_VIEWS:
        stage = _ident(STAGES[view])
        rows[view] = pg.execute(sql.SQL('SELECT count(*) FROM {}').format(stage)).fetchone()[0]
        if rows[view] != stager.streamed[view]:
            raise Abort('STAGE_COUNT')
        source_absent(pg, stage, COPY_TABLES[view], registry)
        key = sql.SQL(',').join(map(_ident, COPY_KEYS[view]))
        if pg.execute(sql.SQL('SELECT count(*) FROM (SELECT 1 FROM {} GROUP BY {} HAVING count(*) > 1) d')
                      .format(stage, key)).fetchone()[0]:
            raise Abort('KEY_DUPLICATE')
        current = source_count(pg, COPY_TABLES[view], registry)
        if current and not rows[view]:
            raise Abort('ZERO_ROWS', previousRows=current)
        if current and rows[view] < current * 0.8:
            raise Abort('ROW_DECREASE', previousRows=current, rows=rows[view])
    # 0026 derivation from the same snapshot: skill_scores rows only, all-or-nothing.
    apps, points, report, title_rows, students = validate(stager.derived, expected_titles)
    stage = _ident(STAGES[POINTS])
    pg.execute(sql.SQL('DROP TABLE IF EXISTS {}').format(stage))
    pg.execute(sql.SQL('CREATE TEMP TABLE {} (LIKE {} INCLUDING DEFAULTS) ON COMMIT PRESERVE ROWS')
               .format(stage, _ident(*COPY_TABLES[POINTS])))
    with pg.cursor().copy(sql.SQL('COPY {} ({}) FROM STDIN').format(
            stage, sql.SQL(',').join(map(_ident, POINT_COLUMNS)))) as copy:
        for row in points:
            copy.write_row(row)
    rows[POINTS] = len(points)
    report.update(academic_match(pg, students))
    report.update(viewRows={v: rows[v] for v in VENDOR_VIEWS}, jsonUnparsable=dict(sorted(stager.json_bad.items())),
                  columnTypeChanges=stager.column_type_changes, skippedApplicationIdNull=stager.skipped_key_null,
                  syntheticApplicationIds=stager.synthetic_keys)
    if registry is not None:
        # Verify the original vendor snapshot first. Preserve test data before publication,
        # so its applications and scores never disappear between source commits.
        if pg.execute(sql.SQL('''SELECT count(*) FROM eco.vw_eco_roadmap_application a
          JOIN eco.vw_eco_roadmap_program_topic old ON old.program_id=a.program_id AND old.topic_id=a.topic_id
          WHERE a.student_id=ANY(%s) AND NOT EXISTS (SELECT 1 FROM {} p
          WHERE p.program_id=a.program_id AND p.topic_id=a.topic_id)''').format(_ident(STAGES[VENDOR_VIEWS[0]])),
                      (list(registry.ids),)).fetchone()[0]:
            raise ValueError('TEST_STUDENT_PROGRAM_REFERENCE_MISSING')
        fixtures = {}
        for name in (VENDOR_VIEWS[1], POINTS):
            fixtures[name] = merge(pg, _ident(STAGES[name]), COPY_TABLES[name], registry)
            rows[name] += fixtures[name]['rows']
        report['testFixtures'] = fixtures
    return rows, report, title_rows


def drop_stages(pg):
    from psycopg import sql
    for stage in STAGES.values():
        pg.execute(sql.SQL('DROP TABLE IF EXISTS {}').format(_ident(stage)))


def publish(pg, rows, report, started, on_publish=None):
    """One transaction: program copy diff -> application copy diff -> skill point diff -> orphan check ->
    eco.sync_run PUBLISHED (+ on_publish = dc.source_sync_run SUCCESS). Readers are never blocked (no TRUNCATE)."""
    from psycopg import sql
    from psycopg.types.json import Jsonb
    import time
    views = {}
    wal_before = pg.execute('SELECT pg_current_wal_lsn()').fetchone()[0]
    began = time.monotonic()
    with pg.transaction():
        pg.execute("SET LOCAL lock_timeout = '10s'")
        pg.execute("SET LOCAL statement_timeout = '60s'")
        for name in (*VENDOR_VIEWS, POINTS):
            table = _ident(*COPY_TABLES[name])
            delete, update, insert = _diff_statements(table, _ident(STAGES[name]), DIFF_KEYS[name], DIFF_COLUMNS[name])
            deleted, updated, inserted = (pg.execute(s).rowcount for s in (delete, update, insert))
            views[name] = dict(status='published' if deleted or updated or inserted else 'unchanged',
                               rows=rows[name], inserted=inserted, updated=updated, deleted=deleted)
        if pg.execute('''SELECT count(*) FROM eco.roadmap_application_skill_point p WHERE NOT EXISTS (
            SELECT 1 FROM eco.vw_eco_roadmap_application a
            WHERE a.application_id = p.application_id AND a.student_id = p.student_id)''').fetchone()[0]:
            raise Abort('ORPHAN_POINTS')
        for name in (*VENDOR_VIEWS, POINTS):
            if pg.execute(sql.SQL('SELECT count(*) FROM {}').format(_ident(*COPY_TABLES[name]))).fetchone()[0] != rows[name]:
                raise Abort('COUNT_MISMATCH')
        report = dict(report, views=views)
        pg.execute("INSERT INTO eco.sync_run (id,started_at,status,report) VALUES (%s,%s,'PUBLISHED',%s)",
                   (uuid.uuid4(), started, Jsonb(report)))
        if on_publish is not None:
            on_publish(pg, report)
    seconds = time.monotonic() - began
    wal = pg.execute('SELECT pg_wal_lsn_diff(pg_current_wal_lsn(), %s)', (wal_before,)).fetchone()[0]
    changed = [name for name, v in views.items() if v['status'] == 'published']
    if changed:
        pg.execute(sql.SQL('ANALYZE {}').format(sql.SQL(', ').join(_ident(*COPY_TABLES[n]) for n in changed)))
    return dict(report, published=True, publish_seconds=round(seconds, 1), publish_wal_bytes=int(wal))


def run(args, vendor, pg, expected_titles, out=print, on_publish=None):
    """vendor: object with read(sink); pg: autocommit psycopg connection (owner). Returns the report."""
    started = datetime.now(timezone.utc)
    locked = False
    try:
        if args.publish or getattr(args, 'test_student_registry', None) is not None:
            locked = pg.execute(LOCK_SQL).fetchone()[0]
            if not locked:
                raise Abort('LOCK_BUSY')
            if expected_titles is None:
                raise Abort('TITLES_NOT_PINNED')
        rows, report, title_rows = stage_and_check(pg, vendor, expected_titles,
                                                  getattr(args, 'test_student_registry', None))
        if not args.publish:
            plan = {name: _diff_plan_counts(pg, name) for name in (*VENDOR_VIEWS, POINTS)}
            report = dict(report, planned=plan)
            out(json.dumps(dict(mode='dry-run', report=report, titles=title_rows), ensure_ascii=False, indent=1))
            out('DRY-RUN: nothing written. Review counts and titles, pin EXPECTED_TITLES, then rerun with --publish.')
            return report
        result = publish(pg, rows, dict(report, mode='publish'), started, on_publish)
        out(json.dumps(dict(mode='publish', report=result), ensure_ascii=False, indent=1))
        out('PUBLISHED: ' + ', '.join(f"{n} +{v['inserted']} ~{v['updated']} -{v['deleted']}"
                                      for n, v in result['views'].items()))
        return result
    except Exception as exc:
        if args.publish and locked:
            if pg.info.transaction_status != 0:   # not idle: discard any half-open transaction first
                pg.rollback()
            code = exc.code if isinstance(exc, Abort) else 'ERROR_' + type(exc).__name__
            record(pg, started, 'ABORTED', dict(code=code, **getattr(exc, 'counts', {})))
        raise
    finally:
        if pg.info.transaction_status == 0:
            drop_stages(pg)
        if locked:
            pg.execute(UNLOCK_SQL)


def map_pg_type(data_type, column_type):
    """rev2 §3-3 mapping (original values preserved). None = outside the table: stop, request a revision."""
    data_type, column_type = data_type.lower(), column_type.lower()
    if data_type in INTEGER_TYPES:
        return 'numeric(20,0)' if data_type == 'bigint' and 'unsigned' in column_type.split() else 'bigint'
    if data_type == 'decimal':
        match = DECIMAL_COLUMN.fullmatch(column_type)
        return match and f'numeric({match[1]},{match[2]})'
    if data_type in TEXT_TYPES:
        return 'text'
    if data_type in ('datetime', 'timestamp'):
        # information_schema DATETIME_PRECISION is not in the fixed statement; COLUMN_TYPE carries it ("datetime(3)").
        match = TIME_COLUMN.fullmatch(column_type)
        return match and f'timestamp({match[1] or 0}) without time zone'
    if data_type == 'date':
        return 'date'
    return None


def _meta_text(value):
    return value.decode('utf-8') if isinstance(value, (bytes, bytearray)) else value


def build_spec(meta_rows):
    """information_schema rows -> (vendor_view_columns spec, problems). Names and types only, never row values."""
    views, problems = {}, []
    for meta in meta_rows:
        table, position, column, data_type, column_type, nullable = (_meta_text(v) for v in meta)
        pg_type = map_pg_type(data_type, column_type)
        if pg_type is None:
            problems.append(f'PG_TYPE_UNMAPPED {table}.{column} DATA_TYPE={data_type} COLUMN_TYPE={column_type}')
        view = views.setdefault(table, dict(VIEW_SPEC.get(table, {}), columns=[]))
        view['columns'].append(dict(ORDINAL_POSITION=position, COLUMN_NAME=column, DATA_TYPE=data_type,
                                    COLUMN_TYPE=column_type, IS_NULLABLE=nullable, pg_type=pg_type))
    for name in VENDOR_VIEWS:
        if name not in views:
            problems.append(f'VIEW_MISSING {name}')
            continue
        columns = {c['COLUMN_NAME'] for c in views[name]['columns']}
        problems += [f'KEY_COLUMN_MISSING {name}.{k}' for k in VIEW_SPEC[name]['key'] if k not in columns]
    problems += [f'VIEW_NAME_UNEXPECTED {name}' for name in views if name not in VIEW_SPEC]
    spec = dict(source='information_schema.COLUMNS via sync_eco_competency.py --inspect-metadata',
                typeMapping='handoff 0028 work-order rev2 §3-3',
                inspectedAt=datetime.now(timezone.utc).isoformat(timespec='seconds'), views=views)
    return spec, problems


def report_metadata(meta_rows, write_spec, out=print, err=None):
    """Print the spec JSON on stdout. Non-zero when anything needs a revision; the spec file is then not written."""
    err = err or (lambda line: print(line, file=sys.stderr))
    spec, problems = build_spec(meta_rows)
    text = json.dumps(spec, ensure_ascii=False, indent=1)
    out(text)
    for problem in problems:
        err(problem)
    if problems:
        err('METADATA STOP: spec not written. Report to the team lead and Astra for a revision (0028 rev2 §3-3).')
        return 1
    if write_spec:
        SPEC_PATH.parent.mkdir(parents=True, exist_ok=True)
        SPEC_PATH.write_text(text + '\n', encoding='utf-8')
        err(f'WROTE {SPEC_PATH.name}')
    return 0


def error_line(exc):
    """Class name and integer errno only. str(exc) of driver errors may carry the host or row values."""
    if isinstance(exc, Abort):
        return f'ABORTED ({exc.code}); existing copy unchanged.'
    errno = exc.args[0] if exc.args and isinstance(exc.args[0], int) and not isinstance(exc.args[0], bool) else None
    return f'FAILED ({type(exc).__name__}' + ('' if errno is None else f', errno {errno}') + '); existing copy unchanged.'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--vendor-env-file', type=Path, default=ROOT / '.env.local')
    p.add_argument('--vendor-database', default='coursemos')
    p.add_argument('--pg-host', choices=PG_HOSTS, default='127.0.0.1',
                   help='127.0.0.1 (host, default) or db (the sync container on the compose network)')
    p.add_argument('--pg-port', type=int, default=None, help='default 15432 on 127.0.0.1, 5432 on db')
    p.add_argument('--pg-database', default='dreamcatch')
    p.add_argument('--pg-password-file', type=Path, help='required except with --inspect-metadata')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', dest='publish', action='store_false', help='default: validate and report only')
    mode.add_argument('--publish', dest='publish', action='store_true', help='replace the local eco copy')
    mode.add_argument('--inspect-metadata', action='store_true',
                      help='print vendor view column metadata only; never connects to PostgreSQL')
    p.add_argument('--write-spec', action='store_true', help='with --inspect-metadata: write ' + SPEC_PATH.name)
    p.set_defaults(publish=False)
    args = p.parse_args(argv)
    if args.write_spec and not args.inspect_metadata:
        p.error('--write-spec requires --inspect-metadata')
    if args.inspect_metadata:
        # One vendor login attempt. Any failure propagates (no retry); PostgreSQL is never opened.
        vendor = Vendor(read_vendor_env(args.vendor_env_file), args.vendor_database)
        try:
            meta_rows = vendor.inspect_metadata()
        finally:
            vendor.close()
        return report_metadata(meta_rows, args.write_spec)
    if args.pg_password_file is None:
        p.error('--pg-password-file is required')
    import psycopg
    conf = read_vendor_env(args.vendor_env_file)
    # PostgreSQL first (the vendor is never logged into when the target is down); host is loopback or `db` only.
    port = args.pg_port if args.pg_port is not None else (5432 if args.pg_host == 'db' else 15432)
    with psycopg.connect(host=args.pg_host, port=port, dbname=args.pg_database, user='postgres',
                         password=args.pg_password_file.read_text().strip(), connect_timeout=5,
                         application_name='eco-competency-copy', autocommit=True) as pg:
        vendor = LazyVendor(lambda: conf, args.vendor_database)
        try:
            run(args, vendor, pg, EXPECTED_TITLES)
        finally:
            vendor.close()


class LazyVendor:
    """Logs into the vendor on the first read only — after the lock and title gates. One attempt, no retry.
    `connected` tells callers whether a failure happened at login or while reading (0028 failure codes)."""

    def __init__(self, conf, database):
        self.conf, self.database, self.vendor, self.attempts = conf, database, None, 0

    @property
    def connected(self):
        return self.vendor is not None

    def read(self, sink):
        self.attempts += 1
        self.vendor = Vendor(self.conf(), self.database)
        self.vendor.read(sink)

    def close(self):
        if self.vendor is not None:
            self.vendor.close()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(error_line(exc), file=sys.stderr)
        sys.exit(1)

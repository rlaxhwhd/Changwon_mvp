"""Nightly source sync (handoff 0028 rev2 §3-1·§3-4): academic DC_V_* views, then the two vendor views.

Order: PostgreSQL first (unavailable -> exit 2, no source is contacted) -> per source ACADEMIC then ECO, each in its
own try: auth-block check -> lock -> one source login -> sync -> dc.source_sync_run. SUCCESS is written inside the
source's publication transaction; FAILED / SKIPPED after rollback. One source failing never stops the other.

No retry anywhere. After a SOURCE_AUTH failure the source stays blocked (later runs record SOURCE_AUTH_BLOCKED and
do not log in) until an operator fixes the secret and runs --rearm-auth <SOURCE> once by hand. cron never rearms.
Output and summaries hold codes and counts only: no row value, student number, host or secret.

Container (dreamcatch-sync image; the entrypoint supplies the fixed source/secret arguments):
  docker run … dreamcatch-sync:<tag> --plan daily --pg-host db
Host (local check; see docs/ACADEMIC_SYNC.md for the full command):
  backend/.venv/Scripts/python.exe backend/scripts/nightly_sync.py --plan daily --dry-run --oracle-url … ...
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import psycopg  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

import sync_academic as academic  # noqa: E402
import sync_eco_competency as eco  # noqa: E402

SOURCES = ('ACADEMIC', 'ECO')
ACADEMIC_TRY_LOCK = 'SELECT pg_try_advisory_lock(480093)'
ACADEMIC_UNLOCK = 'SELECT pg_advisory_unlock(480093)'
ORACLE_AUTH = {1017, 28000, 28001}
MYSQL_AUTH = {1044, 1045}
MYSQL_UNREACHABLE = {2003, 2005}
# summary allowlist (rev2 §3-4): view key -> fixed status + integer counts, plus detail / publishSeconds / walBytes.
VIEW_KEY = re.compile(r'[A-Z][A-Z0-9_]*(\.[A-Z][A-Z0-9_]*)?')
DETAIL = re.compile(r'[A-Za-z0-9_]{1,64}')
VIEW_STATUSES = frozenset(('published', 'unchanged', 'missing', 'drift_new', 'not_in_plan'))
VIEW_COUNTS = ('rows', 'inserted', 'updated', 'deleted', 'sourceRows', 'cohortExcluded')
# 0034 §5-1 — 강의·이뤄드림 로드맵 칸 자동 완료·보류 정합(196 ⑧). 공개 트랜잭션 밖, 공개 직후 별도 트랜잭션.
RECONCILE = 'SELECT dc.reconcile_roadmap_links(%s, %s)'
RECONCILE_COUNTS = ('completed', 'reopened', 'held', 'released')


class LockBusy(Exception):
    pass


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def clean_summary(summary):
    """Drop everything outside the allowlist before it is stored (values, hosts, messages never pass)."""
    clean = {}
    for key, value in summary.items():
        if key == 'detail':
            if _integer(value) or (isinstance(value, str) and DETAIL.fullmatch(value)):
                clean[key] = value
        elif key in ('publishSeconds', 'walBytes'):
            if _integer(value) or isinstance(value, float):
                clean[key] = value
        elif isinstance(key, str) and VIEW_KEY.fullmatch(key) and isinstance(value, dict):
            item = {field: value[field] for field in VIEW_COUNTS if _integer(value.get(field))}
            if value.get('status') in VIEW_STATUSES:
                item['status'] = value['status']
            clean[key] = item
    return clean


def to_summary(report):
    views = {}
    for key, view in (report.get('views') or {}).items():
        if view.get('plan') == 'not_in_plan':
            views[key] = dict(status='not_in_plan')
        else:
            views[key] = view
    return clean_summary(views)


def oracle_code(exc):
    get = getattr(exc, 'getErrorCode', None)
    try:
        return int(get()) if get is not None else None
    except Exception:
        return None


def mysql_errno(exc):
    first = exc.args[0] if getattr(exc, 'args', None) else None
    return first if _integer(first) else None


def classify(exc, source, connected):
    """Exception -> (failure_code, detail). Uses types and integer codes only, never the message text."""
    failure = getattr(exc, 'failure', None)
    if isinstance(failure, str):
        return failure, getattr(exc, 'code', None)
    if isinstance(exc, psycopg.Error):
        return 'TARGET_ERROR', exc.sqlstate
    if source == 'ACADEMIC':
        code = oracle_code(exc)
        if code in ORACLE_AUTH:
            return 'SOURCE_AUTH', code
        if code == 1013:
            return 'SOURCE_TIMEOUT', code
        if code is not None and 12000 <= code < 13000:
            return 'SOURCE_UNREACHABLE', code
        if code == 17002:              # thin-driver IO error: at login = unreachable, while reading = read timeout
            return ('SOURCE_TIMEOUT' if connected else 'SOURCE_UNREACHABLE'), code
    else:
        code = mysql_errno(exc)
        if code in MYSQL_AUTH:
            return 'SOURCE_AUTH', code
        if code == 3024:
            return 'SOURCE_TIMEOUT', code
        if code in MYSQL_UNREACHABLE:
            return 'SOURCE_UNREACHABLE', code
        if code == 2013:               # lost connection: at login = unreachable, while reading = read timeout
            return ('SOURCE_TIMEOUT' if connected else 'SOURCE_UNREACHABLE'), code
    if isinstance(exc, TimeoutError):
        return ('SOURCE_TIMEOUT' if connected else 'SOURCE_UNREACHABLE'), None
    return 'INTERNAL', type(exc).__name__


def is_blocked(conn, source):
    """Blocked = the latest SOURCE_AUTH failure has no later SUCCESS."""
    return conn.execute('''SELECT EXISTS (SELECT 1 FROM dc.source_sync_run a
        WHERE a.source = %s AND a.failure_code = 'SOURCE_AUTH'
        AND NOT EXISTS (SELECT 1 FROM dc.source_sync_run s
                        WHERE s.source = a.source AND s.status = 'SUCCESS' AND s.started_at > a.started_at))''',
                        (source,)).fetchone()[0]


def record(conn, run_id, source, plan, started, status, failure, summary):
    conn.execute('''INSERT INTO dc.source_sync_run (id,source,plan,started_at,status,failure_code,summary)
        VALUES (%s,%s,%s,%s,%s,%s,%s)''', (run_id, source, plan, started, status, failure, Jsonb(clean_summary(summary))))


class Runner:
    """Real source access. Tests replace these four methods with fakes (no Oracle / vendor connection)."""

    def academic_source(self, args):
        return academic.Source(args)              # Oracle login (one attempt)

    def academic_sync(self, source, conn, args, hook):
        return academic.sync_dc_views(source, conn, args, on_publish=hook)

    def eco_vendor(self, args):
        return eco.LazyVendor(lambda: eco.read_vendor_env(args.vendor_env_file), args.vendor_database)

    def eco_sync(self, vendor, conn, args, hook):
        return eco.run(SimpleNamespace(publish=not args.dry_run,
                       test_student_registry=getattr(args, 'test_student_registry', None)), vendor, conn, eco.EXPECTED_TITLES,
                       out=lambda *_: None, on_publish=hook)


def reconcile(conn, source, run_id):
    """원천 공개가 끝난 뒤 로드맵 연결 칸을 맞춘다(autocommit 한 문장 = 한 트랜잭션). 원천 공개 결과
    (dc.source_sync_run)는 바꾸지 않는다. 출력은 건수만. 실패하면 (SQLSTATE 줄, False) — cron 이 종료 코드 1 로 알린다."""
    try:
        counts = conn.execute(RECONCILE, (source, str(run_id))).fetchone()[0] or {}
        return 'ROADMAP_RECONCILE ' + json.dumps({k: counts[k] for k in RECONCILE_COUNTS if _integer(counts.get(k))}), True
    except Exception as exc:          # driver messages may carry values: SQLSTATE or class name only
        if conn.info.transaction_status != 0:
            conn.rollback()
        return f"ROADMAP_RECONCILE FAILED {getattr(exc, 'sqlstate', None) or type(exc).__name__}", False


def run_source(conn, source, args, plan, runner, out):
    started, run_id, dry = datetime.now(timezone.utc), uuid.uuid4(), args.dry_run

    def write(status, failure, summary):
        if dry:
            return
        try:
            record(conn, run_id, source, plan, started, status, failure, summary)
        except psycopg.Error as exc:     # the target itself failed: stale detection will surface the gap
            out(f'{source}: could not record {status} ({type(exc).__name__})')

    def hook(target, report):            # inside the source's publication transaction
        record(target, run_id, source, plan, started, 'SUCCESS', None, to_summary(report))

    if args.rearm_auth != source and is_blocked(conn, source):
        write('FAILED', 'SOURCE_AUTH_BLOCKED', {})
        out(f'{source} FAILED SOURCE_AUTH_BLOCKED: not contacted. Fix the secret, then run --rearm-auth {source} once.')
        return 'FAILED'
    connected = False
    roadmap = (None, True)
    try:
        if source == 'ACADEMIC':
            if not conn.execute(ACADEMIC_TRY_LOCK).fetchone()[0]:
                raise LockBusy()
            try:
                handle = runner.academic_source(args)
                connected = True
                try:
                    report = runner.academic_sync(handle, conn, args, None if dry else hook)
                finally:
                    handle.close()
                # 세션 잠금 480093 을 쥔 채(ACADEMIC_UNLOCK 전) — 모든 로드맵 쓰기와 직렬. dry-run 은 부르지 않는다.
                if not dry:
                    roadmap = reconcile(conn, source, run_id)
            finally:
                conn.execute(ACADEMIC_UNLOCK)
        else:
            vendor = runner.eco_vendor(args)
            try:
                report = runner.eco_sync(vendor, conn, args, None if dry else hook)
            finally:
                connected = vendor.connected
                vendor.close()
            if not dry:
                roadmap = reconcile(conn, source, run_id)
        # Printed line also carries the publication time and WAL (measured after commit, so not in the stored row).
        printed = clean_summary({**to_summary(report), 'publishSeconds': report.get('publish_seconds'),
                                 'walBytes': report.get('publish_wal_bytes')})
        out(f'{source} {"DRY-RUN" if dry else "SUCCESS"} ' + json.dumps(printed, ensure_ascii=False)
            + (' ' + roadmap[0] if roadmap[0] else ''))
        # 원천은 성공했다(기록 그대로). 정합 실패만 종료 코드 1 로 드러낸다 — 다음 밤에 따라잡는다.
        return 'SUCCESS' if roadmap[1] else 'RECONCILE_FAILED'
    except Exception as exc:
        if conn.info.transaction_status != 0:   # not idle: discard any half-open transaction first
            conn.rollback()
        if isinstance(exc, LockBusy) or getattr(exc, 'failure', None) == 'LOCK_BUSY':
            write('SKIPPED', 'LOCK_BUSY', {})
            out(f'{source} SKIPPED LOCK_BUSY: another sync holds the lock; not contacted.')
            return 'SKIPPED'
        failure, detail = classify(exc, source, connected)
        write('FAILED', failure, {} if detail is None else {'detail': detail})
        out(f'{source} FAILED {failure}' + ('' if detail is None else f' ({detail})'))
        return 'FAILED'


def orchestrate(conn, args, runner=None, out=print):
    from sync_test_students import load_registry
    args.test_student_registry = load_registry(getattr(args, 'test_students_file', None))
    runner = runner or Runner()
    academic.configure_dc_views()
    selected = args.rearm_auth or args.only
    plan = 'manual' if selected else args.plan
    results = [run_source(conn, source, args, plan, runner, out) for source in ((selected,) if selected else SOURCES)]
    return 1 if {'FAILED', 'RECONCILE_FAILED'} & set(results) else 0


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--plan', choices=('daily', 'weekly'), required=True,
                   help='daily: academic views except DC_V_STU_SUGANG_INF + vendor; weekly: every view + vendor')
    p.add_argument('--dry-run', action='store_true', help='extract, verify and plan the diff only; no PostgreSQL write')
    manual = p.add_mutually_exclusive_group()
    manual.add_argument('--only', choices=SOURCES, help='manual check of one source (recorded as plan=manual)')
    manual.add_argument('--rearm-auth', choices=SOURCES,
                        help='manual only: try one login of a source blocked by SOURCE_AUTH (after fixing the secret)')
    academic.add_source_arguments(p)
    academic.add_target_arguments(p)
    p.add_argument('--vendor-env-file', type=Path, required=True)
    p.add_argument('--vendor-database', default='coursemos')
    p.add_argument('--test-students-file', type=Path,
                   help='Operator-owned registry of synthetic student ids to retain during source publication')
    return p


def main(argv=None, runner=None, out=print):
    args = parser().parse_args(argv)
    try:
        conn = academic.connect_target(args, autocommit=True, application_name='nightly-sync')
    except Exception as exc:
        out(f'FAILED (TARGET_UNREACHABLE, {type(exc).__name__}): PostgreSQL unavailable; no source was contacted.')
        return 2
    with conn:
        return orchestrate(conn, args, runner, out)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        # Driver messages may carry hosts or row values: class name only.
        print(f'FAILED ({type(exc).__name__}); see dc.source_sync_run.', file=sys.stderr)
        sys.exit(1)

"""System administrator alerts for the nightly source sync (handoff 0028 rev2 §3-4).

Alerts are computed on read from dc.source_sync_run; nothing is written by GET. Acknowledging is one global row
per alert key (dc.source_sync_alert_ack): once any administrator confirms, no administrator sees it again.
Run summaries and exception text are never returned. Korean labels live in the frontend (code + label split).
"""
from datetime import timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .administration import administrator
from .db import connection

router = APIRouter()

ALERT_KEY = r'^(RUN:[0-9a-f-]{36}|STALE:(ACADEMIC|ECO):(daily|weekly):([0-9a-f-]{36}|NONE))$'
FAILED_LIMIT = 20
# (source, plan shown, window, plan filter). A window without any SUCCESS/FAILED run is one STALE alert.
# SKIPPED (lock busy) is neither a run nor an alert.
STALE_RULES = (('ACADEMIC', 'daily', '26 hours', None), ('ACADEMIC', 'weekly', '8 days', 'weekly'),
               ('ECO', 'daily', '26 hours', None))


def iso(value):
    return None if value is None else value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def stale_alerts(conn):
    """Current stale keys, acknowledged or not. Key = the plan's latest run id (or NONE): a new run changes it."""
    items = []
    for source, plan, window, plan_filter in STALE_RULES:
        last = conn.execute('''SELECT id, started_at, started_at >= now() - %s::interval AS fresh
            FROM dc.source_sync_run
            WHERE source = %s AND status IN ('SUCCESS', 'FAILED') AND (%s::text IS NULL OR plan = %s::text)
            ORDER BY started_at DESC LIMIT 1''', (window, source, plan_filter, plan_filter)).fetchone()
        if last and last['fresh']:
            continue
        items.append(dict(alertKey=f"STALE:{source}:{plan}:{last['id'] if last else 'NONE'}", kind='STALE',
                          source=source, plan=plan, failureCode=None, startedAt=None, finishedAt=None,
                          lastRunAt=iso(last['started_at']) if last else None, resolved=False))
    return items


@router.get('/system/source-sync/alerts')
def alerts(user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    failed = conn.execute('''SELECT r.id, r.source, r.plan, r.failure_code, r.started_at, r.finished_at,
        EXISTS (SELECT 1 FROM dc.source_sync_run s
                WHERE s.source = r.source AND s.status = 'SUCCESS' AND s.started_at > r.started_at) AS resolved,
        count(*) OVER () AS total
      FROM dc.source_sync_run r
      WHERE r.status = 'FAILED'
        AND NOT EXISTS (SELECT 1 FROM dc.source_sync_alert_ack a WHERE a.alert_key = 'RUN:' || r.id::text)
      ORDER BY r.started_at DESC LIMIT %s''', (FAILED_LIMIT,)).fetchall()
    items = [dict(alertKey=f"RUN:{r['id']}", kind='FAILED', source=r['source'], plan=r['plan'],
                  failureCode=r['failure_code'], startedAt=iso(r['started_at']), finishedAt=iso(r['finished_at']),
                  resolved=r['resolved']) for r in failed]
    stale = stale_alerts(conn)
    acked = {r['alert_key'] for r in conn.execute(
        'SELECT alert_key FROM dc.source_sync_alert_ack WHERE alert_key = ANY(%s)', ([s['alertKey'] for s in stale],))}
    items += [s for s in stale if s['alertKey'] not in acked]
    return dict(items=items, totalFailed=failed[0]['total'] if failed else 0)


AlertKey = Annotated[str, StringConstraints(pattern=ALERT_KEY)]


class Ack(BaseModel):
    model_config = ConfigDict(extra='forbid')
    alertKeys: list[AlertKey] = Field(min_length=1, max_length=50)


def _run_id(key):
    try:
        value = UUID(key[4:])
    except ValueError:
        return None
    return value if str(value) == key[4:] else None


@router.post('/system/source-sync/alerts/ack')
def acknowledge(body: Ack, user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    keys = list(dict.fromkeys(body.alertKeys))
    # Only keys GET can produce right now: an existing FAILED run, or a currently computed stale key.
    run_ids = {key: _run_id(key) for key in keys if key.startswith('RUN:')}
    if None in run_ids.values():
        raise HTTPException(404, '확인할 수 없는 알림입니다.')
    existing = {r['id'] for r in conn.execute(
        "SELECT id FROM dc.source_sync_run WHERE status = 'FAILED' AND id = ANY(%s::uuid[])",
        ([str(v) for v in run_ids.values()],))} if run_ids else set()
    stale = {s['alertKey'] for s in stale_alerts(conn)}
    if any((run_ids[key] not in existing) if key in run_ids else (key not in stale) for key in keys):
        raise HTTPException(404, '확인할 수 없는 알림입니다.')
    acked = conn.execute('''INSERT INTO dc.source_sync_alert_ack (alert_key, acked_by)
        SELECT key, %s FROM unnest(%s::text[]) AS key ON CONFLICT (alert_key) DO NOTHING''',
                         (user['intg_uid'], keys)).rowcount
    return dict(acked=acked)

"""0034 §3-5·§5-1 — 생성 칸의 자동 완료·보류 배선.

- 비교과 수료(sync_roadmap)가 생성 칸도 닫는다.
- 신청 상태가 바뀌는 4곳(신청·선발/탈락·학생 취소·신청 삭제)과 update_program·sync_rounds 뒤에 sync_program_hold.
- 새벽 동기화(nightly_sync.run_source)가 원천 공개 뒤 dc.reconcile_roadmap_links 를 부른다(정합 함수 자체는 Phase 0 시험).

API 시험은 시험 연결 하나(test_psych_referrals.db: 의존성 교체 + 끝에 롤백)로 돈다.
"""
from datetime import date, datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest

from app import programs
from test_api import headers
from test_nightly_sync import FakeRunner, conn, nightly, orchestrate, runs  # noqa: F401 -- conn is a fixture
from test_programs import SERVER_OWNED, new_program
from test_psych_referrals import db  # noqa: F401 -- rollback-only connection shared with the API
from test_roadmap_links_schema import cell, new_plan
from test_roadmap_student_check import make_student

SEOUL = ZoneInfo('Asia/Seoul')


def midnight(y, m, d):
    return datetime(y, m, d, tzinfo=SEOUL)


def item(db, uid, cid):
    return db.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s', (uid, cid)).fetchone()


def linked(db, client):
    """확정 계획 + 생성 비교과 칸 1개(만료 = 마감 다음 날). 비교과는 API 로 만든다(마감 2099-12-31)."""
    uid = make_student(db)
    new_plan(db, uid, status='CONFIRMED', base=(0, 0, 1))
    program = new_program(client, title='보류 검증 비교과')
    cell(db, uid, 'IAP', 'gen-p', 1, link_kind='PROGRAM', program_id=program['id'], entry='RECOMMEND',
         expires_at=midnight(2100, 1, 1), link_snapshot={'title': program['title']})
    return uid, program


def staff_apply(client, program, uid):
    response = client.post(f"/api/v1/programs/{program['id']}/applications",
                           headers={**headers('career_kim'), 'Idempotency-Key': uuid4().hex}, json={'studentId': uid})
    assert response.status_code == 201, response.text


def hold_events(db, uid):
    return db.execute('''SELECT count(*) AS n FROM dc.roadmap_item_event WHERE student_uid=%s AND item_id='gen-p'
      AND action_code='PROGRAM_SYNC' AND cause_kind='PROGRAM_APPLY' ''', (uid,)).fetchone()['n']


def test_program_completion_closes_a_generated_cell(db, client):
    uid, program = linked(db, client)
    staff = db.execute("SELECT * FROM dc.person WHERE alias='career_kim'").fetchone()
    programs.sync_roadmap(db, staff, uid, program['id'], True)
    row = item(db, uid, 'gen-p')
    assert row['status'] == 'DONE' and row['completion_source_code'] == 'PROGRAM_OUTCOME'
    programs.sync_roadmap(db, staff, uid, program['id'], False)
    assert item(db, uid, 'gen-p')['status'] == 'TODO'


def test_application_selection_and_removal_hold_or_release_the_cell(db, client):
    uid, program = linked(db, client)
    staff_apply(client, program, uid)
    assert item(db, uid, 'gen-p')['expires_at'] is None, '신청하면 마감 뒤에도 남는다(보류)'
    selection = f"/api/v1/programs/{program['id']}/applications/selection"
    rejected = client.post(selection, headers=headers('career_kim'), json={'studentIds': [uid], 'selection': 'REJECTED'})
    assert rejected.status_code == 200, rejected.text
    assert item(db, uid, 'gen-p')['expires_at'] == midnight(2100, 1, 1), '탈락하면 만료가 돌아온다'
    client.post(selection, headers=headers('career_kim'), json={'studentIds': [uid], 'selection': 'PENDING'})
    assert item(db, uid, 'gen-p')['expires_at'] is None
    removed = client.post(f"/api/v1/programs/{program['id']}/applications/remove", headers=headers('career_kim'),
                          json={'studentIds': [uid]})
    assert removed.status_code == 200, removed.text
    row = item(db, uid, 'gen-p')
    assert row['expires_at'] == midnight(2100, 1, 1) and row['status'] == 'TODO'
    assert hold_events(db, uid) == 4 and row['version'] == 5


def test_student_cancel_releases_and_deadline_changes_follow(db, client):
    uid, program = linked(db, client)
    staff_apply(client, program, uid)
    cancelled = client.delete(f"/api/v1/programs/{program['id']}/applications/mine", headers=headers(uid))
    assert cancelled.status_code == 204, cancelled.text
    assert item(db, uid, 'gen-p')['expires_at'] == midnight(2100, 1, 1)
    # 마감 변경(공고·차수)은 생성 칸 만료가 따라간다 — 생성 칸 때문에 마감 연장이 막히지 않는다.
    current = client.get(f"/api/v1/programs/{program['id']}", headers=headers('career_kim')).json()
    body = {k: v for k, v in current.items() if k not in SERVER_OWNED}
    body.update(expectedVersion=current['version'], endDate='2099-06-30')
    updated = client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'), json=body)
    assert updated.status_code == 200, updated.text
    assert item(db, uid, 'gen-p')['expires_at'] == midnight(2099, 7, 1)
    current = updated.json()
    body = {k: v for k, v in current.items() if k not in SERVER_OWNED}
    body.update(expectedVersion=current['version'], rounds=[
        {'round': 2, 'startDate': '2099-08-01', 'endDate': '2099-09-30', 'capacity': 5}])
    with_round = client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'), json=body)
    assert with_round.status_code == 200, with_round.text
    assert item(db, uid, 'gen-p')['expires_at'] == midnight(2099, 10, 1), '마지막 창(2차) 마감 다음 날'


def test_auto_cells_still_lock_the_deadline(db, client):
    uid = make_student(db)
    new_plan(db, uid, status='CONFIRMED', base=(0, 0, 1))
    program = new_program(client, title='자동 편입 잠금 검증')
    cell(db, uid, 'IAP', 'auto-lock', 1, link_kind='PROGRAM', program_id=program['id'], entry='REQUIRED',
         origin_code='AUTO_PROGRAM')
    current = client.get(f"/api/v1/programs/{program['id']}", headers=headers('career_kim')).json()
    body = {k: v for k, v in current.items() if k not in SERVER_OWNED}
    body.update(expectedVersion=current['version'], endDate='2099-06-30')
    assert client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'), json=body).status_code == 409


# ── 새벽 동기화 → 정합 함수 ────────────────────────────────────────────────

def test_reconcile_runs_after_each_source_and_academic_holds_the_sync_lock(conn, monkeypatch):
    seen = []
    original = nightly.reconcile

    def spy(connection, source, run_id):
        held = connection.execute('''SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND objid=480093
          AND pid=pg_backend_pid() AND granted''').fetchone()[0]
        seen.append((source, held))
        return original(connection, source, run_id)
    monkeypatch.setattr(nightly, 'reconcile', spy)
    printed = []
    assert orchestrate(conn, FakeRunner(), printed) == 0
    assert [s for s, _ in seen] == ['ACADEMIC', 'ECO']
    assert seen[0][1] >= 1, '학사 정합은 ACADEMIC_UNLOCK 전(세션 잠금 보유 중)에 돈다'
    success = [line for line in printed if line.startswith(('ACADEMIC SUCCESS', 'ECO SUCCESS'))]
    assert len(success) == 2 and all('ROADMAP_RECONCILE {' in line for line in success)
    # dry-run 은 부르지 않는다.
    seen.clear()
    assert orchestrate(conn, FakeRunner(), [], dry_run=True) == 0 and seen == []


def test_reconcile_failure_exits_1_without_touching_the_source_record(conn, monkeypatch):
    monkeypatch.setattr(nightly, 'RECONCILE', 'SELECT 1/0 WHERE %s::text IS NOT NULL AND %s::text IS NOT NULL')
    printed = []
    assert orchestrate(conn, FakeRunner(), printed) == 1
    assert any(line.endswith('ROADMAP_RECONCILE FAILED 22012') for line in printed)
    # 원천 공개는 성공했다 — 기록은 SUCCESS 그대로.
    assert [r[:3] for r in runs(conn)] == [('ACADEMIC', 'daily', 'SUCCESS'), ('ECO', 'daily', 'SUCCESS')]

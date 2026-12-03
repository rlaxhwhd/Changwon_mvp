"""0034 §5-1 · Q12 — 성장활동 글 칸은 학생 본인이 체크한다(POST /students/{id}/roadmap/items/{itemId}/check).

API 는 시험 연결 하나(test_psych_referrals.db: 의존성 교체 + 끝에 롤백)로 돈다 — 학생·계획을 이 시험이 만들고 남기지 않는다.
"""
from datetime import date
from uuid import uuid4

import pytest

from test_api import headers
from test_psych_referrals import db  # noqa: F401 -- rollback-only connection shared with the API
from test_roadmap_links_schema import cell, new_plan, new_program


def check(client, identity, item, done, version, actor=None, key=None):
    return client.post(f'/api/v1/students/{identity}/roadmap/items/{item}/check',
                       headers={**headers(actor or identity), 'Idempotency-Key': key or uuid4().hex},
                       json={'done': done, 'expectedItemVersion': version})


def make_student(db):
    uid = 'rsc-' + uuid4().hex[:12]
    db.execute("INSERT INTO dc.person VALUES(%s,%s,'Check test','STUDENT','fixture','{}',1)", (uid, uid))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade) VALUES(%s,%s,'test',2)", (uid, uid))
    return uid


@pytest.fixture
def plan(db):
    uid = make_student(db)
    new_plan(db, uid, status='CONFIRMED', base=(0, 0, 0))
    pid = new_program(db, apply_end=date(2099, 12, 31))
    auto = new_program(db, apply_end=date(2099, 12, 31))
    cell(db, uid, 'IAP', 'p1', 1, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND', link_snapshot={'title': 'x'})
    cell(db, uid, 'IAP', 'auto-1', 2, link_kind='PROGRAM', program_id=auto, entry='REQUIRED', origin_code='AUTO_PROGRAM')
    cell(db, uid, 'CORE', 'c1', 1, link_kind='COURSE', course_curi_num='RSC1', course_term='2031-2', course_state='OPEN')
    cell(db, uid, 'CORE', 'legacy-core', 2)
    cell(db, uid, 'GROWTH', 'g1', 1, source_refs=[{'url': 'https://q-net.or.kr', 'title': '큐넷'}])
    cell(db, uid, 'GROWTH', 'g-manual', 2, status='DONE', completion_source_code='MANUAL', completed_at=date(2030, 1, 1))
    return uid


def item(db, uid, cid):
    return db.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s', (uid, cid)).fetchone()


def events(db, uid, cid):
    return db.execute('''SELECT action_code,actor_uid FROM dc.roadmap_item_event WHERE student_uid=%s AND item_id=%s
      ORDER BY id''', (uid, cid)).fetchall()


def test_student_checks_and_unchecks_own_growth_cell(client, db, plan):
    uid = plan
    lock_before = db.execute('SELECT lock_version FROM dc.roadmap WHERE student_uid=%s', (uid,)).fetchone()['lock_version']
    key = uuid4().hex
    done = check(client, uid, 'g1', True, 1, key=key)
    assert done.status_code == 200, done.text
    body = done.json()
    assert body['cell']['status'] == 'DONE' and body['cell']['completionSource'] == 'STUDENT_CHECK'
    assert body['cell']['version'] == 2 and body['cell']['sources'] == [{'url': 'https://q-net.or.kr', 'title': '큐넷'}]
    assert body['byAxis']['GROWTH'] == {'done': 2, 'total': 2, 'pct': 100}
    assert body['progress']['done'] >= 2
    row = item(db, uid, 'g1')
    assert row['completion_ref'] == {} and row['completed_at'] is not None
    assert events(db, uid, 'g1') == [{'action_code': 'COMPLETE', 'actor_uid': uid}]
    # 같은 키 재전송은 저장된 응답, 이미 목표 상태면 사건 없이 현재 칸(멱등) — 오래된 버전이어도 409 가 아니다.
    assert check(client, uid, 'g1', True, 1, key=key).json() == body
    again = check(client, uid, 'g1', True, 1)
    assert again.status_code == 200 and again.json()['cell']['version'] == 2 and len(events(db, uid, 'g1')) == 1
    # 해제는 버전이 맞아야 한다.
    stale = check(client, uid, 'g1', False, 1)
    assert stale.status_code == 409 and stale.json()['detail']['code'] == 'VERSION_CONFLICT'
    undone = check(client, uid, 'g1', False, 2)
    assert undone.status_code == 200, undone.text
    assert undone.json()['cell']['status'] == 'TODO' and undone.json()['cell']['completionSource'] is None
    # Event ids are UUIDs; their sort order does not represent execution order.
    assert sorted(e['action_code'] for e in events(db, uid, 'g1')) == ['COMPLETE', 'REOPEN']
    # 상담사 편집 세션을 깨지 않는다 — 계획 잠금 토큰은 그대로다.
    assert db.execute('SELECT lock_version FROM dc.roadmap WHERE student_uid=%s', (uid,)).fetchone()['lock_version'] == lock_before


def test_only_the_student_checks_and_only_growth_text_cells(client, db, plan):
    uid = plan
    staff = check(client, uid, 'g1', True, 1, actor='career_kim')
    assert staff.status_code == 403 and staff.json()['detail']['code'] == 'STUDENT_ONLY'
    # 다른 학생의 계획은 보이지 않는다(학생 로드맵 조회와 같은 404).
    other = make_student(db)
    assert check(client, uid, 'g1', True, 1, actor=other).status_code == 404
    for cid in ('p1', 'auto-1', 'c1', 'legacy-core'):
        response = check(client, uid, cid, True, 1)
        assert response.status_code == 409, cid
        assert response.json()['detail']['code'] == 'INVALID_TRANSITION'
    # 상담사가 닫은 옛 칸(MANUAL)은 학생이 풀 수 없다.
    manual = check(client, uid, 'g-manual', False, 1)
    assert manual.status_code == 409 and item(db, uid, 'g-manual')['status'] == 'DONE'
    assert check(client, uid, 'missing-cell', True, 1).status_code == 404
    assert all(item(db, uid, cid)['version'] == 1 for cid in ('p1', 'auto-1', 'c1', 'legacy-core', 'g-manual'))


def test_check_needs_a_confirmed_plan(client, db):
    uid = make_student(db)
    new_plan(db, uid, status='DRAFT', base=(0, 0, 0))
    cell(db, uid, 'GROWTH', 'g1', 1)
    response = check(client, uid, 'g1', True, 1)
    assert response.status_code == 409 and item(db, uid, 'g1')['status'] == 'TODO'

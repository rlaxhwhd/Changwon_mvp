"""0035 — 로드맵 선택형 편집·변경 요청(work-order rev2 §6, architecture-review 조건 2·4·7·10).

엔드포인트 함수를 한 연결로 직접 부르고 끝에 롤백한다 — 다른 시험이 보는 학생·계획 상태를 바꾸지 않는다.
판정 시각은 2031-04-15(KST)로 고정한다(as_of 를 바꿔 끼운다). 학생은 이 시험이 만든 가짜 식별자뿐이다.
거부를 확인하는 호출은 저장점(db.transaction) 안에서 해서 실패한 쓰기가 다음 단계에 남지 않게 한다.
"""
import uuid

from fastapi import HTTPException
from pydantic import ValidationError
import pytest

from app import roadmap, roadmap_selection
from test_roadmap_candidates import (APRIL, SEOUL, db, eco_topic, insert, lecture, program, student,  # noqa: F401
                                     subject)
from test_roadmap_links_schema import cell, new_plan, new_program

OLD_REQUEST_KEYS = {'id', 'studentId', 'studentName', 'studentNo', 'studentMajor', 'axis', 'title', 'reason',
                    'status', 'requestedAt', 'handledAt', 'handlingNote', 'roadmapVersion', 'targetItemId',
                    'appliedEventId', 'version'}


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(roadmap, 'as_of', lambda conn: APRIL)
    monkeypatch.setattr(roadmap_selection, 'as_of', lambda conn: APRIL)


@pytest.fixture
def eligible(monkeypatch):
    """연간 CARE 7+ 게이트는 다른 도메인의 계약이다 — 여기서는 통과한 학생으로 둔다."""
    gate = lambda conn, uid: {'eligible': True, 'reasons': []}
    monkeypatch.setattr(roadmap, 'program_gate', gate)
    monkeypatch.setattr(roadmap_selection, 'program_gate', gate)


@pytest.fixture
def staff(db):
    return db.execute("SELECT * FROM dc.person WHERE alias='career_kim'").fetchone()


def person(db, uid):
    return db.execute('SELECT * FROM dc.person WHERE intg_uid=%s', (uid,)).fetchone()


def key():
    return 'k-' + uuid.uuid4().hex


def code_of(error):
    return error.value.status_code, error.value.detail['code']


def refused(db, call):
    with pytest.raises(HTTPException) as error:
        with db.transaction():
            call()
    return error


def op(**fields):
    return roadmap.Operation(**fields)


def link(kind, ref):
    return {'kind': kind, 'ref': str(ref)}


def edit(db, user, uid, operations=(), requests=()):
    row = roadmap.lock_plan(db, uid, lock=False)
    body = roadmap.Patch(expectedRoadmapVersion=row['version'], expectedVersion=row['lock_version'],
                         operations=list(operations), requests=list(requests))
    return roadmap.edit_roadmap(uid, body, idempotency_key=key(), user=user, conn=db)


def items(db, uid, axis=None):
    rows = db.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s ORDER BY axis,position', (uid,)).fetchall()
    return [r for r in rows if axis is None or r['axis'] == axis]


def item(db, uid, item_id):
    return db.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s', (uid, item_id)).fetchone()


def candidates(db, user, uid, kind, **query):
    params = {'q': '', 'page': 1, 'pageSize': 20, 'college': '', 'dept': '', **query}
    return roadmap_selection.roadmap_candidates(uid, kind=kind, user=user, conn=db, **params)


def world(db):
    """학사 학생(2학년·재학·T2) + 계획(DRAFT, 성장활동 글 1칸) + 각 종류 후보."""
    uid = student(db, grade='2')
    new_plan(db, uid, base=(0, 0, 1))
    tag = 'RS' + uuid.uuid4().hex[:4].upper()
    for name in ('A', 'B', 'C'):
        subject(db, tag + name, f'{tag}{name} 과목')
        lecture(db, tag + name, '2031', '2', 'I1', 'RLD1')
    base = 600000000 + int(uuid.uuid4().int % 1000000) * 10
    # 제목에 이 시험의 태그를 넣는다 — 시드·다른 시험의 비교과가 많아도 검색(q=tag)으로 이 시험 것만 본다.
    p = {k: program(db, tag + k, '2031-04-01', '2031-04-30') for k in ('open1', 'open2', 'open3')}
    p.update({k: program(db, tag + k, '2031-05-01', '2031-05-10') for k in ('up1', 'up2', 'up3')})
    p['closed'] = program(db, tag + 'closed', '2031-03-01', '2031-03-31')
    eco = [eco_topic(db, base + i) for i in range(5)]
    return uid, tag, p, eco


# ── 후보 API ──────────────────────────────────────────────────────────────

def test_candidates_api_filters_pages_and_excludes_the_plan(db, staff):
    uid, tag, p, eco = world(db)
    mine = set(p.values())
    found = candidates(db, staff, uid, 'PROGRAM', q=tag, pageSize=50)
    assert {c['ref'] for c in found['items']} == mine - {p['closed']}, '마감된 비교과는 후보가 아니다'
    assert found['totalCount'] == 6
    by_ref = {c['ref']: c for c in found['items']}
    assert by_ref[p['up1']]['upcoming'] is True and by_ref[p['open1']]['upcoming'] is False
    assert set(by_ref[p['open1']]) == {'kind', 'ref', 'title', 'meta', 'rank', 'upcoming'}
    # 검색(대소문자 무시)·페이지는 서버가 한다.
    one = candidates(db, staff, uid, 'PROGRAM', q=f'후보 {tag}OPEN', pageSize=1, page=2)
    assert (one['totalCount'], len(one['items']), one['page'], one['pageSize']) == (3, 1, 2, 1)
    assert all('open' in c['title'].lower() for c in candidates(db, staff, uid, 'PROGRAM', q='OPEN', pageSize=50)['items'])
    course = [c for c in candidates(db, staff, uid, 'COURSE', q=tag, pageSize=50)['items']]
    assert [c['ref'] for c in course] == [tag + 'A', tag + 'B', tag + 'C']
    assert course[0]['courseState'] == 'OPEN' and course[0]['term'] == '2031-2' and course[0]['kind'] == 'COURSE'
    eco_prefix = '이뤄드림 ' + eco[0].split(':')[0][:-1]                   # 이 시험의 토픽 5개가 같은 접두
    eco_refs = {c['ref'] for c in candidates(db, staff, uid, 'ECO_PROGRAM', q=eco_prefix, pageSize=50)['items']}
    assert set(eco) <= eco_refs
    # 지금 계획에 연결된 실물은 후보에서 빠진다(exclude_plan).
    cell(db, uid, 'IAP', 'linked', 1, link_kind='PROGRAM', program_id=p['open1'], entry='RECOMMEND')
    assert {c['ref'] for c in candidates(db, staff, uid, 'PROGRAM', q=tag, pageSize=50)['items']} == \
        mine - {p['closed'], p['open1']}


def test_candidates_api_access(db, staff, monkeypatch):
    uid, *_ = world(db)
    me = person(db, uid)
    # 학생 본인: 확정 계획이 없으면 409, 게이트를 못 넘으면 403, 둘 다면 조회된다.
    assert code_of(refused(db, lambda: candidates(db, me, uid, 'PROGRAM'))) == (409, 'INVALID_TRANSITION')
    db.execute("UPDATE dc.roadmap SET status_code='CONFIRMED',confirmed_at=now() WHERE student_uid=%s", (uid,))
    monkeypatch.setattr(roadmap_selection, 'program_gate', lambda conn, uid: {'eligible': False, 'reasons': []})
    assert code_of(refused(db, lambda: candidates(db, me, uid, 'PROGRAM'))) == (403, 'ANNUAL_CARE7_REQUIRED')
    monkeypatch.setattr(roadmap_selection, 'program_gate', lambda conn, uid: {'eligible': True, 'reasons': []})
    assert candidates(db, me, uid, 'PROGRAM')['totalCount'] >= 6
    # 다른 학생의 후보는 학생에게 없는 학생이다.
    other = student(db)
    assert code_of(refused(db, lambda: candidates(db, me, other, 'PROGRAM')))[0] == 404
    # 로드맵 메뉴가 없는 교직원은 거부된다.
    outsider = {'kind': 'STAFF', 'intg_uid': 'nobody', 'profile': {'role': 'professor'}}
    assert code_of(refused(db, lambda: candidates(db, outsider, uid, 'PROGRAM'))) == (403, 'MENU_DENIED')


# ── 편집 op ───────────────────────────────────────────────────────────────

def test_add_replace_remove_for_each_kind(db, staff):
    uid, tag, p, eco = world(db)
    edit(db, staff, uid, [
        op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']), why='모집 중'),
        op(op='addItem', axis='CORE', link=link('COURSE', tag + 'A')),
        op(op='addItem', axis='CORE', link=link('ECO_PROGRAM', eco[0])),
        op(op='addItem', axis='GROWTH', title='정보처리기사 필기', why='직무 필수 자격'),
    ])
    iap, core, growth = items(db, uid, 'IAP'), items(db, uid, 'CORE'), items(db, uid, 'GROWTH')
    title = db.execute('SELECT title FROM dc.program WHERE id=%s', (p['open1'],)).fetchone()['title']
    assert [(r['link_kind'], r['program_id'], r['title'], r['entry'], r['why']) for r in iap] == \
        [('PROGRAM', p['open1'], title, 'RECOMMEND', '모집 중')]
    assert iap[0]['expires_at'] is not None and iap[0]['link_snapshot']['title'] == title
    assert [(r['link_kind'], r['title'], r['position']) for r in core] == \
        [('COURSE', f'{tag}A 과목', 1), ('ECO_PROGRAM', f'이뤄드림 {eco[0].split(":")[0]}', 2)]
    assert core[0]['course_state'] == 'OPEN' and core[0]['course_term'] == '2031-2' and core[0]['entry'] == 'NONE'
    assert [(r['title'], r['link_kind'], r['position']) for r in growth][-1] == ('정보처리기사 필기', None, 2)
    assert all(r['origin_code'] == 'BASE' and r['status'] == 'TODO' for r in iap + core + growth)
    # 교체 = 같은 행(id 유지·version+1), 이유는 비운다.
    target = iap[0]
    edit(db, staff, uid, [op(op='replaceItem', itemId=target['id'], expectedItemVersion=1,
                             link=link('PROGRAM', p['open2']))])
    replaced = item(db, uid, target['id'])
    assert (replaced['program_id'], replaced['version'], replaced['why']) == (p['open2'], 2, '')
    course_id = core[0]['id']
    edit(db, staff, uid, [op(op='replaceItem', itemId=course_id, expectedItemVersion=1, link=link('COURSE', tag + 'B'))])
    assert item(db, uid, course_id)['course_curi_num'] == tag + 'B'
    # 삭제 → 번호를 다시 매긴다.
    edit(db, staff, uid, [op(op='removeItem', itemId=course_id, expectedItemVersion=2)])
    assert [(r['link_kind'], r['position']) for r in items(db, uid, 'CORE')] == [('ECO_PROGRAM', 1)]
    events = db.execute('''SELECT action_code,count(*)::int AS n FROM dc.roadmap_item_event
      WHERE student_uid=%s GROUP BY action_code''', (uid,)).fetchall()
    assert {r['action_code']: r['n'] for r in events} == {'CREATE': 4, 'REPLACE': 2, 'REMOVE': 1}
    db.execute('SET CONSTRAINTS ALL IMMEDIATE')                           # 칸 번호 유니크·연결 CHECK 를 지금 검사


def test_add_refuses_ineligible_duplicate_and_wrong_axis(db, staff):
    uid, tag, p, eco = world(db)
    closed = refused(db, lambda: edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['closed']))]))
    assert code_of(closed) == (409, 'CANDIDATE_UNAVAILABLE')
    twice = refused(db, lambda: edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1'])),
                                                      op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))]))
    assert code_of(twice) == (409, 'CANDIDATE_UNAVAILABLE')
    wrong = refused(db, lambda: edit(db, staff, uid, [op(op='addItem', axis='CORE', link=link('PROGRAM', p['open1']))]))
    assert code_of(wrong) == (422, 'INVALID_FIELD')
    assert items(db, uid, 'IAP') == [], '실패한 편집이 칸을 남겼다'
    # 클라이언트가 연결 칸 제목을 보내거나, 성장활동에 후보를 넣거나, 교체에 후보가 없으면 형식 오류다.
    for bad in ({'op': 'addItem', 'axis': 'IAP', 'link': link('PROGRAM', p['open1']), 'title': '지어낸 제목'},
                {'op': 'addItem', 'axis': 'GROWTH', 'link': link('PROGRAM', p['open1']), 'title': 'x'},
                {'op': 'addItem', 'axis': 'GROWTH'},
                {'op': 'replaceItem', 'itemId': 'x', 'expectedItemVersion': 1},
                {'op': 'removeItem', 'itemId': 'x'}):
        with pytest.raises(ValidationError):
            roadmap.Operation(**bad)
    with pytest.raises(ValidationError):
        roadmap.Operation(op='addItem', axis='IAP', link=link('PROGRAM', 'x'), _request_id='forged')


@pytest.mark.parametrize('case', ['upcoming', 'iap_max', 'enrolled', 'eco', 'growth_min', 'core_max'])
def test_axis_rules_reject_with_422(db, staff, case):
    uid, tag, p, eco = world(db)
    if case == 'upcoming':
        ops = [op(op='addItem', axis='IAP', link=link('PROGRAM', p[k])) for k in ('up1', 'up2', 'up3')]
        expected = ('AXIS_LIMIT_EXCEEDED', 'upcoming')
    elif case == 'iap_max':
        for index in range(5):
            cell(db, uid, 'IAP', f'old-{index}', index + 1)                  # 옛 글 칸 5개
        ops = [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))]
        expected = ('INVALID_AXIS_COUNT', None)
    elif case == 'enrolled':
        for name in ('E1', 'E2', 'E3'):
            subject(db, tag + name, tag + name)
            insert(db, 'academic.dc_v_stu_sugang_inf', intg_uid=uid, year='2031', smt='1', grad_div='00',
                   curi_num=tag + name, course_cls='01', comdiv_cd='I1', finish_yn=None)
        ops = [op(op='addItem', axis='CORE', link=link('COURSE', tag + n)) for n in ('E1', 'E2', 'E3')]
        expected = ('AXIS_LIMIT_EXCEEDED', 'enrolled')
    elif case == 'eco':
        ops = [op(op='addItem', axis='CORE', link=link('ECO_PROGRAM', ref)) for ref in eco[:4]]
        expected = ('AXIS_LIMIT_EXCEEDED', 'eco')
    elif case == 'core_max':
        for index in range(8):
            cell(db, uid, 'CORE', f'old-{index}', index + 1)
        ops = [op(op='addItem', axis='CORE', link=link('COURSE', tag + 'A'))]
        expected = ('INVALID_AXIS_COUNT', None)
    else:
        ops = [op(op='removeItem', itemId='base-growth-1', expectedItemVersion=1)]
        expected = ('INVALID_AXIS_COUNT', None)
    error = refused(db, lambda: edit(db, staff, uid, ops))
    assert code_of(error) == (422, expected[0])
    if expected[1]:
        assert error.value.detail['rule'] == expected[1]


def test_auto_cells_cannot_be_removed_or_replaced(db, staff):
    uid, tag, p, eco = world(db)
    auto = new_program(db)
    cell(db, uid, 'IAP', 'auto-x', 1, link_kind='PROGRAM', program_id=auto, entry='REQUIRED', origin_code='AUTO_PROGRAM')
    for operation in (op(op='removeItem', itemId='auto-x', expectedItemVersion=1),
                      op(op='replaceItem', itemId='auto-x', expectedItemVersion=1, link=link('PROGRAM', p['open1']))):
        assert code_of(refused(db, lambda: edit(db, staff, uid, [operation]))) == (409, 'INVALID_TRANSITION')
    assert item(db, uid, 'auto-x')['program_id'] == auto
    # 새 칸은 AUTO 칸 앞(BASE 1..n → AUTO)으로 번호가 매겨진다.
    edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))])
    assert [(r['origin_code'], r['position']) for r in items(db, uid, 'IAP')] == [('BASE', 1), ('AUTO_PROGRAM', 2)]
    db.execute('SET CONSTRAINTS ALL IMMEDIATE')


def test_linked_title_stays_locked_but_why_is_editable(db, staff):
    uid, tag, p, eco = world(db)
    edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))])
    [linked] = items(db, uid, 'IAP')
    error = refused(db, lambda: edit(db, staff, uid, [op(op='editItem', itemId=linked['id'], expectedItemVersion=1,
                                                         title='다른 제목')]))
    assert code_of(error) == (409, 'LINKED_TITLE_LOCKED')
    edit(db, staff, uid, [op(op='editItem', itemId=linked['id'], expectedItemVersion=1, why='상담에서 합의', priority='P0')])
    after = item(db, uid, linked['id'])
    assert (after['title'], after['why'], after['priority']) == (linked['title'], '상담에서 합의', 'P0')
    # 성장활동 글 칸은 제목·이유 모두 고칠 수 있다.
    edit(db, staff, uid, [op(op='editItem', itemId='base-growth-1', expectedItemVersion=1, title='새 목표', why='이유')])
    assert (item(db, uid, 'base-growth-1')['title'], item(db, uid, 'base-growth-1')['why']) == ('새 목표', '이유')
    # 성장활동 칸은 후보로 교체하지 않는다.
    error = refused(db, lambda: edit(db, staff, uid, [op(op='replaceItem', itemId='base-growth-1', expectedItemVersion=2,
                                                         link=link('PROGRAM', p['open2']))]))
    assert code_of(error) == (422, 'INVALID_FIELD')


def test_program_parents_are_locked_before_cells_are_touched(db, staff, monkeypatch):
    uid, tag, p, eco = world(db)
    edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))])
    [old] = items(db, uid, 'IAP')
    seen = []
    original = roadmap.lock_link_parents

    def spy(conn, program_ids):
        locked = original(conn, program_ids)
        seen.append((sorted(locked), [(r['id'], r['program_id'], r['version']) for r in items(conn, uid, 'IAP')]))
        return locked
    monkeypatch.setattr(roadmap, 'lock_link_parents', spy)
    edit(db, staff, uid, [op(op='replaceItem', itemId=old['id'], expectedItemVersion=1, link=link('PROGRAM', p['open2'])),
                          op(op='addItem', axis='IAP', link=link('PROGRAM', p['open3']))])
    # 한 번에, 새 후보와 바뀌는 칸의 옛 program 까지 id 순으로 — 칸은 아직 그대로다.
    assert seen == [(sorted([p['open1'], p['open2'], p['open3']]), [(old['id'], p['open1'], 1)])]
    # 실제 잠금 모드는 FOR KEY SHARE 다.
    import inspect
    assert 'FOR KEY SHARE' in inspect.getsource(original)


# ── 변경 요청 ──────────────────────────────────────────────────────────────

def confirmed_world(db):
    uid, tag, p, eco = world(db)
    db.execute("UPDATE dc.roadmap SET status_code='CONFIRMED',confirmed_at=now() WHERE student_uid=%s", (uid,))
    return uid, tag, p, eco


def ask(db, uid, **fields):
    row = roadmap.lock_plan(db, uid, lock=False)
    body = roadmap.NewRequest(reason=fields.pop('reason', '이유'), expectedRoadmapVersion=row['version'],
                              expectedVersion=row['lock_version'], **fields)
    return roadmap.create_request(uid, body, idempotency_key=key(), user=person(db, uid), conn=db)


def ref_of(request):
    return roadmap.RequestRef(id=request['id'], expectedVersion=request['version'])


def test_selection_requests_are_validated_and_applied_by_approval(db, staff, eligible):
    uid, tag, p, eco = confirmed_world(db)
    edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1'])),
                          op(op='addItem', axis='CORE', link=link('COURSE', tag + 'A'))])
    iap_id = items(db, uid, 'IAP')[0]['id']
    course_id = items(db, uid, 'CORE')[0]['id']
    add = ask(db, uid, op='ADD', axis='IAP', link=link('PROGRAM', p['open2']))
    swap = ask(db, uid, op='REPLACE', targetItemId=course_id, link=link('COURSE', tag + 'B'))
    drop = ask(db, uid, op='REMOVE', targetItemId=iap_id)
    text = ask(db, uid, title='토익 목표를 올려 주세요', axis='GROWTH')
    for request in (add, swap, drop, text):
        assert set(request) == OLD_REQUEST_KEYS | {'op', 'link'}
    assert (add['op'], add['axis'], add['link']['kind'], add['link']['ref']) == ('ADD', 'IAP', 'PROGRAM', p['open2'])
    assert add['title'].startswith('추가: ') and swap['axis'] == 'CORE' and swap['title'].startswith('교체: ')
    assert (drop['op'], drop['link'], drop['targetItemId']) == ('REMOVE', None, iap_id)
    assert (text['op'], text['link']) == ('TEXT', None)
    stored = db.execute('SELECT change_op,change_link FROM dc.roadmap_request WHERE id=%s', (swap['id'],)).fetchone()
    assert stored['change_op'] == 'REPLACE' and stored['change_link']['ref'] == tag + 'B'
    # 생성 시 검증: 성장활동은 글뿐, 조건에 안 맞는 후보·AUTO 칸은 거부.
    assert code_of(refused(db, lambda: ask(db, uid, op='ADD', axis='GROWTH', link=link('PROGRAM', p['open3'])))) == \
        (422, 'TEXT_ONLY_AXIS')
    assert code_of(refused(db, lambda: ask(db, uid, op='ADD', axis='IAP', link=link('PROGRAM', p['closed'])))) == \
        (409, 'CANDIDATE_UNAVAILABLE')
    cell(db, uid, 'IAP', 'auto-y', 9, link_kind='PROGRAM', program_id=new_program(db), entry='REQUIRED',
         origin_code='AUTO_PROGRAM')
    assert code_of(refused(db, lambda: ask(db, uid, op='REMOVE', targetItemId='auto-y'))) == (409, 'INVALID_TRANSITION')
    with pytest.raises(ValidationError):
        roadmap.NewRequest(op='ADD', reason='x', axis='IAP', expectedRoadmapVersion=1, expectedVersion=1)
    with pytest.raises(ValidationError):
        roadmap.NewRequest(reason='제목 없는 글 요청', expectedRoadmapVersion=1, expectedVersion=1)
    # 승인 = 같은 run_operations 경로 + 같은 트랜잭션에서 APPLIED.
    plan = edit(db, staff, uid, requests=[ref_of(add), ref_of(swap), ref_of(drop), ref_of(text)])
    assert {r['program_id'] for r in items(db, uid, 'IAP') if r['origin_code'] == 'BASE'} == {p['open2']}
    assert item(db, uid, course_id)['course_curi_num'] == tag + 'B' and item(db, uid, iap_id) is None
    handled = db.execute('''SELECT id,status_code,applied_event_id FROM dc.roadmap_request WHERE id=ANY(%s)''',
                         ([add['id'], swap['id'], drop['id'], text['id']],)).fetchall()
    assert all(r['status_code'] == 'APPLIED' and r['applied_event_id'] for r in handled)
    causes = db.execute('''SELECT cause_id,action_code FROM dc.roadmap_item_event WHERE student_uid=%s
      AND cause_kind='ROADMAP_REQUEST' ''', (uid,)).fetchall()
    assert {(r['cause_id'], r['action_code']) for r in causes} == \
        {(add['id'], 'CREATE'), (swap['id'], 'REPLACE'), (drop['id'], 'REMOVE')}
    assert plan['status'] == 'CONFIRMED'
    db.execute('SET CONSTRAINTS ALL IMMEDIATE')                           # 확정 계획 모양(196 지연 트리거)도 통과


def test_stale_selection_requests_return_409(db, staff, eligible):
    uid, tag, p, eco = confirmed_world(db)
    edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))])
    iap_id = items(db, uid, 'IAP')[0]['id']
    late = ask(db, uid, op='ADD', axis='IAP', link=link('PROGRAM', p['open2']))
    gone = ask(db, uid, op='REMOVE', targetItemId=iap_id)
    # 승인 전에 마감되거나(모집 종료) 대상 칸이 사라졌다.
    db.execute("UPDATE dc.program SET status_code='CLOSED' WHERE id=%s", (p['open2'],))
    edit(db, staff, uid, [op(op='removeItem', itemId=iap_id, expectedItemVersion=1)])
    for request in (late, gone):
        error = refused(db, lambda: edit(db, staff, uid, requests=[ref_of(request)]))
        assert code_of(error) == (409, 'STALE_REQUEST_TARGET') and error.value.detail['requestId'] == request['id']
    # 상담사는 반려할 수 있다.
    rejected = roadmap.reject_requests(roadmap.Reject(requests=[ref_of(late), ref_of(gone)]),
                                       idempotency_key=key(), user=staff, conn=db)
    assert [r['status'] for r in rejected['items']] == ['REJECTED', 'REJECTED']
    assert all(set(r) == OLD_REQUEST_KEYS | {'op', 'link'} for r in rejected['items'])


def test_selection_request_is_not_marked_applied_without_running_it(db, staff, eligible):
    """재생성 등 다른 경로(apply_requests 만 부름)는 선택형 요청을 실행 없이 반영으로 바꾸지 않는다."""
    uid, tag, p, eco = confirmed_world(db)
    request = ask(db, uid, op='ADD', axis='IAP', link=link('PROGRAM', p['open1']))
    row = roadmap.lock_plan(db, uid, lock=False)
    error = refused(db, lambda: roadmap.apply_requests(db, staff, uid, row['version'], [ref_of(request)], None,
                                                       uuid.uuid4()))
    assert code_of(error) == (409, 'SELECTION_REQUEST_NOT_EXECUTED')


def test_restore_edit_refuses_structural_edits(db, staff):
    uid, tag, p, eco = world(db)
    edit(db, staff, uid, [op(op='editItem', itemId='base-growth-1', expectedItemVersion=1, title='글만 고침')])
    edit(db, staff, uid, [op(op='addItem', axis='IAP', link=link('PROGRAM', p['open1']))])
    events = db.execute('''SELECT id FROM dc.roadmap_event WHERE student_uid=%s AND action_code='EDIT'
      ORDER BY occurred_at,id''', (uid,)).fetchall()
    text_event, add_event = (str(e['id']) for e in db.execute('''SELECT e.id FROM dc.roadmap_event e
      WHERE e.student_uid=%s AND e.action_code='EDIT' ORDER BY EXISTS(SELECT 1 FROM dc.roadmap_item_event i
        WHERE i.transaction_id=e.transaction_id AND i.action_code='CREATE')''', (uid,)).fetchall())
    assert len(events) == 2

    def restore(event_id):
        row = roadmap.lock_plan(db, uid, lock=False)
        body = roadmap.Restore(eventId=event_id, expectedRoadmapVersion=row['version'], expectedVersion=row['lock_version'])
        return roadmap.restore_edit(uid, body, idempotency_key=key(), user=staff, conn=db)
    assert code_of(refused(db, lambda: restore(add_event))) == (409, 'RESTORE_UNSUPPORTED')
    assert len(items(db, uid, 'IAP')) == 1
    restore(text_event)                                                      # 글만 고친 수정은 지금처럼 되돌린다
    assert item(db, uid, 'base-growth-1')['title'] == 'base-growth-1'

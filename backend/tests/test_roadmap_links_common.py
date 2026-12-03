"""0034 Phase 0 — roadmap.py 공통 함수·DTO·거부 규칙(work-order rev2 §3-4·§3-5·§5-1·§5-2·§9 Phase 0 3).

엔드포인트 함수를 한 연결로 직접 부르고 끝에 롤백한다 — 다른 시험이 보는 학생·계획 상태를 바꾸지 않는다.
"""
from datetime import date, datetime, timedelta, timezone
import uuid
from zoneinfo import ZoneInfo

from fastapi import HTTPException
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
import pytest

from app import roadmap
from app.settings import settings
from test_roadmap_links_schema import cell, new_plan, new_program, new_student

SEOUL = ZoneInfo('Asia/Seoul')
OLD_CELL_KEYS = {'id', 'title', 'priority', 'importance', 'why', 'editorNote', 'reasonOrigin', 'aiSuggestionId',
                 'status', 'origin', 'axis', 'position', 'programId', 'entry', 'expiresAt', 'completedAt',
                 'completionSource', 'version', 'alive'}
NEW_COLUMNS = ('link_kind', 'link_group', 'course_curi_num', 'course_term', 'course_state', 'course_state_group',
               'eco_program_id', 'eco_topic_id', 'link_url', 'link_snapshot', 'source_refs')


@pytest.fixture
def db():
    assert settings.db_name.endswith('_test')
    with psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


@pytest.fixture
def staff(db):
    return db.execute("SELECT * FROM dc.person WHERE alias='career_kim'").fetchone()


def key():
    return 'k-' + uuid.uuid4().hex


def code_of(error):
    return error.value.status_code, error.value.detail['code']


def linked_plan(db, status='DRAFT'):
    """IAP 비교과 1 · CORE 강의 1 + 이뤄드림 1 · GROWTH 글 1(출처 1)."""
    uid = new_student(db)
    new_plan(db, uid, status=status, base=(0, 0, 0))
    pid = new_program(db, apply_end=date(2031, 4, 30))
    cell(db, uid, 'IAP', 'p1', 1, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND',
         link_snapshot={'title': 'x', 'category': 'CAREER'})
    cell(db, uid, 'CORE', 'c1', 1, link_kind='COURSE', course_curi_num='RLC1', course_term='2031-2',
         course_state='OPEN', link_snapshot={'name': '자료구조'})
    cell(db, uid, 'CORE', 'e1', 2, link_kind='ECO_PROGRAM', eco_program_id=11, eco_topic_id=0,
         link_url='https://apply.test/e', entry='RECOMMEND')
    cell(db, uid, 'GROWTH', 'g1', 1, source_refs=[{'url': 'https://q-net.or.kr', 'title': '큐넷'}])
    return uid, pid


# ── DTO ───────────────────────────────────────────────────────────────────

def test_cell_dto_keeps_keys_and_adds_link_and_sources(db):
    uid, pid = linked_plan(db)
    cells = {c['id']: c for axis in roadmap.plan_body(db, uid, datetime.now(timezone.utc)) for c in axis['cells']}
    assert all(set(c) == OLD_CELL_KEYS | {'link', 'sources'} for c in cells.values())
    assert cells['p1']['programId'] == pid and cells['p1']['link'] == {
        'kind': 'PROGRAM', 'programId': pid, 'url': None, 'snapshot': {'title': 'x', 'category': 'CAREER'}}
    assert cells['c1']['link'] == {'kind': 'COURSE', 'curiNum': 'RLC1', 'term': '2031-2', 'courseState': 'OPEN',
                                   'url': None, 'snapshot': {'name': '자료구조'}}
    assert cells['e1']['link'] == {'kind': 'ECO_PROGRAM', 'ecoProgramId': 11, 'ecoTopicId': 0,
                                   'url': 'https://apply.test/e', 'snapshot': {}}
    assert cells['g1']['link'] is None and cells['g1']['sources'] == [{'url': 'https://q-net.or.kr', 'title': '큐넷'}]
    plain = new_student(db)
    new_plan(db, plain, base=(1, 0, 1))
    [text] = [c for a in roadmap.plan_body(db, plain, datetime.now(timezone.utc)) if a['axis'] == 'IAP' for c in a['cells']]
    assert text['link'] is None and text['sources'] == [] and set(text) == OLD_CELL_KEYS | {'link', 'sources'}


# ── 편집·완료·확정 ─────────────────────────────────────────────────────────

def test_edit_item_rejects_title_change_on_linked_cells_only(db, staff):
    uid, _ = linked_plan(db)
    op = lambda item, **fields: roadmap.Operation(op='editItem', itemId=item, expectedItemVersion=1, **fields)
    with pytest.raises(HTTPException) as error:
        roadmap.run_operations(db, staff, uid, 1, [op('c1', title='다른 제목')], uuid.uuid4())
    assert code_of(error) == (409, 'LINKED_TITLE_LOCKED')
    roadmap.run_operations(db, staff, uid, 1, [op('c1', title='c1', editorNote='상담 메모', priority='P0')], uuid.uuid4())
    edited = db.execute("SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id='c1'", (uid,)).fetchone()
    assert (edited['title'], edited['editor_note'], edited['priority'], edited['version']) == ('c1', '상담 메모', 'P0', 2)
    roadmap.run_operations(db, staff, uid, 1, [op('g1', title='성장활동 새 제목')], uuid.uuid4())


def completion(db, staff, uid, item_id):
    body = roadmap.Completion(expectedRoadmapVersion=1, expectedVersion=1, expectedItemVersion=1, done=True, reason='검증')
    return roadmap.set_completion(uid, item_id, body, idempotency_key=key(), user=staff, conn=db)


def test_counselor_completion_refuses_growth_and_linked_cells(db, staff):
    uid, _ = linked_plan(db)
    for item_id in ('g1', 'c1', 'e1', 'p1'):
        with pytest.raises(HTTPException) as error:
            completion(db, staff, uid, item_id)
        assert code_of(error) == (409, 'INVALID_TRANSITION'), item_id
    legacy = new_student(db)
    new_plan(db, legacy, base=(1, 1, 1))
    done = completion(db, staff, legacy, 'base-iap-1')                  # 옛 IAP 글 칸은 지금처럼 상담사 수동
    assert done['progress']['done'] == 1


def transition(db, staff, uid, action='confirm'):
    row = roadmap.lock_plan(db, uid, lock=False)
    body = roadmap.Transition(expectedRoadmapVersion=row['version'], expectedVersion=row['lock_version'])
    return roadmap.transition(uid, action, body, idempotency_key=key(), user=staff, conn=db)


@pytest.mark.parametrize('base,ok', [((0, 8, 1), True), ((5, 5, 5), True), ((5, 0, 1), True),
                                     ((5, 5, 0), False), ((0, 9, 1), False), ((6, 0, 1), False)])
def test_confirm_counts_axis_ranges_including_empty_axes(db, staff, base, ok):
    uid = new_student(db)
    new_plan(db, uid, base=base)
    if ok:
        assert transition(db, staff, uid)['status'] == 'CONFIRMED'
        db.execute('SET CONSTRAINTS ALL IMMEDIATE')                       # DB 지연 트리거도 같은 범위를 받아들인다
    else:
        with pytest.raises(HTTPException) as error:
            transition(db, staff, uid)
        assert code_of(error) == (422, 'INVALID_AXIS_COUNT')


# ── 축 규칙·번호 ──────────────────────────────────────────────────────────

def test_check_axis_rules(db):
    now = datetime(2031, 4, 15, 12, tzinfo=SEOUL)
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    roadmap.check_axis_rules(db, uid, now)
    upcoming = [new_program(db, apply_start=date(2031, 5, 1), apply_end=date(2031, 5, 9)) for _ in range(3)]
    for position, pid in enumerate(upcoming, start=1):
        cell(db, uid, 'IAP', f'up{position}', position, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND')
    with pytest.raises(HTTPException) as error:
        roadmap.check_axis_rules(db, uid, now)
    assert code_of(error) == (422, 'AXIS_LIMIT_EXCEEDED') and error.value.detail['rule'] == 'upcoming'
    # 열린 창이 있으면 예정이 아니다.
    db.execute("UPDATE dc.program SET apply_start='2031-04-01' WHERE id=%s", (upcoming[0],))
    roadmap.check_axis_rules(db, uid, now)
    for index in range(3):
        cell(db, uid, 'CORE', f'en{index}', index + 1, link_kind='COURSE', course_curi_num=f'RLE{index}',
             course_term='2031-1', course_state='ENROLLED')
    with pytest.raises(HTTPException) as error:
        roadmap.check_axis_rules(db, uid, now)
    assert error.value.detail['rule'] == 'enrolled'
    db.execute("UPDATE dc.roadmap_item SET course_state='OPEN' WHERE student_uid=%s AND id='en0'", (uid,))
    for index in range(4):
        cell(db, uid, 'CORE', f'eco{index}', 10 + index, link_kind='ECO_PROGRAM', eco_program_id=70 + index,
             eco_topic_id=0)
    with pytest.raises(HTTPException) as error:
        roadmap.check_axis_rules(db, uid, now)
    assert error.value.detail['rule'] == 'eco'
    db.execute("DELETE FROM dc.roadmap_item WHERE student_uid=%s AND id='eco3'", (uid,))
    roadmap.check_axis_rules(db, uid, now)
    # 새 칸: IAP·CORE 는 연결 필수, GROWTH 는 글 칸. 기존 글 칸은 묻지 않는다.
    cell(db, uid, 'IAP', 'text-new', 9)
    roadmap.check_axis_rules(db, uid, now)
    with pytest.raises(HTTPException) as error:
        roadmap.check_axis_rules(db, uid, now, created_ids={'text-new'})
    assert code_of(error) == (422, 'LINK_REQUIRED')
    roadmap.check_axis_rules(db, uid, now, created_ids={'up1', 'base-growth-1'})
    db.execute("DELETE FROM dc.roadmap_item WHERE student_uid=%s AND axis='GROWTH'", (uid,))
    with pytest.raises(HTTPException) as error:
        roadmap.check_axis_rules(db, uid, now)
    assert code_of(error) == (422, 'INVALID_AXIS_COUNT')


def test_renumber_axis_puts_base_before_auto(db):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    cell(db, uid, 'IAP', 'auto-z', 2, link_kind='PROGRAM', program_id=new_program(db), entry='REQUIRED',
         origin_code='AUTO_PROGRAM')
    cell(db, uid, 'IAP', 'b7', 7)
    cell(db, uid, 'IAP', 'b3', 3)
    roadmap.renumber_axis(db, uid, 'IAP')
    rows = db.execute("SELECT id,position FROM dc.roadmap_item WHERE student_uid=%s AND axis='IAP' ORDER BY position",
                      (uid,)).fetchall()
    assert [(r['id'], r['position']) for r in rows] == [('b3', 1), ('b7', 2), ('auto-z', 3)]
    db.execute('SET CONSTRAINTS ALL IMMEDIATE')


# ── 비교과 편입·보류·만료 ───────────────────────────────────────────────────

def test_enroll_program_skips_students_whose_plan_already_links_the_program(db, staff):
    pid = new_program(db, roadmap_entry='REQUIRED', care_types=['T6'])
    program = db.execute('SELECT * FROM dc.program WHERE id=%s', (pid,)).fetchone()
    linked, fresh = new_student(db), new_student(db)
    for uid in (linked, fresh):
        new_plan(db, uid, base=(2, 0, 1))
        db.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source) VALUES(%s,'T6','fixture:test')", (uid,))
    cell(db, linked, 'IAP', 'gen-p', 3, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND')
    roadmap.enroll_program(db, staff, program)
    rows = db.execute('''SELECT student_uid,id,position,link_kind,origin_code FROM dc.roadmap_item
      WHERE program_id=%s ORDER BY student_uid''', (pid,)).fetchall()
    by_student = {r['student_uid']: r for r in rows}
    assert by_student[linked]['id'] == 'gen-p', '생성 칸이 있는 학생에 AUTO 칸이 더 붙었다'
    assert (by_student[fresh]['origin_code'], by_student[fresh]['link_kind'], by_student[fresh]['position']) == \
        ('AUTO_PROGRAM', 'PROGRAM', 3)
    # 편입 조건 잠금은 AUTO 칸만, 삭제 차단은 모든 연결 칸을 센다.
    assert roadmap.auto_linked_cells(db, pid) == 1 and roadmap.linked_cells(db, pid) == 2
    only_generated = new_program(db)
    cell(db, linked, 'IAP', 'gen-q', 4, link_kind='PROGRAM', program_id=only_generated, entry='RECOMMEND')
    assert roadmap.auto_linked_cells(db, only_generated) == 0 and roadmap.linked_cells(db, only_generated) == 1


def test_program_link_expiry_uses_the_last_window(db, staff):
    pid = new_program(db, apply_start=date(2031, 4, 1), apply_end=date(2031, 4, 10))
    assert roadmap.program_link_expiry(db, pid) == datetime(2031, 4, 11, tzinfo=SEOUL)
    db.execute('''INSERT INTO dc.program_round(program_id,round_no,apply_start,apply_end,capacity,created_by)
      VALUES(%s,2,'2031-05-01','2031-05-20',5,%s)''', (pid, staff['intg_uid']))
    assert roadmap.program_link_expiry(db, pid) == datetime(2031, 5, 21, tzinfo=SEOUL)
    assert roadmap.program_link_expiry(db, new_program(db)) is None


def apply_row(db, pid, uid, **columns):
    values = {'applied_at': datetime.now(timezone.utc), 'snapshot': Jsonb({}), **columns}
    db.execute(f'''INSERT INTO dc.program_apply(program_id,student_uid,{",".join(values)})
      VALUES(%s,%s,{",".join(["%s"] * len(values))})''', (pid, uid, *values.values()))


def test_sync_program_hold_follows_active_application(db, staff):
    uid = new_student(db)
    new_plan(db, uid, base=(0, 0, 1))
    pid = new_program(db, apply_start=date(2031, 4, 1), apply_end=date(2031, 4, 10))
    deadline = datetime(2031, 4, 11, tzinfo=SEOUL)
    cell(db, uid, 'IAP', 'gen', 1, link_kind='PROGRAM', program_id=pid, entry='RECOMMEND', expires_at=deadline)
    assert roadmap.sync_program_hold(db, staff, uid, pid) == 0           # 이미 목표값이면 사건 없음
    apply_row(db, pid, uid)
    assert roadmap.sync_program_hold(db, staff, uid, pid) == 1
    held = db.execute("SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id='gen'", (uid,)).fetchone()
    assert held['expires_at'] is None and held['version'] == 2
    event = db.execute('''SELECT * FROM dc.roadmap_item_event WHERE student_uid=%s AND item_id='gen' ''', (uid,)).fetchone()
    assert (event['action_code'], event['cause_kind'], event['cause_id']) == ('PROGRAM_SYNC', 'PROGRAM_APPLY', pid)
    db.execute("UPDATE dc.program_apply SET selection_code='REJECTED' WHERE program_id=%s AND student_uid=%s", (pid, uid))
    assert roadmap.sync_program_hold(db, staff, None, pid) == 1           # uid=None = 그 프로그램의 BASE 칸 전부
    restored = db.execute("SELECT expires_at FROM dc.roadmap_item WHERE student_uid=%s AND id='gen'", (uid,)).fetchone()
    assert restored['expires_at'] == deadline


def test_lock_link_parents_returns_existing_ids_in_order(db):
    first, second = sorted([new_program(db), new_program(db)])
    assert roadmap.lock_link_parents(db, [second, None, first, 'missing', first]) == [first, second]
    assert roadmap.lock_link_parents(db, []) == []


def test_link_values_build_columns_from_source_rows(db):
    uid = new_student(db)
    now = datetime(2031, 4, 15, tzinfo=SEOUL)
    pid = new_program(db, apply_start=date(2031, 4, 1), apply_end=date(2031, 4, 10))
    values = roadmap.link_values(db, uid, {'kind': 'PROGRAM', 'ref': pid, 'title': 'LLM 이 지은 제목',
                                           'meta': {'applyStart': '2031-04-01', 'applyEnd': '2031-04-10'}}, now)
    title = db.execute('SELECT title FROM dc.program WHERE id=%s', (pid,)).fetchone()['title']
    assert values['title'] == title and values['program_id'] == pid and values['link_kind'] == 'PROGRAM'
    assert values['entry'] == 'RECOMMEND' and values['expires_at'] == datetime(2031, 4, 11, tzinfo=SEOUL)
    assert values['link_snapshot']['applyEnd'] == '2031-04-10'
    apply_row(db, pid, uid)
    assert roadmap.link_values(db, uid, {'kind': 'PROGRAM', 'ref': pid}, now)['expires_at'] is None
    db.execute('''INSERT INTO academic.dc_v_subj_inf(grad_div,curi_num,curi_nm,cdt_num,use_yn)
      VALUES('00','RLV1','운영체제',3,'Y')''')
    course = roadmap.link_values(db, uid, {'kind': 'COURSE', 'ref': 'RLV1', 'title': '다른 이름', 'meta': {
        'term': '2031-2', 'courseState': 'PLANNED', 'credits': 3.0, 'comdivCode': 'I1', 'comdivLabel': '전공필수',
        'openDeptCode': 'RLD1'}}, now)
    assert (course['title'], course['course_curi_num'], course['course_term'], course['course_state'],
            course['entry'], course['expires_at']) == ('운영체제', 'RLV1', '2031-2', 'PLANNED', 'NONE', None)
    assert course['link_snapshot'] == {'name': '운영체제', 'credits': 3.0, 'comdivCode': 'I1',
                                       'comdivLabel': '전공필수', 'openDeptCode': 'RLD1'}
    db.execute('''INSERT INTO eco.vw_eco_roadmap_program_topic(program_id,topic_id,program_name,topic_name,
      signin_start_date,signin_end_date,application_url) VALUES(770001,3,'취업캠프','면접 특강','2031-04-01','2031-04-20 18:00',
      'http://apply.test/c')''')
    eco = roadmap.link_values(db, uid, {'kind': 'ECO_PROGRAM', 'ref': '770001:3'}, now)
    assert (eco['title'], eco['eco_program_id'], eco['eco_topic_id'], eco['link_url'], eco['entry']) == \
        ('취업캠프 · 면접 특강', 770001, 3, 'http://apply.test/c', 'RECOMMEND')
    assert eco['expires_at'] == datetime(2031, 4, 21, tzinfo=SEOUL)
    assert eco['link_snapshot']['signinEnd'] == '2031-04-20T18:00:00'
    for candidate in ({'kind': 'PROGRAM', 'ref': 'missing'}, {'kind': 'COURSE', 'ref': 'NOPE', 'meta': {}},
                      {'kind': 'ECO_PROGRAM', 'ref': '1:x'}, {'kind': 'ECO_PROGRAM', 'ref': '999999999:0'}):
        with pytest.raises(HTTPException) as error:
            roadmap.link_values(db, uid, candidate, now)
        assert code_of(error) == (409, 'LINK_TARGET_GONE')


# ── 생성 되돌리기 ──────────────────────────────────────────────────────────

def regenerate_over(db, uid, undo):
    """재생성을 흉내 낸다: 칸을 지우고 세대를 올린 뒤 undo 를 남긴다(생성 경로는 Phase 1-A 가 바꾼다)."""
    db.execute('DELETE FROM dc.roadmap_item WHERE student_uid=%s', (uid,))
    db.execute('DELETE FROM dc.roadmap_axis WHERE student_uid=%s', (uid,))
    row = db.execute('''UPDATE dc.roadmap SET version=2,lock_version=lock_version+1,generation_undo=%s
      WHERE student_uid=%s RETURNING *''', (Jsonb(undo), uid)).fetchone()
    for axis in ('IAP', 'CORE', 'GROWTH'):
        db.execute("INSERT INTO dc.roadmap_axis(student_uid,axis,headline,rationale) VALUES(%s,%s,'new','new')", (uid, axis))
    cell(db, uid, 'GROWTH', 'new-g', 1)
    return row


@pytest.mark.parametrize('pre196', [False, True])
def test_undo_generation_restores_links_including_pre196_undo(db, staff, pre196):
    uid, pid = linked_plan(db)
    row = roadmap.lock_plan(db, uid, lock=False)
    undo = roadmap.generation_before(db, uid, row)
    if pre196:
        # 196 이전에 저장된 undo: 새 열이 하나도 없다. program 칸은 link_kind 를 유도해 복원해야 한다.
        undo['items'] = [{k: v for k, v in i.items() if k not in NEW_COLUMNS} for i in undo['items']
                         if i['link_kind'] in (None, 'PROGRAM') and not i.get('source_refs')]
    row = regenerate_over(db, uid, undo)
    body = roadmap.UndoGeneration(expectedRoadmapVersion=row['version'], expectedVersion=row['lock_version'])
    result = roadmap.undo_generation(uid, body, idempotency_key=key(), user=staff, conn=db)
    assert result['restored'] is True
    items = {i['id']: i for i in db.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s', (uid,)).fetchall()}
    assert items['p1']['link_kind'] == 'PROGRAM' and items['p1']['program_id'] == pid
    if not pre196:
        assert (items['c1']['course_curi_num'], items['c1']['course_term'], items['c1']['course_state']) == \
            ('RLC1', '2031-2', 'OPEN')
        assert items['c1']['link_snapshot'] == {'name': '자료구조'}
        assert (items['e1']['eco_program_id'], items['e1']['link_url']) == (11, 'https://apply.test/e')
        assert items['g1']['source_refs'] == [{'url': 'https://q-net.or.kr', 'title': '큐넷'}]
    else:
        assert items['p1']['link_snapshot'] is None
    assert 'new-g' not in items

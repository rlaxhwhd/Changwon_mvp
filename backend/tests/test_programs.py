"""비교과 운영 통합 테스트 — 실제 PostgreSQL *_test DB 에서만 돌린다.

검증 대상은 spec_v1 §7.2 의 확정 규칙이다: 수료만 로드맵 칸을 닫는다,
선발·출석은 닫지 않는다, 이력은 append-only, 벌점은 합이지 저장된 총점이 아니다.
"""
from uuid import uuid4

import psycopg
import pytest

from app.db import pool
from app.programs import EXPORT_HEADER, EXPORT_TITLE
from app.xlsx_export import read_workbook
from test_api import headers


# 서버가 정하는 값 — 화면(updateProgram)도 이 키들을 떼고 PUT 한다. 본문은 extra='forbid' 다.
SERVER_OWNED = ('id', 'version', 'createdAt', 'applicants', 'applyCount', 'managers', 'competencyFormId', 'satisfactionFormId')


def new_program(client, **overrides):
    body = {'title': '통합 검증 프로그램', 'desc': '설명', 'category': 'CAREER', 'capacity': 2,
            'startDate': '2026-01-01', 'endDate': '2099-12-31', 'manager': '검증',
            'fiscalYear': '2026', 'location': '검증실', 'sessions': 1}
    body.update(overrides)
    response = client.post('/api/v1/programs', headers=headers('career_kim'), json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_program_images_are_files_not_base64(client):
    """썸네일·본문 이미지는 파일로 두고 주소만 저장한다(215). 업로드 주소·옛 data URL 둘 다 파일이 되고,
    공개 주소는 인증 없이 열리며 다른 슬롯(첨부)은 그 주소로 열리지 않는다. 다시 저장·복사해도 이미지가 남는다."""
    import base64
    from io import BytesIO
    from PIL import Image

    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a9uoAAAAASUVORK5CYII=')
    data_url = 'data:image/png;base64,' + base64.b64encode(png).decode()
    head = headers('career_kim')

    def assert_png(url):
        response = client.get(url)   # 인증 헤더 없이 — 본문 <img> 가 그렇게 연다.
        assert response.status_code == 200, response.text
        assert response.headers['content-type'] == 'image/png'
        assert 'immutable' in response.headers['cache-control']
        assert Image.open(BytesIO(response.content)).size == (1, 1)

    uploaded = client.post('/api/v1/program-files?slot=PROGRAM_IMAGE&name=poster.png', headers=head, content=png)
    assert uploaded.status_code == 201, uploaded.text
    thumb = uploaded.json()['downloadUrl']
    assert thumb.startswith('/api/v1/images/')
    program = new_program(client, image=thumb, detail=f'<p>본문</p><img src="{data_url}">')
    assert program['image'] == thumb
    assert 'base64' not in program['detail']
    body_image = program['detail'].split('src="')[1].split('"')[0]
    assert_png(thumb)
    assert_png(body_image)
    with pool.connection() as conn:
        owners = conn.execute('SELECT owner_id FROM dc.file_object WHERE id=ANY(%s)',
                              ([thumb.rsplit('/', 1)[1], body_image.rsplit('/', 1)[1]],)).fetchall()
    assert {r['owner_id'] for r in owners} == {program['id']}

    body = {key: value for key, value in program.items() if key not in SERVER_OWNED}
    body.update(expectedVersion=program['version'], title='이미지 그대로 다시 저장')
    response = client.put(f"/api/v1/programs/{program['id']}", headers=head, json=body)
    assert response.status_code == 200, response.text
    assert response.json()['image'] == thumb
    assert_png(thumb)

    # 복사 — 다른 공고의 이미지 주소를 그대로 써도 저장되고 열린다.
    copied = new_program(client, image=thumb)
    assert copied['image'] == thumb
    assert_png(thumb)

    # 다른 슬롯 파일은 공개 주소로 열리지 않는다. 없는 id 도 404.
    with pool.connection() as conn:
        other = conn.execute("SELECT id FROM dc.file_object WHERE slot NOT IN ('PROGRAM_IMAGE','JOB_IMAGE') LIMIT 1").fetchone()
    if other:
        assert client.get('/api/v1/images/' + other['id']).status_code == 404
    assert client.get('/api/v1/images/' + uuid4().hex).status_code == 404
    assert client.get('/api/v1/images/not-a-file-id').status_code == 404


def test_classification_and_targets_roundtrip(client):
    program = new_program(client, category='EMPLOY', middleCategory='UNIV_PLUS_GRAD',
                          targetStatuses=['ENROLLED', 'GRADUATED_COMPLETED'], targetGrades=['1', '4'])
    assert program['middleCategory'] == 'UNIV_PLUS_GRAD'
    assert program['targetStatuses'] == ['ENROLLED', 'GRADUATED_COMPLETED']
    assert program['targetGrades'] == ['1', '4']
    body = {key: value for key, value in program.items() if key not in SERVER_OWNED}
    body.update(expectedVersion=program['version'], middleCategory='GLOCAL', targetGrades=['2'])
    response = client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'), json=body)
    assert response.status_code == 200, response.text
    assert response.json()['middleCategory'] == 'GLOCAL'
    assert response.json()['targetGrades'] == ['2']
    body['expectedVersion'] = response.json()['version']
    for field, invalid in [('middleCategory', 'UNKNOWN'), ('targetStatuses', ['STAFF']), ('targetGrades', ['5'])]:
        response = client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'),
                              json={**body, field: invalid})
        assert response.status_code == 422, response.text


def test_certificate_flag_roundtrips_and_survives_an_old_client(client):
    assert new_program(client)['certificateIssued'] is True
    program = new_program(client, certificateIssued=False)
    assert program['certificateIssued'] is False
    body = {key: value for key, value in program.items() if key not in SERVER_OWNED and key != 'certificateIssued'}
    response = client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'),
                          json={**body, 'expectedVersion': program['version']})
    assert response.status_code == 200, response.text
    assert response.json()['certificateIssued'] is False


def exported_states(client, program_id, *statuses):
    response = client.post('/api/v1/programs/export', headers=headers('career_kim'),
                           json={'programIds': [program_id], 'statuses': list(statuses)})
    assert response.status_code == 200, response.text
    rows, _ = read_workbook(response.content)
    assert rows[0] == [EXPORT_TITLE] and rows[1] == EXPORT_HEADER
    return sorted(row[14] for row in rows[2:])


def test_student_export_follows_the_student_status_filter(client):
    program = new_program(client, capacity=5)
    base = f"/api/v1/programs/{program['id']}/applications"
    for student in ('chaewon', 'changwon'):
        assert apply_as(client, student, program['id']).status_code == 201
    head = headers('career_kim')
    client.post(base + '/selection', headers=head, json={'studentIds': ['chaewon'], 'selection': 'SELECTED'})
    assert exported_states(client, program['id'], 'SELECTED') == ['선발']
    client.post(base + '/outcome', headers=head,
                json={'studentIds': ['chaewon'], 'outcome': 'ABSENT', 'absencePoints': 2})

    assert exported_states(client, program['id']) == ['대기', '불참(벌점2점)']
    assert exported_states(client, program['id'], 'APPLIED') == ['대기', '불참(벌점2점)']
    assert exported_states(client, program['id'], 'ABSENT_2') == ['불참(벌점2점)']
    assert exported_states(client, program['id'], 'ABSENT_3') == []
    assert exported_states(client, program['id'], 'PENDING') == ['대기']
    assert exported_states(client, program['id'], 'SELECTED') == ['불참(벌점2점)'], '결과가 나도 선발된 학생이다'

    with pool.connection() as conn:
        conn.execute("""UPDATE dc.program_apply SET selection_code='CANCELLED',cancelled_at=now()
          WHERE program_id=%s AND selection_code='PENDING'""", (program['id'],))
    assert exported_states(client, program['id']) == ['불참(벌점2점)', '취소'], '미선택이면 취소도 나온다'
    assert exported_states(client, program['id'], 'APPLIED') == ['불참(벌점2점)']
    assert exported_states(client, program['id'], 'CANCELLED') == ['취소']


def test_student_export_needs_the_manage_menu_and_is_audited(client):
    program = new_program(client)
    assert apply_as(client, 'chaewon', program['id']).status_code == 201
    body = {'programIds': [program['id']], 'statuses': []}
    for identity in ('chaewon', 'psych_lee', 'acc-1'):
        assert client.post('/api/v1/programs/export', headers=headers(identity), json=body).status_code == 403, identity
    assert client.post('/api/v1/programs/export', headers=headers('career_kim'),
                       json={**body, 'statuses': ['UNKNOWN']}).status_code == 422
    with pool.connection() as conn:
        before = conn.execute("SELECT count(*) AS n FROM dc.admin_event WHERE entity='program_student_export'").fetchone()
    assert client.post('/api/v1/programs/export', headers=headers('career_kim'), json=body).status_code == 200
    with pool.connection() as conn:
        events = conn.execute("""SELECT after_value FROM dc.admin_event WHERE entity='program_student_export'
          ORDER BY changed_at DESC""").fetchall()
    assert len(events) == list(before.values())[0] + 1
    assert events[0]['after_value'] == {'programCount': 1, 'statuses': [], 'distinct': False, 'rowCount': 1}


def test_distinct_completed_roster_is_one_row_per_student_and_sheets_fit_their_values(client):
    from io import BytesIO
    from zipfile import ZipFile
    first, second = new_program(client, capacity=5), new_program(client, capacity=5)
    head = headers('career_kim')
    for program, students in ((first, ('chaewon', 'changwon')), (second, ('chaewon',))):
        base = f"/api/v1/programs/{program['id']}/applications"
        for student in students:
            assert apply_as(client, student, program['id']).status_code == 201
        assert client.post(base + '/selection', headers=head, json={'studentIds': list(students), 'selection': 'SELECTED'}).status_code == 200
        assert client.post(base + '/outcome', headers=head, json={'studentIds': list(students), 'outcome': 'COMPLETED', 'absencePoints': 0}).status_code == 200
    body = {'programIds': [first['id'], second['id']], 'statuses': ['COMPLETED']}
    plain = read_workbook(client.post('/api/v1/programs/export', headers=head, json=body).content)[0]
    assert len(plain) == 2 + 3  # 수료인원(중복) 3줄
    response = client.post('/api/v1/programs/export', headers=head, json={**body, 'distinct': True})
    assert response.status_code == 200, response.text
    rows = read_workbook(response.content)[0]
    assert rows[0] == [EXPORT_TITLE] and rows[1] == EXPORT_HEADER and len(rows) == 2 + 2  # 순인원 2명
    column = {name: i for i, name in enumerate(EXPORT_HEADER)}
    both = next(row for row in rows[2:] if '\n' in row[column['프로그램명']])
    assert both[column['프로그램명']] == f"{first['title']}\n{second['title']}"
    assert both[column['상태']] == '수료\n수료' and '\n' not in both[column['학번']]
    assert sorted(row[column['번호']] for row in rows[2:]) == ['1', '2']
    # 모든 엑셀: 머리글 서식(회색·굵게)·열 너비·줄 높이가 값에 맞춰 들어간다.
    with ZipFile(BytesIO(response.content)) as book:
        assert 'FFD9D9D9' in book.read('xl/styles.xml').decode()
        sheet = book.read('xl/worksheets/sheet1.xml').decode()
    assert '<cols>' in sheet and 'customWidth="1"' in sheet
    assert '<row r="2" ht="' in sheet and '<c s="2" t="inlineStr"><is><t xml:space="preserve">번호' in sheet


def test_program_lists_carry_no_contact_fields(client):
    program = new_program(client)
    assert apply_as(client, 'chaewon', program['id']).status_code == 201
    for path in ('/api/v1/programs?pageSize=100', f"/api/v1/programs/{program['id']}"):
        text = client.get(path, headers=headers('career_kim')).text
        assert '"mobile"' not in text and '"email"' not in text


def test_legacy_category_can_be_preserved_but_not_newly_selected(client):
    program = new_program(client)
    with pool.connection() as conn:
        conn.execute("UPDATE dc.program SET category_code='LANGUAGE' WHERE id=%s", (program['id'],))
    body = {key: value for key, value in program.items() if key not in SERVER_OWNED}
    body.update(category='LANGUAGE', expectedVersion=program['version'])
    response = client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'), json=body)
    assert response.status_code == 200, response.text
    assert response.json()['category'] == 'LANGUAGE'
    body.pop('expectedVersion')
    assert client.post('/api/v1/programs', headers=headers('career_kim'), json=body).status_code == 422


def apply_as(client, identity, program_id, **body):
    return client.post(f'/api/v1/programs/{program_id}/applications',
                       headers={**headers(identity), 'Idempotency-Key': uuid4().hex},
                       json={'path': '학과 게시판', 'motive': '검증', **body})


def test_catalog_visible_but_applications_are_scoped(client):
    program = new_program(client)
    assert apply_as(client, 'chaewon', program['id']).status_code == 201
    # 학생은 카탈로그를 보되 남의 신청은 보지 못한다.
    mine = client.get(f"/api/v1/programs/{program['id']}", headers=headers('changwon')).json()
    assert mine['title'] == program['title'] and mine['applicants'] == []
    seen = client.get(f"/api/v1/programs/{program['id']}", headers=headers('chaewon')).json()
    assert [a['studentId'] for a in seen['applicants']] == ['chaewon']


def test_duplicate_and_closed_applications_refused(client):
    program = new_program(client)
    assert apply_as(client, 'chaewon', program['id']).status_code == 201
    assert apply_as(client, 'chaewon', program['id']).status_code == 409
    closed = new_program(client, startDate='2019-01-01', endDate='2020-01-01')
    assert apply_as(client, 'chaewon', closed['id']).status_code == 409
    ended = new_program(client, status='ENDED')
    assert apply_as(client, 'chaewon', ended['id']).status_code == 409


def test_idempotent_apply_returns_one_row(client):
    program = new_program(client)
    key = uuid4().hex
    send = lambda: client.post(f"/api/v1/programs/{program['id']}/applications",
                               headers={**headers('chaewon'), 'Idempotency-Key': key},
                               json={'path': 'a', 'motive': 'b', 'consents': {}})
    first, second = send(), send()
    assert first.status_code == 201 and second.status_code in (200, 201)
    assert first.json()['studentId'] == second.json()['studentId']
    detail = client.get(f"/api/v1/programs/{program['id']}", headers=headers('career_kim')).json()
    assert len(detail['applicants']) == 1
    # 같은 키에 다른 내용을 저장하려 하면 거절한다.
    assert client.post(f"/api/v1/programs/{program['id']}/applications",
                       headers={**headers('chaewon'), 'Idempotency-Key': key},
                       json={'path': 'x', 'motive': 'y', 'consents': {}}).status_code == 409


def test_capacity_limits_selection_not_application(client):
    program = new_program(client, capacity=1)
    assert apply_as(client, 'chaewon', program['id']).status_code == 201
    assert apply_as(client, 'changwon', program['id']).status_code == 201
    path = f"/api/v1/programs/{program['id']}/applications/selection"
    body = {'studentIds': ['chaewon', 'changwon'], 'selection': 'SELECTED', 'reason': 'test'}
    assert client.post(path, headers=headers('career_kim'), json=body).status_code == 409
    ok = client.post(path, headers=headers('career_kim'),
                     json={'studentIds': ['chaewon'], 'selection': 'SELECTED', 'reason': 'test'})
    assert ok.status_code == 200, ok.text
    assert ok.json()[0]['selectedAt'] is not None
    # 정원을 이미 선발한 인원 아래로 줄일 수 없다.
    current = client.get(f"/api/v1/programs/{program['id']}", headers=headers('career_kim')).json()
    shrink = {k: current[k] for k in ('title', 'desc', 'category', 'status', 'capacity', 'manager',
                                      'fiscalYear', 'location', 'sessions')}
    shrink.update(capacity=0, expectedVersion=current['version'])
    assert client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'),
                      json=shrink).status_code == 422


def test_outcome_not_selection_closes_the_roadmap_cell(client):
    """spec_v1 §7.2 — 선발·출석은 칸을 닫지 않고 수료(COMPLETED)만 닫는다."""
    program = new_program(client, careTypes=['T3'], roadmapEntry='REQUIRED')
    program_id = program['id']
    # 편입 칸은 개설 트랜잭션이 만든다(PROCESS.md §6-4). 손으로 넣지 않는다 —
    # 손으로 만든 행은 실제 경로가 만드는 행과 달라질 수 있다.
    item_id = 'auto-' + program_id
    with pool.connection() as conn:
        student_uid = conn.execute("SELECT intg_uid FROM dc.person WHERE alias='chaewon'").fetchone()['intg_uid']
        cell = conn.execute('''SELECT origin_code,axis,entry FROM dc.roadmap_item
          WHERE student_uid=%s AND id=%s''', (student_uid, item_id)).fetchone()
    assert cell and (cell['origin_code'], cell['axis'], cell['entry']) == ('AUTO_PROGRAM', 'IAP', 'REQUIRED')

    def status():
        with pool.connection() as conn:
            return conn.execute('SELECT status FROM dc.roadmap_item WHERE student_uid=%s AND id=%s',
                                (student_uid, item_id)).fetchone()['status']

    head = headers('career_kim')
    base = f'/api/v1/programs/{program_id}/applications'
    apply_as(client, 'chaewon', program_id)
    client.post(base + '/selection', headers=head,
                json={'studentIds': ['chaewon'], 'selection': 'SELECTED', 'reason': 'test'})
    client.put(base + '/chaewon/attendance', headers=head, json={'attendance': 'PRESENT', 'reason': 't'})
    assert status() == 'TODO', '선발·출석만으로 칸이 닫혔다'
    assert client.post(base + '/outcome', headers=head,
                       json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED', 'reason': 't'}).status_code == 200
    assert status() == 'DONE'
    client.post(base + '/outcome', headers=head,
                json={'studentIds': ['chaewon'], 'outcome': 'NOT_COMPLETED', 'reason': 't'})
    assert status() == 'TODO', '수료를 되돌렸는데 칸이 열리지 않았다'


def test_outcome_requires_selection_and_absence_requires_points(client):
    program = new_program(client)
    apply_as(client, 'chaewon', program['id'])
    base = f"/api/v1/programs/{program['id']}/applications"
    head = headers('career_kim')
    assert client.post(base + '/outcome', headers=head,
                       json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED'}).status_code == 409
    client.post(base + '/selection', headers=head,
                json={'studentIds': ['chaewon'], 'selection': 'SELECTED'})
    assert client.post(base + '/outcome', headers=head,
                       json={'studentIds': ['chaewon'], 'outcome': 'ABSENT'}).status_code == 422
    assert client.post(base + '/outcome', headers=head,
                       json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED',
                             'absencePoints': 2}).status_code == 422
    # 이수 결과가 남은 신청은 선발을 해제할 수 없다.
    client.post(base + '/outcome', headers=head, json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED'})
    assert client.post(base + '/selection', headers=head,
                       json={'studentIds': ['chaewon'], 'selection': 'PENDING'}).status_code == 409


def total_of(identity):
    with pool.connection() as conn:
        return conn.execute('''SELECT COALESCE(sum(points),0)::int AS n FROM dc.penalty_entry
          WHERE student_uid=(SELECT intg_uid FROM dc.person WHERE alias=%s)''', (identity,)).fetchone()['n']


def test_noshow_grants_and_reverting_waives_without_deleting_history(client):
    program = new_program(client)
    apply_as(client, 'chaewon', program['id'])
    base = f"/api/v1/programs/{program['id']}/applications/chaewon/attendance"
    head = headers('career_kim')
    before = total_of('chaewon')
    assert client.put(base, headers=head, json={'attendance': 'NO_SHOW'}).status_code == 200
    assert total_of('chaewon') == before + 10
    assert client.put(base, headers=head, json={'attendance': 'PRESENT'}).status_code == 200
    assert total_of('chaewon') == before, '노쇼 해제가 벌점을 되돌리지 않았다'
    with pool.connection() as conn:
        rows = conn.execute('''SELECT kind FROM dc.penalty_entry WHERE program_id=%s ORDER BY created_at''',
                            (program['id'],)).fetchall()
    assert [r['kind'] for r in rows] == ['NOSHOW', 'WAIVE'], '이력을 지웠다 — append-only 위반'


def test_absence_tier_change_does_not_stack(client):
    program = new_program(client)
    apply_as(client, 'chaewon', program['id'])
    base = f"/api/v1/programs/{program['id']}/applications"
    head = headers('career_kim')
    before = total_of('chaewon')
    client.post(base + '/selection', headers=head,
                json={'studentIds': ['chaewon'], 'selection': 'SELECTED'})
    client.post(base + '/outcome', headers=head,
                json={'studentIds': ['chaewon'], 'outcome': 'ABSENT', 'absencePoints': 3})
    assert total_of('chaewon') == before + 3
    client.post(base + '/outcome', headers=head,
                json={'studentIds': ['chaewon'], 'outcome': 'ABSENT', 'absencePoints': 1})
    assert total_of('chaewon') == before + 1, 'tier 를 바꿨는데 벌점이 누적됐다'
    client.post(base + '/outcome', headers=head, json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED'})
    assert total_of('chaewon') == before


def test_penalty_history_is_append_only_and_waive_is_bounded(client):
    head = headers('system-admin')
    detail = client.get('/api/v1/penalties/chaewon', headers=head)
    assert detail.status_code == 200, detail.text
    current = detail.json()['total']
    assert client.post('/api/v1/penalties/chaewon/entries', headers=head,
                       json={'kind': 'WAIVE', 'points': current + 5, 'reason': '초과 차감'}).status_code == 422
    added = client.post('/api/v1/penalties/chaewon/entries', headers=head,
                        json={'kind': 'MANUAL', 'points': 4, 'reason': '검증용 부여'})
    assert added.status_code == 201 and added.json()['total'] == current + 4
    with pytest.raises(psycopg.Error):
        with pool.connection() as conn:
            conn.execute('DELETE FROM dc.penalty_entry')
    with pytest.raises(psycopg.Error):
        with pool.connection() as conn:
            conn.execute('UPDATE dc.program_apply_event SET reason=%s', ('tampered',))


def test_every_state_change_is_recorded(client):
    program = new_program(client)
    apply_as(client, 'chaewon', program['id'])
    base = f"/api/v1/programs/{program['id']}/applications"
    head = headers('career_kim')
    client.post(base + '/selection', headers=head, json={'studentIds': ['chaewon'], 'selection': 'SELECTED'})
    client.put(base + '/chaewon/attendance', headers=head, json={'attendance': 'PRESENT'})
    client.post(base + '/outcome', headers=head, json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED'})
    events = client.get(base + '/chaewon/events', headers=head).json()
    assert [e['action'] for e in events['items']] == ['OUTCOME', 'ATTENDANCE', 'SELECTION', 'APPLY']


def test_students_cannot_manage_and_deletion_protects_results(client):
    program = new_program(client)
    apply_as(client, 'chaewon', program['id'])
    base = f"/api/v1/programs/{program['id']}/applications"
    assert client.post(base + '/selection', headers=headers('chaewon'),
                       json={'studentIds': ['chaewon'], 'selection': 'SELECTED'}).status_code == 403
    assert client.post('/api/v1/programs', headers=headers('chaewon'),
                       json={'title': 'x', 'category': 'CAREER', 'capacity': 1}).status_code == 403
    assert client.get('/api/v1/penalties', headers=headers('chaewon')).status_code == 403
    head = headers('career_kim')
    client.post(base + '/selection', headers=head, json={'studentIds': ['chaewon'], 'selection': 'SELECTED'})
    client.post(base + '/outcome', headers=head, json={'studentIds': ['chaewon'], 'outcome': 'COMPLETED'})
    assert client.delete(f"/api/v1/programs/{program['id']}", headers=head).status_code == 409


def test_unknown_category_and_entry_without_types_refused(client):
    assert client.post('/api/v1/programs', headers=headers('career_kim'),
                       json={'title': 'x', 'category': 'NOT_A_CODE', 'capacity': 1}).status_code == 422
    assert client.post('/api/v1/programs', headers=headers('career_kim'),
                       json={'title': 'x', 'category': 'CAREER', 'capacity': 1,
                             'roadmapEntry': 'REQUIRED'}).status_code == 422


def test_statistics_excludes_opted_out_programs(client):
    included = new_program(client, title='통계 포함')
    excluded = new_program(client, title='통계 제외', includeInStats=False)
    result = client.get('/api/v1/programs/statistics', headers=headers('career_kim'))
    assert result.status_code == 200, result.text
    ids = [p['id'] for p in result.json()['programs']]
    assert included['id'] in ids and excluded['id'] not in ids


def test_stale_program_write_is_rejected(client):
    program = new_program(client)
    body = {'title': '수정본', 'desc': '', 'category': 'CAREER', 'capacity': 5, 'manager': '검증',
            'fiscalYear': '2026', 'location': '검증실', 'sessions': 1,
            'expectedVersion': program['version']}
    assert client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'),
                      json=body).status_code == 200
    assert client.put(f"/api/v1/programs/{program['id']}", headers=headers('career_kim'),
                      json=body).status_code == 409


def test_student_outside_target_care_types_cannot_apply(client):
    """대상 진단유형을 정한 프로그램은 그 유형 학생만 신청한다 — 화면의 「신청불가」와 같은 판정."""
    from test_roadmap import ensure_type
    # 현재 유형은 상담 확정이 fixture 이벤트보다 우선이다(current_student_type, 116) — 앞선 시험이 상담으로 유형을
    # 정했을 수 있으므로 지금 유형을 읽어 그 유형/다른 유형 대상 프로그램을 만든다.
    def current():
        with pool.connection() as conn:
            row = conn.execute('''SELECT t.student_type FROM dc.current_student_type t JOIN dc.person p
              ON p.intg_uid=t.student_uid WHERE p.alias='chaewon' ''').fetchone()
        return row['student_type'] if row else None
    if current() is None:
        ensure_type('chaewon', 'T2')
    mine = current()
    other = 'T1' if mine != 'T1' else 'T2'
    program = new_program(client, title='유형 제한 검증', careTypes=[other])
    blocked = apply_as(client, 'chaewon', program['id'])
    assert blocked.status_code == 403 and '진단유형' in blocked.text
    allowed = new_program(client, title='유형 일치 검증', careTypes=[mine])
    assert apply_as(client, 'chaewon', allowed['id']).status_code == 201


def test_completion_certificate_numbers_once_and_only_for_completed(client):
    """참여인증서(205) — 수료자만, 처음 받을 때 연도별 번호를 1회 매기고 다시 받아도 같은 번호."""
    from test_program_survey import select_and_complete
    program = new_program(client, title='인증서 검증', completionHours=3, runStartDate='2026-12-02', runEndDate='2026-12-02')
    assert program['completionHours'] == 3
    assert apply_as(client, 'chaewon', program['id']).status_code == 201
    url = f"/api/v1/programs/{program['id']}/certificates/chaewon"
    assert client.post(url, headers=headers('chaewon')).status_code == 409, '수료 전에는 발급하지 않는다'
    select_and_complete(client, program['id'], 'chaewon', complete=True)
    first = client.post(url, headers=headers('chaewon'))
    assert first.status_code == 200, first.text
    cert = first.json()
    assert cert['completionHours'] == 3 and cert['runStart'] == '2026-12-02' and cert['studentName']
    again = client.post(url, headers=headers('career_kim')).json()
    assert again['number'] == cert['number'], '교직원이 다시 받아도 같은 증서다'
    assert client.post(url, headers=headers('jiwoo')).status_code == 404, '다른 학생은 받을 수 없다'


def test_third_party_consent_question_accepts_yes_no(client):
    question = {'id': 'third', 'type': 'THIRD_PARTY', 'question': '개인정보 제3자 제공 동의서', 'required': True, 'content': '경남청년센터'}
    program = new_program(client, title='제3자 동의 검증', applicationQuestions=[question])
    assert program['applicationQuestions'][0]['content'] == '경남청년센터'
    assert apply_as(client, 'chaewon', program['id'], answers={'third': 'maybe'}).status_code == 422
    assert apply_as(client, 'chaewon', program['id'], answers={'third': 'yes'}).status_code == 201

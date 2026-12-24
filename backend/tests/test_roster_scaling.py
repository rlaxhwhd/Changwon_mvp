from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import staff_identity
from app.counsel import SELECT, dto, resolve_assignee
from app.db import connection, pool
from app.main import app
from app.staff import public_professors
from test_api import headers
from test_psych_referrals import db  # noqa: F401
from academic_test_support import add_academic_user


def test_six_thousand_students_are_counted_but_only_one_page_is_returned(client):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        if not conn.execute("SELECT has_table_privilege(current_user,'dc.person','INSERT') AS ok").fetchone()['ok']:
            pytest.skip('Scale fixtures require the isolated test DB owner')
        conn.execute('''INSERT INTO dc.person(intg_uid,alias,name,kind,source,profile)
          SELECT 'scale:'||n,'scale-'||n,'Scale Student '||n,'STUDENT','fixture','{}'
          FROM generate_series(1,6000) n''')
        conn.execute('''INSERT INTO dc.student(intg_uid,student_no,major_label,grade,roster)
          SELECT 'scale:'||n,'scale-'||n,'Scale Department',2,'{}' FROM generate_series(1,6000) n''')
        conn.execute('''INSERT INTO dc.fixture_student_scope(staff_uid,student_uid,source)
          SELECT 'local:career_kim','scale:'||n,'test:scale' FROM generate_series(1,6000) n''')
        app.dependency_overrides[connection] = lambda: conn
        try:
            params = {'departments': 'Scale Department'}
            head = headers('career_kim')
            result = client.get('/api/v1/students', headers=head, params={**params, 'page': 300, 'pageSize': 20})
            assert result.status_code == 200, result.text
            assert len(result.json()['items']) == 20 and result.json()['totalCount'] == 6000
            assert len(result.content) < 30_000
            summary = client.get('/api/v1/students/summary', headers=head, params={**params, 'groupBy': 'type'}).json()
            assert summary['total'] == 6000
            assert sum(group['count'] for group in summary['groups']) == 6000
            assert summary['risk']['high'] == 0  # Unknown GPA never means low GPA.
            meta = client.get('/api/v1/students/metadata', headers=head, params=params).json()
            assert meta['summary']['total'] == 6000
            assert meta['options']['majors'] == ['Scale Department']
            other = client.get('/api/v1/students', headers=headers('asst_kim'), params=params).json()
            assert other['totalCount'] == 0
            last = client.get('/api/v1/students', headers=head, params={**params, 'page': 301, 'pageSize': 20}).json()
            assert last['items'] == [] and last['totalCount'] == 6000
        finally:
            app.dependency_overrides.pop(connection, None)


def test_advisor_server_filters_and_counsel_counts(client, db):
    # Explicit scope fixture; other modules may have released assignments.
    db.execute('''INSERT INTO dc.fixture_student_scope(staff_uid,student_uid,source)
      SELECT (SELECT intg_uid FROM dc.person WHERE alias='asst_kim'),intg_uid,'test:advisor-roster'
      FROM dc.person WHERE alias='chaewon'
      ON CONFLICT DO NOTHING''')
    # 0033: 배정 목록 모집단은 학사 학생이다 — fixture 학생에게 학사 재학 행을 준다(로컬 DB 의 local_usr_inf 와 같은 형태).
    student = db.execute("SELECT intg_uid,grade FROM dc.student_list WHERE alias='chaewon'").fetchone()
    add_academic_user(db, student['intg_uid'], local=True, usr_nm='Roster Test', hofc_sta_cd='0001',
                      stu_schgr=str(student['grade']) if student['grade'] else None)
    head = headers('asst_kim')
    all_rows = client.get('/api/v1/advisor-assignments/roster', headers=head, params={'pageSize': 1})
    assert all_rows.status_code == 200, all_rows.text
    student = all_rows.json()['items'][0]
    filtered = client.get('/api/v1/advisor-assignments/roster', headers=head,
                          params={'q': student['studentNo'], 'filters.grade': str(student['grade'])}).json()
    assert filtered['totalCount'] == 1 and filtered['items'][0]['id'] == student['id']
    absent = client.get('/api/v1/advisor-assignments/roster', headers=head,
                        params={'q': 'no-such-student-unique'}).json()
    assert absent['totalCount'] == 0
    stats = client.get('/api/v1/advisor-assignments/counsel-summary', headers=head)
    assert stats.status_code == 200, stats.text
    rows = client.get('/api/v1/advisor-assignments/counsel-status', headers=head, params={'pageSize': 1})
    assert rows.status_code == 200, rows.text
    assert rows.json()['totalCount'] == sum(p['adviseeCount'] for p in stats.json()['professors'])
    assert len(rows.json()['items']) <= 1
    assert client.get('/api/v1/advisor-assignments/counsel-summary', headers=headers('chaewon')).status_code == 403


def test_assistant_professor_stats_cover_department_professors(client):
    # 현행 CoAs020L — 배정과 무관하게 담당 학과 교수 전원이 행으로 나오고, 학과는 세션 범위 코드만 받는다.
    head = headers('asst_kim')
    result = client.get('/api/v1/advisor-assignments/professor-stats', headers=head)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body['departments'] and body['totalCount'] == len(body['professors']) > 0
    assert all(row['total'] == row['online'] + row['offline'] for row in body['items'])
    code = body['departments'][0]['code']
    one = client.get('/api/v1/advisor-assignments/professor-stats', headers=head, params={'deptCode': code}).json()
    assert all(row['dept'] == body['departments'][0]['name'] for row in one['items'])
    assert client.get('/api/v1/advisor-assignments/professor-stats', headers=head,
                      params={'deptCode': 'NO-SUCH-DEPT'}).status_code == 403
    assert client.get('/api/v1/advisor-assignments/professor-stats', headers=headers('cse-1')).status_code == 403
    # 상세내역(학생 참여자 리스트) — 완료 건수 = 집계표의 온라인+오프라인 합, 같은 학과 범위 검사.
    detail = client.get('/api/v1/advisor-assignments/professor-stats/details', headers=head, params={'pageSize': 5000})
    assert detail.status_code == 200, detail.text
    every = client.get('/api/v1/advisor-assignments/professor-stats', headers=head, params={'pageSize': 2000}).json()
    assert detail.json()['totalCount'] == sum(row['total'] for row in every['items'])
    assert client.get('/api/v1/advisor-assignments/professor-stats/details', headers=head,
                      params={'deptCode': 'NO-SUCH-DEPT'}).status_code == 403
    assert client.get('/api/v1/advisor-assignments/professor-stats/details', headers=headers('cse-1')).status_code == 403


def test_assistant_professor_stats_show_full_time_and_admin_registered_only(client):
    # 전임(1001~1003)만 자동으로 나오고, 강사 등은 관리자가 교수학과배정에 등록하면 나오고 해제하면 빠진다.
    head, admin = headers('asst_kim'), headers('system-admin')
    stats = '/api/v1/advisor-assignments/professor-stats'
    code = client.get(stats, headers=head).json()['departments'][0]['code']
    full, by_uid, retired, no_uid, lecturer = everyone = ['r' + uuid4().hex[:9] for _ in range(5)]
    no_uid2 = 'r' + uuid4().hex[:9]
    everyone.append(no_uid2)
    with pool.connection() as conn:
        college = conn.execute('SELECT college_code FROM dc.department WHERE dept_code=%s', (code,)).fetchone()['college_code']
        for emp in everyone:  # 학사에는 intg_uid 가 빈 강사도 있다
            conn.execute('''INSERT INTO academic.dc_v_usr_inf(intg_uid,emp_no,usr_nm,user_ty_cd,hofc_sta_cd,hakbu_cd,rankid)
              VALUES(%s,%s,'직급시험','0002',%s,%s,%s)''', (None if emp in (no_uid, no_uid2) else 'u' + emp, emp,
              '00007' if emp == retired else '0006', code, '1001' if emp in (full, retired) else '1020'))

    def shown():
        return [p['id'] for p in client.get(stats, headers=head, params={'deptCode': code}).json()['professors']]

    def listed():
        groups = client.get('/api/v1/staff', headers=headers('chaewon'), params={'role': 'professor', 'groupBy': 'college'}).json()
        ids = [p['id'] for group in groups for rows in group['divisions'].values() for p in rows]
        return [emp for emp in everyone for _ in range(ids.count(emp))]

    def accepted(emp):
        with pool.connection() as conn, conn.transaction(force_rollback=True):
            try:
                return resolve_assignee(conn, emp, '교수')['alias'] == emp
            except HTTPException as error:
                assert error.status_code == 422
                return False
    try:
        ids = shown()
        assert [emp for emp in everyone if emp in ids] == [full]
        # 학생이 보는 교수 목록과 신청 때 서버 검사도 같은 기준이다.
        assert listed() == [full]
        assert accepted(full) and not any(accepted(emp) for emp in everyone if emp != full)
        base = '/api/v1/system/department-assignments'
        with pool.connection() as conn:  # 로그인한 교수는 배정에 사번 대신 intg_uid 가 남을 수 있다
            conn.execute('''INSERT INTO dc.department_staff_assignment(college_code,dept_code,staff_uid,role_code)
              VALUES(%s,%s,%s,'professor')''', (college, code, 'u' + by_uid))
        for emp in (full, no_uid, no_uid2, lecturer):  # 이미 나오는 전임을 등록해도 한 행이다
            person = client.get(base + '/candidates', headers=admin, params={'role': 'professor', 'q': emp}).json()['items'][0]
            made = client.post(base, headers=admin, json={'role': 'professor', 'collegeCode': college, 'deptCode': code,
                                                         'staffUid': person['staff_uid']})
            assert made.status_code == 201, made.text
        ids = shown()
        assert all(ids.count(emp) == 1 for emp in (full, by_uid, no_uid, no_uid2, lecturer)) and retired not in ids
        # 통합ID 가 없는 교원은 상담 행을 만들 수 없어 학생 목록·신청에서는 빠진다.
        assert listed() == [full, by_uid, lecturer]
        assert accepted(by_uid) and accepted(lecturer) and not accepted(no_uid)
        assert client.post(f"{base}/{made.json()['id']}/release", headers=admin, json={'expectedVersion': 1}).status_code == 200
        assert lecturer not in shown()
        # 목록에서 빠진 교수와의 지난 상담도 학생에게 교수 이름을 준다.
        with pool.connection() as conn, conn.transaction(force_rollback=True):
            uid = staff_identity.ensure(conn, lecturer)['intg_uid']
            row = conn.execute("SELECT id FROM dc.counsel_request WHERE legacy_type='교수' LIMIT 1").fetchone()
            conn.execute('UPDATE dc.counsel_request SET counselor_uid=%s WHERE id=%s', (uid, row['id']))
            result = dto(conn.execute(SELECT + ' WHERE r.id=%s', (row['id'],)).fetchone())
            assert (result['professorId'], result['professorName']) == (lecturer, '직급시험')
    finally:
        with pool.connection() as conn:
            conn.execute('UPDATE dc.department_staff_assignment SET is_active=false WHERE staff_uid=ANY(%s)', (everyone + ['u' + by_uid],))
            conn.execute('DELETE FROM academic.dc_v_usr_inf WHERE emp_no=ANY(%s)', (everyone,))


def test_professor_directory_uses_codes_and_marks_unresolved_members(client):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute('''UPDATE dc.staff SET profile=profile||'{"collegeName":"Incorrect", "dept":"Incorrect"}'
          WHERE intg_uid=(SELECT intg_uid FROM dc.person WHERE alias='cse-1')''')
        groups = public_professors(conn)
        found = [(group['name'], dept, prof) for group in groups for dept, rows in group['divisions'].items()
                 for prof in rows if prof['id'] == 'cse-1']
        assert found and all(g[0] != 'Incorrect' and g[1] != 'Incorrect' for g in found)
        conn.execute('''UPDATE dc.org_assignment SET is_active=false WHERE staff_uid=
          (SELECT intg_uid FROM dc.person WHERE alias='cse-1')''')
        groups = public_professors(conn)
        found = [(group['name'], dept, prof) for group in groups for dept, rows in group['divisions'].items()
                 for prof in rows if prof['id'] == 'cse-1']
        assert found == [('소속 미등록', '소속 미등록', {**found[0][2], 'accept': False})]

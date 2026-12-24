import pytest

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

"""0033 — 전담교수 배정·교수 상담을 학사 학생 기준으로(첫 로그인 전 학생 포함).

픽스처는 롤백 전용 트랜잭션(db) 안의 합성 학사 행이다. 동시성 시험만 두 커넥션이 같은 행을 봐야 해서
커밋하고 끝에 지운다. 학생 값은 모두 합성값이다.
"""
import threading
import time
from datetime import date
from uuid import uuid4

import psycopg
import pytest
from fastapi import HTTPException
from psycopg.rows import dict_row

from app.advisor_assignments import AssignBody, assign
from app.settings import settings
from test_api import headers
from test_psych_referrals import db  # noqa: F401
from academic_test_support import add_academic_dept, add_academic_user

BASE = '/api/v1/advisor-assignments'
# 지금 students.roster() 키 + advisor — 추가·삭제 0(0033 §6).
ROSTER_KEYS = {'id', 'studentNo', 'name', 'star', 'major', 'grade', 'studentType', 'tier', 'status', 'gpa', 'progress',
               'phone', 'language', 'competencyScore', 'typeScores', 'targetRole', 'targetCompanySummary',
               'roadmapSummary', 'programCount', 'counselCount', 'hasRoadmap', 'hasDetail', 'collegeName', 'advisor'}


def staff(db, uid, role):
    db.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source,profile) VALUES(%s,%s,'Advisor Staff','STAFF','local',%s)",
               (uid, uid, '{"role":"%s"}' % role))
    db.execute("INSERT INTO dc.staff(intg_uid,role_code,profile) VALUES(%s,%s,'{}')", (uid, role))


def build(db, x):
    """D1 = 조교(학과담당)·교수(조직 배정) 범위, D2 = 범위 밖. 학사 학생은 서비스 행이 없다(e6 만 있다)."""
    k = dict(x=x, college='Z' + x[0], d1='E' + x + '1', d2='F' + x + '2', prof='ap-' + x, prof2='ap2-' + x,
             asst='aa-' + x, e1='ae1-' + x, e2='ae2-' + x, e3='ae3-' + x, e4='ae4-' + x, e5='ae5-' + x, e6='ae6-' + x)
    c = k['college']
    k['d1_name'] = 'Advisor Dept One ' + x
    for dept, name in ((k['d1'], k['d1_name']), (k['d2'], 'Advisor Dept Two ' + x)):
        db.execute("INSERT INTO dc.department VALUES(%s,%s,%s,%s,'test')", (c, dept, 'Advisor College ' + x, name))
        add_academic_dept(db, c, 'Advisor College ' + x, dept, name)
    base = dict(usr_nm='Advisor Test', univ_cd='00', daehak_cd=c)
    add_academic_user(db, k['e1'], hakbu_cd=k['d1'], hofc_sta_cd='0001', stu_schgr='2', hp='010-0000-0000',
                      email='synthetic@example.test', sex='0', **base)
    add_academic_user(db, k['e2'], hakbu_cd=k['d1'], hofc_sta_cd='0002', stu_schgr='3', **base)   # 휴학
    add_academic_user(db, k['e3'], hakbu_cd=k['d1'], hofc_sta_cd='0005', stu_schgr='4', **base)   # 졸업
    add_academic_user(db, k['e4'], hakbu_cd=k['d2'], hofc_sta_cd='0001', stu_schgr='2', **base)   # 범위 밖
    add_academic_user(db, k['e5'], hakbu_cd=k['d1'], hofc_sta_cd='0001', stu_schgr='1', **base)
    add_academic_user(db, k['e6'], hakbu_cd=k['d1'], hofc_sta_cd='0005', stu_schgr='4', **base)   # 졸업·배정 있음
    for uid, role in ((k['prof'], 'professor'), (k['prof2'], 'professor'), (k['asst'], 'assistant')):
        staff(db, uid, role)
    db.execute("INSERT INTO dc.org_assignment(staff_uid,college_code,dept_code,role_code,valid_from) VALUES(%s,%s,%s,'professor',CURRENT_DATE - 1)",
               (k['prof'], c, k['d1']))
    db.execute("INSERT INTO dc.department_staff_assignment(college_code,dept_code,major_code,staff_uid,role_code) VALUES(%s,%s,'',%s,'assistant')",
               (c, k['d1'], k['asst']))
    return k


@pytest.fixture
def w(db):
    k = build(db, uuid4().hex[:6])
    # 배정 뒤 졸업한 학생 — 서비스 행과 활성 배정이 있다.
    db.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'Advisor Test','STUDENT','academic')", (k['e6'], k['e6']))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade,college_code,dept_code) VALUES(%s,%s,%s,4,%s,%s)",
               (k['e6'], k['e6'], k['d1_name'], k['college'], k['d1']))
    db.execute('''INSERT INTO dc.advisor_assignment(id,student_uid,professor_uid,assigned_by_uid,assigned_on,snapshot)
      VALUES(%s,%s,%s,%s,DATE '2025-03-02',%s)''', (str(uuid4()), k['e6'], k['prof'], k['asst'],
      '{"studentNo":"x","name":"Advisor Test","major":"x","grade":4,"professorName":"Advisor Staff"}'))
    return k


def rows(db, uid):
    return {t: db.execute(f'SELECT count(*) n FROM dc.{t} WHERE intg_uid=%s', (uid,)).fetchone()['n'] for t in ('person', 'student')}


def post_assign(client, w, student, key=None, professor=None):
    return client.post(BASE, headers={**headers(w['asst']), 'Idempotency-Key': key or str(uuid4())},
                       json=dict(studentId=w[student], professorId=professor or w['prof'], assignedAt='2026-03-02'))


def test_assign_creates_service_row_once_and_is_idempotent(client, db, w):
    assert rows(db, w['e1']) == {'person': 0, 'student': 0}
    key = str(uuid4())
    first = post_assign(client, w, 'e1', key)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body['studentId'] == w['e1'] and body['snapshot']['status'] == '재학' and body['snapshot']['grade'] == 2
    assert rows(db, w['e1']) == {'person': 1, 'student': 1}
    person = db.execute('SELECT alias,kind,source FROM dc.person WHERE intg_uid=%s', (w['e1'],)).fetchone()
    assert person == {'alias': w['e1'], 'kind': 'STUDENT', 'source': 'academic'}
    again = post_assign(client, w, 'e1', key)
    assert again.status_code == 201 and again.json()['id'] == body['id']
    # 409 는 고유 위반으로 트랜잭션이 중단된다 — 공유 커넥션이라 savepoint 로 되돌린 뒤 센다.
    db.execute('SAVEPOINT duplicate')
    duplicate = post_assign(client, w, 'e1')
    db.execute('ROLLBACK TO SAVEPOINT duplicate')
    assert duplicate.status_code == 409 and duplicate.json()['detail']['code'] == 'ALREADY_ASSIGNED'
    assert rows(db, w['e1']) == {'person': 1, 'student': 1}
    assert db.execute('SELECT count(*) n FROM dc.advisor_assignment WHERE student_uid=%s', (w['e1'],)).fetchone()['n'] == 1


def test_assign_status_scope_and_validation_guards(client, db, w):
    leave = post_assign(client, w, 'e2')
    assert leave.status_code == 201, leave.text
    assert leave.json()['snapshot']['status'] == '휴학'
    for student in ('e3', 'e4'):   # 졸업(행 없음)·범위 밖 → 403, 행 0
        response = post_assign(client, w, student)
        assert response.status_code == 403 and response.json()['detail']['code'] == 'OUT_OF_SCOPE'
        assert rows(db, w[student]) == {'person': 0, 'student': 0}
    invalid = post_assign(client, w, 'e5', professor='no-such-professor-' + w['x'])
    assert invalid.status_code == 422 and invalid.json()['detail']['code'] == 'INVALID_PROFESSOR'
    assert rows(db, w['e5']) == {'person': 0, 'student': 0}


def record(client, w, student, key=None, **changes):
    body = dict(studentId=w[student], categoryCode='MAJOR_STUDY', method='대면', date='2026-10-20',
                title='Advisor report', summary='Synthetic summary', start='14:00', end='14:30', place='Office', fileIds=[])
    body.update(changes)
    return client.post('/api/v1/counsel-records/professor',
                       headers={**headers(w['prof']), 'Idempotency-Key': key or str(uuid4())}, json=body)


def test_professor_record_for_student_before_first_login_and_later_login(client, db, w):
    key = str(uuid4())
    created = record(client, w, 'e1', key)
    assert created.status_code == 201, created.text
    request_id = created.json()['requestId']
    assert rows(db, w['e1']) == {'person': 1, 'student': 1}
    assert db.execute("SELECT status_code FROM dc.counsel_request WHERE id=%s", (request_id,)).fetchone()['status_code'] == 'DONE'
    assert db.execute('SELECT count(*) n FROM dc.counsel_record WHERE request_id=%s', (request_id,)).fetchone()['n'] == 1
    assert db.execute('SELECT count(*) n FROM dc.counsel_event WHERE request_id=%s', (request_id,)).fetchone()['n'] == 2
    again = record(client, w, 'e1', key)
    assert again.status_code == 201 and again.json() == created.json()
    assert rows(db, w['e1']) == {'person': 1, 'student': 1}
    assert record(client, w, 'e4').status_code == 404          # 범위 밖
    assert record(client, w, 'e3').status_code == 404          # 졸업·행 없음
    assert record(client, w, 'e5', categoryCode='NO_SUCH').status_code == 422
    for student in ('e3', 'e4', 'e5'):
        assert rows(db, w[student]) == {'person': 0, 'student': 0}
    # 나중 로그인: 같은 id·같은 행, 본인 기록(완료)이 보인다.
    student_head = {**headers('ignored-selector'), 'X-DC-Portal': 'student'}
    login = client.post('/api/v1/auth/student/login', headers=student_head, json={'studentNo': w['e1'], 'password': '!'})
    assert login.status_code == 200, login.text
    assert login.json()['id'] == w['e1']
    assert rows(db, w['e1']) == {'person': 1, 'student': 1}
    own = client.get('/api/v1/counsel-records', headers=student_head)
    assert own.status_code == 200, own.text
    mine = [r for r in own.json()['items'] if r['requestId'] == request_id]
    assert len(mine) == 1 and mine[0]['status'] == '완료'


def roster(client, who, **params):
    response = client.get(BASE + '/roster', headers=headers(who), params={'pageSize': 100, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_roster_population_keys_and_filters(client, db, w):
    data = roster(client, w['asst'])
    ids = {r['id'] for r in data['items']}
    assert ids == {w['e1'], w['e2'], w['e5'], w['e6']} and data['totalCount'] == 4   # 졸업(배정 없음)·범위 밖 제외
    by_id = {r['id']: r for r in data['items']}
    assert all(set(r) == ROSTER_KEYS for r in data['items'])
    fresh = by_id[w['e1']]
    assert fresh['hasDetail'] is False and fresh['studentType'] is None and fresh['progress'] == 0
    assert fresh['star'] is False and fresh['programCount'] == 0 and fresh['advisor'] is None
    assert fresh['status'] == '재학' and fresh['grade'] == 2 and fresh['major'] == w['d1_name']
    assert by_id[w['e2']]['status'] == '휴학' and by_id[w['e6']]['status'] == '졸업'
    assert by_id[w['e6']]['advisor']['professorId'] == w['prof'] and by_id[w['e6']]['advisor']['assignedAt'] == '2025-03-02'
    assert {r['id'] for r in roster(client, w['asst'], **{'filters.status': '재학'})['items']} == {w['e1'], w['e5']}
    assert {r['id'] for r in roster(client, w['asst'], tab='assigned')['items']} == {w['e6']}
    assert roster(client, w['asst'], tab='unassigned')['totalCount'] == 3
    assert roster(client, w['asst'], departments=[w['d1_name']])['totalCount'] == 4
    assert roster(client, w['asst'], departments=['Nowhere ' + w['x']])['totalCount'] == 0
    assert {r['id'] for r in roster(client, w['asst'], q=w['e5'])['items']} == {w['e5']}
    assert {r['id'] for r in roster(client, w['asst'], **{'filters.year': '2025'})['items']} == {w['e6']}
    assert roster(client, w['asst'], **{'filters.grade': '3'})['totalCount'] == 1
    paged = roster(client, w['asst'], pageSize=1, page=2)
    assert paged['totalCount'] == 4 and len(paged['items']) == 1
    # 교수는 본인 배정만(professorId 를 바꿔도 본인).
    assert {r['id'] for r in roster(client, w['prof'], professorId=w['prof2'])['items']} == {w['e6']}
    assert client.get(BASE + '/roster', headers=headers('career_kim')).status_code == 403


def test_summary_counts_options_and_role(client, db, w):
    response = client.get(BASE + '/summary', headers=headers(w['asst']))
    assert response.status_code == 200, response.text
    summary = response.json()
    assert set(summary) == {'all', 'assigned', 'unassigned', 'years', 'professors', 'options'}
    assert (summary['all'], summary['assigned'], summary['unassigned']) == (4, 1, 3)
    assert summary['years'] == ['2025']
    assert summary['professors'] == [{'id': w['prof'], 'name': 'Advisor Staff', 'count': 1}]
    options = summary['options']
    assert set(options) == {'majors', 'grades', 'statuses'}
    assert options['majors'] == [w['d1_name']] and options['grades'] == [1, 2, 3, 4]
    assert options['statuses'] == sorted(options['statuses']) and set(options['statuses']) == {'재학', '휴학', '졸업'}
    assert client.get(BASE + '/summary', headers=headers('career_kim')).status_code == 403


def test_professor_home_grades_count_academic_enrolled_students(client, db, w):
    def grades():
        response = client.get('/api/v1/professor-counsel/home', headers=headers(w['prof']))
        assert response.status_code == 200, response.text
        return response.json()['grades']
    # 재학만(e1·e5) — 서비스 행 없는 학생 포함, 휴학 e2·졸업 e3/e6·범위 밖 e4 제외.
    assert grades() == [{'grade': 1, 'assigned': 0, 'unassigned': 1}, {'grade': 2, 'assigned': 0, 'unassigned': 1}]
    assert post_assign(client, w, 'e1').status_code == 201
    assert grades() == [{'grade': 1, 'assigned': 0, 'unassigned': 1}, {'grade': 2, 'assigned': 1, 'unassigned': 0}]


def test_student_basic_reads_academic_contact_without_creating_rows(client, db, w):
    before = db.execute('SELECT count(*) n FROM dc.student').fetchone()['n']
    response = client.get('/api/v1/professor-counsel/students/' + w['e1'], headers=headers(w['prof']))
    assert response.status_code == 200, response.text
    assert response.json() == {'phone': '010-0000-0000', 'email': 'synthetic@example.test', 'sex': '남자'}
    blank = client.get('/api/v1/professor-counsel/students/' + w['e5'], headers=headers(w['prof']))
    assert blank.status_code == 200 and blank.json() == {'phone': '', 'email': '', 'sex': ''}
    for hidden in (w['e4'], 'missing-' + w['x']):
        assert client.get('/api/v1/professor-counsel/students/' + hidden, headers=headers(w['prof'])).status_code == 404
    assert db.execute('SELECT count(*) n FROM dc.student').fetchone()['n'] == before


def test_counsel_status_shows_academic_enrollment(client, db, w):
    assert post_assign(client, w, 'e2').status_code == 201
    response = client.get(BASE + '/counsel-status', headers=headers(w['asst']), params={'pageSize': 100})
    assert response.status_code == 200, response.text
    statuses = {r['studentId']: r['status'] for r in response.json()['items']}
    assert statuses == {w['e2']: '휴학', w['e6']: '졸업'}
    leave = client.get(BASE + '/counsel-status', headers=headers(w['asst']), params={'filters.status': '휴학'}).json()
    assert [r['studentId'] for r in leave['items']] == [w['e2']]


def owner():
    assert settings.db_name.endswith('_test')
    return psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row)


def test_concurrent_first_assignments_create_one_student(client):
    """서비스 행 없는 같은 학생에게 서로 다른 키로 동시 배정 → 하나 201·하나 409, dc.student 1행."""
    x = uuid4().hex[:6]
    with owner() as setup:
        k = build(setup, x)
    first, second = owner(), owner()
    outcome = {}
    try:
        user = first.execute('SELECT * FROM dc.person WHERE intg_uid=%s', (k['asst'],)).fetchone()
        body = AssignBody(studentId=k['e1'], professorId=k['prof'], assignedAt=date(2026, 3, 2))
        created = assign(body, idempotency_key='c1-' + x, user=user, conn=first)   # 잠금을 쥔 채 커밋 전
        pid = second.info.backend_pid

        def run():
            try:
                outcome['created'] = assign(body, idempotency_key='c2-' + x, user=user, conn=second)
            except HTTPException as error:
                outcome['status'], outcome['code'] = error.status_code, error.detail['code']
            finally:
                second.rollback()
        thread = threading.Thread(target=run)
        thread.start()
        with owner() as watch:
            for _ in range(100):
                if watch.execute("SELECT 1 FROM pg_locks WHERE pid=%s AND locktype='advisory' AND NOT granted", (pid,)).fetchone():
                    break
                time.sleep(0.05)
            else:
                pytest.fail('second assignment did not wait on the student-login lock')
        first.commit()
        thread.join(10)
        assert not thread.is_alive()
        assert created['studentId'] == k['e1']
        assert outcome == {'status': 409, 'code': 'ALREADY_ASSIGNED'}
        with owner() as check:
            assert rows(check, k['e1']) == {'person': 1, 'student': 1}
            assert check.execute('SELECT count(*) n FROM dc.advisor_assignment WHERE student_uid=%s AND released_at IS NULL',
                                 (k['e1'],)).fetchone()['n'] == 1
    finally:
        first.close()
        second.close()
        with owner() as clean:   # 배정은 삭제 금지 트리거가 있다 — 이 합성 행만 지운다.
            clean.execute('SET LOCAL session_replication_role=replica')
            students = [k[s] for s in ('e1', 'e2', 'e3', 'e4', 'e5', 'e6')]
            staff_uids = [k['prof'], k['prof2'], k['asst']]
            clean.execute('DELETE FROM dc.advisor_assignment WHERE student_uid=ANY(%s)', (students,))
            clean.execute('DELETE FROM dc.student WHERE intg_uid=ANY(%s)', (students,))
            clean.execute('DELETE FROM dc.org_assignment WHERE staff_uid=ANY(%s)', (staff_uids,))
            clean.execute('DELETE FROM dc.department_staff_assignment WHERE staff_uid=ANY(%s)', (staff_uids,))
            clean.execute('DELETE FROM dc.staff WHERE intg_uid=ANY(%s)', (staff_uids,))
            clean.execute('DELETE FROM dc.person WHERE intg_uid=ANY(%s)', (students + staff_uids,))
            clean.execute('DELETE FROM academic.dc_v_usr_inf WHERE intg_uid=ANY(%s)', (students,))
            clean.execute('DELETE FROM dc.department WHERE college_code=%s AND dept_code IN (%s,%s)', (k['college'], k['d1'], k['d2']))
            clean.execute('DELETE FROM academic.dc_v_dept_inf WHERE dept_code IN (%s,%s)', (k['d1'], k['d2']))
            clean.execute('DELETE FROM academic.dc_v_col_inf WHERE col_code=%s AND NOT EXISTS (SELECT 1 FROM academic.dc_v_dept_inf WHERE col_code=%s)',
                          (k['college'], k['college']))

from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from app.db import pool
from app.settings import settings
from academic_test_support import add_academic_user, update_academic_user
from test_api import headers
from test_counsel_dashboard import db  # noqa: F401

# 0032: 진단현황 대상 = 학사 재학생(로그인 여부 무관). 회귀 DB 에는 학사 사본이 없으므로 시험마다
# 롤백 트랜잭션(db) 안에서 재학 학사 행을 넣는다.
ROW_KEYS = {'key','attemptId','studentId','hasAccount','studentNo','studentName','studentMajor','studentGrade',
            'enrollStatus','testId','testName','status','attemptNo','date','resultSummary','isRetake','comment','nudgedAt'}


def enroll(db, alias):
    """Give a fixture student a matching academic identity enrolled now (0001)."""
    row = db.execute("SELECT s.intg_uid,p.name FROM dc.student s JOIN dc.person p USING(intg_uid) WHERE p.alias=%s",
                     (alias,)).fetchone()
    add_academic_user(db, row['intg_uid'], usr_nm=row['name'], hofc_sta_cd='0001', stu_schgr='3')
    update_academic_user(db, row['intg_uid'], hofc_sta_cd='0001')
    return row['intg_uid']


@contextmanager
def enrolled_committed(alias):
    """Committed academic identity for one fixture student, removed afterwards. Comments are written by the API in
    separate transactions here: inside one rollback transaction now() ties and the latest comment is undefined."""
    root = Path(__file__).resolve().parents[2]
    kwargs = {**settings.connection_kwargs(), 'user': 'postgres',
              'password': (root / 'deploy/secrets/postgres_password_local').read_text().strip()}
    with psycopg.connect(**kwargs, row_factory=dict_row, autocommit=True) as conn:
        uid = conn.execute("SELECT intg_uid FROM dc.person WHERE alias=%s", (alias,)).fetchone()['intg_uid']
        existed = conn.execute('SELECT hofc_sta_cd FROM academic.dc_v_usr_inf WHERE intg_uid=%s', (uid,)).fetchone()
        add_academic_user(conn, uid, usr_nm='Comment test', hofc_sta_cd='0001', stu_schgr='3')
        update_academic_user(conn, uid, hofc_sta_cd='0001')
        try:
            yield uid
        finally:
            if existed:
                update_academic_user(conn, uid, hofc_sta_cd=existed['hofc_sta_cd'])
            else:
                conn.execute('DELETE FROM academic.dc_v_usr_inf WHERE intg_uid=%s', (uid,))


def enroll_without_account(db, count=1, status='0001'):
    uids = ['diag-na-' + uuid4().hex[:20] for _ in range(count)]
    for uid in uids:
        add_academic_user(db, uid, usr_nm='Not yet logged in', hofc_sta_cd=status, stu_schgr='2')
    return uids


def test_result_access_and_precomputed_not_exposed(client):
    assert client.get('/api/v1/diagnosis/students/chaewon',headers=headers('jiwoo')).status_code==404
    response=client.get('/api/v1/diagnosis/students/jiwoo',headers=headers('jiwoo'))
    assert response.status_code==200,response.text
    assert response.json()['results']==[]
    metadata=client.get('/api/v1/metadata',headers=headers('jiwoo')).json()
    assert len([r for r in metadata['factors'] if r['test_code']=='C2'])==3
    assert len([r for r in metadata['factors'] if r['test_code']=='C3'])==5
    # C5 요인(PHQ9·GAD7)은 160 이 정의했고 검사 폐지(2026-12-15) 뒤에도 남은 응시 이력을 읽으려고 유지한다. C6 은 정의가 없다.
    assert {r['factor_code'] for r in metadata['factors'] if r['test_code']=='C5'}=={'PHQ9','GAD7'}
    assert not [r for r in metadata['factors'] if r['test_code']=='C6']


def test_diagnosis_simulation_is_retired_without_writes(client):
    head={**headers('jiwoo'),'Idempotency-Key':str(uuid4())}
    before=client.get('/api/v1/diagnosis/students/jiwoo',headers=head).json()
    response=client.post('/api/v1/development/diagnosis/ccore/complete',headers=head)
    assert response.status_code==410
    assert client.get('/api/v1/diagnosis/students/jiwoo',headers=head).json()==before


def test_paginated_status_comments_and_nudges(client, db):
    enroll(db, 'chaewon')
    enroll_without_account(db, 6)
    head=headers('career_kim')
    response=client.get('/api/v1/diagnosis/status?pageSize=5',headers=head)
    assert response.status_code==200,response.text
    assert len(response.json()['items'])==5
    assert response.json()['totalCount']>5
    summary=client.get('/api/v1/diagnosis/summary',headers=head)
    assert summary.status_code==200,summary.text
    assert sum(row['target'] for row in summary.json())==response.json()['totalCount']


def test_comments_accumulate_in_order(client):
    head=headers('career_kim')
    rows=client.get('/api/v1/diagnosis/students/chaewon',headers=head).json()['attempts']
    attempt=next(row for row in rows if row['status']=='완료')
    path='/api/v1/diagnosis/attempts/'+attempt['id']+'/comments'
    assert client.post(path,headers=headers('chaewon'),json={'body':'unauthorized'}).status_code==403
    for message in ('first','second'):
        result=client.post(path,headers=head,json={'body':message})
        assert result.status_code==201,result.text
    result=client.get('/api/v1/diagnosis/students/chaewon',headers=head).json()
    assert [row['body'] for row in result['comments']]==['first','second']


def test_status_list_query_count_does_not_grow_with_page_size(client, db):
    # 목록은 행마다 최신 코멘트와 최근 권유를 물었다. 그래서 pageSize 100 이면 이 함수
    # 하나가 202 회를 실행했다 — 대상이 8천 명이 되면 그대로 비용이 된다. 페이지를
    # 20 배로 키워도 조회 횟수가 그만큼 늘지 않는다는 것을 여기에 고정한다.
    # 근거: .ai/db/SCHEMA_REVIEW_2026-09-10.md §4 F4
    import psycopg
    enroll(db, 'chaewon')
    enroll_without_account(db, 120)
    head=headers('career_kim')
    original=psycopg.Connection.execute
    counts=[]
    def counted(self,*args,**kwargs):
        counts[-1]+=1
        return original(self,*args,**kwargs)
    psycopg.Connection.execute=counted
    try:
        for size in (5,100):
            counts.append(0)
            assert client.get(f'/api/v1/diagnosis/status?pageSize={size}',headers=head).status_code==200
    finally:
        psycopg.Connection.execute=original
    small,large=counts
    # 20 배 페이지에 조회가 2 회를 넘게 늘면 다시 행마다 묻고 있다는 뜻이다.
    assert large-small<=2,f'pageSize 5 에서 {small} 회, 100 에서 {large} 회 — 행마다 조회하고 있다'


def test_status_list_shows_the_latest_comment_on_the_right_attempt(client):
    # 일괄 조회로 바꾸면서 코멘트를 행에 되붙이는 코드가 새로 생겼다. 잘못 붙으면
    # **남의 코멘트가 남의 행에** 뜨는데, 코멘트가 0 행이면 그 경로가 실행되지 않아
    # 테스트가 초록으로 지나간다. 그래서 코멘트를 직접 만들고 확인한다.
    with enrolled_committed('changwon'):
        head=headers('career_kim')
        attempts=client.get('/api/v1/diagnosis/students/changwon',headers=head).json()['attempts']
        attempt=next(row for row in attempts if row['status']=='완료')
        for message in ('예전 코멘트','최신 코멘트'):
            assert client.post('/api/v1/diagnosis/attempts/'+attempt['id']+'/comments',
                               headers=head,json={'body':message}).status_code==201
        items=client.get('/api/v1/diagnosis/status?pageSize=100',headers=head).json()['items']
    row=next(item for item in items if item['attemptId']==attempt['id'])
    assert row['comment'] is not None and row['comment']['body']=='최신 코멘트'
    assert row['comment']['studentId']==row['studentId']
    assert row['comment']['attemptId']==attempt['id']
    # 코멘트가 없는 행에는 남의 것이 새어 들어오지 않는다
    assert all(item['comment'] is None for item in items if item['attemptId']!=attempt['id']
               and item['attemptId'] not in {c['attemptId'] for c in
                   (i['comment'] for i in items) if c})


def test_enrolled_students_without_an_account_are_listed_but_cannot_be_nudged(client, db):
    # 0032: 첫 로그인 전 재학생도 진단현황 대상이다. dc.person 이 없으니 학번 uid 로 가리키고 권유는 쓰지 않는다.
    head = headers('career_kim')
    before = client.get('/api/v1/diagnosis/summary', headers=head).json()
    [uid] = enroll_without_account(db)
    response = client.get('/api/v1/diagnosis/status?q=' + uid, headers=head)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['totalCount'] == 1 and set(body) == {'items', 'totalCount', 'page', 'pageSize'}
    [row] = body['items']
    assert set(row) == ROW_KEYS
    assert row['hasAccount'] is False and row['studentId'] == uid and row['key'] == uid + '::ccore'
    assert row['status'] == '미응시' and row['enrollStatus'] == '재학' and row['studentGrade'] == 2
    after = client.get('/api/v1/diagnosis/summary', headers=head).json()
    assert set(after[0]) == {'testId', 'testName', 'target', 'done', 'inProgress', 'notStarted', 'rate'}
    ccore = lambda rows: next((r['target'] for r in rows if r['testId'] == 'ccore'), 0)
    assert ccore(after) == ccore(before) + 1
    # 요약 분모 = 재학생 × 대상 검사(뷰 행 수)
    enrolled_rows = db.execute("SELECT count(*) AS n FROM dc.diagnosis_status WHERE hofc_sta_cd='0001'").fetchone()['n']
    assert sum(r['target'] for r in after) == enrolled_rows
    nudges = db.execute('SELECT count(*) AS n FROM dc.diagnosis_nudge').fetchone()['n']
    assert client.post('/api/v1/diagnosis/students/' + uid + '/nudges/ccore', headers=head).status_code == 404
    assert db.execute('SELECT count(*) AS n FROM dc.diagnosis_nudge').fetchone()['n'] == nudges
    # 학과 범위 밖 교수에게는 보이지 않는다(교수·조교 범위는 그대로).
    assert client.get('/api/v1/diagnosis/status?q=' + uid, headers=headers('cse-1')).json()['totalCount'] == 0


def test_only_enrolled_students_are_listed_and_logged_in_students_keep_nudges(client, db):
    head = headers('career_kim')
    [on_leave] = enroll_without_account(db, status='0002')
    assert client.get('/api/v1/diagnosis/status?q=' + on_leave, headers=head).json()['totalCount'] == 0
    # 로그인한 재학생(응시 없음) — 목록에 계정 있음으로 나오고 권유가 그대로 된다.
    uid = 'diag-in-' + uuid4().hex[:20]
    add_academic_user(db, uid, usr_nm='Logged in', hofc_sta_cd='0001', stu_schgr='1')
    db.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'Logged in','STUDENT','local')", (uid, uid))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade) VALUES(%s,%s,'Regression',1)", (uid, uid))
    [row] = client.get('/api/v1/diagnosis/status?q=' + uid, headers=head).json()['items']
    assert (row['hasAccount'], row['studentId'], row['status']) == (True, uid, '미응시')
    assert client.post('/api/v1/diagnosis/students/' + uid + '/nudges/ccore', headers=head).status_code == 201
    assert client.get('/api/v1/diagnosis/status?q=' + uid, headers=head).json()['items'][0]['nudgedAt']
    # 휴학으로 바뀌면 목록에서는 빠지지만 권유 대상 확인은 학적과 무관하다(지금처럼).
    update_academic_user(db, uid, hofc_sta_cd='0002')
    assert client.get('/api/v1/diagnosis/status?q=' + uid, headers=head).json()['totalCount'] == 0
    assert client.post('/api/v1/diagnosis/students/' + uid + '/nudges/ccore', headers=head).status_code == 201

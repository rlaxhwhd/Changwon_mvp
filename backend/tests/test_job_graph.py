"""직무 지식그래프 추천 계약 — POST /students/{id}/roadmap/job-recommendations. 모델·임베딩은 가짜, 그래프는 실제 DB."""
import json

import httpx
import pytest

from app import job_graph
from app.db import pool
from app.settings import settings
from test_api import headers
from test_roadmap import care7_request

PATH = '/api/v1/students/changwon/roadmap/job-recommendations'


def nearest(title, *labels):
    """가짜 임베딩 — 지정한 역량만 그 근거 제목에 가깝다."""
    def match(queries, asked):
        assert set(labels) <= set(asked)
        return {label: [{'query': queries.index(title), 'score': .7}] for label in labels} if title in queries else {}
    return match


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    real, calls, reply = httpx.Client, [], {'letter': 'A', 'finish': 'stop'}

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        keys = body['response_format']['json_schema']['schema']['required']
        return httpx.Response(200, json={'choices': [{'finish_reason': reply['finish'],
            'message': {'content': json.dumps({key: reply['letter'] for key in keys})}}]})
    monkeypatch.setattr(job_graph.httpx, 'Client', lambda **kw: real(transport=httpx.MockTransport(handler)))
    return calls, reply


@pytest.fixture
def student(client):
    """changwon 에게 자기 입력 프로젝트 1건을 근거로 준다. 끝나면 지운다."""
    with pool.connection() as conn:
        uid = conn.execute("SELECT intg_uid FROM dc.person WHERE alias='changwon'").fetchone()['intg_uid']
        conn.execute('''INSERT INTO dc.growth_entry(id,student_uid,kind_code,title,content) VALUES
          ('test_job_graph',%s,'PROJECT','Sensor dashboard','{"certificateNumber":"SECRET-123"}')''', (uid,))
    yield uid
    with pool.connection() as conn:
        conn.execute("DELETE FROM dc.growth_entry WHERE id='test_job_graph'")


def recommend(client, who='career_kim'):
    return client.post(PATH, headers=headers(who), json={'counselRequestId': care7_request('changwon')})


def test_seeded_graph_is_complete_and_stays_draft(client):
    with pool.connection() as conn:
        rows = conn.execute('SELECT job_key,approved FROM job_kg.current_requirements').fetchall()
        assert len(rows) == 1710 and len({r['job_key'] for r in rows}) == 285
        assert not any(r['approved'] for r in rows)
        assert conn.execute('SELECT count(*) AS n FROM job_kg.approved_requirements').fetchone()['n'] == 0


def test_app_role_reads_only_the_serving_views(client):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute('SET LOCAL ROLE dc_app')
        assert conn.execute('SELECT count(*) AS n FROM job_kg.current_requirements').fetchone()['n'] == 1710
        conn.execute('SELECT 1 FROM job_kg.current_academic_affinity LIMIT 1')
        for table in ('job', 'job_skill', 'department_job'):
            assert not conn.execute("SELECT has_table_privilege('dc_app',%s,'SELECT,INSERT,UPDATE,DELETE') AS ok",
                                    ('job_kg.' + table,)).fetchone()['ok']


def test_candidates_keep_evidence_jobs_when_majors_fill_the_limit():
    academic, rough = [f'm{n}' for n in range(24)], [f'e{n}' for n in range(16)]
    chosen = job_graph.candidates(academic, rough)
    assert len(chosen) == 16 and set(rough[:8]) <= chosen and set(academic[:8]) <= chosen
    assert set(academic[:8]) <= job_graph.candidates(academic[:8], rough)


def test_no_transaction_is_held_while_waiting_and_unlinked_department_returns_nothing(client, monkeypatch):
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    monkeypatch.setattr(job_graph, 'student_evidence', lambda conn, uid: {'Unrelated': .7})
    monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: [])
    with pool.connection() as conn:
        states = []
        monkeypatch.setattr(job_graph.rag, 'match_sync', lambda q, l: states.append(conn.info.transaction_status.name) or {})
        result = job_graph.recommend_jobs(conn, {'intg_uid': 'x'}, before_network=conn.commit)
    assert states == ['IDLE'] and result == {'jobs': [], 'draft': False}


def test_endpoint_releases_its_transaction_before_the_embedding_call(client, monkeypatch, ai, student):
    waiting = []

    def match(queries, labels):
        with pool.connection() as other:
            waiting.append(other.execute("""SELECT count(*) AS n FROM pg_stat_activity
              WHERE datname=current_database() AND pid<>pg_backend_pid() AND state LIKE 'idle in transaction%'""").fetchone()['n'])
        return {}
    monkeypatch.setattr(job_graph.rag, 'match_sync', match)
    assert recommend(client).status_code == 200
    assert waiting == [0]


def test_retired_rows_leave_the_serving_views_and_unlinked_department_has_no_jobs(client, student):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        assert job_graph.academic_jobs(conn, {'intg_uid': student, 'dept_code': 'NONE'}) == []
        conn.execute("""INSERT INTO dc.department(college_code,dept_code,college_name,dept_name,course)
          VALUES ('T5','T501','공과대학','컴퓨터공학과','학부')""")
        linked = "SELECT job_key FROM job_kg.current_academic_affinity WHERE dept_code='T501' ORDER BY 1"
        first, second, *_ = [r['job_key'] for r in conn.execute(linked).fetchall()]
        conn.execute("UPDATE job_kg.job SET state='retired' WHERE job_key=%s", (first,))
        conn.execute("UPDATE job_kg.department_job SET state='retired' WHERE job_key=%s", (second,))
        assert not {first, second} & {r['job_key'] for r in conn.execute(linked).fetchall()}
        count = 'SELECT count(*) AS n FROM job_kg.current_requirements WHERE job_key=%s'
        assert conn.execute(count, (first,)).fetchone()['n'] == 0
        before = conn.execute(count, (second,)).fetchone()['n']
        conn.execute("""UPDATE job_kg.job_skill SET state='retired' WHERE job_key=%s AND skill_key=
          (SELECT min(skill_key) FROM job_kg.job_skill WHERE job_key=%s)""", (second, second))
        assert conn.execute(count, (second,)).fetchone()['n'] == before - 1


def test_embedding_failure_is_reported_not_hidden(client, monkeypatch, ai, student):
    def down(queries, labels):
        raise httpx.ConnectError('down')
    monkeypatch.setattr(job_graph.rag, 'match_sync', down)
    assert recommend(client).status_code == 502


def test_affinity_view_maps_department_codes(client):
    # 회귀 DB 의 학과표는 fixture 뿐이라 그래프 학과명을 가진 학과를 넣어 본다(되돌림).
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute("""INSERT INTO dc.department(college_code,dept_code,college_name,dept_name,course)
          VALUES ('T5','T501','공과대학','컴퓨터공학과','학부'),('T5','T502','공과대학','컴퓨터공학과','대학원(석사)')""")
        rows = conn.execute("""SELECT dept_code,count(*) AS n FROM job_kg.current_academic_affinity
          WHERE dept_code IN ('T501','T502') GROUP BY 1""").fetchall()
        assert {r['dept_code']: r['n'] for r in rows} == {'T501': 8, 'T502': 8}


def test_ranks_graph_jobs_from_confirmed_evidence_without_identity(client, monkeypatch, ai, student):
    calls, _ = ai
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard', 'SQL', '데이터 시각화', '통계 분석'))
    response = recommend(client)
    assert response.status_code == 200, response.text
    body = response.json()
    evidence = [job for job in body['jobs'] if job['basis'] == 'EVIDENCE']
    assert len(body['jobs']) == 5 and body['draft'] is True
    assert '데이터 분석가' in {job['title'] for job in evidence}
    assert [job['fit'] for job in evidence] == sorted((job['fit'] for job in evidence), reverse=True)
    assert all(set(job) == {'title', 'fit', 'basis', 'reasons', 'gaps'} for job in body['jobs'])
    assert any('Sensor dashboard' in line for line in evidence[0]['reasons'])
    sent = json.dumps(calls[0]['messages'], ensure_ascii=False)
    assert len(calls) == 1 and 'SECRET-123' not in sent and student not in sent and 'changwon' not in sent


def test_unconfirmed_evidence_falls_back_to_major_without_score(client, monkeypatch, ai, student):
    _, reply = ai
    reply['letter'] = 'X'
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard', 'SQL'))
    monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: [{'job_key': f'job-{n:03}', 'approved': False} for n in range(1, 9)])
    jobs = recommend(client).json()['jobs']
    assert len(jobs) == 5 and all(job['basis'] == 'MAJOR' and job['fit'] is None for job in jobs)


def test_incomplete_model_answer_and_other_roles_are_rejected(client, monkeypatch, ai, student):
    _, reply = ai
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard', 'SQL'))
    reply['finish'] = 'length'
    assert recommend(client).status_code == 502
    reply.update(finish='stop', letter='Z')
    assert recommend(client).status_code == 502
    assert recommend(client, 'chaewon').status_code in (403, 404)

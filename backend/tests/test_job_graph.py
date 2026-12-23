"""직무 지식그래프 추천 계약 — POST /students/{id}/roadmap/job-recommendations. 모델·임베딩은 가짜, 그래프는 실제 DB."""
import json

import httpx
import pytest

from app import course_skills, job_advice, job_graph, job_skills
from app.db import pool
from app.roadmap_candidates import terms
from app.settings import settings
from test_api import headers
from test_roadmap import care7_request

PATH = '/api/v1/students/changwon/roadmap/job-recommendations'


def nearest(title, *labels):
    """가짜 임베딩 — 지정한 역량(없으면 물어본 첫 역량)만 그 근거 제목에 가깝다."""
    def match(queries, asked):
        assert set(labels) <= set(asked)
        return {label: [{'query': queries.index(title), 'score': .7}] for label in labels or asked[:1]} if title in queries else {}
    return match


def advice(job, fit, title='-', reason='「Sensor dashboard」 활동에서 배운 내용이 이 업무로 이어집니다.'):
    return {'job': job, 'title': title, 'fit': fit, 'reason': reason, 'advice': '실습으로 보완합니다.'}


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    real, calls, reply = httpx.Client, [], {'letter': 'A3', 'finish': 'stop', 'advice': [[advice(f'J{n}', 90 - n) for n in range(1, 6)]]}

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        rule = body['response_format']['json_schema']
        if rule['name'] == 'job_advice':
            answers = reply['advice']
            return httpx.Response(200, json={'choices': [{'finish_reason': reply['finish'], 'message': {
                'content': json.dumps({'jobs': answers.pop(0) if len(answers) > 1 else answers[0]})}}]})
        keys = rule['schema']['required']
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


@pytest.fixture
def whole_graph(monkeypatch):
    """학과·단과대학 연결이 없는 학생 — 전체 직무를 근거로 비교한다."""
    monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: [])
    monkeypatch.setattr(job_graph, 'college_jobs', lambda conn, uid: [])


def recommend(client, who='career_kim'):
    return client.post(PATH, headers=headers(who), json={'counselRequestId': care7_request('changwon')})


def graph_jobs(uid):
    """LLM 이 고르기 전 그래프 후보."""
    with pool.connection() as conn:
        return job_graph.recommend_jobs(conn, conn.execute('SELECT * FROM dc.student WHERE intg_uid=%s', (uid,)).fetchone())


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
        for view in ('current_course', 'current_course_skill', 'current_skill_cover'):
            conn.execute(f'SELECT 1 FROM job_kg.{view} LIMIT 1')
        for table in ('job', 'job_skill', 'department_job', 'course_profile', 'course_skill', 'skill_cover'):
            assert not conn.execute("SELECT has_table_privilege('dc_app',%s,'SELECT,INSERT,UPDATE,DELETE') AS ok",
                                    ('job_kg.' + table,)).fetchone()['ok']


BUSINESS = {'경영기획 담당자', '사업개발 담당자', '시장조사 분석가', '재무기획 담당자', '마케팅 기획자', '공급망 관리 담당자', '인사 담당자', '제품 매니저'}


def special_education(queries, labels):
    """특수교육 교사의 역량이 전부 근거와 가깝다고 답하는 임베딩 — 추천 범위 밖이면 묻지도 않는다."""
    return {label: [{'query': 0, 'score': .9}] for label in labels if '특수교육' in label or label in ('교육 평가', '협업')}


def test_major_decides_the_jobs_before_any_evidence(client, monkeypatch, ai, student):
    monkeypatch.setattr(job_graph.rag, 'match_sync', special_education)
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute("""INSERT INTO dc.department(college_code,dept_code,college_name,dept_name,course)
          VALUES ('T8','T801','경영대학','경영학과','학부')""")
        linked = [dict(r) for r in conn.execute("""SELECT job_key,approved FROM job_kg.current_academic_affinity
          WHERE dept_code='T801' ORDER BY job_key""").fetchall()]
        monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: linked)
        jobs = job_graph.recommend_jobs(conn, {'intg_uid': student})['jobs']
    assert len(jobs) == 5 and {job['title'] for job in jobs} <= BUSINESS


def test_unlinked_department_stays_inside_its_college(client, monkeypatch, ai, student):
    monkeypatch.setattr(job_graph.rag, 'match_sync', special_education)
    monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: [])
    monkeypatch.setattr(job_graph, 'student_evidence', lambda conn, uid, extracted: {'Unrelated': .7})
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        uid = 'test_college_scope'
        conn.execute("INSERT INTO academic.dc_v_dept_inf(dept_code,col_code,dept_name) VALUES ('T899','T8','연결 없는 학과')")
        conn.execute("INSERT INTO academic.dc_v_usr_inf(intg_uid,user_ty_cd,hakbu_cd) VALUES (%s,'0001','T899')", (uid,))
        # 연결이 하나도 없는 단과대학은 전체 직무를 근거로 비교한다.
        assert '특수교육 교사' in {job['title'] for job in job_graph.recommend_jobs(conn, {'intg_uid': uid})['jobs']}
        conn.execute("""INSERT INTO dc.department(college_code,dept_code,college_name,dept_name,course)
          VALUES ('T8','T801','경영대학','경영학과','학부')""")
        assert len(job_graph.college_jobs(conn, uid)) == 8
        # 같은 단과대학 직무의 역량으로만 근거를 찾는다.
        monkeypatch.setattr(job_graph.rag, 'match_sync', lambda q, labels: {label: [{'query': 0, 'score': .9}] for label in labels})
        jobs = job_graph.recommend_jobs(conn, {'intg_uid': uid})['jobs']
    assert len(jobs) == 5 and {job['title'] for job in jobs} <= BUSINESS and all(job['basis'] == 'EVIDENCE' for job in jobs)


def test_no_transaction_is_held_while_waiting_and_unlinked_department_returns_nothing(client, monkeypatch):
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    monkeypatch.setattr(job_graph, 'student_evidence', lambda conn, uid, extracted: {'Unrelated': .7})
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


def test_ranks_graph_jobs_from_confirmed_evidence_without_identity(client, monkeypatch, ai, student, whole_graph):
    calls, _ = ai
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard', 'SQL', '데이터 시각화', '통계 분석'))
    body = graph_jobs(student)
    evidence = [job for job in body['jobs'] if job['basis'] == 'EVIDENCE']
    assert len(body['jobs']) == 5 and body['draft'] is True
    assert '데이터 분석가' in {job['title'] for job in evidence}
    assert [job['fit'] for job in evidence] == sorted((job['fit'] for job in evidence), reverse=True)
    assert all(set(job) == {'title', 'fit', 'basis', 'matched', 'gaps'} for job in body['jobs'])
    assert evidence[0]['matched'][0]['source'] == 'Sensor dashboard' and evidence[0]['matched'][0]['excerpt'] is None
    sent = json.dumps(calls[0]['messages'], ensure_ascii=False)
    assert len(calls) == 1 and 'SECRET-123' not in sent and student not in sent and 'changwon' not in sent


def test_unconfirmed_evidence_falls_back_to_major_without_score(client, monkeypatch, ai, student):
    _, reply = ai
    reply['letter'] = 'X'
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard'))
    monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: [{'job_key': f'job-{n:03}', 'approved': False} for n in range(1, 9)])
    jobs = graph_jobs(student)['jobs']
    assert len(jobs) == 5 and all(job['basis'] == 'MAJOR' and job['fit'] is None for job in jobs)


def test_incomplete_model_answer_and_other_roles_are_rejected(client, monkeypatch, ai, student):
    _, reply = ai
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard'))
    reply['finish'] = 'length'
    assert recommend(client).status_code == 502
    reply.update(finish='stop', letter='A9')
    assert recommend(client).status_code == 502
    assert recommend(client, 'chaewon').status_code in (403, 404)


def test_llm_chooses_and_explains_the_final_jobs(client, monkeypatch, ai, student, whole_graph):
    calls, reply = ai
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard', 'SQL', '데이터 시각화', '통계 분석'))
    reply['advice'] = [[advice('J3', 70), advice('J1', 80), advice('NEW', 90, '스마트팩토리 데이터 기획자'), advice('J2', 60), advice('J4', 50)]]
    response = recommend(client)
    assert response.status_code == 200, response.text
    jobs, graph = response.json()['jobs'], graph_jobs(student)['jobs']
    assert [job['title'] for job in jobs] == ['스마트팩토리 데이터 기획자', graph[0]['title'], graph[2]['title'], graph[1]['title'], graph[3]['title']]
    assert all(set(job) == {'title', 'fit', 'basis', 'matched', 'gaps', 'reason', 'advice'} for job in jobs)
    assert jobs[0]['basis'] == 'AI' and jobs[0]['matched'] == [] and jobs[1]['matched'] == graph[0]['matched']
    sent = json.dumps([call['messages'] for call in calls], ensure_ascii=False)
    assert '- Sensor dashboard' in sent and 'SECRET-123' not in sent and student not in sent and 'changwon' not in sent


def test_made_up_evidence_is_asked_again_and_never_shown(client, monkeypatch, ai, student, whole_graph):
    calls, reply = ai
    monkeypatch.setattr(job_graph.rag, 'match_sync', nearest('Sensor dashboard', 'SQL', '데이터 시각화', '통계 분석'))
    invented = [advice('J1', 90, reason='「없는 과목」을 이수했습니다.'), *(advice(f'J{n}', 90 - n) for n in range(2, 6))]
    reply['advice'] = [invented, [advice(f'J{n}', 90 - n) for n in range(1, 6)]]
    assert len(recommend(client).json()['jobs']) == 5
    assert '없는 과목' in calls[-1]['messages'][1]['content']
    reply['advice'] = [invented]
    jobs = recommend(client).json()['jobs']
    assert len(jobs) == 4 and all('없는 과목' not in job['reason'] for job in jobs)
    reply['advice'] = [[advice('J1', 90, reason='videos, videos')] * 5]
    assert recommend(client).status_code == 502


def test_new_jobs_are_limited_unless_the_graph_has_none():
    jobs = [{'title': f'직무{n}', 'basis': 'MAJOR', 'fit': None, 'matched': [], 'gaps': []} for n in range(8)]
    answer = {'jobs': [advice('NEW', 50, f'새 직무{n}', '전공에 맞습니다.') for n in range(5)]}
    assert len(job_advice.checked(answer, '', jobs)[0]) == job_advice.NEW_JOBS
    assert len(job_advice.checked(answer, '', [])[0]) == 5
    same = {'jobs': [advice('NEW', 50, '직무1', '전공에 맞습니다.')]}
    assert job_advice.checked(same, '', jobs)[0][0]['basis'] == 'MAJOR', '후보와 같은 이름이면 후보로 본다'


def test_syllabus_sentences_drop_markup_contacts_and_class_notices():
    found = job_graph.sentences('<b>생산운영관리의 주요 개념을 학습한다.</b>\n수요예측, 총괄생산계획, 재고관리\n'
                                '- 문의 prof@example.ac.kr\n- 010-1234-5678\n평가 방법은 중간고사 40%')
    text = ' '.join(found)
    assert '재고관리' in text and '<b>' not in text
    assert not any(word in text for word in ('@', '1234', '중간고사'))
    assert all(len(line) <= job_graph.SENTENCE_LENGTH for line in job_graph.sentences('가나다 ' * 2000))


def test_syllabus_reveals_skills_the_course_title_hides(client, monkeypatch, ai, student, whole_graph):
    calls, reply = ai
    monkeypatch.setattr(job_graph, 'student_evidence', lambda conn, uid, extracted: {'생산관리': .7, '회계원리': .7})
    monkeypatch.setattr(job_graph, 'syllabus_sentences', lambda conn, uid: {'생산관리': ['수요예측과 재고관리 기법을 배운다.']})

    def match(queries, labels):
        assert queries == ['생산관리', '회계원리', '생산관리: 수요예측과 재고관리 기법을 배운다.']
        # 같은 과목의 제목·문장은 후보 한 자리만 쓴다.
        return {'재고 관리': [{'query': 2, 'score': .6}, {'query': 0, 'score': .5}, {'query': 1, 'score': .45}]}
    monkeypatch.setattr(job_graph.rag, 'match_sync', match)
    job = next(job for job in graph_jobs(student)['jobs'] if job['basis'] == 'EVIDENCE')
    assert job['matched'] == [{'skill': '재고 관리', 'source': '생산관리', 'excerpt': '수요예측과 재고관리 기법을 배운다.'}]
    sent = calls[0]['messages'][1]['content']
    assert sent == '1. 재고 관리 | A=생산관리 [수요예측과 재고관리 기법을 배운다.] B=회계원리'
    direct = job['fit']
    reply['letter'] = 'A2'
    assert next(job for job in graph_jobs(student)['jobs'] if job['basis'] == 'EVIDENCE')['fit'] < direct
    reply['letter'] = 'A1'
    assert not [job for job in graph_jobs(student)['jobs'] if job['basis'] == 'EVIDENCE']


def test_syllabus_is_read_for_the_term_the_student_took(client, student):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute("INSERT INTO academic.dc_v_subj_inf(grad_div,curi_num,curi_nm,use_yn) VALUES ('1','TST001','시험 생산관리','Y')")
        conn.execute("""INSERT INTO academic.dc_v_stu_sugang_inf(intg_uid,year,smt,grad_div,curi_num,course_cls,finish_yn,grade)
          VALUES (%s,'2025','1','1','TST001','01','Y','1'),(%s,'2023','1','1','TST001','01','Y','9')""", (student, student))
        conn.execute("""INSERT INTO academic.dc_v_lect_open_inf(year,smt,grad_div,curi_num,course_cls,lect_goal) VALUES
          ('2025','1','1','TST001','01','재고관리 기법을 자세히 학습하고 실습한다.'),
          ('2023','1','1','TST001','01','미이수한 학기의 강의목표도 읽지 않는다. 더 길어도 읽지 않는다.'),
          ('2024','1','1','TST001','01','다른 해의 강의목표는 읽지 않는다. 더 길어도 읽지 않는다.')""")
        conn.execute('SET LOCAL ROLE dc_app')
        assert job_graph.syllabus_sentences(conn, student)['시험 생산관리'] == ['재고관리 기법을 자세히 학습하고 실습한다.']


def test_every_department_has_eight_jobs(client):
    with pool.connection() as conn:
        rows = conn.execute("""SELECT c.college_name,c.dept_name,count(e.job_key) AS n FROM job_kg.department_candidate c
          LEFT JOIN job_kg.department_job e USING(college_name,dept_name) WHERE c.lifecycle='active' GROUP BY 1,2""").fetchall()
        assert len(rows) == 254 and {r['n'] for r in rows} == {8}


@pytest.fixture
def taught(client, student):
    """「시험 데이터베이스」를 이수한 학생. 과목 역량 = 데이터베이스 설계(직접)."""
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute("INSERT INTO academic.dc_v_subj_inf(grad_div,curi_num,curi_nm,use_yn) VALUES ('1','TST101','시험 데이터베이스','Y'),('1','TST102','시험 미이수','Y')")
        conn.execute("""INSERT INTO academic.dc_v_stu_sugang_inf(intg_uid,year,smt,grad_div,curi_num,course_cls,finish_yn,grade)
          VALUES (%s,'2025','1','1','TST101','01','Y','1'),(%s,'2025','1','1','TST102','01','Y','9')""", (student, student))
        keys = {r['skill_name']: r['skill_key'] for r in conn.execute(
            'SELECT DISTINCT skill_name,skill_key FROM job_kg.current_requirements').fetchall()}
        course_skills.store(conn, 'TST101', '시험 데이터베이스', 'h1', [('데이터베이스 설계', 3, '관계형 모델을 설계한다.'), ('없는 역량', 3, None)], keys)
        course_skills.store(conn, 'TST102', '시험 미이수', 'h2', [('Python', 3, None)], keys)
        conn.execute("INSERT INTO job_kg.source(source_key,title,reuse_note,recorded_on) VALUES ('test-cover','시험','시험','2026-12-23')")
        conn.execute("""INSERT INTO job_kg.skill_cover(skill_key,covers_key,source_key) VALUES (%s,%s,'test-cover')
          ON CONFLICT DO NOTHING""", (keys['데이터베이스 설계'], keys['SQL']))
        yield conn, student, keys


def test_stored_course_skill_reaches_many_jobs_without_asking_again(taught, monkeypatch):
    conn, uid, keys = taught
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    monkeypatch.setattr(settings, 'rag_enabled', True)
    monkeypatch.setattr(job_graph, 'academic_jobs', lambda conn, student: [])
    monkeypatch.setattr(job_graph, 'college_jobs', lambda conn, uid: [])
    asked = []
    monkeypatch.setattr(job_graph.rag, 'match_sync', lambda queries, labels: asked.extend(queries) or {})
    conn.execute('SET LOCAL ROLE dc_app')
    items, codes = job_skills.course_evidence(conn, uid)
    assert codes == {'TST101'} and [i['skill_key'] for i in items] == [keys['데이터베이스 설계']]
    jobs = job_graph.recommend_jobs(conn, {'intg_uid': uid})['jobs']
    assert '시험 데이터베이스' not in asked and 'Sensor dashboard' in asked, '추출해 둔 과목은 다시 비교하지 않고 활동은 비교한다'
    assert jobs[0]['title'] == '백엔드 개발자' and len(jobs) == 5
    assert {'skill': '데이터베이스 설계', 'source': '시험 데이터베이스', 'excerpt': '관계형 모델을 설계한다.'} in jobs[0]['matched']
    assert all('SQL' in {m['skill'] for m in job['matched']} for job in jobs), 'SQL 은 포함 관계로 여러 직무에 이어진다'


def test_target_focus_splits_gaps_and_tags_courses(taught):
    conn, uid, keys = taught
    course_skills.store(conn, 'TST103', '시험 API', 'h3', [('API 설계', 3, 'REST API 를 만든다.'), ('SQL', 3, None), ('데이터베이스 설계', 2, None)], keys)
    focus = job_skills.target_focus(conn, uid, ' 백엔드 개발자 ')
    state = {s['name']: s['source'] for s in focus['skills'].values()}
    assert state['SQL'] == state['데이터베이스 설계'] == '시험 데이터베이스' and state['API 설계'] is None
    tags = job_skills.course_tags(conn, focus, ['TST103', 'NONE'])
    assert [(t['name'], t['gap']) for t in tags['TST103']] == [('API 설계', True), ('SQL', False)]
    assert job_skills.target_focus(conn, uid, '그래프에 없는 직무') is None


def test_store_replaces_a_course_as_a_whole(taught):
    conn, _, keys = taught
    course_skills.store(conn, 'TST101', '시험 데이터베이스', 'h9', [('SQL', 2, None)], keys)
    assert [r['skill_name'] for r in conn.execute("SELECT skill_name FROM job_kg.current_course_skill WHERE curi_num='TST101'").fetchall()] == ['SQL']


def test_extraction_spreads_candidates_over_sentences_and_keeps_only_taught_skills(monkeypatch):
    def match(queries, labels):
        assert queries == ['생산관리', '생산관리: 수요예측 기법과 재고관리 모형을 실제 자료로 계산하며 배운다.', '생산관리: 이 수업의 강의와 발표는 모두 영어로 진행한다고 학생에게 안내한다.']
        return {'재고 관리': [{'query': 1, 'score': .7}], '영어교육': [{'query': 2, 'score': .6}], '품질관리': [{'query': 0, 'score': .45}]}
    monkeypatch.setattr(course_skills.rag, 'match_sync', match)
    asked = []

    def judge(client, name, texts, skills):
        asked.append(skills)
        return {'재고 관리': 3, '품질관리': 3}
    monkeypatch.setattr(course_skills, 'judge', judge)
    goal = '수요예측 기법과 재고관리 모형을 실제 자료로 계산하며 배운다.\n이 수업의 강의와 발표는 모두 영어로 진행한다고 학생에게 안내한다.'
    found = course_skills.extract([('생산관리', goal), ('생산관리', goal)], ['재고 관리', '영어교육', '품질관리'])
    assert len(asked) == 1 and set(asked[0]) == {'재고 관리', '영어교육', '품질관리'}
    assert found[0] == found[1] and {(s, level) for s, level, _ in found[0]} == {('재고 관리', 3), ('품질관리', 3)}


def test_same_named_course_that_was_not_extracted_stays_as_evidence(taught):
    conn, uid, _ = taught
    conn.execute("INSERT INTO academic.dc_v_subj_inf(grad_div,curi_num,curi_nm,use_yn) VALUES ('1','TST104','시험 데이터베이스','Y')")
    conn.execute("""INSERT INTO academic.dc_v_stu_sugang_inf(intg_uid,year,smt,grad_div,curi_num,course_cls,finish_yn,grade)
      VALUES (%s,'2025','1','1','TST104','01','Y','1')""", (uid,))
    extracted = job_skills.course_evidence(conn, uid)[1]
    assert extracted == {'TST101'} and '시험 데이터베이스' in job_graph.student_evidence(conn, uid, extracted)


def test_latest_term_syllabus_wins_over_a_longer_older_one(taught):
    conn, uid, _ = taught
    conn.execute("""INSERT INTO academic.dc_v_lect_open_inf(year,smt,grad_div,curi_num,course_cls,lect_goal) VALUES
      ('2025','1','1','TST101','01','1학기 강의목표는 훨씬 더 길게 적혀 있어도 옛 것이다.'),('2025','2','1','TST101','01','2학기 목표')""")
    conn.execute("INSERT INTO academic.dc_v_usr_inf(intg_uid,user_ty_cd,hofc_sta_cd) SELECT %s,'0001','0001' WHERE NOT EXISTS(SELECT 1 FROM academic.dc_v_usr_inf WHERE intg_uid=%s)", (uid, uid))
    row = next(r for r in conn.execute(course_skills.COURSES, (['0001', '0002'],)).fetchall() if r['curi_num'] == 'TST101')
    assert row['lect_goal'] == '2학기 목표' and row['goal_hash'] == 'h1'


def test_unfinished_course_counts_only_in_the_current_term(taught):
    conn, uid, keys = taught
    (year, smt), _ = terms(conn.execute('SELECT now() AS t').fetchone()['t'])
    for code, y, s in (('TST105', str(year), str(smt)), ('TST106', '2019', '1')):
        conn.execute("INSERT INTO academic.dc_v_subj_inf(grad_div,curi_num,curi_nm,use_yn) VALUES ('1',%s,%s,'Y')", (code, '시험 ' + code))
        conn.execute("""INSERT INTO academic.dc_v_stu_sugang_inf(intg_uid,year,smt,grad_div,curi_num,course_cls) VALUES (%s,%s,%s,'1',%s,'01')""", (uid, y, s, code))
        course_skills.store(conn, code, '시험 ' + code, 'h', [('Python', 3, None)], keys)
    items, codes = job_skills.course_evidence(conn, uid)
    assert codes == {'TST101', 'TST105'}
    assert next(i for i in items if i['evidence_ref'] == '시험 TST105')['strength'] == job_skills.ENROLLED

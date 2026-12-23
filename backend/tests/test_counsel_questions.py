"""상담 진행 화면 AI 추천질문 계약 — POST /ai/counsel-questions. 모델은 가짜, 입력은 실제 DB."""
import json

import httpx
import pytest

from app import counsel_questions, job_graph
from app.db import pool
from app.settings import settings
from test_api import headers
from test_roadmap import care7_request

PATH = '/api/v1/ai/counsel-questions'


def item(n, why='「캡스톤디자인」 기록을 보고 떠올린 질문입니다.'):
    return {'question': f'{n}번째로 궁금한 점은 무엇인가요?', 'why': why}


@pytest.fixture
def request_id(client, monkeypatch):
    monkeypatch.setattr(settings, 'chatbot_enabled', True)
    identity = care7_request('changwon', 'CONFIRMED')
    yield identity
    with pool.connection() as conn:
        conn.execute('DELETE FROM dc.counsel_request WHERE id=%s', (identity,))


def reply(response):
    frame = next(part for part in response.text.split('\n\n') if 'event: done' in part or 'event: error' in part)
    return frame.split('\n')[0], json.loads(frame.split('data: ', 1)[1])


def test_returns_three_questions_and_sends_no_identity_or_psych_record(client, monkeypatch, request_id):
    sent = []
    with pool.connection() as conn:
        person = conn.execute('''SELECT p.name,s.student_no,s.intg_uid FROM dc.person p JOIN dc.student s USING(intg_uid)
          WHERE p.alias='changwon' ''').fetchone()
        conn.execute('''INSERT INTO dc.counsel_request(id,student_uid,type_code,legacy_type,status_code,method_code,topic,requested_at,snapshot,source_payload)
          VALUES('test_cq_psych',%s,'PSY','심리','DONE','OFFLINE','비밀 심리 주제',now(),'{}','{}')''', (person['intg_uid'],))
        conn.execute('''INSERT INTO dc.counsel_record(id,request_id,counselor_uid,summary,comment,follow_up,status_code,created_at,updated_at,snapshot)
          SELECT 'test_cq_record','test_cq_psych',intg_uid,'비밀 심리 요약','','','DONE',now(),now(),'{}' FROM dc.person WHERE alias='career_kim' ''')

    def ask(system, content, *rest):
        sent.append(content)
        return {'questions': [item(n, '기록을 보고 떠올린 질문입니다.') for n in range(3)]}
    monkeypatch.setattr(counsel_questions, 'ask', ask)
    try:
        response = client.post(PATH, headers=headers('career_kim'), json={'requestId': request_id})
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM dc.counsel_record WHERE id='test_cq_record'")
            conn.execute("DELETE FROM dc.counsel_request WHERE id='test_cq_psych'")
    kind, body = reply(response)
    assert kind == 'event: done' and len(body['questions']) == 3 and set(body['questions'][0]) == {'question', 'why'}
    assert len(sent) == 1 and '[이미 있는 질문 주제]\n- ' in sent[0]
    assert all(secret not in sent[0] for secret in (person['name'], person['student_no'], '비밀 심리'))


def test_ungrounded_question_is_asked_again_then_dropped(monkeypatch):
    answers = [[item(1), item(2, '「없는 과목」을 이수했습니다.'), {**item(3), 'question': '진로동기 점수가 왜 낮을까요?'}], [item(1), item(2), item(3, '「없는 활동」이 있습니다.')]]
    notes = []

    def ask(system, content, *rest):
        notes.append(content)
        return {'questions': answers.pop(0)}
    monkeypatch.setattr(counsel_questions, 'ask', ask)
    assert [q['question'][0] for q in counsel_questions.suggest('캡스톤디자인')['questions']] == ['1', '2']
    assert '[재요청]' in notes[1] and '없는 과목' in notes[1] and '점수를' in notes[1]


def test_only_career_staff_on_an_open_career_request(client, monkeypatch, request_id):
    monkeypatch.setattr(counsel_questions, 'ask', lambda *a: pytest.fail('LLM 을 부르면 안 된다'))

    def status(alias):
        return client.post(PATH, headers=headers(alias), json={'requestId': request_id}).status_code
    assert status('changwon') == 403
    assert status('psych_lee') in (403, 404)
    with pool.connection() as conn:
        conn.execute("UPDATE dc.counsel_request SET status_code='DONE',completed_at=now() WHERE id=%s", (request_id,))
    assert status('career_kim') == 409


def test_model_failure_is_reported(client, monkeypatch, request_id):
    monkeypatch.setattr(counsel_questions, 'ask', lambda *a: {'questions': [item(n, '「없는 과목」') for n in range(3)]})
    kind, body = reply(client.post(PATH, headers=headers('career_kim'), json={'requestId': request_id}))
    assert kind == 'event: error' and '다시 시도' in body['message']


@pytest.mark.parametrize('statuses,calls', [([500, 200], 2), ([500, 500], 2), ([400], 1)])
def test_first_call_after_model_crash_is_sent_once_more(monkeypatch, statuses, calls):
    seen, real = [], httpx.Client

    def handler(request):
        seen.append(json.loads(request.content)['messages'][1]['content'])
        return httpx.Response(statuses[len(seen) - 1], json={'choices': [{'finish_reason': 'stop', 'message': {'content': '{"ok": 1}'}}]})
    monkeypatch.setattr(job_graph.httpx, 'Client', lambda **kw: real(transport=httpx.MockTransport(handler)))
    if statuses[-1] == 200:
        assert job_graph.ask('s', 'c', 'n', {}, 10) == {'ok': 1}
    else:
        with pytest.raises(httpx.HTTPStatusError):
            job_graph.ask('s', 'c', 'n', {}, 10)
    assert seen == ['c'] * calls

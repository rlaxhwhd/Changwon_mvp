"""Server-only adapter for the DeepResume external API (docs/Deep_API_v7.xlsx, 2026-11-11).

The service key and Deep bearer tokens never reach the browser. Provider bodies are
never logged or echoed; only safe messages cross the application boundary.
Members are identified by (service, school code, student number) — 2026-11-13 user decision:
an existing DeepResume member with the same school+student number is refused, not linked.
"""
from html.parser import HTMLParser
from pathlib import Path
import re
import threading
import time

import httpx

from .db import pool
from .settings import settings

ACCOUNT_EXISTS = '이미 DeepResume에 가입된 회원입니다. 기존 계정은 드림캐치와 연결되지 않습니다.'
UNAVAILABLE = 'DeepResume 서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.'
STUDENT_NO = re.compile(r'[A-Za-z0-9_.\-]{1,100}')
MAX_BODY = 5_000_000


class DeepError(Exception):
    """Safe status/message pair for the application boundary."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def enabled():
    return bool(settings.deep_key_file)


def service_key():
    try:
        key = Path(settings.deep_key_file or '').read_text().strip()
    except OSError:
        key = ''
    if not key:
        raise DeepError(503, 'DeepResume 연동 설정을 확인해 주세요.')
    return key


def client(timeout=20):
    return httpx.Client(base_url=settings.deep_api_url.rstrip('/') + '/external/v1/',
                        timeout=httpx.Timeout(timeout, connect=5), follow_redirects=False, trust_env=False)


def body(response):
    if len(response.content) > MAX_BODY:
        raise DeepError(502, 'DeepResume 응답 크기가 허용 범위를 초과했습니다.')
    try:
        return response.json()
    except ValueError:
        return None


def error_code(response):
    data = body(response)
    if isinstance(data, dict):
        for key in ('code', 'error', 'detail'):
            if isinstance(data.get(key), str):
                return data[key]
    return ''


def failure(response, messages=None):
    """Map a provider status to a safe error. `messages` overrides per status or code."""
    messages = messages or {}
    code = error_code(response)
    if code in messages:
        return DeepError(*messages[code])
    if response.status_code in messages:
        return DeepError(*messages[response.status_code])
    if response.status_code == 429:
        return DeepError(429, 'AI 요청이 많습니다. 잠시 후 다시 시도해 주세요.')
    if response.status_code in (401, 403) or code == 'unknown_school_code':
        return DeepError(503, 'DeepResume 연동 설정을 확인해 주세요.')
    return DeepError(502, UNAVAILABLE)


def send(session, method, path, **kwargs):
    try:
        return session.request(method, path, **kwargs)
    except httpx.HTTPError:
        raise DeepError(502, UNAVAILABLE) from None


# ── 회원 · 토큰 ──────────────────────────────────────────────────────────

_tokens = {}           # student_uid -> (access_token, monotonic expiry)
_user_locks = {}
_locks_guard = threading.Lock()


def _user_lock(uid):
    with _locks_guard:
        return _user_locks.setdefault(uid, threading.Lock())


def forget(uid):
    _tokens.pop(uid, None)


def identity(conn, user):
    row = conn.execute('''SELECT s.student_no,s.major_label,p.name FROM dc.student s
      JOIN dc.person p USING(intg_uid) WHERE s.intg_uid=%s''', (user['intg_uid'],)).fetchone()
    number = (row or {}).get('student_no') or ''
    if user['kind'] != 'STUDENT' or not STUDENT_NO.fullmatch(number):
        raise DeepError(403, '학번이 확인되는 학생만 DeepResume을 이용할 수 있습니다.')
    name = (row['name'] or '').strip()
    if not name or len(name) > 25:
        raise DeepError(422, 'DeepResume 가입에 쓸 이름(25자 이내)을 확인할 수 없습니다.')
    payload = {'university_num': number, 'school_code': settings.deep_school_code.lower(), 'name': name}
    department = (row['major_label'] or '').strip()
    if department and department != '소속 미등록' and len(department) <= 100:
        payload['department'] = department
    return payload


def _login(payload):
    headers = {'X-Service-Key': service_key()}
    with client() as session:
        response = send(session, 'POST', 'auth/login', json=payload, headers=headers)
        if response.status_code == 404:
            # 자동 가입하지 않는 API다 — 미가입(404 not_registered)일 때만 가입한다.
            response = send(session, 'POST', 'auth/signup', json=payload, headers=headers)
            if response.status_code == 409:
                # already_registered(동시 가입)면 로그인이 된다. account_exists(기존 회원)는 거부한다.
                response = send(session, 'POST', 'auth/login', json=payload, headers=headers)
                if response.status_code == 404:
                    raise DeepError(409, ACCOUNT_EXISTS)
    if response.status_code not in (200, 201):
        raise failure(response)
    data = body(response)
    token = data.get('access_token') if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise DeepError(502, 'DeepResume 로그인 응답을 확인할 수 없습니다.')
    lifetime = data.get('expires_in')
    lifetime = lifetime if type(lifetime) is int and lifetime > 0 else 3600
    return token, time.monotonic() + max(lifetime - 120, 30)


def token_for(user, refresh=False):
    uid = user['intg_uid']
    cached = _tokens.get(uid)
    if cached and not refresh and cached[1] > time.monotonic():
        return cached[0]
    # 캐시가 없을 때만 짧게 커넥션을 빌린다 — Deep HTTP 동안 풀 커넥션을 쥐지 않는다.
    with pool.connection() as conn:
        payload = identity(conn, user)
    with _user_lock(uid):
        cached = _tokens.get(uid)
        if cached and not refresh and cached[1] > time.monotonic():
            return cached[0]
        _tokens[uid] = _login(payload)
        return _tokens[uid][0]


def call(user, method, path, json=None, timeout=20, params=None):
    """Authenticated request. A revoked or expired token is renewed once."""
    for attempt in (0, 1):
        token = token_for(user, refresh=attempt == 1)
        with client(timeout) as session:
            response = send(session, method, path, json=json, params=params,
                            headers={'Authorization': 'Bearer ' + token})
        if response.status_code != 401:
            return response
        forget(user['intg_uid'])
    raise DeepError(503, 'DeepResume 로그인을 확인할 수 없습니다.')


# ── 자소서 ───────────────────────────────────────────────────────────────

def _within(value, limit, label):
    if value and len(value) > limit:
        raise DeepError(422, f'{label}은(는) {limit}자 이내여야 DeepResume에 저장됩니다.')
    return value


def cover_fields(row, extras=None):
    """우리 자소서 → Deep cover 필드. 길이 초과는 자르지 않고 거부한다."""
    fields = {'title': _within(row['title'], 500, '자소서 제목'), 'status': '저장'}
    if row['job_type_text']:
        fields['job_type'] = _within(row['job_type_text'], 15, '직종')
    if row['company_text']:
        fields['company'] = _within(row['company_text'], 100, '기업명')
    if row['position_text']:
        fields['supportArea'] = _within(row['position_text'], 100, '지원 직무')
    for key, field, label in (('industry', 'industry_type', '업종'), ('companyType', 'corporate_type', '기업형태'),
                              ('experience', 'exp_type', '경력')):
        if (extras or {}).get(key):
            fields[field] = _within(extras[key], 15, label)
    if (extras or {}).get('keywords') is not None:
        fields['hashtag'] = list(extras['keywords'])
    return fields


def topic_fields(row):
    label = row.get('category_label') or row.get('category_label_legacy') or ''
    if not label:
        raise DeepError(422, '자소서 항목 카테고리를 선택해야 DeepResume에 저장됩니다.')
    # Deep 평가는 title 을 질문으로, 외부 API 는 type 을 질문으로 쓴다 — 둘 다 분야의 질문 문장
    # (code_item.payload.question, 마이그레이션 163)으로 보낸다. 질문이 없는 분야만 분야 이름으로.
    question = row.get('category_question') or label
    return {'type': question, 'title': question, 'body': row['content']}


def _topic_id(data, question):
    topics = data.get('topic') if isinstance(data, dict) else None
    if not isinstance(topics, list):
        return None
    same = [t for t in topics if isinstance(t, dict) and t.get('type') == question and t.get('id')]
    pick = same or [t for t in topics if isinstance(t, dict) and t.get('id')]
    return str(pick[0]['id']) if pick else None


def push_cover(user, row, extras=None):
    """Create or update the linked Deep cover. Returns (cover_id, topic_id)."""
    fields = cover_fields(row, extras)
    topic = topic_fields(row)
    if row['deep_cover_id']:
        patch = {**fields, 'topic': [{**topic, **({'id': str(row['deep_topic_id'])} if row['deep_topic_id'] else {})}]}
        response = call(user, 'PATCH', f"covers/{row['deep_cover_id']}", json=patch)
        if response.status_code == 200:
            return str(row['deep_cover_id']), _topic_id(body(response), topic['type']) or row['deep_topic_id']
        if response.status_code != 404:
            raise failure(response, {400: (422, 'DeepResume가 자소서 형식을 거부했습니다. 입력값을 확인해 주세요.')})
        # Deep 웹에서 지운 자소서 — 새로 만들어 다시 연결한다.
    if 'job_type' not in fields:
        raise DeepError(422, '직종을 선택해야 DeepResume에 저장할 수 있습니다.')
    response = call(user, 'POST', 'covers', json={**fields, 'topic': [topic]})
    if response.status_code != 201:
        raise failure(response, {400: (422, 'DeepResume가 자소서 형식을 거부했습니다. 입력값을 확인해 주세요.')})
    data = body(response)
    cover_id = data.get('id') if isinstance(data, dict) else None
    if not cover_id:
        raise DeepError(502, 'DeepResume 자소서 응답을 확인할 수 없습니다.')
    return str(cover_id), _topic_id(data, topic['type'])


def delete_cover(user, cover_id):
    response = call(user, 'DELETE', f'covers/{cover_id}')
    if response.status_code not in (204, 404):
        raise failure(response, {400: (409, 'DeepResume에서 진행 중인 컨설팅이 있어 지우지 못했습니다.')})


def write_ai(user, row, company, field, prompt=''):
    # 이어쓰기는 쓰지 않는다(2026-11-13) — 빈 글에서 새로 쓰고 Deep 문항을 덮어쓴다.
    # Deep 에 요청사항 전용 필드가 없어 학생이 적은 「꼭 들어갈 내용」은 tag 로 보낸다(사용자 확정).
    payload = {'question': topic_fields(row)['type'], 'save': True, 'mode': 'replace', 'text': ''}
    if prompt:
        payload['tag'] = prompt
    if row['deep_topic_id']:
        payload['topic_id'] = str(row['deep_topic_id'])
    if company:
        payload['company'] = company
    if field:
        payload['field'] = field
    response = call(user, 'POST', f"covers/{row['deep_cover_id']}/ai", json=payload, timeout=60)
    if response.status_code != 201:
        raise failure(response, {503: (502, 'AI 작성에 실패했습니다. 잠시 후 다시 시도해 주세요.'),
                                 400: (422, 'DeepResume가 AI 작성 요청을 거부했습니다. 입력한 내용을 확인해 주세요.')})
    data = body(response)
    generated = data.get('generated') if isinstance(data, dict) else None
    if not isinstance(generated, str) or not generated.strip():
        raise DeepError(502, 'AI가 빈 결과를 돌려주었습니다. 다시 시도해 주세요.')
    topic = data.get('topic') if isinstance(data.get('topic'), dict) else {}
    return generated, topic


# ── AI 평가(우리 DB에 저장하지 않는다) ───────────────────────────────────

class _Advice(HTMLParser):
    """`<para>원문 구절<span tag="pos|neg">코멘트</span></para>` → 구절·코멘트 목록. HTML 로 렌더하지 않는다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self.quote, self.span = [], '', None

    def handle_starttag(self, tag, attrs):
        if tag == 'para':
            self.quote = ''
        elif tag == 'span':
            tone = dict(attrs).get('tag')
            self.span = {'quote': self.quote.strip(), 'tone': tone if tone in ('pos', 'neg') else 'note', 'comment': ''}

    def handle_endtag(self, tag):
        if tag == 'span' and self.span is not None:
            self.span['comment'] = self.span['comment'].strip()
            if self.span['comment']:
                self.items.append(self.span)
            self.span, self.quote = None, ''

    def handle_data(self, data):
        if self.span is not None:
            self.span['comment'] += data
        else:
            self.quote += data


def parse_advice(text):
    if not isinstance(text, str):
        return []
    parser = _Advice()
    parser.feed(text)
    parser.close()
    rest = parser.quote.strip()
    if not parser.items and rest:
        return [{'quote': '', 'tone': 'note', 'comment': rest}]
    return parser.items


def _score(value):
    return value if type(value) in (int, float) else None


def evaluate(user, cover_id, force=False):
    # v3(Deep_API_v3.xlsx): 문항당 Gemini 7~9회(상세 평가·예상 질문·답변까지) — nginx 평가 경로 330s 안에서 끝낸다.
    response = call(user, 'POST', f'covers/{cover_id}/evaluations', json={'force': bool(force)}, timeout=300)
    if response.status_code not in (200, 201):
        raise failure(response, {
            'no_topics': (422, '평가할 본문이 없습니다. 자소서를 작성한 뒤 다시 시도해 주세요.'),
            'empty_topic': (422, '본문이 비어 있으면 평가할 수 없습니다.'),
            'too_many_topics': (422, '문항이 너무 많아 평가할 수 없습니다.'),
            'evaluation_in_progress': (409, '이 자소서를 평가하는 중입니다. 잠시 후 다시 시도해 주세요.'),
            429: (429, 'AI 평가는 시간당 10회까지 이용할 수 있습니다. 잠시 후 다시 시도해 주세요.'),
            503: (502, 'AI 평가에 실패했습니다. 잠시 후 다시 시도해 주세요.'),
            404: (404, 'DeepResume에서 자소서를 찾지 못했습니다. 다시 저장한 뒤 시도해 주세요.'),
        })
    return evaluation_dto(body(response))


def evaluation_dto(data):
    """평가 실행 응답과 평가 결과 조회(GET evaluations/<id>) 응답은 같은 형식이다."""
    if not isinstance(data, dict) or not isinstance(data.get('consult'), dict):
        raise DeepError(502, 'AI 평가 응답을 확인할 수 없습니다.')
    consult = data['consult']
    contents = [c for c in data.get('contents') or [] if isinstance(c, dict)] if isinstance(data.get('contents'), list) else []
    # v3 topics[] — 문항별 상세 평가·예상 면접 질문·답변. v3 이전 평가본에는 없다. 생성 실패 시 detail=null·answer=''.
    topics = [t for t in data.get('topics') or [] if isinstance(t, dict)] if isinstance(data.get('topics'), list) else []
    by_id = {str(t.get('topic_id')): t for t in topics if t.get('topic_id')}

    def item(index, content):
        topic = by_id.get(str(content.get('topic_id'))) or (topics[index] if not by_id and index < len(topics) else {})
        questions = topic.get('questions') if isinstance(topic.get('questions'), list) else []
        return {'order': content.get('order'), 'topicId': content.get('topic_id'),
                'type': _text_or_empty(topic.get('type')), 'title': _text_or_empty(topic.get('title')),
                'paragraph': content.get('paragraph') or '',
                'advice': parse_advice(content.get('consult_content')),
                'detail': topic.get('detail') if isinstance(topic.get('detail'), str) and topic['detail'].strip() else None,
                'questions': [{'question': q['question'], 'answer': _text_or_empty(q.get('answer'))}
                              for q in questions
                              if isinstance(q, dict) and isinstance(q.get('question'), str) and q['question'].strip()]}

    return {
        'evaluationId': data.get('evaluation_id'), 'cached': data.get('cached') is True,
        'createdAt': data.get('created'),
        'scores': {'consult': _score(consult.get('consult_score')),
                   'spellcheck': _score(consult.get('spellcheck_score')),
                   'human': _score(consult.get('detector'))},
        'wrongWords': _score(consult.get('wrong_words')),
        'items': [item(i, c) for i, c in enumerate(contents)],
    }


def _text_or_empty(value):
    return value.strip() if isinstance(value, str) else ''


def evaluated_cover_ids(user):
    """AI 평가를 받은 적이 있는 내 Deep 자소서 id. 목록 카드의 badge_pen 으로 한 번에 판정한다."""
    response = call(user, 'GET', 'covers')
    if response.status_code != 200:
        raise failure(response)
    data = body(response)
    if not isinstance(data, list):
        raise DeepError(502, 'DeepResume 자소서 목록을 확인할 수 없습니다.')
    return {str(card['id']) for card in data
            if isinstance(card, dict) and card.get('badge_pen') is True and card.get('id')}


def latest_evaluation(user, cover_id):
    """가장 최근 평가본. 없으면 None. stale = 평가 뒤 Deep 자소서 내용이 바뀌었다."""
    response = call(user, 'GET', f'covers/{cover_id}/evaluations')
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise failure(response)
    data = body(response)
    results = data.get('results') if isinstance(data, dict) else None
    if not isinstance(results, list):
        raise DeepError(502, 'AI 평가 목록을 확인할 수 없습니다.')
    latest = next((r for r in results if isinstance(r, dict) and r.get('evaluation_id')), None)  # 최신순
    if latest is None:
        return None
    response = call(user, 'GET', f"evaluations/{latest['evaluation_id']}")
    if response.status_code != 200:
        raise failure(response, {404: (404, '지난 컨설팅 결과를 찾지 못했습니다.')})
    return {**evaluation_dto(body(response)), 'stale': latest.get('stale') is True}


# ── AI 인터뷰(면접 IFRAME) — 영상·결과는 Deep 에만 있다 ───────────────────

def cover_application(user, cover_id):
    """Deep 자소서에 저장된 업종·기업형태·경력. 우리 DB에는 칸이 없다. 없는 값은 빈 문자열."""
    response = call(user, 'GET', f'covers/{cover_id}')
    if response.status_code not in (200, 404):
        raise failure(response)
    data = body(response) if response.status_code == 200 else {}
    if not isinstance(data, dict):
        raise DeepError(502, 'DeepResume 자소서 응답을 확인할 수 없습니다.')
    fields = (('industry', 'industry_type'), ('companyType', 'corporate_type'), ('experience', 'exp_type'))
    return {key: data[field].strip() if isinstance(data.get(field), str) else '' for key, field in fields}


_INTERVIEW_REFUSALS = {
    'origin_not_allowed': (503, '이 사이트 주소가 DeepResume 면접 허용 도메인에 등록되지 않았습니다. 관리자에게 문의해 주세요.'),
    'interview_not_enabled': (503, '학교의 AI 인터뷰 사용 설정이 꺼져 있습니다. 관리자에게 문의해 주세요.'),
    400: (422, 'DeepResume가 면접 정보를 거부했습니다. 입력한 지원 정보를 확인해 주세요.'),
}
_COMPANY_NOT_FOUND = (404, '등록되지 않은 기업입니다. 기업 목록에서 골라 주세요.')


def _launch(response):
    """면접 세션 응답 → (session_id, iframe_url). iframe_url 의 티켓은 60초·1회용이다."""
    data = body(response)
    session_id = data.get('session_id') if isinstance(data, dict) else None
    iframe_url = data.get('iframe_url') if isinstance(data, dict) else None
    if not session_id or not isinstance(iframe_url, str) or not iframe_url.startswith(('https://', 'http://')):
        raise DeepError(502, 'AI 인터뷰 응답을 확인할 수 없습니다.')
    return str(session_id), iframe_url


def create_interview(user, cover_id, info, parent_origin):
    """자소서 기반 면접(면접 시작①) 세션을 만들고 (session_id, iframe_url) 을 돌려준다."""
    response = call(user, 'POST', 'interview/sessions', timeout=30, json={
        'parent_origin': parent_origin, 'interview_info': info, 'cover_id': str(cover_id)})
    if response.status_code != 201:
        raise failure(response, {**_INTERVIEW_REFUSALS,
                                 404: (404, 'DeepResume에서 자소서를 찾지 못했습니다. 자소서를 다시 저장한 뒤 시도해 주세요.')})
    return _launch(response)


def create_direct_interview(user, mode, info, direct, parent_origin):
    """자소서 없이(no_cover)·기업별 질문(company) 면접(면접 시작②, Deep_APII_V2). direct 는 Deep 필드명 그대로의
    직접 입력값(interview_content / company·job_category)이다 — 빈 값은 보내지 않는다."""
    response = call(user, 'POST', 'interview/direct/sessions', timeout=30, json={
        'mode': mode, 'parent_origin': parent_origin, 'interview_info': info,
        **{key: value for key, value in direct.items() if value}})
    if response.status_code != 201:
        raise failure(response, {
            **_INTERVIEW_REFUSALS, 'company_not_found': _COMPANY_NOT_FOUND,
            'question_not_found': (404, '이 기업·직무의 면접 질문이 아직 없습니다. 직무를 「전체」로 바꾸거나 다른 기업을 골라 주세요.')})
    return _launch(response)


def _names(response, field, label):
    if response.status_code != 200:
        raise failure(response, {'company_not_found': _COMPANY_NOT_FOUND})
    data = body(response)
    names = data.get(field) if isinstance(data, dict) else None
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise DeepError(502, f'{label} 응답을 확인할 수 없습니다.')
    return names


def search_companies(user, query, limit=10):
    """기업별 질문이 등록된 기업명 자동완성(앞글자 일치 먼저). 질문이 없는 기업은 나오지 않는다."""
    response = call(user, 'GET', 'interview/companies/search', params={'q': query, 'limit': limit})
    return _names(response, 'companies', '기업 목록')


def job_categories(user, company):
    """선택한 기업의 직무 목록. 등록되지 않은 기업이면 404."""
    response = call(user, 'GET', 'interview/companies/job-categories', params={'company': company})
    return _names(response, 'job_categories', '직무 목록')


def create_result_view(user, parent_origin):
    """응시결과(면접 응시내역) 화면의 iframe_url. 면접 시작과 같은 60초·1회용 티켓이다."""
    response = call(user, 'POST', 'interview/results/sessions', json={'parent_origin': parent_origin})
    if response.status_code != 201:
        raise failure(response, {
            'origin_not_allowed': (503, '이 사이트 주소가 DeepResume 면접 허용 도메인에 등록되지 않았습니다. 관리자에게 문의해 주세요.'),
        })
    data = body(response)
    iframe_url = data.get('iframe_url') if isinstance(data, dict) else None
    if not isinstance(iframe_url, str) or not iframe_url.startswith(('https://', 'http://')):
        raise DeepError(502, 'AI 인터뷰 결과 화면 응답을 확인할 수 없습니다.')
    return iframe_url


def interview_results(user):
    """내 면접 결과 목록(Deep 원본: result_id·title·supportDepartment·created·evaluation). 본인 것만 온다."""
    response = call(user, 'GET', 'interview/results')
    if response.status_code != 200:
        raise failure(response)
    data = body(response)
    if not isinstance(data, list):
        raise DeepError(502, 'AI 인터뷰 결과 목록을 확인할 수 없습니다.')
    return [item for item in data if isinstance(item, dict) and item.get('result_id')]


def interview_result_ids(user):
    """내 면접 결과 id. 화면이 알려 온 종료(result_id)가 정말 본인 결과인지 확인하는 데 쓴다."""
    return {str(item['result_id']) for item in interview_results(user)}


def interview_result(user, result_id):
    """면접 결과 상세(Deep 원본: resultTableData[] 질문별 평가, TotalResultData 종합). 본인 것이 아니면 404."""
    response = call(user, 'GET', f'interview/results/{result_id}')
    if response.status_code != 200:
        raise failure(response, {404: (404, 'AI 인터뷰 결과를 찾을 수 없습니다.')})
    data = body(response)
    if (not isinstance(data, dict) or not isinstance(data.get('resultTableData'), list)
            or not isinstance(data.get('TotalResultData'), dict)):
        raise DeepError(502, 'AI 인터뷰 결과 응답을 확인할 수 없습니다.')
    return data


# ── 컨설턴트 · 컨설팅(Deep_API v8, 2026-12-02 — 0031 amendment 192) ─────────────────
# 컨설턴트 = 우리 진로취업상담사, consultant_id = 사번. 컨설턴트 토큰은 학생 토큰과 서로 통용되지 않아 캐시를 나눈다.

_consultant_tokens = {}   # staff_uid -> (access_token, monotonic expiry)
CONSULT_DONE = '컨설팅 완료'
# 신청 후 7일 안에 컨설팅하지 않으면 Deep 이 자동으로 「반려」로 바꾼다(Deep 측 답변, 2026-12-02 사용자 전달 — 문서에 문자열 없음).
CONSULT_REJECTED = '반려'


def consult_closed(status):
    """Deep 신청 상태 → 우리 신청을 닫을 (status_code, 이력 action). 진행 중(신청 완료·컨설팅 중)이면 None.
    반려 문자열은 문서에 없어 '반려' 포함으로 본다 — 다른 상태에는 이 말이 없다."""
    if status == CONSULT_DONE:
        return 'DONE', 'COMPLETE'
    if CONSULT_REJECTED in (status or ''):
        return 'REJECTED', 'REJECT'
    return None


def consultant_identity(conn, staff_uid):
    row = conn.execute('''SELECT s.profile->>'empNo' AS emp_no,s.profile->>'specialty' AS specialty,
      s.profile->>'scope' AS scope,COALESCE(s.profile->>'displayName',p.name) AS name
      FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE s.intg_uid=%s AND s.role_code='career' ''',
      (staff_uid,)).fetchone()
    number = (row or {}).get('emp_no') or ''
    # Deep 컨설턴트는 학생에게 목록(GET consultants)으로 노출된다 — 진로취업상담사만 가입시킨다(0031 amendment 192).
    if not STUDENT_NO.fullmatch(number):
        raise DeepError(403, '사번이 등록된 진로취업상담사만 DeepResume 컨설턴트로 연결할 수 있습니다.')
    name = (row['name'] or '').strip()
    if not name or len(name) > 25:
        raise DeepError(422, 'DeepResume 컨설턴트 이름(25자 이내)을 확인할 수 없습니다.')
    introduction = ((row['specialty'] or '').strip() or (row['scope'] or '').strip()
                    or '국립창원대학교 진로취업상담사')
    return {'consultant_id': number, 'name': name, 'introduction': introduction,
            'school_code': settings.deep_school_code.lower()}


def _consultant_login(payload):
    headers = {'X-Service-Key': service_key()}
    with client() as session:
        response = send(session, 'POST', 'consultant/auth/login', json=payload, headers=headers)
        if response.status_code == 404:
            # 자동 가입하지 않는 API — 미가입(404 not_registered)일 때만 가입한다.
            response = send(session, 'POST', 'consultant/auth/signup', json=payload, headers=headers)
            if response.status_code == 409:
                response = send(session, 'POST', 'consultant/auth/login', json=payload, headers=headers)
                if response.status_code == 404:
                    raise DeepError(409, '이미 DeepResume에 같은 컨설턴트 정보가 있어 연결하지 못했습니다.')
    if response.status_code not in (200, 201):
        raise failure(response)
    data = body(response)
    token = data.get('access_token') if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise DeepError(502, 'DeepResume 컨설턴트 로그인 응답을 확인할 수 없습니다.')
    lifetime = data.get('expires_in')
    lifetime = lifetime if type(lifetime) is int and lifetime > 0 else 3600
    return token, time.monotonic() + max(lifetime - 120, 30)


def consultant_token_for(staff_uid, refresh=False):
    """상담사를 Deep 컨설턴트로 로그인(처음이면 가입)시킨다. 상담사가 한 번도 로그인하지 않았어도 서비스 키로 된다."""
    key = 'consultant:' + staff_uid
    cached = _consultant_tokens.get(key)
    if cached and not refresh and cached[1] > time.monotonic():
        return cached[0]
    with pool.connection() as conn:
        payload = consultant_identity(conn, staff_uid)
    with _user_lock(key):
        cached = _consultant_tokens.get(key)
        if cached and not refresh and cached[1] > time.monotonic():
            return cached[0]
        _consultant_tokens[key] = _consultant_login(payload)
        return _consultant_tokens[key][0]


def consultant_call(staff_uid, method, path, json=None, timeout=20):
    for attempt in (0, 1):
        token = consultant_token_for(staff_uid, refresh=attempt == 1)
        with client(timeout) as session:
            response = send(session, method, path, json=json, headers={'Authorization': 'Bearer ' + token})
        if response.status_code != 401:
            return response
        _consultant_tokens.pop('consultant:' + staff_uid, None)
    raise DeepError(503, 'DeepResume 컨설턴트 로그인을 확인할 수 없습니다.')


def consultant_id_of(staff_uid):
    with pool.connection() as conn:
        return consultant_identity(conn, staff_uid)['consultant_id']


def _apply_id(value):
    text = str(value) if isinstance(value, (int, str)) and not isinstance(value, bool) else ''
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', text):
        raise DeepError(502, 'DeepResume 컨설팅 신청 응답을 확인할 수 없습니다.')
    return text


def apply_consulting(student, consultant_id, cover_id):
    """학생 토큰으로 컨설팅 신청 → Deep 신청 id. Deep 은 알림·취소가 없고 중복 신청을 막지 않는다."""
    response = call(student, 'POST', 'consulting/applications', timeout=30,
                    json={'consultant_id': consultant_id, 'cover_id': str(cover_id)})
    if response.status_code != 201:
        raise failure(response, {
            'cover_has_no_topic': (422, '내용이 없는 자소서는 컨설팅을 신청할 수 없습니다. 본문을 작성해 저장해 주세요.'),
            'consultant_not_found': (422, '선택한 상담사가 DeepResume 컨설턴트로 연결되지 않았습니다. 잠시 후 다시 시도해 주세요.'),
            404: (404, 'DeepResume에서 자소서를 찾지 못했습니다. 자소서를 다시 저장한 뒤 신청해 주세요.'),
        })
    data = body(response)
    return _apply_id(data.get('id') if isinstance(data, dict) else None)


def _statuses(response):
    if response.status_code != 200:
        raise failure(response)
    data = body(response)
    rows = data.get('results') if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise DeepError(502, 'DeepResume 컨설팅 목록 응답을 확인할 수 없습니다.')
    return {str(row.get('id')): str(row.get('status') or '') for row in rows if isinstance(row, dict)}


def consultant_statuses(staff_uid, timeout=20):
    """받은 신청 {Deep 신청 id: 상태}. 목록 GET 안의 상태 맞추기는 짧은 timeout 으로 부른다."""
    return _statuses(consultant_call(staff_uid, 'GET', 'consultant/applications', timeout=timeout))


def student_statuses(student, timeout=20):
    """내 신청 {Deep 신청 id: 상태}. 목록 GET 안의 상태 맞추기는 짧은 timeout 으로 부른다."""
    return _statuses(call(student, 'GET', 'consulting/applications', timeout=timeout))


_SESSION_REFUSALS = {
    'origin_not_allowed': (503, '이 사이트 주소가 DeepResume 허용 도메인에 등록되지 않았습니다. 관리자에게 문의해 주세요.'),
    'not_workable': (409, 'DeepResume에서 지금 열 수 없는 신청입니다.'),
    'not_done': (409, '컨설팅이 아직 완료되지 않았습니다.'),
    404: (404, 'DeepResume에서 이 컨설팅 신청을 찾지 못했습니다.'),
}


def _iframe(response):
    if response.status_code != 201:
        raise failure(response, _SESSION_REFUSALS)
    data = body(response)
    iframe_url = data.get('iframe_url') if isinstance(data, dict) else None
    if not isinstance(iframe_url, str) or not iframe_url.startswith(('https://', 'http://')):
        raise DeepError(502, 'DeepResume 컨설팅 화면 응답을 확인할 수 없습니다.')
    return iframe_url


def consultant_session(staff_uid, apply_id, parent_origin):
    """컨설턴트 작업 화면 iframe_url(60초·1회용). 완료된 건은 보기만 된다."""
    return _iframe(consultant_call(staff_uid, 'POST', f'consultant/applications/{apply_id}/session',
                                   json={'parent_origin': parent_origin}))


def result_session(student, apply_id, parent_origin):
    """학생 컨설팅 결과 화면 iframe_url(읽기 전용·PDF). 완료 전이면 409."""
    return _iframe(call(student, 'POST', f'consulting/applications/{apply_id}/result-session',
                        json={'parent_origin': parent_origin}))

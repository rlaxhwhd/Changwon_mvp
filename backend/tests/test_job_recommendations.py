"""AI 맞춤채용 외부 추천 API 중계 — 실제 서버는 부르지 않는다. 응답 모양은 2026-12-21 관측값을 가공했다."""
import httpx
import pytest

from app import job_recommendations as reco
from app.settings import settings
from test_api import headers

ROWS = [
    {'title': '생산기술 신입', 'company': '가상정공', 'location': '경남 창원시',
     'role': '["생산관리 사무원(기계", "자동차", "금속)(028502)", "생산기술"]',
     'url': 'https://example.com/a', 'match_quality': '높음'},
    {'title': '설비 보전', 'company': '가상플랜트', 'location': '경기', 'role': '[]',
     'url': 'https://example.com/b', 'match_quality': '낮음'},
    {'title': '링크 없음', 'company': '버림', 'role': '[]', 'url': 'javascript:alert(1)', 'match_quality': '보통'},
]


class Reply:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError('fail', request=httpx.Request('POST', reco.settings.job_reco_api_url), response=None)


@pytest.fixture
def reco_key(tmp_path, monkeypatch):
    key = tmp_path / 'reco_key'
    key.write_text('test-key\n')
    monkeypatch.setattr(settings, 'job_reco_key_file', str(key))
    monkeypatch.setattr(reco, 'employment_gate', lambda conn, uid: {'eligible': True})
    reco._cache.clear()
    yield
    reco._cache.clear()


def test_roles_rejoin_split_parentheses_and_drop_job_codes():
    assert reco._roles(ROWS[0]['role']) == ['생산관리 사무원(기계, 자동차, 금속)', '생산기술']
    assert reco._roles('not json') == ['not json']
    assert reco._roles('[]') == []


def test_student_gets_mapped_items_and_second_call_is_cached(client, reco_key, monkeypatch):
    calls = []

    def fake_post(url, headers, json, timeout, trust_env):
        calls.append((headers, json))
        return Reply({'count': 3, 'items': ROWS})

    monkeypatch.setattr(reco.httpx, 'post', fake_post)
    response = client.get('/api/v1/job-recommendations?hope=생산기술&region=경남', headers=headers('jiwoo'))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['hope'] == '생산기술' and body['region'] == '경남' and body['department']
    # 외부로는 학과·희망 직무·지역만 나간다(학번·이름 없음). 키는 헤더로만.
    assert calls[0][0] == {'X-API-Key': 'test-key'}
    assert set(calls[0][1]) == {'department', 'hope', 'region'}
    assert body['items'][0] == {'title': '생산기술 신입', 'company': '가상정공', 'location': '경남 창원시',
                                'roles': ['생산관리 사무원(기계, 자동차, 금속)', '생산기술'],
                                'url': 'https://example.com/a', 'quality': 'HIGH'}
    assert [i['quality'] for i in body['items']] == ['HIGH', 'LOW']   # javascript: 링크는 버린다
    client.get('/api/v1/job-recommendations?hope=생산기술&region=경남', headers=headers('jiwoo'))
    assert len(calls) == 1


def test_omitted_hope_uses_roadmap_target_role(client, reco_key, monkeypatch):
    sent = []
    monkeypatch.setattr(reco.httpx, 'post', lambda url, headers, json, timeout, trust_env: sent.append(json) or Reply({'items': []}))
    body = client.get('/api/v1/job-recommendations', headers=headers('jiwoo')).json()
    assert sent[0]['hope'] == body['targetRole'] == body['hope']
    assert sent[0]['region'] == ''


def test_staff_gate_and_provider_errors(client, reco_key, monkeypatch):
    assert client.get('/api/v1/job-recommendations', headers=headers('career_kim')).status_code == 403
    monkeypatch.setattr(reco.httpx, 'post', lambda *a, **k: Reply({'detail': 'Invalid API Key'}, 401))
    assert client.get('/api/v1/job-recommendations?hope=a', headers=headers('jiwoo')).status_code == 503
    monkeypatch.setattr(reco, 'employment_gate', lambda conn, uid: {'eligible': False})
    assert client.get('/api/v1/job-recommendations?hope=b', headers=headers('jiwoo')).status_code == 403

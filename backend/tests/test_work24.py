"""고용24 채용정보(210L01) 중계 — 실제 고용24는 부르지 않는다. 응답 모양은 2026-12-09 관측값을 가공했다."""
import httpx
import pytest

from app import work24
from app.settings import settings
from test_api import headers

LIST_XML = '''<?xml version="1.0" encoding="UTF-8"?><wantedRoot><total>2</total><startPage>1</startPage><display>10</display>
<wanted><wantedAuthNo>K000000000000001</wantedAuthNo><company>가상기계</company><indTpNm>기계 제조업</indTpNm>
<title>설계 신입 모집</title><salTpNm>연봉</salTpNm><sal>3000만원</sal><region>경남 창원시 의창구</region>
<minEdubg>대졸(4년)</minEdubg><career>신입</career><regDt>26-12-09</regDt><closeDt>26-12-31</closeDt>
<wantedInfoUrl>https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do?wantedAuthNo=K000000000000001&amp;infoTypeCd=VALIDATION</wantedInfoUrl></wanted>
<wanted><wantedAuthNo>K000000000000002</wantedAuthNo><company>가상물류</company><title>물류 관리</title></wanted></wantedRoot>'''


class Reply:
    def __init__(self, text, status=200):
        self.text = text
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError('fail', request=httpx.Request('GET', work24.LIST_URL), response=None)


@pytest.fixture
def work24_key(tmp_path, monkeypatch):
    key = tmp_path / 'work24_key'
    key.write_text('test-key\n')
    monkeypatch.setattr(settings, 'work24_job_key_file', str(key))
    work24._cache.clear()
    yield
    work24._cache.clear()


def test_list_maps_xml_and_caches(client, work24_key, monkeypatch):
    calls = []

    def fake_get(url, params, timeout):
        calls.append(params)
        return Reply(LIST_XML)

    monkeypatch.setattr(work24.httpx, 'get', fake_get)
    query = '/api/v1/plus/work24/jobs?page=1&size=10&region=48000&keyword=설계'
    response = client.get(query, headers=headers(''))
    assert response.status_code == 200
    body = response.json()
    assert body['total'] == 2 and body['page'] == 1 and body['size'] == 10
    first = body['items'][0]
    assert first == {
        'id': 'K000000000000001', 'company': '가상기계', 'title': '설계 신입 모집', 'industry': '기계 제조업',
        'salaryType': '연봉', 'salary': '3000만원', 'region': '경남 창원시 의창구', 'education': '대졸(4년)',
        'career': '신입', 'registeredAt': '26-12-09', 'closesAt': '26-12-31',
        'url': 'https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do?wantedAuthNo=K000000000000001&infoTypeCd=VALIDATION',
    }
    assert body['items'][1]['salary'] == '' and body['items'][1]['url'] == ''
    assert calls[0]['authKey'] == 'test-key' and calls[0]['region'] == '48000' and calls[0]['keyword'] == '설계'
    # 같은 조건은 캐시에서 — 고용24를 다시 부르지 않는다.
    assert client.get(query, headers=headers('')).json() == body
    assert len(calls) == 1


def test_nationwide_omits_region(client, work24_key, monkeypatch):
    calls = []
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: calls.append(params) or Reply(LIST_XML))
    assert client.get('/api/v1/plus/work24/jobs?region=', headers=headers('')).status_code == 200
    assert 'region' not in calls[0] and 'keyword' not in calls[0]


def test_rejects_unknown_region_and_missing_token(client, work24_key):
    assert client.get('/api/v1/plus/work24/jobs?region=99999', headers=headers('')).status_code == 422
    assert client.get('/api/v1/plus/work24/jobs').status_code == 401


def test_upstream_errors(client, work24_key, monkeypatch):
    error_xml = "<?xml version='1.0' encoding='UTF-8'?><GO24><error>신청하신 OpenApi 서비스가 존재하지 않습니다</error></GO24>"
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: Reply(error_xml))
    response = client.get('/api/v1/plus/work24/jobs?page=2', headers=headers(''))
    assert response.status_code == 502 and '존재하지 않습니다' in response.json()['detail']

    def unreachable(url, params, timeout):
        raise httpx.ConnectError('down')

    monkeypatch.setattr(work24.httpx, 'get', unreachable)
    assert client.get('/api/v1/plus/work24/jobs?page=3', headers=headers('')).status_code == 502


def test_missing_key_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, 'work24_job_key_file', None)
    work24._cache.clear()
    assert client.get('/api/v1/plus/work24/jobs?page=4', headers=headers('')).status_code == 503

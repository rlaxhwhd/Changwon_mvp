"""고용24 공채속보(210L21·210D21) 중계 — 실제 고용24는 부르지 않는다. 응답 모양은 2026-12-10 관측값을 가공했다."""
import httpx
import pytest

from app import work24
from app.settings import settings
from test_api import headers

LIST_XML = '''<?xml version="1.0" encoding="UTF-8"?><dhsOpenEmpInfoList><total>2</total><startPage>1</startPage><display>10</display>
<dhsOpenEmpInfo><empSeqno>100001</empSeqno><empWantedTitle>설계 신입 모집</empWantedTitle><empBusiNm>가상기계</empBusiNm>
<coClcdNm>중견기업</coClcdNm><empWantedStdt>20261207</empWantedStdt><empWantedEndt>20261220</empWantedEndt>
<empWantedTypeNm>정규직|기간제</empWantedTypeNm><regLogImgNm>http://www.work.go.kr/framework/filedownload/getImage.do?filePathName=abc%3D</regLogImgNm>
<empWantedHomepgDetail>https://example.com/apply</empWantedHomepgDetail><empWantedMobileUrl></empWantedMobileUrl></dhsOpenEmpInfo>
<dhsOpenEmpInfo><empSeqno>100002</empSeqno><empWantedTitle>물류 관리</empWantedTitle><empBusiNm>가상물류</empBusiNm></dhsOpenEmpInfo>
</dhsOpenEmpInfoList>'''

DETAIL_XML = '''<?xml version="1.0" encoding="UTF-8"?><dhsOpenEmpInfoDetailRoot><empSeqno>100001</empSeqno>
<empWantedTitle>설계 신입 모집</empWantedTitle><empBusiNm>가상기계</empBusiNm><coClcdNm>중견기업</coClcdNm>
<empWantedStdt>20261207</empWantedStdt><empWantedEndt>20261220</empWantedEndt><empWantedHomepg>https://example.com</empWantedHomepg>
<empWantedHomepgDetail>https://example.com/apply</empWantedHomepgDetail><empWantedMobileUrl></empWantedMobileUrl>
<regLogImgNm></regLogImgNm><empWantedTypeNm>정규직</empWantedTypeNm>
<empSelfintroList><empSelsListInfo><selfintroQstCont></selfintroQstCont></empSelsListInfo></empSelfintroList>
<empSelsList><empSelsListInfo><selsNm>서류전형</selsNm><selsSchdCont></selsSchdCont><selsCont></selsCont><selsMemoCont></selsMemoCont></empSelsListInfo>
<empSelsListInfo><selsNm>면접전형</selsNm><selsSchdCont>12월</selsSchdCont><selsCont>대면</selsCont><selsMemoCont></selsMemoCont></empSelsListInfo></empSelsList>
<empRecrList><empRecrListInfo><empRecrNm>설계팀</empRecrNm><jobCont>- 기계 설계&#xd;
- 도면 관리</jobCont><empWantedCareerNm>신입</empWantedCareerNm><empWantedEduNm>대졸(4)</empWantedEduNm><sptCertEtc>- 기계 전공</sptCertEtc>
<recrPsncnt>0</recrPsncnt><empRecrMemoCont></empRecrMemoCont><workRegionNm>창원</workRegionNm></empRecrListInfo></empRecrList>
<empJobsList><empJobsListInfo><jobsCd>028406</jobsCd><jobsCdKorNm>기계 설계 기술자</jobsCdKorNm></empJobsListInfo></empJobsList>
<empnRecrSummaryCont></empnRecrSummaryCont><recrCommCont>공통</recrCommCont><empSubmitDocCont></empSubmitDocCont>
<empRcptMthdCont>- 온라인 지원</empRcptMthdCont><empAcptPsnAnncCont></empAcptPsnAnncCont><inqryCont>- 인사팀</inqryCont>
<empnEtcCont></empnEtcCont></dhsOpenEmpInfoDetailRoot>'''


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
        calls.append((url, params))
        return Reply(LIST_XML)

    monkeypatch.setattr(work24.httpx, 'get', fake_get)
    query = '/api/v1/plus/work24/jobs?page=1&size=10&companyType=40&wantedType=10&keyword=설계'
    response = client.get(query, headers=headers(''))
    assert response.status_code == 200
    body = response.json()
    assert body['total'] == 2 and body['page'] == 1 and body['size'] == 10
    assert body['items'][0] == {
        'id': '100001', 'title': '설계 신입 모집', 'company': '가상기계', 'companyType': '중견기업',
        'startsAt': '20261207', 'endsAt': '20261220', 'employmentType': '정규직|기간제',
        # 로고는 https 로 바꿔 준다(혼합 콘텐츠).
        'logoUrl': 'https://www.work.go.kr/framework/filedownload/getImage.do?filePathName=abc%3D',
        'applyUrl': 'https://example.com/apply', 'mobileApplyUrl': '',
    }
    assert body['items'][1]['logoUrl'] == '' and body['items'][1]['companyType'] == ''
    url, params = calls[0]
    assert url == work24.LIST_URL and params['authKey'] == 'test-key' and params['callTp'] == 'L'
    assert params['coClcd'] == '40' and params['empWantedTypeCd'] == '10' and params['empWantedTitle'] == '설계'
    # 같은 조건은 캐시에서 — 고용24를 다시 부르지 않는다.
    assert client.get(query, headers=headers('')).json() == body
    assert len(calls) == 1


def test_list_without_filters_omits_params(client, work24_key, monkeypatch):
    calls = []
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: calls.append(params) or Reply(LIST_XML))
    assert client.get('/api/v1/plus/work24/jobs', headers=headers('')).status_code == 200
    assert not {'coClcd', 'empWantedTypeCd', 'empWantedTitle'} & set(calls[0])


def test_detail_maps_nested_lists(client, work24_key, monkeypatch):
    calls = []
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: calls.append((url, params)) or Reply(DETAIL_XML))
    response = client.get('/api/v1/plus/work24/jobs/100001', headers=headers(''))
    assert response.status_code == 200
    body = response.json()
    assert calls[0][0] == work24.DETAIL_URL and calls[0][1]['empSeqno'] == '100001' and calls[0][1]['callTp'] == 'D'
    assert body['homepage'] == 'https://example.com' and body['receiptMethod'] == '- 온라인 지원'
    assert body['questions'] == []
    assert [s['name'] for s in body['steps']] == ['서류전형', '면접전형'] and body['steps'][1]['schedule'] == '12월'
    assert body['jobs'] == ['기계 설계 기술자(028406)']
    assert body['recruits'][0]['duty'] == '- 기계 설계\n- 도면 관리' and body['recruits'][0]['region'] == '창원'


def test_rejects_bad_input_and_missing_token(client, work24_key):
    assert client.get('/api/v1/plus/work24/jobs?companyType=99', headers=headers('')).status_code == 422
    assert client.get('/api/v1/plus/work24/jobs?wantedType=99', headers=headers('')).status_code == 422
    assert client.get('/api/v1/plus/work24/jobs/abc', headers=headers('')).status_code == 422
    assert client.get('/api/v1/plus/work24/jobs').status_code == 401


def test_upstream_errors(client, work24_key, monkeypatch):
    error_xml = "<?xml version='1.0' encoding='UTF-8'?><GO24><error>신청하신 OpenApi 서비스가 존재하지 않습니다</error></GO24>"
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: Reply(error_xml))
    response = client.get('/api/v1/plus/work24/jobs?page=2', headers=headers(''))
    assert response.status_code == 502 and '존재하지 않습니다' in response.json()['detail']

    empty = '<?xml version="1.0" encoding="UTF-8"?><dhsOpenEmpInfoDetailRoot><empSeqno></empSeqno></dhsOpenEmpInfoDetailRoot>'
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: Reply(empty))
    assert client.get('/api/v1/plus/work24/jobs/999', headers=headers('')).status_code == 404

    def unreachable(url, params, timeout):
        raise httpx.ConnectError('down')

    monkeypatch.setattr(work24.httpx, 'get', unreachable)
    assert client.get('/api/v1/plus/work24/jobs?page=3', headers=headers('')).status_code == 502


def test_missing_key_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, 'work24_job_key_file', None)
    work24._cache.clear()
    assert client.get('/api/v1/plus/work24/jobs?page=4', headers=headers('')).status_code == 503


EVENTS_XML = '''<?xml version="1.0" encoding="UTF-8"?><empEvList><total>1</total><startPage>1</startPage><display>10</display>
<empEvent><areaCd>52</areaCd><area>부산/경남 지역</area><eventNo>40001</eventNo><eventNm>가상 채용박람회</eventNm>
<eventTerm>2026-12-16 ~ 2026-12-16</eventTerm><startDt>2026-12-16</startDt></empEvent></empEvList>'''

EVENT_XML = '''<?xml version="1.0" encoding="UTF-8"?><empEventDtl><eventNm>가상 채용박람회</eventNm>
<eventTerm>2026-12-16 ~ 2026-12-16 (10:00 ~ 16:00)</eventTerm><eventPlc>창원컨벤션센터</eventPlc>
<joinCoWantedInfo>참여기업 10곳
현장 면접</joinCoWantedInfo><subMatter></subMatter><inqTelNo>055-000-0000</inqTelNo><fax>--</fax>
<charger>담당자</charger><email>job@example.com</email><visitPath></visitPath></empEventDtl>'''


def test_events_list_and_detail(client, work24_key, monkeypatch):
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params))
        return Reply(EVENTS_XML if url == work24.EVENT_LIST_URL else EVENT_XML)

    monkeypatch.setattr(work24.httpx, 'get', fake_get)
    body = client.get('/api/v1/plus/work24/events?area=52', headers=headers('')).json()
    assert body['total'] == 1 and body['page'] == 1 and body['size'] == 10
    assert body['items'][0] == {'id': '40001', 'areaCode': '52', 'area': '부산/경남 지역', 'title': '가상 채용박람회',
                                'term': '2026-12-16 ~ 2026-12-16', 'startsAt': '2026-12-16'}
    assert calls[0][0] == work24.EVENT_LIST_URL and calls[0][1]['areaCd'] == '52'

    detail = client.get('/api/v1/plus/work24/events/52/40001', headers=headers('')).json()
    assert calls[1][0] == work24.EVENT_DETAIL_URL and calls[1][1]['eventNo'] == '40001' and calls[1][1]['areaCd'] == '52'
    assert detail['place'] == '창원컨벤션센터' and detail['companies'] == '참여기업 10곳\n현장 면접' and detail['phone'] == '055-000-0000'


def test_events_reject_bad_input_and_missing(client, work24_key, monkeypatch):
    assert client.get('/api/v1/plus/work24/events?area=99', headers=headers('')).status_code == 422
    assert client.get('/api/v1/plus/work24/events/99/1', headers=headers('')).status_code == 422
    missing = ('<?xml version="1.0" encoding="UTF-8"?><empEventDtl><message>정보가 존재하지 않습니다.</message>'
               '<messageCd>006</messageCd></empEventDtl>')
    monkeypatch.setattr(work24.httpx, 'get', lambda url, params, timeout: Reply(missing))
    response = client.get('/api/v1/plus/work24/events/51/1', headers=headers(''))
    assert response.status_code == 404 and '존재하지 않습니다' in response.json()['detail']

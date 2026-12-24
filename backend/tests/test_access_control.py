"""시스템 관리 — 권한 부여·회수, 접속·업무접근 기록, 관리자 IP (2026-12-18, 213)."""
import pytest
from app.db import pool
from app.xlsx_export import read_workbook
from test_api import headers

ADMIN = headers('system-admin')


def uid(alias):
    with pool.connection() as conn:
        return conn.execute('SELECT intg_uid FROM dc.person WHERE alias=%s', (alias,)).fetchone()['intg_uid']


def test_admin_role_grant_makes_counselor_switchable_and_is_audited(client):
    """권한관리 — 상담사에게 시스템관리자를 주면 /metadata 가 전환 버튼을 열고, 회수하면 닫힌다. 이력에 IP·사유가 남는다."""
    counselor = uid('career_kim')
    url = f'/api/v1/system/auth-users/{counselor}/roles/AUTH0006'
    assert client.get('/api/v1/metadata', headers=headers('career_kim')).json()['administrator'] is False
    # 관리자가 아니면 부여할 수 없다.
    assert client.put(url, headers=headers('career_kim'), json={'reason': 'self'}).status_code == 403
    # 신분 역할(교수·조교)은 여기서 부여하지 않는다. 상담사는 228 부터 부여 역할이다(현행 AUTH0012).
    assert client.put(f'/api/v1/system/auth-users/{counselor}/roles/professor', headers=ADMIN, json={'reason': 'x'}).status_code == 422
    try:
        granted = client.put(url, headers=ADMIN, json={})  # 부여는 사유 없이 바로 된다
        assert granted.status_code == 200, granted.text
        assert granted.json()['action'] == 'GRANT'
        meta = client.get('/api/v1/metadata', headers=headers('career_kim')).json()
        assert meta['administrator'] is True
        codes = {m['menu_code'] for m in meta['menus']}
        assert {'system', 'counsel'} <= codes  # 관리자·상담사 메뉴를 함께 받는다(화면이 한쪽씩 보여 준다)
        # 겸직자는 관리자 API 를 쓸 수 있다.
        assert client.get('/api/v1/system/auth-groups', headers=headers('career_kim')).status_code == 200
        extended = client.put(url, headers=ADMIN, json={'reason': '기간 지정', 'validTo': '2099-12-31'})
        assert extended.json()['action'] == 'EXTEND'
        person = client.get(f'/api/v1/system/auth-users/{counselor}', headers=ADMIN).json()
        assert next(g for g in person['grants'] if g['role_code'] == 'AUTH0006')['active'] is True
        members = client.get('/api/v1/system/auth-groups/AUTH0006/members', headers=ADMIN).json()
        assert any(m['person_uid'] == counselor and m['active'] for m in members['items'])
    finally:
        revoked = client.post(f'{url}/revoke', headers=ADMIN, json={'reason': '담당 종료'})
        assert revoked.status_code == 200, revoked.text
    assert client.get('/api/v1/metadata', headers=headers('career_kim')).json()['administrator'] is False
    assert client.post(f'{url}/revoke', headers=ADMIN, json={'reason': '두 번'}).status_code == 409
    events = client.get('/api/v1/system/auth-events', headers=ADMIN, params={'q': 'career_kim'}).json()['items']
    assert [e['action'] for e in events[:3]] == ['REVOKE', 'EXTEND', 'GRANT']
    assert [e['reason'] for e in events[:3]] == ['담당 종료', '기간 지정', '']


def test_own_admin_role_cannot_be_revoked(client):
    admin = uid('system-admin')
    result = client.post(f'/api/v1/system/auth-users/{admin}/roles/AUTH0006/revoke', headers=ADMIN, json={'reason': 'x'})
    assert result.status_code == 422 and '자기 자신' in result.json()['detail']


def test_access_log_once_per_session_and_listed(client):
    """사용자 접속이력 — 같은 사람·포털은 30분 안에 한 번, 기기·이전 사이트·구분·IP 가 남는다."""
    person = uid('career_kim')
    with pool.connection() as conn:
        before = conn.execute('SELECT count(*) AS n FROM dc.access_log WHERE person_uid=%s', (person,)).fetchone()['n']
    mobile = {**headers('career_kim'), 'User-Agent': 'Mozilla/5.0 (iPhone)', 'X-Forwarded-For': '203.0.113.9'}
    body = {'portal': 'admin', 'referrer': 'https://www.changwon.ac.kr/portal/main.do'}
    assert client.post('/api/v1/access-log', headers=mobile, json=body).status_code == 204
    assert client.post('/api/v1/access-log', headers=mobile, json=body).status_code == 204
    with pool.connection() as conn:
        rows = conn.execute('''SELECT user_group,device,referrer_host,host(ip) AS ip FROM dc.access_log
          WHERE person_uid=%s ORDER BY id DESC''', (person,)).fetchall()
    assert len(rows) == before + 1
    assert rows[0] == {'user_group': 'career', 'device': 'MOBILE', 'referrer_host': 'www.changwon.ac.kr', 'ip': '203.0.113.9'}
    listed = client.get('/api/v1/system/access-logs', headers=ADMIN, params={'group': 'career', 'q': 'career_kim'}).json()
    assert listed['totalCount'] >= 1 and listed['items'][0]['device'] == 'MOBILE'
    paths = client.get('/api/v1/system/access-paths', headers=ADMIN).json()
    assert any(s['source'] == 'www.changwon.ac.kr' and s['user_group'] == 'career' for s in paths['sources'])
    stats = client.get('/api/v1/system/access-stats', headers=ADMIN).json()
    assert any(s['user_group'] == 'career' and s['n'] >= 1 for s in stats['staff'])
    # 1년보다 긴 구간은 거부한다(총계가 표 전체를 훑지 않게).
    assert client.get('/api/v1/system/access-logs', headers=ADMIN, params={'start': '2020-01-01', 'end': '2026-12-18'}).status_code == 422


def test_work_access_resolves_deepest_menu_and_target(client):
    """업무접근 현황 — 상위·하위 메뉴가 같은 경로면 하위 메뉴로 남기고, 학생 상세는 조회 대상을 남긴다. 쿼리스트링은 받지 않는다."""
    h = headers('system-admin')
    assert client.post('/api/v1/work-access', headers=h, json={'path': '/companies/postings'}).status_code == 204
    assert client.post('/api/v1/work-access', headers=h, json={'path': '/companies/postings'}).status_code == 204
    assert client.post('/api/v1/work-access', headers=h, json={'path': '/system/menus?q=name'}).status_code == 422
    assert client.post('/api/v1/work-access', headers=headers('career_kim'),
                       json={'path': '/students/jiwoo', 'targetUid': 'jiwoo'}).status_code == 204
    with pool.connection() as conn:
        rows = conn.execute('''SELECT menu_code FROM dc.work_access_log WHERE staff_uid=%s AND path='/companies/postings' ''',
                            (uid('system-admin'),)).fetchall()
        target = conn.execute('''SELECT target_uid FROM dc.work_access_log WHERE staff_uid=%s AND path='/students/jiwoo'
          ORDER BY id DESC LIMIT 1''', (uid('career_kim'),)).fetchone()
    assert [r['menu_code'] for r in rows] == ['adm-companies.jobs.postings']
    assert target['target_uid'] == uid('jiwoo')
    listed = client.get('/api/v1/system/work-access', headers=ADMIN, params={'q': '채용공고'}).json()
    assert listed['items'][0]['menu_label'] == '채용정보 > 채용공고 관리'
    viewed = client.get('/api/v1/system/work-access', headers=ADMIN, params={'group': 'career'}).json()['items']
    assert any(row['target_alias'] == 'jiwoo' and row['target_views'] >= 1 for row in viewed)


def test_student_detail_view_records_target_and_counts(client):
    """학생 상세 API 를 연 1회 = 대상 1행(현행 SY_PRIVACY_LOG R 행). 경로는 상세를 띄운 화면(Referer),
    10초 안 재조회는 한 번, 검색어로 조회대상을 찾는다. 학생 본인 조회는 남기지 않는다.
    대상은 changwon — 바로 앞 시험이 jiwoo 를 방금 기록해 10초 묶음에 걸리지 않게 한다."""
    staff, target = uid('career_kim'), uid('changwon')

    def views():
        with pool.connection() as conn:
            return conn.execute('''SELECT path,menu_code FROM dc.work_access_log WHERE staff_uid=%s AND target_uid=%s
              ORDER BY id DESC''', (staff, target)).fetchall()
    before = len(views())
    opened = {**headers('career_kim'), 'Referer': 'http://localhost:8080/admin/counsel/requests?tab=1'}
    assert client.get('/api/v1/academic-students/changwon', headers=opened, params={'optional': 'true'}).status_code == 200
    assert client.get('/api/v1/academic-students/changwon', headers=opened, params={'optional': 'true'}).status_code == 200
    rows = views()
    assert len(rows) == before + 1
    assert rows[0]['path'] == '/counsel/requests'  # 쿼리스트링 없이 부모 화면 경로
    client.get('/api/v1/academic-students/changwon', headers=headers('changwon'), params={'optional': 'true'})
    with pool.connection() as conn:
        own = conn.execute('SELECT count(*) AS n FROM dc.work_access_log WHERE staff_uid=%s', (target,)).fetchone()['n']
    assert own == 0
    found = client.get('/api/v1/system/work-access', headers=ADMIN, params={'q': 'changwon', 'group': 'career'}).json()['items']
    assert any(r['target_alias'] == 'changwon' and r['target_views'] >= 1 for r in found)


def test_access_logs_are_append_only():
    with pool.connection() as conn:
        for table in ('dc.access_log', 'dc.work_access_log'):
            with pytest.raises(Exception, match='append-only'):
                with conn.transaction():
                    conn.execute(f'DELETE FROM {table}')


def test_admin_ip_allow_list_blocks_other_ips_and_guards_lockout(client):
    """관리자 IP관리 — 허용 목록이 있으면 다른 IP 의 관리자 요청은 막는다. 지금 IP 를 막는 저장은 거부한다."""
    here = {**ADMIN, 'X-Forwarded-For': '198.51.100.7'}
    elsewhere = {**ADMIN, 'X-Forwarded-For': '192.0.2.50'}
    url = '/api/v1/system/admin-ips/new'
    locked_out = client.put(url, headers=here, json={'expectedVersion': 0, 'reason': '사무실', 'ipRange': '10.0.0.0/8'})
    assert locked_out.status_code == 422 and '198.51.100.7' in locked_out.json()['detail']
    assert client.put(url, headers=here, json={'expectedVersion': 0, 'reason': 'x', 'ipRange': 'not-an-ip'}).status_code == 422
    saved = client.put(url, headers=here, json={'expectedVersion': 0, 'reason': '사무실', 'ipRange': '198.51.100.0/24', 'memo': '본관'})
    assert saved.status_code == 200, saved.text
    item = saved.json()
    try:
        assert client.get('/api/v1/system/admin-ips', headers=here).json()['currentIp'] == '198.51.100.7'
        blocked = client.get('/api/v1/system/auth-groups', headers=elsewhere)
        assert blocked.status_code == 403 and 'IP' in blocked.json()['detail']
        # 일반 교직원 API 는 IP 목록과 무관하다.
        assert client.get('/api/v1/metadata', headers={**headers('career_kim'), 'X-Forwarded-For': '192.0.2.50'}).status_code == 200
        assert client.put(f"/api/v1/system/admin-ips/{item['id']}", headers=here,
                          json={'expectedVersion': 0, 'reason': '옛 버전', 'ipRange': '198.51.100.0/24'}).status_code == 409
    finally:
        off = client.put(f"/api/v1/system/admin-ips/{item['id']}", headers=here,
                         json={'expectedVersion': item['version'], 'reason': '시험 종료', 'ipRange': item['ip_range'], 'isActive': False})
        assert off.status_code == 200, off.text
    assert client.get('/api/v1/system/auth-groups', headers=elsewhere).status_code == 200
    with pool.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM dc.admin_event WHERE entity='admin_ip_allow' AND entity_id=%s",
                            (str(item['id']),)).fetchone()['n'] == 2


def test_excel_exports_follow_filters_and_are_logged(client):
    """엑셀다운로드(2026-12-18) — 화면 조건 그대로 xlsx 를 내려주고, 내려받은 사실은 업무접근 현황에 남는다."""
    client.post('/api/v1/access-log', headers={**headers('career_kim'), 'X-Forwarded-For': '203.0.113.10'}, json={'portal': 'admin'})
    for path, first in (('/api/v1/system/access-logs/export', '구분'), ('/api/v1/system/work-access/export', '구분'),
                        ('/api/v1/system/auth-events/export', '변경자')):
        response = client.get(path, headers=ADMIN)
        assert response.status_code == 200, response.text
        assert response.headers['content-type'].startswith('application/vnd.openxmlformats')
        assert read_workbook(response.content)[0][0][0] == first
    rows = read_workbook(client.get('/api/v1/system/access-logs/export', headers=ADMIN, params={'group': 'career'}).content)[0][1:]
    assert rows and all(row[0] == '진로·취업 상담사' for row in rows)
    assert client.get('/api/v1/system/access-logs/export', headers=headers('career_kim')).status_code == 403
    logged = client.get('/api/v1/system/work-access', headers=ADMIN, params={'q': '엑셀 다운로드'}).json()['items']
    assert {'사용자 접속이력 · 엑셀 다운로드', '업무접근 현황 · 엑셀 다운로드', '권한변경이력 · 엑셀 다운로드'} <= {
        row['menu_label'].split(' > ')[-1] for row in logged}


def test_logs_expire_after_one_year():
    """보존기간 1년(214) — 지난 행만 지울 수 있고 정리 함수가 지운다. 1년 안의 행은 여전히 못 지운다."""
    person = uid('career_kim')
    insert = '''INSERT INTO dc.access_log(person_uid,portal,user_group,device,accessed_at)
      VALUES(%s,'admin','career','PC',now()-%s::interval) RETURNING id'''
    with pool.connection() as conn:
        old = conn.execute(insert, (person, '400 days')).fetchone()['id']
        recent = conn.execute(insert, (person, '300 days')).fetchone()['id']
    with pool.connection() as conn:
        assert conn.execute('SELECT dc.purge_expired_access_logs(1000) AS n').fetchone()['n'] >= 1
        assert not conn.execute('SELECT 1 FROM dc.access_log WHERE id=%s', (old,)).fetchone()
        assert conn.execute('SELECT 1 FROM dc.access_log WHERE id=%s', (recent,)).fetchone()
        with pytest.raises(Exception, match='append-only'):
            with conn.transaction():
                conn.execute('DELETE FROM dc.access_log WHERE id=%s', (recent,))

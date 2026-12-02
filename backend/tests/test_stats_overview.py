"""통계 현황 대시보드(/stats/overview) — 상담사만, 영역·범위별 응답 형식, 범위·역할 격리. *_test DB 에서만 돈다."""
from uuid import uuid4

import pytest

from academic_test_support import add_academic_user
from test_api import headers
from test_counsel_dashboard import db  # noqa: F401

AREAS = ('diagnosis', 'counsel', 'roadmap', 'program', 'job')
RANGE = {'from': '2026-01-01', 'to': '2026-12-31'}


def overview(client, who, **params):
    return client.get('/api/v1/stats/overview', params={**RANGE, **params}, headers=headers(who))


def test_only_counselors_may_read(client):
    assert overview(client, 'chaewon', area='counsel').status_code == 403
    assert overview(client, 'career_kim', area='counsel').status_code == 200


@pytest.mark.parametrize('area', AREAS)
def test_every_area_returns_kpis_and_month_series(client, area):
    body = overview(client, 'career_kim', area=area, scope='all').json()
    assert body['area'] == area and body['scope'] == 'all' and body['role'] == 'career'
    assert body['population'] == body['pipeline']['students'] >= 0
    assert [s['key'] for s in body['pipeline']['stages']] == ['diagnosis', 'counsel', 'roadmap', 'program', 'job']
    data = body['data']
    assert isinstance(data['kpis'], dict) and data['kpis']
    monthly = data['byMonth'] if 'byMonth' in data else data['applicationsByMonth']
    assert monthly['months'][0] == '2026-01' and monthly['months'][-1] == '2026-12'
    assert all(len(s['values']) == 12 for s in monthly['series'])


def test_program_funnel_branches_after_selection(client):
    funnel = overview(client, 'career_kim', area='program', scope='all').json()['data']['funnel']
    assert [s['key'] for s in funnel] == ['applied', 'selected', 'completed', 'notCompleted']
    by = {s['key']: s['count'] for s in funnel}
    assert by['completed'] + by['notCompleted'] <= by['applied']


def test_all_is_the_academic_enrolled_population(client, db):
    # 0032: 전체(all) 모집단 = 학사 재학생(KPI 와 같은 기준, 로그인 여부 무관). 개인(mine)은 그대로 로그인 학생 범위.
    # 휴학·졸업 상태의 로그인 학생은 mine 에만 있을 수 있으므로 「mine ⊆ all」은 불변식이 아니다.
    keys = {'refDate', 'role', 'scope', 'area', 'filters', 'population', 'pipeline', 'data'}
    mine_before = overview(client, 'career_kim', area='counsel', scope='mine').json()
    suffix = uuid4().hex[:12]
    add_academic_user(db, 'pop-in-' + suffix, usr_nm='Population test', hofc_sta_cd='0001', stu_schgr='2')
    on_leave = 'pop-lv-' + suffix
    add_academic_user(db, on_leave, usr_nm='Population test', hofc_sta_cd='0002', stu_schgr='2')
    db.execute("INSERT INTO dc.person(intg_uid,alias,name,kind,source) VALUES(%s,%s,'Population test','STUDENT','local')",
               (on_leave, on_leave))
    db.execute("INSERT INTO dc.student(intg_uid,student_no,major_label,grade) VALUES(%s,%s,'Population',2)",
               (on_leave, on_leave))
    enrolled = db.execute("SELECT count(*) AS n FROM dc.student_login_source WHERE hofc_sta_cd='0001'").fetchone()['n']
    everyone = overview(client, 'career_kim', area='counsel', scope='all').json()
    assert set(everyone) == keys and isinstance(everyone['population'], int)
    assert everyone['population'] == everyone['pipeline']['students'] == enrolled >= 1
    assert overview(client, 'career_kim', area='counsel', scope='all', grade=2).json()['population'] == db.execute(
        "SELECT count(*) AS n FROM dc.student_login_source WHERE hofc_sta_cd='0001' AND stu_schgr='2'").fetchone()['n']
    mine = overview(client, 'career_kim', area='counsel', scope='mine').json()
    assert set(mine) == keys and mine['population'] == mine_before['population']


def test_roles_see_only_their_counsel_kind(client):
    # 심리상담사와 진로취업상담사는 서로의 상담을 보지 않는다(counsel.visibility 와 같은 경계).
    wide = {'from': '2020-01-01', 'to': '2022-12-31'}
    psych = overview(client, 'psych_lee', area='counsel', scope='all', **wide).json()
    career = overview(client, 'career_kim', area='counsel', scope='all', **wide).json()
    assert psych['role'] == 'psych' and career['role'] == 'career'
    assert all(b['key'] == '심리' for b in psych['data']['byKind'])
    assert all(b['key'] != '심리' for b in career['data']['byKind'])


def test_rejects_bad_parameters(client):
    assert overview(client, 'career_kim', area='nope').status_code == 422
    assert overview(client, 'career_kim', area='counsel', scope='team').status_code == 422
    assert client.get('/api/v1/stats/overview', params={'area': 'counsel', 'from': '2026-05-01', 'to': '2026-04-01'},
                      headers=headers('career_kim')).status_code == 422
    assert overview(client, 'career_kim', area='counsel', type='T9').status_code == 422

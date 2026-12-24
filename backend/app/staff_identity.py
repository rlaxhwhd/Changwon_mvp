"""학사 재직 교직원 → 드림캐치 교직원(2026-12-23 사용자 확정, 228).

현행처럼 신분(USER_TY_CD)이 역할을 정한다: 교원=교수, 조교=조교. 상담사(진로·심리)와 시스템관리자는
관리자가 사람에게 부여한 역할(dc.auth_user)로 정하고, 부여 역할이 신분 역할보다 앞선다.
직원(0003)은 부여 역할이 없으면 들어오지 못한다 — 관리자가 권한관리에서 역할을 준다.
첫 로그인(또는 첫 부여) 때 dc.person·dc.staff 행을 만들고, 그 뒤에는 로그인·부여·회수마다 역할을 다시 맞춘다.
"""
from psycopg.types.json import Jsonb

ROLE_LABEL = {'career': '진로취업상담사', 'psych': '심리상담사', 'professor': '교수', 'assistant': '조교',
              'admin': '시스템관리자', 'staff': '직원'}
# 역할이 없는 직원 — 행은 남기되(이력 FK) 어떤 화면·메뉴에도 들어오지 못한다.
NO_ROLE = 'staff'

# 학사 재직 교직원(229 뷰 — 앱 역할은 academic 스키마를 직접 읽지 못한다).
ACADEMIC_STAFF = 'SELECT * FROM dc.academic_staff u WHERE true'

ACTIVE_GRANTS = '''SELECT u.role_code FROM dc.auth_user u JOIN dc.auth_role r USING(role_code)
  WHERE u.person_uid=%s AND r.is_active AND u.valid_from<=now() AND (u.valid_to IS NULL OR u.valid_to>now())'''


def academic_staff(conn, *, emp_no: str | None = None, uid: str | None = None):
    if emp_no is not None:
        return conn.execute(ACADEMIC_STAFF + ' AND u.emp_no=%s LIMIT 1', (emp_no,)).fetchone()
    return conn.execute(ACADEMIC_STAFF + ' AND u.intg_uid=%s LIMIT 1', (uid,)).fetchone()


def resolve_role(conn, uid: str, user_ty_cd: str) -> str:
    granted = {r['role_code'] for r in conn.execute(ACTIVE_GRANTS, (uid,)).fetchall()}
    for role in ('career', 'psych'):
        if role in granted:
            return role
    # 교수·조교가 시스템관리자(AUTH0006)도 가지면 신분 역할로 들어오고 상단바 「관리자 페이지」로 오간다(2026-12-18).
    if user_ty_cd == '0002':
        return 'professor'
    if user_ty_cd == '0004':
        return 'assistant'
    return 'admin' if 'AUTH0006' in granted else NO_ROLE


def sync(conn, row) -> str:
    """학사 행으로 person·staff 를 만들거나 맞춘다. 정해진 역할을 돌려준다."""
    role = resolve_role(conn, row['intg_uid'], row['user_ty_cd'])
    dept = row['dept_name'] or ''
    if not dept and row['user_ty_cd'] == '0003':
        # 직원은 학과가 없고 부서·기관에 속한다. 교수·조교의 dept 는 학과 이름으로 쓰이므로 부서명을 넣지 않는다.
        org = conn.execute('SELECT orgz_nm FROM dc.academic_people WHERE intg_uid=%s AND emp_no=%s LIMIT 1',
                           (row['intg_uid'], row['emp_no'])).fetchone()
        dept = (org and org['orgz_nm']) or ''
    profile ={'id': row['emp_no'], 'empNo': row['emp_no'], 'name': row['name'], 'role': role,
               'roleLabel': ROLE_LABEL[role], 'title': ROLE_LABEL[role], 'dept': dept,
               'collegeName': row['college_name'] or '', 'email': row['email'] or ''}
    # dc.person 은 앱이 직접 고치지 못한다 — 학사 교직원 행만 맞추는 소유자 권한 함수(230).
    conn.execute('SELECT dc.sync_academic_staff_person(%s,%s,%s)', (row['intg_uid'], row['name'], Jsonb(profile)))
    # 학사 키만 덮고 교수가 저장한 상담 설정(counselAccept·officeHours·intro)은 남긴다 — 통째로 바꾸면 로그인마다 지워진다.
    conn.execute('''INSERT INTO dc.staff(intg_uid,role_code,profile) VALUES(%s,%s,%s)
      ON CONFLICT(intg_uid) DO UPDATE SET role_code=excluded.role_code,profile=dc.staff.profile||excluded.profile,version=dc.staff.version+1
      WHERE (dc.staff.role_code,dc.staff.profile) IS DISTINCT FROM (excluded.role_code,dc.staff.profile||excluded.profile)
        AND EXISTS (SELECT 1 FROM dc.person p WHERE p.intg_uid=excluded.intg_uid AND p.source='academic')''',
      (row['intg_uid'], role, Jsonb(profile)))
    return role


STAFF_ROW = 'SELECT s.*,p.alias,p.name FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE p.alias=%s OR p.intg_uid=%s'


def ensure(conn, identity: str):
    """드림캐치 교직원 행을 돌려준다. 로그인 전 학사 재직 교직원(사번·uid)이면 지금 만든다.
    학생의 교수상담 신청·조교의 전담교수 배정처럼 상대가 아직 로그인하지 않았을 수 있는 곳에서 쓴다."""
    row = conn.execute(STAFF_ROW, (identity, identity)).fetchone()
    if row:
        return row
    academic = academic_staff(conn, emp_no=identity) or academic_staff(conn, uid=identity)
    if not academic or not academic['intg_uid']:  # 통합ID 가 빈 학사 교원은 교직원 행을 만들 수 없다
        return None
    sync(conn, academic)
    return conn.execute(STAFF_ROW, (academic['intg_uid'], academic['intg_uid'])).fetchone()


def resync(conn, uid: str):
    """부여·회수 뒤 학사 교직원의 역할을 다시 맞춘다. 데모·고정 계정은 건드리지 않는다."""
    person = conn.execute('SELECT source FROM dc.person WHERE intg_uid=%s', (uid,)).fetchone()
    if person and person['source'] == 'academic':
        row = academic_staff(conn, uid=uid)
        if row:
            sync(conn, row)

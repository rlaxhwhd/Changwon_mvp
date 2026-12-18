"""시스템 관리 — 접속 기록·업무접근 기록·관리자 IP·권한(역할) 부여 (2026-12-18, 현행 관리자 시스템관리 메뉴 계승, 213).

현행 화면과의 대응:
  사용자 접속이력 · 접속통계 · 접근경로 → dc.access_log (브라우저 세션 시작 1건, 30분 중복 제외)
  업무접근 현황                     → dc.work_access_log (교직원이 연 화면·조회 대상 학생, 60초 중복 제외)
  관리자 IP관리                     → dc.admin_ip_allow (+ dc.admin_event 이력)
  그룹관리(그룹별 사용자)·권한변경이력 → dc.auth_user (+ dc.auth_user_event)
신분으로 자동 부여되는 역할(auth_role.base_group)은 dc.staff.role_code 가 정하므로 여기서 부여·회수하지 않는다.
"""
import ipaddress
import re
from datetime import date, timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from .administration import Change, admin_ip_covered, administrator, audit, client_ip, page_result
from .auth import principal
from .db import connection

router = APIRouter()

GROUPS = ('student', 'career', 'psych', 'professor', 'assistant', 'admin', 'staff')
MOBILE = re.compile(r'Mobi|Android|iPhone|iPad|iPod', re.I)
# 날짜(KST) 구간 → timestamptz 범위. 인덱스(accessed_at)를 그대로 탄다.
RANGE_SQL = "{col}>=(%s::date::timestamp AT TIME ZONE 'Asia/Seoul') AND {col}<(%s::date::timestamp AT TIME ZONE 'Asia/Seoul')"


def kst_range(start: date | None, end: date | None):
    """화면의 시작·종료일(포함) → [시작일, 종료일+1). 기본은 오늘 하루."""
    from .quests import today_kst
    end = end or today_kst()
    start = start or end
    if start > end:
        raise HTTPException(422, '시작일은 종료일보다 늦을 수 없습니다.')
    if (end - start).days > 366:
        raise HTTPException(422, '조회 기간은 1년 이내로 선택하세요.')
    return start, end + timedelta(days=1)


def user_group(conn, user):
    if user['kind'] == 'STUDENT':
        return 'student'
    row = conn.execute('SELECT role_code FROM dc.staff WHERE intg_uid=%s', (user['intg_uid'],)).fetchone()
    return row['role_code'] if row and row['role_code'] in GROUPS else 'staff'


def search_clause(field: str, q: str, values: list):
    if not q:
        return ''
    values.append('%' + q + '%')
    return f' AND {field} ILIKE %s'


# ── 기록 ─────────────────────────────────────────────────────────────────

class AccessIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    portal: str = Field(pattern='^(admin|student)$')
    referrer: str = Field(default='', max_length=2000)


@router.post('/access-log', status_code=204)
def record_access(data: AccessIn, request: Request, user=Depends(principal, scope='function'),
                  conn=Depends(connection, scope='function')):
    if user['kind'] not in ('STUDENT', 'STAFF'):
        return None
    # 같은 사람·포털이 30분 안에 다시 들어오면 새 접속으로 세지 않는다(새로고침·탭 여러 개).
    if conn.execute('''SELECT 1 FROM dc.access_log WHERE person_uid=%s AND portal=%s
      AND accessed_at>now()-interval '30 minutes' LIMIT 1''', (user['intg_uid'], data.portal)).fetchone():
        return None
    host = (urlsplit(data.referrer).hostname or '').lower()[:200] if data.referrer else ''
    own = (request.headers.get('host') or '').split(':')[0].lower()
    student = conn.execute('SELECT college_code,dept_code,grade FROM dc.student WHERE intg_uid=%s',
                           (user['intg_uid'],)).fetchone() if user['kind'] == 'STUDENT' else None
    conn.execute('''INSERT INTO dc.access_log(person_uid,portal,user_group,college_code,dept_code,grade,ip,device,referrer_host)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
      (user['intg_uid'], data.portal, user_group(conn, user), student and student['college_code'],
       student and student['dept_code'], student and student['grade'], client_ip(request),
       'MOBILE' if MOBILE.search(request.headers.get('user-agent', '')) else 'PC',
       host if host and host != own else None))
    return None


class WorkAccessIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    # 검색어가 남지 않게 쿼리스트링·해시는 받지 않는다(경로만).
    path: str = Field(min_length=1, max_length=300, pattern='^/[^?#]*$')
    targetUid: str | None = Field(default=None, max_length=100)


@router.post('/work-access', status_code=204)
def record_work_access(data: WorkAccessIn, request: Request, user=Depends(principal, scope='function'),
                       conn=Depends(connection, scope='function')):
    if user['kind'] != 'STAFF':
        return None
    if conn.execute('''SELECT 1 FROM dc.work_access_log WHERE staff_uid=%s AND path=%s
      AND accessed_at>now()-interval '60 seconds' LIMIT 1''', (user['intg_uid'], data.path)).fetchone():
        return None
    # 학생 상세(/students/:id)는 조회 대상 학생을 남긴다. 학번·별칭이 와도 우리 식별자로 바꾼다.
    target = None
    if data.targetUid:
        row = conn.execute('SELECT intg_uid FROM dc.person WHERE intg_uid=%s OR alias=%s LIMIT 1',
                           (data.targetUid, data.targetUid)).fetchone()
        target = row['intg_uid'] if row else data.targetUid
    # 상위 메뉴는 첫 하위 메뉴와 경로가 같다 → 같은 경로에 활성 하위가 없는 가장 깊은 메뉴를 고른다.
    menu = conn.execute('''SELECT m.menu_code FROM dc.menu m WHERE m.portal='admin' AND m.is_active AND m.route=%s
      AND NOT EXISTS(SELECT 1 FROM dc.menu c WHERE c.parent_code=m.menu_code AND c.is_active AND c.route=m.route)
      ORDER BY m.menu_code LIMIT 1''', (data.path,)).fetchone()
    conn.execute('INSERT INTO dc.work_access_log(staff_uid,menu_code,path,target_uid,ip) VALUES(%s,%s,%s,%s,%s)',
                 (user['intg_uid'], menu and menu['menu_code'], data.path, target, client_ip(request)))
    return None


# ── 조회 (시스템관리자) ────────────────────────────────────────────────────

@router.get('/system/access-logs')
def access_logs(start: date | None = None, end: date | None = None, group: str = Query('', max_length=20),
                q: str = Query('', max_length=100), page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    s, e = kst_range(start, end)
    values: list = [s, e]
    where = RANGE_SQL.format(col='accessed_at')
    if group:
        where += ' AND user_group=%s'
        values.append(group)
    where += search_clause("concat_ws(' ',name,alias)", q, values)
    table = '''(SELECT l.id,l.user_group,l.portal,p.name,p.alias,d.college_name,d.dept_name,l.grade,
        host(l.ip) AS ip,l.device,l.referrer_host,l.accessed_at
      FROM dc.access_log l JOIN dc.person p ON p.intg_uid=l.person_uid
      LEFT JOIN dc.department d ON (d.college_code,d.dept_code)=(l.college_code,l.dept_code)) v'''
    return page_result(conn, table, where, values, page, pageSize, 'accessed_at DESC,id DESC')


@router.get('/system/work-access')
def work_access(start: date | None = None, end: date | None = None, group: str = Query('', max_length=20),
                q: str = Query('', max_length=100), page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    s, e = kst_range(start, end)
    values: list = [s, e]
    where = 'true'
    if group:
        where += ' AND user_group=%s'
        values.append(group)
    where += search_clause("concat_ws(' ',name,alias,menu_label)", q, values)
    # 대상 열람횟수 = 같은 기간에 같은 교직원이 같은 학생을 연 횟수(현행 「대상 열람횟수」).
    table = f'''(SELECT w.id,coalesce(s.role_code,'staff') AS user_group,p.name,p.alias,
        coalesce(pm.label||' > ','')||m.label AS menu_label,w.path,
        t.name AS target_name,t.alias AS target_alias,td.dept_name AS target_dept,
        CASE WHEN w.target_uid IS NULL THEN NULL ELSE count(*) OVER (PARTITION BY w.staff_uid,w.target_uid) END AS target_views,
        host(w.ip) AS ip,w.accessed_at
      FROM dc.work_access_log w JOIN dc.person p ON p.intg_uid=w.staff_uid
      LEFT JOIN dc.staff s ON s.intg_uid=w.staff_uid
      LEFT JOIN dc.menu m ON m.menu_code=w.menu_code LEFT JOIN dc.menu pm ON pm.menu_code=m.parent_code
      LEFT JOIN dc.person t ON t.intg_uid=w.target_uid
      LEFT JOIN dc.student ts ON ts.intg_uid=w.target_uid
      LEFT JOIN dc.department td ON (td.college_code,td.dept_code)=(ts.college_code,ts.dept_code)
      WHERE {RANGE_SQL.format(col='w.accessed_at')}) v'''
    return page_result(conn, table, where, values, page, pageSize, 'accessed_at DESC,id DESC')


@router.get('/system/access-stats')
def access_stats(start: date | None = None, end: date | None = None,
                 user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """현행 「접속통계」: 학생은 단과대학 × 학년(5학년 이상은 5), 교직원은 구분별 접속 수."""
    s, e = kst_range(start, end)
    students = conn.execute(f'''SELECT coalesce(d.college_name,'단과대학 구분 없음') AS college,
        least(coalesce(l.grade,0),5) AS grade,count(*)::int AS n
      FROM dc.access_log l LEFT JOIN dc.department d ON (d.college_code,d.dept_code)=(l.college_code,l.dept_code)
      WHERE l.user_group='student' AND {RANGE_SQL.format(col='l.accessed_at')}
      GROUP BY 1,2 ORDER BY 1,2''', (s, e)).fetchall()
    staff = conn.execute(f'''SELECT user_group,count(*)::int AS n FROM dc.access_log
      WHERE user_group<>'student' AND {RANGE_SQL.format(col='accessed_at')} GROUP BY 1 ORDER BY 1''', (s, e)).fetchall()
    return dict(start=s, end=e - timedelta(days=1), students=students, staff=staff)


@router.get('/system/access-paths')
def access_paths(start: date | None = None, end: date | None = None,
                 user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """현행 「접근경로」: 들어온 곳(이전 사이트) × 구분, PC·모바일 × 구분."""
    s, e = kst_range(start, end)
    sources = conn.execute(f'''SELECT coalesce(referrer_host,'') AS source,user_group,count(*)::int AS n FROM dc.access_log
      WHERE {RANGE_SQL.format(col='accessed_at')} GROUP BY 1,2 ORDER BY 1,2''', (s, e)).fetchall()
    devices = conn.execute(f'''SELECT device,user_group,count(*)::int AS n FROM dc.access_log
      WHERE {RANGE_SQL.format(col='accessed_at')} GROUP BY 1,2 ORDER BY 1,2''', (s, e)).fetchall()
    return dict(start=s, end=e - timedelta(days=1), sources=sources, devices=devices)


# ── 관리자 IP 허용 목록 ─────────────────────────────────────────────────────

class IpChange(Change):
    ipRange: str = Field(min_length=3, max_length=50)
    memo: str = Field(default='', max_length=200)
    isActive: bool = True


IP_COLUMNS = 'id,ip_range::text AS ip_range,memo,is_active,version'


@router.get('/system/admin-ips')
def admin_ips(request: Request, user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    rows = conn.execute('''SELECT a.id,a.ip_range::text AS ip_range,a.memo,a.is_active,a.version,a.updated_at,p.name AS updated_by_name
      FROM dc.admin_ip_allow a JOIN dc.person p ON p.intg_uid=a.updated_by ORDER BY a.is_active DESC,a.ip_range''').fetchall()
    return dict(items=rows, currentIp=client_ip(request))


@router.put('/system/admin-ips/{item_id}')
def save_admin_ip(item_id: str, data: IpChange, request: Request,
                  user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    try:
        network = str(ipaddress.ip_network(data.ipRange.strip(), strict=False))
    except ValueError:
        raise HTTPException(422, 'IP 주소 형식이 올바르지 않습니다. 예: 10.100.29.44 또는 10.100.0.0/16')
    # 목록 전체를 잠가 동시 저장이 서로의 「잠김 방지」 판정을 건너뛰지 못하게 한다.
    conn.execute('LOCK TABLE dc.admin_ip_allow IN SHARE ROW EXCLUSIVE MODE')
    duplicate = conn.execute('SELECT 1 FROM dc.admin_ip_allow WHERE ip_range=%s::cidr AND id::text<>%s',
                             (network, item_id)).fetchone()
    if duplicate:
        raise HTTPException(409, '이미 등록된 IP입니다.')
    if item_id == 'new':
        if data.expectedVersion != 0:
            raise HTTPException(409, '새 항목은 버전 0으로 저장합니다.')
        before = None
        after = conn.execute(f'''INSERT INTO dc.admin_ip_allow(ip_range,memo,is_active,updated_by)
          VALUES(%s,%s,%s,%s) RETURNING {IP_COLUMNS}''', (network, data.memo, data.isActive, user['intg_uid'])).fetchone()
    else:
        before = conn.execute(f'SELECT {IP_COLUMNS} FROM dc.admin_ip_allow WHERE id::text=%s', (item_id,)).fetchone()
        if not before:
            raise HTTPException(404, 'IP 항목을 찾을 수 없습니다.')
        if before['version'] != data.expectedVersion:
            raise HTTPException(409, '다른 관리자가 먼저 수정했습니다. 새로 조회하세요.')
        after = conn.execute(f'''UPDATE dc.admin_ip_allow SET ip_range=%s,memo=%s,is_active=%s,updated_by=%s,updated_at=now(),
          version=version+1 WHERE id::text=%s RETURNING {IP_COLUMNS}''',
          (network, data.memo, data.isActive, user['intg_uid'], item_id)).fetchone()
    # 저장 결과가 지금 이 관리자를 막는다면 저장하지 않는다(예외 → 트랜잭션 롤백).
    ip = client_ip(request)
    if not admin_ip_covered(conn, ip):
        raise HTTPException(422, f'이 변경을 저장하면 지금 접속한 IP({ip or "확인 불가"})에서 관리자 화면을 쓸 수 없습니다. 현재 IP를 먼저 등록하세요.')
    audit(conn, user, 'admin_ip_allow', after['id'], before, after, data.reason)
    return after


# ── 권한(역할) 부여 ────────────────────────────────────────────────────────

ACTIVE = 'u.valid_from<=now() AND (u.valid_to IS NULL OR u.valid_to>now())'


@router.get('/system/auth-groups')
def auth_groups(user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """그룹(역할) 목록과 현재 인원. 신분 역할은 dc.staff 인원, 명시 역할은 유효한 auth_user 인원."""
    return conn.execute(f'''SELECT r.role_code,r.label,r.description,r.base_group,
        CASE WHEN r.base_group THEN (SELECT count(*) FROM dc.staff s WHERE s.role_code=r.role_code)
             ELSE (SELECT count(*) FROM dc.auth_user u WHERE u.role_code=r.role_code AND {ACTIVE}) END::int AS members
      FROM dc.auth_role r WHERE r.is_active AND r.portal='admin' ORDER BY r.base_group,r.sort_order,r.role_code''').fetchall()


@router.get('/system/auth-groups/{role_code}/members')
def auth_group_members(role_code: str, q: str = Query('', max_length=100), page: int = Query(1, ge=1),
                       pageSize: int = Query(20, ge=1, le=100),
                       user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    role = conn.execute("SELECT * FROM dc.auth_role WHERE role_code=%s AND is_active AND portal='admin'", (role_code,)).fetchone()
    if not role:
        raise HTTPException(404, '그룹을 찾을 수 없습니다.')
    values: list = [role_code]
    if role['base_group']:
        table = '''(SELECT s.intg_uid AS person_uid,p.name,p.alias,s.profile->>'empNo' AS emp_no,
            NULL::timestamptz AS valid_from,NULL::timestamptz AS valid_to,true AS active,s.role_code
          FROM dc.staff s JOIN dc.person p USING(intg_uid)) v'''
    else:
        table = f'''(SELECT u.person_uid,p.name,p.alias,s.profile->>'empNo' AS emp_no,u.valid_from,u.valid_to,
            ({ACTIVE}) AS active,u.role_code
          FROM dc.auth_user u JOIN dc.person p ON p.intg_uid=u.person_uid LEFT JOIN dc.staff s ON s.intg_uid=u.person_uid) v'''
    where = 'role_code=%s' + search_clause("concat_ws(' ',name,alias,emp_no)", q, values)
    return page_result(conn, table, where, values, page, pageSize, 'active DESC,name,person_uid')


class GrantIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)
    # 마지막 유효일(포함). 없으면 회수할 때까지.
    validTo: date | None = None


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)


def grantable(conn, person_uid, role_code):
    # 역할 행 잠금이 같은 역할의 동시 부여·회수(특히 마지막 관리자 판정)를 직렬화한다.
    role = conn.execute('SELECT * FROM dc.auth_role WHERE role_code=%s AND is_active FOR UPDATE', (role_code,)).fetchone()
    if not role or role['base_group'] or role['portal'] != 'admin':
        raise HTTPException(422, '신분으로 정해지는 역할은 여기서 부여·회수하지 않습니다.')
    if not conn.execute("SELECT 1 FROM dc.person p JOIN dc.staff s USING(intg_uid) WHERE p.intg_uid=%s AND p.kind='STAFF'",
                        (person_uid,)).fetchone():
        raise HTTPException(404, '교직원을 찾을 수 없습니다.')


def log_auth_event(conn, user, request, person_uid, role_code, action, before, after, reason):
    conn.execute('''INSERT INTO dc.auth_user_event(person_uid,role_code,action,before,after,reason,changed_by,ip)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',
      (person_uid, role_code, action, Jsonb(jsonable_encoder(before)) if before else None, Jsonb(jsonable_encoder(after)),
       reason, user['intg_uid'], client_ip(request)))


@router.put('/system/auth-users/{person_uid}/roles/{role_code}')
def grant_role(person_uid: str, role_code: str, data: GrantIn, request: Request,
               user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    from .quests import today_kst
    grantable(conn, person_uid, role_code)
    if data.validTo and data.validTo < today_kst():
        raise HTTPException(422, '종료일은 오늘 이후로 선택하세요.')
    # 마지막 유효일 다음 날 0시(KST)에 끝난다.
    end = data.validTo + timedelta(days=1) if data.validTo else None
    end_sql = "(%s::date::timestamp AT TIME ZONE 'Asia/Seoul')"
    before = conn.execute(f'''SELECT valid_from,valid_to,({ACTIVE}) AS active FROM dc.auth_user u
      WHERE person_uid=%s AND role_code=%s FOR UPDATE''', (person_uid, role_code)).fetchone()
    if before and before['active']:
        action = 'EXTEND'  # 이미 유효한 권한 — 종료일만 바꾼다(현행 「기간 연장」).
        after = conn.execute(f'''UPDATE dc.auth_user SET valid_to={end_sql}
          WHERE person_uid=%s AND role_code=%s RETURNING valid_from,valid_to''', (end, person_uid, role_code)).fetchone()
    elif before:
        action = 'GRANT'
        after = conn.execute(f'''UPDATE dc.auth_user SET valid_from=now(),valid_to={end_sql}
          WHERE person_uid=%s AND role_code=%s RETURNING valid_from,valid_to''', (end, person_uid, role_code)).fetchone()
    else:
        action = 'GRANT'
        after = conn.execute(f'''INSERT INTO dc.auth_user(person_uid,role_code,valid_to) VALUES(%s,%s,{end_sql})
          RETURNING valid_from,valid_to''', (person_uid, role_code, end)).fetchone()
    previous = before and dict(valid_from=before['valid_from'], valid_to=before['valid_to'])
    log_auth_event(conn, user, request, person_uid, role_code, action, previous, after, data.reason)
    return dict(action=action, **after)


@router.post('/system/auth-users/{person_uid}/roles/{role_code}/revoke')
def revoke_role(person_uid: str, role_code: str, data: RevokeIn, request: Request,
                user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    grantable(conn, person_uid, role_code)
    before = conn.execute(f'''SELECT valid_from,valid_to FROM dc.auth_user u WHERE person_uid=%s AND role_code=%s
      AND {ACTIVE} FOR UPDATE''', (person_uid, role_code)).fetchone()
    if not before:
        raise HTTPException(409, '이미 회수됐거나 부여되지 않은 권한입니다.')
    if role_code == 'AUTH0006':
        if person_uid == user['intg_uid']:
            raise HTTPException(422, '자기 자신의 시스템관리자 권한은 회수할 수 없습니다.')
        others = conn.execute(f'''SELECT count(*) AS n FROM dc.auth_user u WHERE role_code='AUTH0006' AND person_uid<>%s
          AND {ACTIVE}''', (person_uid,)).fetchone()['n']
        if not others:
            raise HTTPException(422, '마지막 시스템관리자의 권한은 회수할 수 없습니다.')
    # 회수는 지금 바로 닫는다. 같은 순간에 부여된 권한이면(valid_to>valid_from 제약) 시작을 1µs 앞당긴다 — 실제 시각은 이력에 있다.
    after = conn.execute('''UPDATE dc.auth_user SET valid_from=least(valid_from,now()-interval '1 microsecond'),valid_to=now()
      WHERE person_uid=%s AND role_code=%s RETURNING valid_from,valid_to''', (person_uid, role_code)).fetchone()
    log_auth_event(conn, user, request, person_uid, role_code, 'REVOKE', before, after, data.reason)
    return dict(action='REVOKE', **after)


@router.get('/system/auth-users/{person_uid}')
def person_roles(person_uid: str, user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """한 사람의 권한: 신분 역할 + 명시 부여 역할(유효 기간 포함)."""
    person = conn.execute('''SELECT p.intg_uid,p.name,p.alias,p.kind,s.role_code AS base_role,s.profile->>'empNo' AS emp_no
      FROM dc.person p LEFT JOIN dc.staff s USING(intg_uid) WHERE p.intg_uid=%s''', (person_uid,)).fetchone()
    if not person or person['kind'] != 'STAFF':
        raise HTTPException(404, '교직원을 찾을 수 없습니다.')
    grants = conn.execute(f'''SELECT r.role_code,r.label,u.valid_from,u.valid_to,coalesce({ACTIVE},false) AS active
      FROM dc.auth_role r LEFT JOIN dc.auth_user u ON u.role_code=r.role_code AND u.person_uid=%s
      WHERE r.is_active AND r.portal='admin' AND NOT r.base_group ORDER BY r.sort_order,r.role_code''', (person_uid,)).fetchall()
    return dict(person=person, grants=grants)


@router.get('/system/auth-events')
def auth_events(start: date | None = None, end: date | None = None, q: str = Query('', max_length=100),
                page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """현행 「권한변경이력」: 변경자·대상자·권한·내용·IP·일시. 날짜를 안 고르면 전체."""
    values: list = []
    where = 'true'
    if start or end:
        s, e = kst_range(start, end)
        where = RANGE_SQL.format(col='changed_at')
        values += [s, e]
    where += search_clause("concat_ws(' ',changer_name,changer_alias,target_name,target_alias)", q, values)
    table = '''(SELECT e.id,e.action,e.reason,e.role_code,r.label AS role_label,host(e.ip) AS ip,e.changed_at,e.after,e.before,
        c.name AS changer_name,c.alias AS changer_alias,t.name AS target_name,t.alias AS target_alias
      FROM dc.auth_user_event e JOIN dc.auth_role r USING(role_code)
      JOIN dc.person c ON c.intg_uid=e.changed_by JOIN dc.person t ON t.intg_uid=e.person_uid) v'''
    return page_result(conn, table, where, values, page, pageSize, 'changed_at DESC,id DESC')

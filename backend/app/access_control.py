"""시스템 관리 — 접속 기록·업무접근 기록·관리자 IP·권한(역할) 부여 (2026-12-18, 현행 관리자 시스템관리 메뉴 계승, 213).

현행 화면과의 대응:
  사용자 접속이력 · 접속통계 · 접근경로 → dc.access_log (브라우저 세션 시작 1건, 30분 중복 제외)
  업무접근 현황                     → dc.work_access_log (교직원이 연 화면·조회 대상 학생, 60초 중복 제외)
  관리자 IP관리                     → dc.admin_ip_allow (+ dc.admin_event 이력)
  그룹관리(그룹별 사용자)·권한변경이력 → dc.auth_user (+ dc.auth_user_event)
신분으로 자동 부여되는 역할(auth_role.base_group)은 dc.staff.role_code 가 정하므로 여기서 부여·회수하지 않는다.
상담사(진로·심리)는 228 부터 여기서 부여한다(현행 AUTH0012). 학사 교직원은 부여·회수 뒤 역할을 다시 맞춘다(staff_identity).
"""
import ipaddress
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from .administration import Change, admin_ip_covered, administrator, audit, client_ip, page_result
from . import staff_identity
from .auth import principal
from .db import connection
from .xlsx_export import workbook_sheets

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
    # 보존기간 1년(214) — 새 접속을 쌓을 때 지난 기록을 조금씩 정리한다(대부분 0건, 인덱스 범위 검색).
    # 정리가 실패해도 방금 쌓은 접속 기록은 남긴다(세이브포인트) — 다음 접속 때 다시 정리한다.
    try:
        with conn.transaction():
            conn.execute('SELECT dc.purge_expired_access_logs(1000)')
    except Exception:  # noqa: BLE001 — 배경 정리, 접속 기록과 분리
        pass
    return None


class WorkAccessIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    # 검색어가 남지 않게 쿼리스트링·해시는 받지 않는다(경로만).
    path: str = Field(min_length=1, max_length=300, pattern='^/[^?#]*$')
    targetUid: str | None = Field(default=None, max_length=100)


def menu_for(conn, path: str):
    """경로 → 메뉴 코드. 상세 주소(/jobs/123, /students/2026…)는 메뉴에 없으니 뒤 구간을 하나씩 떼며 찾는다.
    상위 메뉴는 첫 하위 메뉴와 경로가 같다 → 같은 경로에 활성 하위가 없는 가장 깊은 메뉴를 고른다."""
    parts = path.rstrip('/').split('/')
    candidates = ['/'.join(parts[:n]) or '/' for n in range(len(parts), 0, -1)]
    row = conn.execute('''SELECT m.menu_code FROM dc.menu m WHERE m.portal='admin' AND m.is_active AND m.route=ANY(%s)
      AND NOT EXISTS(SELECT 1 FROM dc.menu c WHERE c.parent_code=m.menu_code AND c.is_active AND c.route=m.route)
      ORDER BY array_position(%s::text[],m.route),m.menu_code LIMIT 1''', (candidates, candidates)).fetchone()
    return row and row['menu_code']


def person_uid(conn, identity: str) -> str:
    """학번·별칭이 와도 우리 식별자(intg_uid)로 남긴다."""
    row = conn.execute('SELECT intg_uid FROM dc.person WHERE intg_uid=%s OR alias=%s LIMIT 1', (identity, identity)).fetchone()
    return row['intg_uid'] if row else identity


@router.post('/work-access', status_code=204)
def record_work_access(data: WorkAccessIn, request: Request, user=Depends(principal, scope='function'),
                       conn=Depends(connection, scope='function')):
    if user['kind'] != 'STAFF':
        return None
    # 화면 접근 행만 비교한다 — 그 화면에서 학생 상세를 연 행(target_uid 있음)이 화면 접근을 지우지 않게.
    if conn.execute('''SELECT 1 FROM dc.work_access_log WHERE staff_uid=%s AND path=%s AND target_uid IS NULL
      AND accessed_at>now()-interval '60 seconds' LIMIT 1''', (user['intg_uid'], data.path)).fetchone():
        return None
    target = person_uid(conn, data.targetUid) if data.targetUid else None
    if target and conn.execute('''SELECT 1 FROM dc.work_access_log WHERE target_uid=%s AND staff_uid=%s AND path=%s
      AND accessed_at>now()-interval '60 seconds' LIMIT 1''', (target, user['intg_uid'], data.path)).fetchone():
        return None
    conn.execute('INSERT INTO dc.work_access_log(staff_uid,menu_code,path,target_uid,ip) VALUES(%s,%s,%s,%s,%s)',
                 (user['intg_uid'], menu_for(conn, data.path), data.path, target, client_ip(request)))
    return None


def record_student_view(conn, user, request: Request, identity: str):
    """교직원이 학생 상세(연락처·주소가 나가는 GET /academic-students/{id})를 연 1회 = 1행 (현행 SY_PRIVACY_LOG 의 R 행).
    상세 페이지·모달·상담 진행 좌측이 모두 이 API 한 곳을 거치므로 화면마다 훅을 달지 않는다.
    탭은 따로 남기지 않는다 → 대상이 있는 행 수가 곧 열람횟수다(현행 MAIN_YN='Y' 만 세는 것과 같은 결과).
    경로는 상세를 띄운 화면(Referer)이다 — 현행이 팝업 대신 부모 화면 메뉴를 남긴 것과 같다.
    감사 기록은 배경이다: 실패해도 상세 응답을 막지 않는다(세이브포인트)."""
    if user['kind'] != 'STAFF':
        return
    target = person_uid(conn, identity)
    if target == user['intg_uid']:
        return
    referer = urlsplit(request.headers.get('referer') or '')
    path = referer.path.removeprefix('/admin') or '/'
    if not referer.path.startswith('/admin') or len(path) > 300:
        path = '/students'
    try:
        with conn.transaction():
            # 같은 학생 상세를 10초 안에 다시 읽은 것(재시도·이중 마운트)은 한 번으로 본다.
            if conn.execute('''SELECT 1 FROM dc.work_access_log WHERE target_uid=%s AND staff_uid=%s
              AND accessed_at>now()-interval '10 seconds' LIMIT 1''', (target, user['intg_uid'])).fetchone():
                return
            conn.execute('INSERT INTO dc.work_access_log(staff_uid,menu_code,path,target_uid,ip) VALUES(%s,%s,%s,%s,%s)',
                         (user['intg_uid'], menu_for(conn, path), path, target, client_ip(request)))
    except Exception:  # noqa: BLE001 — 감사 기록 실패가 상세 조회를 깨면 안 된다(현행 PrivacyLogger 원칙)
        pass


# ── 조회 (시스템관리자) ────────────────────────────────────────────────────

def access_query(start, end, group, q):
    """사용자 접속이력 목록·엑셀이 같은 조건을 쓴다 → (표, 조건, 값)."""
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
    return table, where, values


def work_query(start, end, group, q):
    """업무접근 현황 목록·엑셀 공용."""
    s, e = kst_range(start, end)
    values: list = [s, e]
    where = 'true'
    if group:
        where += ' AND user_group=%s'
        values.append(group)
    # 조회대상 이름·학번으로도 찾는다 — 「이 학생을 누가 봤나」(현행 IX_SY_PRIVACY_LOG_02 의 용도).
    where += search_clause("concat_ws(' ',name,alias,menu_label,target_name,target_alias)", q, values)
    # 대상 열람횟수 = 같은 기간에 같은 교직원이 같은 학생을 연 횟수(현행 「대상 열람횟수」).
    # 대상 행은 학생 상세를 연 1회마다 1행이라(record_student_view) 행 수가 곧 열람횟수다.
    # 엑셀 다운로드도 업무접근으로 남는다(경로 …/excel — 현행 「엑셀 다운건수」).
    table = f'''(SELECT w.id,coalesce(s.role_code,'staff') AS user_group,p.name,p.alias,
        coalesce(pm.label||' > ','')||m.label||CASE WHEN w.path LIKE '%%/excel' THEN ' · 엑셀 다운로드' ELSE '' END AS menu_label,w.path,
        coalesce(t.name,ls.name) AS target_name,coalesce(t.alias,ls.student_no) AS target_alias,
        coalesce(td.dept_name,ls.dept_name) AS target_dept,
        CASE WHEN w.target_uid IS NULL THEN NULL ELSE count(*) OVER (PARTITION BY w.staff_uid,w.target_uid) END AS target_views,
        host(w.ip) AS ip,w.accessed_at
      FROM dc.work_access_log w JOIN dc.person p ON p.intg_uid=w.staff_uid
      LEFT JOIN dc.staff s ON s.intg_uid=w.staff_uid
      LEFT JOIN dc.menu m ON m.menu_code=w.menu_code LEFT JOIN dc.menu pm ON pm.menu_code=m.parent_code
      LEFT JOIN dc.person t ON t.intg_uid=w.target_uid
      LEFT JOIN dc.student ts ON ts.intg_uid=w.target_uid
      LEFT JOIN dc.department td ON (td.college_code,td.dept_code)=(ts.college_code,ts.dept_code)
      -- 첫 로그인 전 학생은 dc.person 행이 없다 → 학사 사본에서 이름·학번·학과(인덱스 점조회, 대상 행만).
      LEFT JOIN LATERAL (SELECT a.name,a.student_no,a.dept_name FROM dc.student_login_source a
        WHERE w.target_uid IS NOT NULL AND t.intg_uid IS NULL AND a.intg_uid=w.target_uid LIMIT 1) ls ON true
      WHERE {RANGE_SQL.format(col='w.accessed_at')}) v'''
    return table, where, values


@router.get('/system/access-logs')
def access_logs(start: date | None = None, end: date | None = None, group: str = Query('', max_length=20),
                q: str = Query('', max_length=100), page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return page_result(conn, *access_query(start, end, group, q), page, pageSize, 'accessed_at DESC,id DESC')


@router.get('/system/work-access')
def work_access(start: date | None = None, end: date | None = None, group: str = Query('', max_length=20),
                q: str = Query('', max_length=100), page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return page_result(conn, *work_query(start, end, group, q), page, pageSize, 'accessed_at DESC,id DESC')


# ── 엑셀 다운로드 (현행 「엑셀다운로드」 — 화면의 검색 조건 그대로, 전 건) ───────────────────

GROUP_LABELS = {'student': '학생', 'career': '진로·취업 상담사', 'psych': '심리 상담사', 'professor': '교수',
                'assistant': '조교', 'admin': '시스템관리자', 'staff': '직원'}
ACTION_LABELS = {'GRANT': '부여', 'REVOKE': '회수', 'EXTEND': '기간 변경'}


def kst_text(value):
    return value.astimezone(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d %H:%M:%S') if value else ''


def xlsx_download(conn, user, request, screen, title, headers, table, where, values, to_row, order='accessed_at DESC,id DESC'):
    """서버 커서로 읽어 통합문서를 만들고 흘려보낸다. 내려받은 사실은 업무접근 현황에 남긴다(개인정보가 든 명단)."""
    with conn.cursor(name=f'export_{screen.replace("-", "_")}') as cursor:
        cursor.execute(f'SELECT * FROM {table} WHERE {where} ORDER BY {order}', values)
        output = workbook_sheets([(title, headers, (to_row(row) for row in cursor))])
    menu = conn.execute("SELECT menu_code FROM dc.menu WHERE portal='admin' AND route=%s ORDER BY menu_code LIMIT 1",
                        (f'/system/{screen}',)).fetchone()
    conn.execute('INSERT INTO dc.work_access_log(staff_uid,menu_code,path,ip) VALUES(%s,%s,%s,%s)',
                 (user['intg_uid'], menu and menu['menu_code'], f'/system/{screen}/excel', client_ip(request)))

    def chunks():
        try:
            while chunk := output.read(64 * 1024):
                yield chunk
        finally:
            output.close()
    return StreamingResponse(chunks(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': "attachment; filename*=UTF-8''" + quote(f'{title}.xlsx'), 'Cache-Control': 'no-store'})


@router.get('/system/access-logs/export')
def export_access_logs(request: Request, start: date | None = None, end: date | None = None, group: str = Query('', max_length=20),
                       q: str = Query('', max_length=100),
                       user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return xlsx_download(conn, user, request, 'access-log', '사용자 접속이력',
        ['구분', '성명', '아이디', '소속', '학년', '접근IP', '기기', '접속경로', '접속일시'], *access_query(start, end, group, q),
        lambda r: [GROUP_LABELS.get(r['user_group'], r['user_group']), r['name'], r['alias'], r['dept_name'] or r['college_name'] or '',
                   r['grade'] or '', r['ip'] or '', '모바일' if r['device'] == 'MOBILE' else 'PC', r['referrer_host'] or '직접 접속',
                   kst_text(r['accessed_at'])])


@router.get('/system/work-access/export')
def export_work_access(request: Request, start: date | None = None, end: date | None = None, group: str = Query('', max_length=20),
                       q: str = Query('', max_length=100),
                       user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return xlsx_download(conn, user, request, 'work-access', '업무접근 현황',
        ['구분', '성명', '아이디', '메뉴명', '조회대상', '대상 아이디', '대상소속', '대상 열람횟수', '접근IP', '접근일시'],
        *work_query(start, end, group, q),
        lambda r: [GROUP_LABELS.get(r['user_group'], r['user_group']), r['name'], r['alias'], r['menu_label'] or r['path'],
                   r['target_name'] or '', r['target_alias'] or '', r['target_dept'] or '', r['target_views'] or '',
                   r['ip'] or '', kst_text(r['accessed_at'])])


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
# 신분 그룹(교수·조교) 구성원 = 학사 재직 교원·조교 전체(로그인 전이어도) + 학사 밖 데모·고정 계정.
# 상담사 권한을 받은 교원은 상담사로 들어오므로(staff_identity.resolve_role) 빠진다.
BASE_MEMBERS = f'''(SELECT s.intg_uid AS person_uid,p.name,p.alias,s.profile->>'empNo' AS emp_no,
    NULL::timestamptz AS valid_from,NULL::timestamptz AS valid_to,true AS active,s.role_code
  FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE p.source IS DISTINCT FROM 'academic'
  UNION ALL
  SELECT a.intg_uid,a.name,a.emp_no,a.emp_no,NULL,NULL,true,
    CASE a.user_ty_cd WHEN '0002' THEN 'professor' ELSE 'assistant' END
  FROM dc.academic_staff a WHERE a.user_ty_cd IN ('0002','0004')
    AND NOT EXISTS (SELECT 1 FROM dc.auth_user u WHERE u.person_uid=a.intg_uid
                    AND u.role_code IN ('career','psych') AND {ACTIVE}))'''


@router.get('/system/auth-groups')
def auth_groups(user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """그룹(역할) 목록과 현재 인원. 신분 역할은 학사 재직 기준(BASE_MEMBERS), 명시 역할은 유효한 auth_user 인원."""
    return conn.execute(f'''WITH base AS MATERIALIZED (SELECT role_code,count(*) AS n FROM {BASE_MEMBERS} b GROUP BY role_code)
      SELECT r.role_code,r.label,r.description,r.base_group,
        CASE WHEN r.base_group THEN coalesce((SELECT n FROM base WHERE base.role_code=r.role_code),0)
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
        table = f'{BASE_MEMBERS} v'
    else:
        table = f'''(SELECT u.person_uid,p.name,p.alias,s.profile->>'empNo' AS emp_no,u.valid_from,u.valid_to,
            ({ACTIVE}) AS active,u.role_code
          FROM dc.auth_user u JOIN dc.person p ON p.intg_uid=u.person_uid LEFT JOIN dc.staff s ON s.intg_uid=u.person_uid) v'''
    where = 'role_code=%s' + search_clause("concat_ws(' ',name,alias,emp_no)", q, values)
    return page_result(conn, table, where, values, page, pageSize, 'active DESC,name,person_uid')


class GrantIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    # 부여는 사유 없이 바로 저장한다(2026-12-24 사용자 확정). 회수는 사유가 필요하다.
    reason: str = Field('', max_length=1000)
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
        # 아직 로그인한 적 없는 학사 재직 교직원 — 부여하려면 먼저 드림캐치 교직원 행을 만든다(228).
        academic = staff_identity.academic_staff(conn, uid=person_uid)
        if not academic:
            raise HTTPException(404, '교직원을 찾을 수 없습니다.')
        staff_identity.sync(conn, academic)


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
    staff_identity.resync(conn, person_uid)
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
    staff_identity.resync(conn, person_uid)
    return dict(action='REVOKE', **after)


@router.get('/system/auth-users/{person_uid}')
def person_roles(person_uid: str, user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    """한 사람의 권한: 신분 역할 + 명시 부여 역할(유효 기간 포함)."""
    person = conn.execute('''SELECT p.intg_uid,p.name,p.alias,p.kind,s.role_code AS base_role,s.profile->>'empNo' AS emp_no
      FROM dc.person p LEFT JOIN dc.staff s USING(intg_uid) WHERE p.intg_uid=%s''', (person_uid,)).fetchone()
    if not person:
        # 아직 로그인한 적 없는 학사 재직 교직원 — 행은 부여할 때 만든다.
        academic = staff_identity.academic_staff(conn, uid=person_uid)
        if academic:
            person = dict(intg_uid=academic['intg_uid'], name=academic['name'], alias=academic['emp_no'], kind='STAFF',
                          base_role=staff_identity.resolve_role(conn, academic['intg_uid'], academic['user_ty_cd']),
                          emp_no=academic['emp_no'])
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
    return page_result(conn, *events_query(start, end, q), page, pageSize, 'changed_at DESC,id DESC')


def events_query(start, end, q):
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
    return table, where, values


def event_content(row):
    if row['action'] == 'REVOKE':
        return f"{row['role_label']} 회수"
    valid_to = (row['after'] or {}).get('valid_to')
    return f"{row['role_label']} {ACTION_LABELS[row['action']]} · " + (
        f'{kst_text(datetime.fromisoformat(valid_to))} 전까지' if valid_to else '종료일 없음')


@router.get('/system/auth-events/export')
def export_auth_events(request: Request, start: date | None = None, end: date | None = None, q: str = Query('', max_length=100),
                       user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    return xlsx_download(conn, user, request, 'auth-events', '권한변경이력',
        ['변경자', '변경자 아이디', '대상자', '대상자 아이디', '권한', '내용', '사유', 'IP', '일시'], *events_query(start, end, q),
        lambda r: [r['changer_name'], r['changer_alias'], r['target_name'], r['target_alias'], r['role_label'], event_content(r),
                   r['reason'], r['ip'] or '', kst_text(r['changed_at'])], order='changed_at DESC,id DESC')

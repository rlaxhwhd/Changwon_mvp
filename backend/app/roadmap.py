"""로드맵·IAP — 현재 계획 1벌, 세대 스냅샷, 변경 요청.

비교과(programs.py)·채용(jobs.py)의 규약을 그대로 따른다: 부모 FOR UPDATE → 자식 순서로
잠그고, 쓰기는 version 낙관적 잠금, 중복은 Idempotency-Key, 이력은 append-only 다.

로드맵에서 달라지는 것 다섯:
  ① 수가 둘이다. roadmapVersion(세대)은 재생성마다, version(lock_version)은 칸 하나를
     고쳐도 오른다. 클라이언트는 둘 다 보내고 서버는 둘 다 검사한다.
  ② 계획은 언제나 1벌이다. 재생성은 구계획을 스냅샷으로 얼린 뒤 15칸을 새로 만들고
     아무것도 이월하지 않는다(PROCESS.md §6-6). 확정본과 초안을 동시에 보관하지 않는다.
  ③ 학생에게는 확정된 계획만 보인다. 해당 연도 CARE7+를 완료했다면 재생성 중에도
     메뉴 접근을 유지한다. 연도별 잠금 판정은 gates.py에서 한다.
  ④ 15칸의 내용은 우리가 만들지 않는다. 이미 승인된 산출물(provider)을 받아 채택할 뿐이고,
     없으면 503 이다. 문구를 채우거나 학년·학과로 추정하지 않는다(CLAUDE.md 14조).
  ⑤ 프로그램 칸은 비교과가 정본이다. 상태·프로그램·편입·만료는 편집 DTO 에서 받지 않는다.
"""
import hashlib
import json
from datetime import datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from .auth import principal, require_staff
from .db import connection
from . import job_advice
from .roadmap_generator import available, provider_name, generate_outcome, unavailable
from .gates import MESSAGES, is_care7_request, program_gate
from .roadmap_candidates import PROGRAM_WINDOWS_SQL, eco_title, http_url
# 0035 선택형 편집·요청 — 생성과 같은 후보 함수를 exclude_plan=True 로 쓴다(§6).
from .roadmap_candidates import course_candidates, eco_candidates, program_candidates, student_context
# 멱등 저장과 메뉴 권한 술어는 채용에서 이미 확정된 것을 그대로 쓴다(CLAUDE.md 12조).
from .jobs import MENU_PREDICATE, idempotent, remember

router = APIRouter()
SEOUL = ZoneInfo('Asia/Seoul')
PLAN_MENU = 'roadmap.0'
REQUEST_MENU = 'roadmap.1'
STATS_MENU = 'roadmap.2'
# 개설 fanout(exclusive)과 학생별 계획 쓰기(shared)의 순서를 통일하는 lifecycle 락.
LIFECYCLE_LOCK = 480093
AXES = ('IAP', 'CORE', 'GROWTH')
# 0034 §3-4 — 축별 BASE 칸 수 범위(min·max 는 DB 지연 트리거 dc.roadmap_shape_valid 와 같다, 확정 계획만)와
# 생성·편집·요청 승인 정책 한도(앱 전용). 정책 숫자는 여기 한 곳만 고친다.
AXIS_LIMITS = {
    'IAP': {'min': 0, 'max': 5, 'upcoming': 2},
    'CORE': {'min': 0, 'max': 8, 'enrolled': 2, 'eco': 3},
    'GROWTH': {'min': 1, 'max': 5},
}
# 시스템관리 → 코드관리 「로드맵 추천 칸 수」(ROADMAP_CELL_LIMIT, 마이그레이션 198) — AI 생성이 고르는 칸 수의
# 최소·최대. 상한(cap)은 DB 트리거 범위(IAP 5·CORE 8)라 넘길 수 없다. 코드가 없거나 비활성이면 기본값.
CELL_LIMIT_DEFAULTS = {'IAP_TOTAL': (0, 5), 'IAP_UPCOMING': (0, 2), 'CORE_TOTAL': (0, 8),
                       'CORE_MAJOR': (0, 8), 'CORE_LIBERAL': (0, 8), 'CORE_ECO': (0, 3)}
CELL_LIMIT_CAPS = {code: AXIS_LIMITS[code.split('_')[0]]['max'] for code in CELL_LIMIT_DEFAULTS}
CELL_LIMIT_PARTS = {'IAP_TOTAL': ('IAP_UPCOMING',), 'CORE_TOTAL': ('CORE_MAJOR', 'CORE_LIBERAL', 'CORE_ECO')}


def default_cell_limits():
    return {code: {'min': lo, 'max': hi} for code, (lo, hi) in CELL_LIMIT_DEFAULTS.items()}


def cell_limits(conn):
    limits = default_cell_limits()
    for row in conn.execute('''SELECT code,payload FROM dc.code_item
      WHERE group_code='ROADMAP_CELL_LIMIT' AND is_active''').fetchall():
        if row['code'] in limits:
            limits[row['code']] = {'min': int(row['payload']['min']), 'max': int(row['payload']['max'])}
    return limits


PRIORITIES = ('P0', 'P1', 'P2')
IMPORTANCES = ('REQUIRED', 'IMPORTANT', 'RECOMMENDED')
# 시드 산출물의 한글 중요도 → 코드. 판정이 아니라 표기 변환이다.
IMPORTANCE_CODE = {'필수': 'REQUIRED', '중요': 'IMPORTANT', '권장': 'RECOMMENDED'}
SNAPSHOT_SCHEMA = 2


def fail(status: int, code: str, message: str, **extra):
    """신규 API 의 오류는 코드를 갖는다. 화면이 문자열을 파싱해 분기하지 않게 한다."""
    raise HTTPException(status, {'code': code, 'message': message, **extra})


# ── 인가 ────────────────────────────────────────────────────────────────

def has_menu(conn, user, menu_code) -> bool:
    if user['kind'] != 'STAFF':
        return False
    if user['profile'].get('role') in ('career','psych') and menu_code in (PLAN_MENU, REQUEST_MENU, 'students.1'):
        return True
    return conn.execute(MENU_PREDICATE, (menu_code, user['intg_uid'], user['intg_uid'])).fetchone()['ok']


def resolve_student(conn, user, identity, menu_code=PLAN_MENU):
    """학생 해석. 교직원은 메뉴 권한과 담당 범위를 **둘 다** 통과해야 한다.
    auth.student_access 의 「과거 상담 담당이면 허용」 우회 경로를 가져오지 않는다."""
    student = conn.execute('''SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid)
      WHERE p.alias=%s OR s.intg_uid=%s''', (identity, identity)).fetchone()
    if not student:
        fail(404, 'NOT_FOUND', '학생을 찾을 수 없습니다.')
    if user['kind'] == 'STUDENT':
        if user['intg_uid'] != student['intg_uid']:
            fail(404, 'NOT_FOUND', '학생을 찾을 수 없습니다.')
        return student
    if not has_menu(conn, user, menu_code):
        fail(403, 'MENU_DENIED', '로드맵 업무 권한이 없습니다.')
    if user['profile'].get('role') not in ('career','psych') and not conn.execute('SELECT 1 FROM dc.staff_student_scope WHERE staff_uid=%s AND student_uid=%s',
                        (user['intg_uid'], student['intg_uid'])).fetchone():
        fail(404, 'NOT_FOUND', '학생을 찾을 수 없습니다.')
    return student


def require_plan_staff(conn, user, menu_code=PLAN_MENU):
    require_staff(user)
    if not has_menu(conn, user, menu_code):
        fail(403, 'MENU_DENIED', '로드맵 업무 권한이 없습니다.')


def scope_condition(user, column):
    if user['kind'] == 'STUDENT':
        return f'{column}=%s', [user['intg_uid']]
    if user['profile'].get('role') in ('career','psych'):
        return 'true', []
    return (f'EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid={column})',
            [user['intg_uid']])


# ── 잠금 ────────────────────────────────────────────────────────────────

def lifecycle_lock(conn, exclusive: bool):
    """개설·편입 조건 변경은 exclusive, 학생별 생성/편집/확정·수료 연동은 shared.
    진입점 첫 줄에서 잡는다 — sync_roadmap 안에서 뒤늦게 잡으면 program 락과 역전된다."""
    conn.execute('SELECT pg_advisory_xact_lock(%s)' if exclusive
                 else 'SELECT pg_advisory_xact_lock_shared(%s)', (LIFECYCLE_LOCK,))


def lock_plan(conn, uid, lock=True):
    """학생 키의 advisory lock 을 먼저 잡아 「아직 계획이 없는 동시 생성」을 직렬화한 뒤
    계획 행을 잠근다. 계획이 없으면 잠글 행 자체가 없어 행 락만으로는 경쟁을 막지 못한다."""
    if lock:
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('roadmap:' + uid,))
    return conn.execute('SELECT * FROM dc.roadmap WHERE student_uid=%s' + (' FOR UPDATE' if lock else ''),
                        (uid,)).fetchone()


def check_versions(row, roadmap_version, lock_version):
    if row['version'] != roadmap_version or row['lock_version'] != lock_version:
        fail(409, 'VERSION_CONFLICT', '다른 담당자가 변경했습니다. 새로 조회한 뒤 수정하세요.',
             currentRoadmapVersion=row['version'], currentVersion=row['lock_version'])


# ── 읽기 ────────────────────────────────────────────────────────────────

def as_of(conn):
    """한 요청은 하나의 시각을 쓴다. 문장마다 now() 를 다시 부르면 목록과 상세가 어긋난다."""
    return conn.execute('SELECT now() AS t').fetchone()['t']


def link_dto(row):
    """연결 칸의 원천 키(0034 §5-2). 글 칸·옛 칸은 None. 학생 성적 값은 넣지 않는다."""
    kind = row.get('link_kind')
    if not kind:
        return None
    link = {'kind': kind, 'url': row.get('link_url'), 'snapshot': row.get('link_snapshot') or {}}
    if kind == 'PROGRAM':
        link['programId'] = row['program_id']
    elif kind == 'COURSE':
        link.update(curiNum=row['course_curi_num'], term=row['course_term'], courseState=row['course_state'])
    else:
        link.update(ecoProgramId=row['eco_program_id'], ecoTopicId=row['eco_topic_id'])
    return link


def cell_dto(row):
    return {
        'id': row['id'], 'title': row['title'], 'priority': row['priority'],
        'importance': row['importance'], 'why': row['why'], 'editorNote': row['editor_note'],
        # 사람이 채택한 문구와 AI 원문을 구분한다. 화면은 표시값 하나(why)를 쓰고,
        # 출처를 알아야 하는 곳만 reasonOrigin/aiSuggestionId 를 읽는다.
        'reasonOrigin': 'EDITOR' if row['editor_note'] else ('AI' if row['ai_suggestion_id'] else 'LEGACY'),
        'aiSuggestionId': row['ai_suggestion_id'],
        'status': row['status'], 'origin': row['origin_code'], 'axis': row['axis'],
        'position': row['position'], 'programId': row['program_id'], 'entry': row['entry'],
        'expiresAt': row['expires_at'], 'completedAt': row['completed_at'],
        'completionSource': row['completion_source_code'], 'version': row['version'],
        'alive': row.get('alive', True),
        **({'qualificationId':row['qid'],'qualificationKind':row['category']} if row.get('category') else {}),
        # 0034: 기존 키·타입은 그대로 두고 두 키만 더한다.
        'link': link_dto(row), 'sources': row.get('source_refs') or [],
    }


def effective_items(conn, uid, moment):
    items = conn.execute('''SELECT (item).*,qid,category,effective_status,verified_at,
      dc.roadmap_item_alive(effective_status,(item).entry,(item).expires_at,%s) AS alive
      FROM dc.roadmap_effective(%s,%s) ORDER BY (item).axis,(item).position,(item).id''',
      (moment,uid,moment)).fetchall()
    for item in items:
        if item['category']:
            item.update(status=item['effective_status'],completed_at=item['verified_at'],
                        completion_source_code='VERIFIED' if item['verified_at'] else None)
    return items


def plan_body(conn, uid, moment):
    axes = conn.execute('''SELECT * FROM dc.roadmap_axis WHERE student_uid=%s
      ORDER BY CASE axis WHEN 'IAP' THEN 1 WHEN 'CORE' THEN 2 ELSE 3 END''', (uid,)).fetchall()
    items = effective_items(conn, uid, moment)
    grouped = {axis['axis']: [] for axis in axes}
    for item in items:
        # 만료된 추천 칸은 목록에서 걸러 낸다 — 화면이 살아 있는지 다시 판단하지 않는다.
        if item['alive'] and item['axis'] in grouped:
            grouped[item['axis']].append(cell_dto(item))
    return [{'axis': a['axis'], 'headline': a['headline'], 'rationale': a['rationale'],
             'editorNote': a['editor_note'], 'aiSuggestionId': a['ai_suggestion_id'],
             'cells': grouped[a['axis']]} for a in axes]


def progress_of(conn, uid, moment):
    """집계는 SQL 이 한다(CLAUDE.md 10조). 전체는 뷰·목록과 같은 함수를 쓴다."""
    total = conn.execute('SELECT * FROM dc.roadmap_progress(%s,%s)', (uid, moment)).fetchone()
    rows = conn.execute('''SELECT (item).axis,count(*) FILTER(WHERE effective_status='DONE')::int AS done,count(*)::int AS total,
      COALESCE(round(100.0*count(*) FILTER(WHERE effective_status='DONE')/NULLIF(count(*),0))::int,0) AS pct
      FROM dc.roadmap_effective(%s,%s) WHERE dc.roadmap_item_alive(effective_status,(item).entry,(item).expires_at,%s)
      GROUP BY (item).axis''', (uid, moment, moment)).fetchall()
    by_axis = {axis: {'done': 0, 'total': 0, 'pct': 0} for axis in AXES}
    for row in rows:
        by_axis[row['axis']] = {'done': row['done'], 'total': row['total'], 'pct': row['pct']}
    return dict(total), by_axis


def plan_dto(conn, uid, row, moment, capabilities):
    progress, by_axis = progress_of(conn, uid, moment)
    return {
        'studentUid': uid, 'roadmapVersion': row['version'], 'version': row['lock_version'],
        'status': row['status_code'], 'confirmed': row['confirmed'],
        'targetRole': row['target_role'], 'targetCompany': row['target_company'],
        'counselRequestId': row['counsel_request_id'], 'basisKind': row['basis_kind'],
        'aiRunId': row['ai_run_id'], 'axes': plan_body(conn, uid, moment),
        'progress': progress, 'byAxis': by_axis, 'updatedAt': row['updated_at'],
        'confirmedAt': row['confirmed_at'], 'capabilities': capabilities, 'asOf': moment,
    }


def capabilities_for(conn, user, student, row):
    manage = user['kind'] == 'STAFF' and has_menu(conn, user, PLAN_MENU)
    return {
        'canEdit': bool(manage and row),
        'canConfirm': bool(manage and row and row['status_code'] != 'CONFIRMED'),
        'canGenerate': bool(manage and not row and available(student)),
        'canRegenerate': bool(manage and row and available(student)),
        'undoGeneration': ('restore' if row['generation_undo']['previous'] else 'cancel')
            if manage and row and row['status_code'] != 'CONFIRMED' and row.get('generation_undo') else None,
        'canRequestChange': user['kind'] == 'STUDENT',
        'providerSource': provider_name() if available(student) else None,
    }


@router.get('/roadmap/capabilities')
def roadmap_capabilities(user=Depends(principal, scope='function'),
                         conn=Depends(connection, scope='function')):
    """화면·부팅 로더가 무엇을 부를 수 있는지. 미제공 기능은 호출하기 전에 걸러진다 —
    권한 없는 역할이 목록을 불러 403 을 화면에 띄우는 일이 없어야 한다
    (jobs/capabilities 와 같은 규약)."""
    return {
        'canManagePlans': has_menu(conn, user, PLAN_MENU),
        'canManageRequests': has_menu(conn, user, REQUEST_MENU),
        'canViewStats': has_menu(conn, user, STATS_MENU),
        # 학생은 본인 변경 요청만 보고 쓴다 — 메뉴 권한과 무관하다.
        'canRequestChange': user['kind'] == 'STUDENT',
    }


@router.get('/students/{identity}/roadmap')
def student_roadmap(identity: str, user=Depends(principal, scope='function'),
                    conn=Depends(connection, scope='function')):
    student = resolve_student(conn, user, identity)
    uid = student['intg_uid']
    row = lock_plan(conn, uid, lock=False)
    caps = capabilities_for(conn, user, student, row)
    # 학생에게는 확정 전까지 계획이 보이지 않는다(04-decisions Q1). 빈 화면이 아니라
    # 사유와 다음 경로를 함께 내려보낸다(PROCESS.md §2 구현규칙 1).
    if not row or (user['kind'] == 'STUDENT' and row['status_code'] != 'CONFIRMED'):
        return {'roadmap': None, 'capabilities': caps, 'gate': program_gate(conn, uid),
                'pending': bool(row)}
    return {'roadmap': plan_dto(conn, uid, row, as_of(conn), caps), 'capabilities': caps,
            'gate': program_gate(conn, uid), 'pending': False}


def list_filters(user, status, hasRoadmap, collegeCode, deptCode, studentType, q):
    condition, values = scope_condition(user, 's.intg_uid')
    where = [condition]
    if status:
        where.append('r.status_code=%s')
        values.append(status)
    if hasRoadmap in ('true', 'false'):
        where.append('r.student_uid IS NOT NULL' if hasRoadmap == 'true' else 'r.student_uid IS NULL')
    # 대학·학과는 코드 쌍으로 건다. 학과명 매칭은 하지 않는다(CLAUDE.md 7조) —
    # 동명 학과가 과정별로 존재해 이름으로 고르면 다른 학과가 섞인다.
    if collegeCode:
        where.append('s.college_code=%s')
        values.append(collegeCode)
    if deptCode:
        where.append('s.dept_code=%s')
        values.append(deptCode)
    if studentType:
        where.append('t.student_type=%s')
        values.append(studentType)
    if q and q.strip():
        where.append("concat_ws(' ',p.name,s.student_no) ILIKE %s")
        values.append('%' + q.strip().replace('%', '\\%').replace('_', '\\_') + '%')
    return ' AND '.join(f'({x})' for x in where), values


LIST_FROM = '''FROM dc.student s JOIN dc.person p USING(intg_uid)
 LEFT JOIN dc.roadmap r ON r.student_uid=s.intg_uid
 LEFT JOIN LATERAL (SELECT student_type FROM dc.current_student_type e WHERE e.student_uid=s.intg_uid
                     ORDER BY decided_at DESC,id DESC LIMIT 1) t ON true'''


@router.get('/roadmaps')
def list_roadmaps(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                  status: str | None = None, hasRoadmap: str | None = None,
                  collegeCode: str | None = None, deptCode: str | None = None,
                  studentType: str | None = None, q: str = Query('', max_length=200),
                  user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    require_plan_staff(conn, user)
    condition, values = list_filters(user, status, hasRoadmap, collegeCode, deptCode, studentType, q)
    moment = as_of(conn)
    total = conn.execute(f'SELECT count(*) AS n {LIST_FROM} WHERE {condition}', values).fetchone()['n']
    rows = conn.execute(f'''SELECT p.alias AS "studentId",p.name AS "studentName",s.student_no AS "studentNo",
      s.major_label AS "studentMajor",s.grade,s.college_code AS "collegeCode",s.dept_code AS "deptCode",
      t.student_type AS "studentType",r.status_code AS status,r.confirmed,r.version AS "roadmapVersion",
      r.lock_version AS version,r.target_role AS "targetRole",r.updated_at AS "updatedAt",
      (r.student_uid IS NOT NULL) AS "hasRoadmap",(%s AND (%s OR s.detail ? 'roadmapOutcome')) AS "canGenerate",
      g.done,g.total,g.pct {LIST_FROM}
      LEFT JOIN LATERAL dc.roadmap_progress(s.intg_uid,%s) g ON true
      WHERE {condition} ORDER BY p.name,s.student_no LIMIT %s OFFSET %s''',
      [bool(provider_name()), provider_name() != 'fixture', moment, *values, pageSize, (page - 1) * pageSize]).fetchall()
    items = [{**{k: v for k, v in row.items() if k not in ('done', 'total', 'pct')},
              'progress': {'done': row['done'], 'total': row['total'], 'pct': row['pct']}} for row in rows]
    return dict(items=items, totalCount=total, page=page, pageSize=pageSize, asOf=moment)


@router.get('/roadmaps/summary')
def roadmap_summary(status: str | None = None, hasRoadmap: str | None = None,
                    collegeCode: str | None = None, deptCode: str | None = None,
                    studentType: str | None = None, q: str = Query('', max_length=200),
                    user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """이행률 분포·상태 카운트는 전부 SQL 이다. 화면이 전 학생을 받아 세지 않는다."""
    require_plan_staff(conn, user, STATS_MENU)
    condition, values = list_filters(user, status, hasRoadmap, collegeCode, deptCode, studentType, q)
    moment = as_of(conn)
    row = conn.execute(f'''SELECT count(*)::int AS total,
      count(*) FILTER(WHERE r.student_uid IS NOT NULL)::int AS "withRoadmap",
      count(*) FILTER(WHERE r.status_code='DRAFT')::int AS draft,
      count(*) FILTER(WHERE r.status_code='REVIEW')::int AS review,
      count(*) FILTER(WHERE r.confirmed)::int AS confirmed,
      count(*) FILTER(WHERE r.student_uid IS NULL AND %s AND (%s OR s.detail ? 'roadmapOutcome'))::int AS "generatable",
      COALESCE(round(avg(g.pct) FILTER(WHERE r.student_uid IS NOT NULL))::int,0) AS "averageProgress",
      count(*) FILTER(WHERE r.student_uid IS NOT NULL AND g.pct<30)::int AS "band0",
      count(*) FILTER(WHERE r.student_uid IS NOT NULL AND g.pct>=30 AND g.pct<60)::int AS "band30",
      count(*) FILTER(WHERE r.student_uid IS NOT NULL AND g.pct>=60 AND g.pct<80)::int AS "band60",
      count(*) FILTER(WHERE r.student_uid IS NOT NULL AND g.pct>=80)::int AS "band80"
      {LIST_FROM} LEFT JOIN LATERAL dc.roadmap_progress(s.intg_uid,%s) g ON true
      WHERE {condition}''', [bool(provider_name()), provider_name() != 'fixture', moment, *values]).fetchone()
    return {'summary': {k: row[k] for k in ('total', 'withRoadmap', 'draft', 'review', 'confirmed',
                                            'generatable', 'averageProgress')},
            'bands': [{'from': 0, 'to': 29, 'count': row['band0']}, {'from': 30, 'to': 59, 'count': row['band30']},
                      {'from': 60, 'to': 79, 'count': row['band60']}, {'from': 80, 'to': 100, 'count': row['band80']}],
            'asOf': moment}


@router.get('/students/{identity}/roadmap/generation-capability')
def generation_capability(identity: str, user=Depends(principal, scope='function'),
                          conn=Depends(connection, scope='function')):
    student = resolve_student(conn, user, identity)
    source = available(student)
    row = lock_plan(conn, student['intg_uid'], lock=False)
    if not source:
        return {'canGenerate': False, 'providerSource': None, 'targetRole': None,
                'reasonCode': 'ROADMAP_GENERATOR_UNAVAILABLE',
                'message': '로드맵 생성 서비스 설정이 필요합니다.'}
    # 산출물 본문(15칸·이유)은 여기서 내려보내지 않는다 — 생성 트랜잭션이 서버에서 채택한다.
    return {'canGenerate': True, 'providerSource': provider_name(), 'targetRole': (student['detail'] or {}).get('targetRole'),
            'currentStatus': row['status_code'] if row else None, 'reasonCode': None, 'message': None}


# ── 사건 ────────────────────────────────────────────────────────────────

def plan_event(conn, user, uid, version, action, after, *, before=None, cause=None,
               lock_before=None, lock_after=None, reason_text='', transaction_id=None):
    return conn.execute('''INSERT INTO dc.roadmap_event(student_uid,roadmap_version,lock_version_before,
      lock_version_after,action_code,cause_kind,cause_id,actor_uid,before_value,after_value,reason,transaction_id)
      VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
      (uid, version, lock_before, lock_after, action, cause[0] if cause else None,
       cause[1] if cause else None, user['intg_uid'],
       Jsonb(jsonable_encoder(before)) if before is not None else None,
       Jsonb(jsonable_encoder(after)), reason_text, transaction_id or uuid4())).fetchone()['id']


def item_event(conn, user, uid, version, item_id, action, before, after, *, cause=None, transaction_id=None):
    conn.execute('''INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,
      schema_version,roadmap_version,action_code,cause_kind,cause_id,item_version_before,item_version_after,
      transaction_id) VALUES(%s,%s,%s,%s,%s,2,%s,%s,%s,%s,%s,%s,%s)''',
      (uid, item_id, user['intg_uid'], Jsonb(jsonable_encoder(before)) if before is not None else Jsonb({}),
       Jsonb(jsonable_encoder(after)), version, action, cause[0] if cause else None,
       cause[1] if cause else None, (before or {}).get('version'), (after or {}).get('version'),
       transaction_id or uuid4()))


def touch(conn, user, uid):
    return conn.execute('''UPDATE dc.roadmap SET lock_version=lock_version+1,updated_at=now(),updated_by=%s
      WHERE student_uid=%s RETURNING *''', (user['intg_uid'], uid)).fetchone()


# ── 생성·재생성 ──────────────────────────────────────────────────────────

class Generate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    counselRequestId: str = Field(min_length=1, max_length=200)
    targetRole: str | None = Field(default=None, min_length=1, max_length=200)
    # 희망 기업(선택, 2026-10-29) — 입력하면 그 기업 기준으로 칸을 추천하고 계획에 {name} 으로 남긴다.
    targetCompany: str | None = Field(default=None, min_length=1, max_length=200)
    expectedRoadmapVersion: int = Field(ge=0)
    expectedVersion: int = Field(ge=0)
    reason: str = Field(default='', max_length=2000)


def check_counsel_basis(conn, uid, request_id, lock=True, initial=False):
    """생성 근거가 되는 상담. 학생·트랙·상태·취소 여부를 전부 서버가 확인한다.
    첫 로드맵은 완료된 상담에서만 난다(상담 완료 → 생성 → 확정, 2026-09-18). 재생성은
    확정된 다음 상담(재상담)에서도 미리 만들 수 있고, 그 상담의 완료가 계획을 함께 확정한다."""
    row = conn.execute('''SELECT * FROM dc.counsel_request WHERE id=%s AND student_uid=%s''' + (' FOR SHARE' if lock else ''),
                       (request_id, uid)).fetchone()
    if not row:
        fail(422, 'INVALID_COUNSEL_BASIS', '이 학생의 상담이 아닙니다.')
    if not is_care7_request(row):
        fail(422, 'INVALID_COUNSEL_BASIS', 'CARE 7+ 진로·취업 상담에서만 로드맵을 만듭니다.')
    if row['status_code'] not in ('CONFIRMED', 'DONE'):
        fail(422, 'INVALID_COUNSEL_BASIS', '확정된 상담 예약에서만 로드맵을 만듭니다.')
    if initial and row['status_code'] != 'DONE':
        fail(422, 'INVALID_COUNSEL_BASIS', '상담일지를 저장 후 완료 처리한 뒤 로드맵을 만들 수 있습니다.')
    from .care7_cycle import annual_status, completed_tests, year_start
    annual = annual_status(conn, uid)
    # 학생상담센터 연계 유형(T5)은 CARE 7+ 로드맵을 만들지 않는다 — 연도와 무관하게 막는다(2026-12-15).
    if annual['psychCenter']:
        fail(409, 'PSYCH_CENTER_TYPE', MESSAGES['PSYCH_CENTER_TYPE'])
    if year_start().year >= 2027 and not annual['eligible']:
        done = completed_tests(conn, uid)
        from .diagnosis_retake import diagnostic_type
        rule = conn.execute('SELECT lower(follow_up_test) AS test FROM dc.student_type_code WHERE code=%s',
                            (diagnostic_type(conn, uid),)).fetchone()
        required = ('ccore', rule['test'] if rule else None)
        basis = max((done[test] for test in required if test in done), default=year_start())
        if (not annual['followUpDone'] or row['status_code'] != 'DONE'
                or not row['completed_at'] or row['completed_at'] < basis):
            fail(409, 'ANNUAL_COUNSEL_REQUIRED', '올해 진단과 후속진단을 마친 뒤 완료한 CARE 7+ 상담으로 새 로드맵을 생성해 주세요.')
    cycle = conn.execute('''SELECT q.status,a.completed_at FROM dc.diagnosis_retake q
      LEFT JOIN dc.diagnosis_attempt a ON a.id=q.completed_attempt_id
      LEFT JOIN dc.roadmap r ON r.student_uid=q.student_uid
      WHERE q.student_uid=%s AND q.test_id='ccore' AND q.status IN ('APPROVED','COMPLETED')
        AND (q.status='APPROVED' OR r.student_uid IS NULL OR NOT r.confirmed OR r.version IS NOT DISTINCT FROM q.roadmap_version)
      ORDER BY q.id DESC LIMIT 1''', (uid,)).fetchone()
    if cycle:
        from .gates import diagnosis_gate
        _, reasons = diagnosis_gate(conn, uid)
        after_diagnosis = row['completed_at'] if row['status_code'] == 'DONE' else row['requested_at']
        if cycle['status'] != 'COMPLETED' or reasons or not after_diagnosis or after_diagnosis <= cycle['completed_at']:
            fail(409, 'RETEST_COUNSEL_REQUIRED', '재진단과 유형별 후속진단을 마친 뒤 새 CARE 7+ 상담에서 로드맵을 생성해 주세요.')
    return row


def target_company(body, source):
    """상담사가 입력한 희망 기업이 정본이다 — 모델이 바꿔 쓴 이름을 저장하지 않는다."""
    return {'name': body.targetCompany} if body.targetCompany else source['targetCompany']


def adopt_run(conn, user, student, counsel, source, target_role, generation):
    """검증된 산출물을 채택하고 모델·입력 스냅샷·생성 출처를 불변 이력으로 남긴다."""
    payload = {'studentUid': student['intg_uid'], 'counselRequestId': counsel['id'],
               'targetRole': target_role, 'roadmapVersion': generation,
               'axes': [a['axis'] for a in source['axes']]}
    payload = source.get('_input', payload)
    type_row = conn.execute('''SELECT id,student_type FROM dc.current_student_type WHERE student_uid=%s
      ORDER BY decided_at DESC,id DESC LIMIT 1''', (student['intg_uid'],)).fetchone()
    payload.setdefault('typeContext', {'source': 'STUDENT_TYPE_EVENT',
        'baseTypeEventId': str(type_row['id']) if type_row else None,
        'code': type_row['student_type'] if type_row else None})
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    run_id = 'ai_roadmap_' + student['intg_uid'] + '_v' + str(generation) + '_' + uuid4().hex[:8]
    conn.execute('''INSERT INTO dc.ai_run(id,kind_code,student_uid,subject_kind,subject_id,model,requested_by,
      schema_version,input_hash,input_snapshot,source_ref) VALUES(%s,'ROADMAP_GENERATION',%s,'ROADMAP',%s,
      %s,%s,1,%s,%s,%s)''',
      (run_id, student['intg_uid'], student['intg_uid'] + ':' + str(generation), source.get('_model', 'fixture'), user['intg_uid'], digest,
       Jsonb(payload),
       Jsonb(source.get('_source', {'kind': 'SEED_ROADMAP_OUTCOME', 'studentUid': student['intg_uid']}))))
    suggestions = {}
    position = 0
    for axis in source['axes']:
        position += 1
        suggestions[('axis', axis['axis'])] = conn.execute('''INSERT INTO dc.ai_suggestion(run_id,position,
          category,title,detail,meta) VALUES(%s,%s,'axis',%s,%s,%s) RETURNING id''',
          (run_id, position, axis['headline'], axis['rationale'], Jsonb({'axis': axis['axis']}))).fetchone()['id']
    for axis in source['axes']:
        for index, cell in enumerate(axis['cells'], start=1):
            position += 1
            suggestions[('item', axis['axis'], index)] = conn.execute('''INSERT INTO dc.ai_suggestion(run_id,
              position,category,title,detail,meta) VALUES(%s,%s,'item',%s,%s,%s) RETURNING id''',
              (run_id, position, cell['title'], cell.get('why', ''),
               Jsonb({'axis': axis['axis'], 'position': index}))).fetchone()['id']
    return run_id, suggestions


def source_program_ids(source):
    """생성 산출물이 고른 비교과 id — 칸을 지우거나 넣기 전에 lock_link_parents 로 잠근다(조건 4)."""
    return [cell['link']['ref'] for axis in source['axes'] for cell in axis['cells']
            if (cell.get('link') or {}).get('kind') == 'PROGRAM']


def write_plan_body(conn, source, uid, run_suggestions, now):
    """3축 BASE 칸을 쓴다(0034 §5-6). 연결 칸의 제목·연결 열·스냅샷·만료는 link_values(원천 값)로만 만든다 —
    provider 가 보낸 programId·제목·완료 상태는 받지 않는다(조건 2). 새 계획의 모든 칸은 TODO 로 시작하고
    아무것도 이월하지 않는다(PROCESS.md §6-6). 칸 수·하위 한도·연결 필수는 check_axis_rules 가 마지막에 본다.
    now = 후보 판정 시각(예정 판정 기준). 호출자는 고른 program 행을 먼저 잠근다(lock_link_parents)."""
    if len(source['axes']) != 3 or {a['axis'] for a in source['axes']} != set(AXES):
        fail(422, 'INVALID_AXIS_COUNT', '생성 결과의 축 구성이 올바르지 않습니다.')
    created = []
    for axis in source['axes']:
        if len(axis['cells']) > AXIS_LIMITS[axis['axis']]['max']:
            fail(422, 'INVALID_AXIS_COUNT', '생성 결과의 칸 수가 축 한도를 넘었습니다.', axis=axis['axis'])
        conn.execute('''INSERT INTO dc.roadmap_axis(student_uid,axis,headline,rationale,ai_suggestion_id)
          VALUES(%s,%s,%s,%s,%s)''', (uid, axis['axis'], axis['headline'], axis['rationale'],
          run_suggestions.get(('axis', axis['axis']))))
        for position, cell in enumerate(axis['cells'], start=1):
            if cell.get('status') == 'DONE' or cell.get('programId'):
                fail(422, 'INVALID_FIELD', '생성 결과는 완료 칸이나 프로그램 id 를 직접 포함할 수 없습니다.')
            importance = IMPORTANCE_CODE.get(cell['importance'], cell['importance'])
            if cell['priority'] not in PRIORITIES or importance not in IMPORTANCES:
                fail(422, 'INVALID_CODE', '생성 결과의 우선순위·중요도 코드를 확인해 주세요.')
            if cell.get('link'):
                values = link_values(conn, uid, cell['link'], now)
            else:
                values = dict(title=cell['title'], link_kind=None, program_id=None, course_curi_num=None,
                              course_term=None, course_state=None, eco_program_id=None, eco_topic_id=None,
                              link_url=None, link_snapshot=None, entry='NONE', expires_at=None)
            item_id = 'rmi_' + uuid4().hex[:16]
            sources = cell.get('sources') or []
            conn.execute('''INSERT INTO dc.roadmap_item(student_uid,axis,id,position,title,priority,importance,
              why,status,entry,expires_at,origin_code,created_at,ai_suggestion_id,program_id,link_kind,
              course_curi_num,course_term,course_state,eco_program_id,eco_topic_id,link_url,link_snapshot,source_refs)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'TODO',%s,%s,'BASE',now(),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
              (uid, axis['axis'], item_id, position, values['title'], cell['priority'], importance,
               cell.get('why', ''), values['entry'], values['expires_at'],
               run_suggestions.get(('item', axis['axis'], position)), values['program_id'], values['link_kind'],
               values['course_curi_num'], values['course_term'], values['course_state'], values['eco_program_id'],
               values['eco_topic_id'], values['link_url'],
               Jsonb(values['link_snapshot']) if values['link_snapshot'] is not None else None,
               Jsonb(sources) if sources else None))
            created.append(item_id)
    check_axis_rules(conn, uid, now, created_ids=created,
                     configured_limits=source.get('_input', {}).get('cellLimits'))


def snapshot_plan(conn, user, uid, row, moment, transaction_id):
    """재생성 직전에 **지금 화면이 보는 구성 전체**를 얼린다. 숨김·만료 칸과 당시 SQL 집계까지
    함께 동결한다 — 과거 스냅샷을 현재 프로그램 목록으로 다시 계산하지 않는다."""
    progress, by_axis = progress_of(conn, uid, moment)
    items = effective_items(conn, uid, moment)
    axes = conn.execute('SELECT * FROM dc.roadmap_axis WHERE student_uid=%s ORDER BY axis', (uid,)).fetchall()
    type_row = conn.execute('''SELECT e.id,e.student_type,c.label FROM dc.current_student_type e
      LEFT JOIN dc.student_type_code c ON c.code=e.student_type WHERE e.student_uid=%s
      ORDER BY e.decided_at DESC,e.id DESC LIMIT 1''', (uid,)).fetchone()
    payload = {
        'schemaVersion': SNAPSHOT_SCHEMA, 'asOf': moment, 'roadmapVersion': row['version'],
        'lockVersion': row['lock_version'], 'status': row['status_code'], 'basisKind': row['basis_kind'],
        'counselRequestId': row['counsel_request_id'], 'aiRunId': row['ai_run_id'],
        'targetRole': row['target_role'], 'targetCompany': row['target_company'],
        'confirmedAt': row['confirmed_at'], 'confirmedBy': row['confirmed_by'],
        'progress': progress, 'byAxis': by_axis,
        'axes': [{'axis': a['axis'], 'headline': a['headline'], 'rationale': a['rationale'],
                  'editorNote': a['editor_note'], 'aiSuggestionId': a['ai_suggestion_id']} for a in axes],
        'cells': [cell_dto(i) for i in items],
        'studentType': {'eventId': str(type_row['id']), 'code': type_row['student_type'],
                        'label': type_row['label']} if type_row else None,
        'transactionId': str(transaction_id),
    }
    try:
        conn.execute('INSERT INTO dc.roadmap_snapshot(student_uid,version,payload,actor_uid) VALUES(%s,%s,%s,%s)',
                     (uid, row['version'], Jsonb(jsonable_encoder(payload)), user['intg_uid']))
    except Exception as error:
        if getattr(error, 'sqlstate', None) == '23505':
            fail(409, 'SNAPSHOT_VERSION_EXISTS', '이 세대의 스냅샷이 이미 있습니다.')
        raise


def apply_requests(conn, user, uid, roadmap_version, requests, event_id, transaction_id):
    """요청 반영은 실제 편집 트랜잭션 안에서만 일어난다. requestId 만 눌러 완료로 바꾸는
    별도 무근거 API 를 두지 않는다 — 그러면 무엇이 반영됐는지 아무도 모른다."""
    for entry in requests or []:
        row = conn.execute('SELECT * FROM dc.roadmap_request WHERE id=%s FOR UPDATE', (entry.id,)).fetchone()
        if not row or row['student_uid'] != uid:
            fail(404, 'NOT_FOUND', '변경 요청을 찾을 수 없습니다.')
        if row['version'] != entry.expectedVersion:
            fail(409, 'VERSION_CONFLICT', '변경 요청이 이미 처리됐습니다.', currentVersion=row['version'])
        if row['status_code'] != 'REQ':
            fail(409, 'INVALID_TRANSITION', '이미 처리된 변경 요청입니다.')
        if row['roadmap_version'] is not None and row['roadmap_version'] != roadmap_version:
            fail(409, 'STALE_REQUEST_TARGET', '지난 세대의 계획을 가리키는 요청입니다.')
        # 0035 — 선택형 요청은 이 트랜잭션에서 그 요청의 op 가 실제로 실행됐을 때만 반영 처리한다
        # (편집 승인 경로). 재생성 등 다른 경로에서 실행 없이 「반영」으로 바꾸지 않는다.
        if row.get('change_op') in REQUEST_SELECTION_OPS and not conn.execute('''SELECT EXISTS(
            SELECT 1 FROM dc.roadmap_item_event WHERE student_uid=%s AND transaction_id=%s
              AND cause_kind='ROADMAP_REQUEST' AND cause_id=%s) AS ok''', (uid, transaction_id, entry.id)).fetchone()['ok']:
            fail(409, 'SELECTION_REQUEST_NOT_EXECUTED', '선택형 변경 요청은 승인(반영)으로만 처리합니다.', requestId=entry.id)
        after = conn.execute('''UPDATE dc.roadmap_request SET status_code='APPLIED',handled_at=now(),
          handled_by=%s,handling_note=%s,applied_event_id=%s,version=version+1 WHERE id=%s RETURNING *''',
          (user['intg_uid'], entry.note, event_id, entry.id)).fetchone()
        conn.execute('''INSERT INTO dc.roadmap_request_event(request_id,student_uid,action,status_before,
          status_after,version_before,version_after,actor_uid,reason,transaction_id)
          VALUES(%s,%s,'APPLY',%s,%s,%s,%s,%s,%s,%s)''',
          (entry.id, uid, row['status_code'], after['status_code'], row['version'], after['version'],
           user['intg_uid'], entry.note, transaction_id))


def next_generation(conn, uid):
    # Cancellation must not reuse a generation number and accept stale clients.
    return conn.execute('''SELECT COALESCE(max(v),0)+1 AS n FROM (
      SELECT version AS v FROM dc.roadmap WHERE student_uid=%s
      UNION ALL SELECT roadmap_version FROM dc.roadmap_event WHERE student_uid=%s
      UNION ALL SELECT version FROM dc.roadmap_snapshot WHERE student_uid=%s) versions''',
      (uid, uid, uid)).fetchone()['n']


def generation_before(conn, uid, row):
    previous = dict(row)
    previous.pop('generation_undo', None)
    return jsonable_encoder({'previous': previous,
        'axes': conn.execute('SELECT * FROM dc.roadmap_axis WHERE student_uid=%s ORDER BY axis', (uid,)).fetchall(),
        'items': conn.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s ORDER BY axis,position', (uid,)).fetchall()})


class JobRecommend(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    counselRequestId: str = Field(min_length=1, max_length=200)


@router.post('/students/{identity}/roadmap/job-recommendations')
def job_recommendations(identity: str, body: JobRecommend, user=Depends(principal, scope='function'),
                        conn=Depends(connection, scope='function')):
    """직무 지식그래프 후보를 LLM 이 학생 자료와 함께 판단한 추천 최대 5개 — 생성과 같은 권한·상담 근거를 요구하고 아무것도 저장하지 않는다(화면 캐시 전용)."""
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    # 추천은 생성이 아니라 참고 자료다 — 재검사 주기 같은 생성 게이트는 생성 버튼이 맡고,
    # 여기서는 이 학생의 확정·완료된 CARE 7+ 상담인지만 확인한다.
    counsel = conn.execute('SELECT * FROM dc.counsel_request WHERE id=%s AND student_uid=%s',
                           (body.counselRequestId, student['intg_uid'])).fetchone()
    if not counsel or not is_care7_request(counsel) or counsel['status_code'] not in ('CONFIRMED', 'DONE'):
        fail(422, 'INVALID_COUNSEL_BASIS', '확정된 CARE 7+ 상담에서 추천직무를 받을 수 있습니다.')
    # LLM 대기 동안 읽기 트랜잭션을 잡고 있지 않는다(generate 와 같은 이유).
    return job_advice.recommend(conn, student, counsel, before_network=conn.commit)


@router.post('/students/{identity}/roadmap/generate', status_code=201)
def generate(identity: str, body: Generate, idempotency_key: str = Header(min_length=8, max_length=200),
             user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    route = 'POST /students/roadmap/generate'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    if not available(student):
        unavailable()
    if lock_plan(conn, uid, lock=False) is not None:
        fail(409, 'INVALID_TRANSITION', '이미 계획이 있습니다. 재생성을 사용하세요.')
    if body.expectedRoadmapVersion or body.expectedVersion:
        fail(409, 'VERSION_CONFLICT', '아직 계획이 없습니다.', currentRoadmapVersion=0, currentVersion=0)
    counsel = check_counsel_basis(conn, uid, body.counselRequestId, lock=False, initial=True)
    source = generate_outcome(conn, student, counsel, body.targetRole, body.targetCompany, before_network=conn.commit)
    # The read-only input transaction ends before LLM I/O (production idle limit
    # is shorter than inference). Reacquire idempotency and authorization after
    # inference; competing duplicate calls can adopt only one saved result.
    conn.execute('SET LOCAL jit=off')
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    # Network I/O never holds the global lifecycle lock. Recheck after acquiring it.
    lifecycle_lock(conn, exclusive=False)
    if lock_plan(conn, uid) is not None:
        fail(409, 'INVALID_TRANSITION', '이미 계획이 있습니다. 새로 조회해 주세요.')
    counsel = check_counsel_basis(conn, uid, body.counselRequestId, initial=True)
    # 조건 4 — 칸을 넣기 전에 고른 program 행을 id 순 FOR KEY SHARE 로 잠근다(신청 경로와 같은 「program → 칸」 순서).
    lock_link_parents(conn, source_program_ids(source))
    target_role = body.targetRole or source['targetRole']
    generation = next_generation(conn, uid)
    run_id, suggestions = adopt_run(conn, user, student, counsel, source, target_role, generation)
    row = conn.execute('''INSERT INTO dc.roadmap(student_uid,target_role,target_company,version,status_code,
      basis_kind,counsel_request_id,ai_run_id,created_by,updated_by,generation_undo) VALUES(%s,%s,%s,%s,'DRAFT','COUNSEL',%s,%s,%s,%s,'{"previous":null}')
      RETURNING *''', (uid, target_role, Jsonb(target_company(body, source)), generation, counsel['id'], run_id,
      user['intg_uid'], user['intg_uid'])).fetchone()
    write_plan_body(conn, source, uid, suggestions, source.get('_asOf') or as_of(conn))
    transaction_id = uuid4()
    plan_event(conn, user, uid, generation, 'CREATE', {'targetRole': target_role, 'aiRunId': run_id},
               cause=('COUNSEL_REQUEST', counsel['id']), lock_after=row['lock_version'],
               reason_text=body.reason, transaction_id=transaction_id)
    result = plan_dto(conn, uid, row, as_of(conn), capabilities_for(conn, user, student, row))
    return remember(conn, user, route, idempotency_key, digest, result)


class Regenerate(Generate):
    requests: list['RequestRef'] = Field(default_factory=list, max_length=100)


@router.post('/students/{identity}/roadmap/regenerate')
def regenerate(identity: str, body: Regenerate, idempotency_key: str = Header(min_length=8, max_length=200),
               user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """스냅샷 → 교체 → 새 세대가 하나의 트랜잭션이다. 어느 단계가 실패해도 전부 되돌린다."""
    route = 'POST /students/roadmap/regenerate'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    if not available(student):
        unavailable()
    row = lock_plan(conn, uid, lock=False)
    if not row:
        fail(404, 'NOT_FOUND', '계획이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    counsel = check_counsel_basis(conn, uid, body.counselRequestId, lock=False)
    source = generate_outcome(conn, student, counsel, body.targetRole, body.targetCompany, before_network=conn.commit)
    conn.execute('SET LOCAL jit=off')
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    lifecycle_lock(conn, exclusive=False)
    row = lock_plan(conn, uid)
    if not row:
        fail(404, 'NOT_FOUND', '계획이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    counsel = check_counsel_basis(conn, uid, body.counselRequestId)
    # 조건 4 — 구세대 칸을 지우기 **전에** 새로 고른 program 행을 잠근다. 먼저 칸을 지우면
    # 「재생성: 칸 잠금 + program FK 대기 ↔ 수료: program 잠금 + 칸 대기」 교착이 생긴다.
    lock_link_parents(conn, source_program_ids(source))
    transaction_id = uuid4()
    moment = as_of(conn)
    before = plan_dto(conn, uid, row, moment, {})
    undo = generation_before(conn, uid, row) if not body.requests else None
    snapshot_plan(conn, user, uid, row, moment, transaction_id)
    generation = next_generation(conn, uid)
    target_role = body.targetRole or source['targetRole']
    run_id, suggestions = adopt_run(conn, user, student, counsel, source, target_role, generation)
    # 구세대 칸은 이월하지 않는다. 완료·자동편입 칸도 전부 사라지고 스냅샷에만 남는다.
    conn.execute('DELETE FROM dc.roadmap_item WHERE student_uid=%s', (uid,))
    conn.execute('DELETE FROM dc.roadmap_axis WHERE student_uid=%s', (uid,))
    row = conn.execute('''UPDATE dc.roadmap SET version=%s,status_code='DRAFT',target_role=%s,target_company=%s,
      basis_kind='COUNSEL',counsel_request_id=%s,ai_run_id=%s,confirmed_at=NULL,confirmed_by=NULL,
      lock_version=lock_version+1,updated_at=now(),updated_by=%s,generation_undo=%s WHERE student_uid=%s RETURNING *''',
      (generation, target_role, Jsonb(target_company(body, source)), counsel['id'], run_id,
       user['intg_uid'], Jsonb(undo) if undo else None, uid)).fetchone()
    write_plan_body(conn, source, uid, suggestions, source.get('_asOf') or moment)
    event_id = plan_event(conn, user, uid, generation, 'REGENERATE',
                          {'targetRole': target_role, 'aiRunId': run_id}, before=before,
                          cause=('COUNSEL_REQUEST', counsel['id']), lock_before=body.expectedVersion,
                          lock_after=row['lock_version'], reason_text=body.reason,
                          transaction_id=transaction_id)
    apply_requests(conn, user, uid, generation, body.requests, event_id, transaction_id)
    result = plan_dto(conn, uid, row, as_of(conn), capabilities_for(conn, user, student, row))
    return remember(conn, user, route, idempotency_key, digest, result)


# ── 편집 ────────────────────────────────────────────────────────────────

class UndoGeneration(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expectedRoadmapVersion: int = Field(ge=1)
    expectedVersion: int = Field(ge=1)


@router.post('/students/{identity}/roadmap/generation/undo')
def undo_generation(identity: str, body: UndoGeneration,
                    idempotency_key: str = Header(min_length=8, max_length=200),
                    user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    route = 'POST /students/roadmap/generation/undo'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    lifecycle_lock(conn, exclusive=False)
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    row = lock_plan(conn, uid)
    if not row:
        fail(409, 'INVALID_TRANSITION', '취소할 로드맵이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    undo = row.get('generation_undo')
    if row['status_code'] == 'CONFIRMED' or not undo:
        fail(409, 'INVALID_TRANSITION', '새로 생성한 로드맵은 최종 확정 전까지만 되돌릴 수 있습니다.')
    transaction_id = uuid4()
    snapshot_plan(conn, user, uid, row, as_of(conn), transaction_id)
    previous = undo['previous']
    generation = next_generation(conn, uid)
    conn.execute('DELETE FROM dc.roadmap_item WHERE student_uid=%s', (uid,))
    conn.execute('DELETE FROM dc.roadmap_axis WHERE student_uid=%s', (uid,))
    if previous is None:
        conn.execute('DELETE FROM dc.roadmap WHERE student_uid=%s', (uid,))
        result = {'restored': False, 'roadmap': None}
    else:
        row_after = conn.execute('''UPDATE dc.roadmap SET target_role=%s,target_company=%s,
          version=%s,lock_version=lock_version+1,status_code=%s,basis_kind=%s,counsel_request_id=%s,
          ai_run_id=%s,confirmed_at=%s,confirmed_by=%s,created_at=%s,created_by=%s,
          updated_at=now(),updated_by=%s,generation_undo=NULL WHERE student_uid=%s RETURNING *''',
          (previous['target_role'], Jsonb(previous['target_company']), generation, previous['status_code'],
           previous['basis_kind'], previous['counsel_request_id'], previous['ai_run_id'],
           previous['confirmed_at'], previous['confirmed_by'], previous['created_at'], previous['created_by'],
           user['intg_uid'], uid)).fetchone()
        for axis in undo['axes']:
            conn.execute('''INSERT INTO dc.roadmap_axis(student_uid,axis,headline,rationale,editor_note,ai_suggestion_id)
              VALUES(%s,%s,%s,%s,%s,%s)''',
              (uid, axis['axis'], axis['headline'], axis['rationale'], axis['editor_note'], axis['ai_suggestion_id']))
        # Restore all original cells, including hidden/expired cells and completion
        # provenance. Generated columns remain computed by PostgreSQL.
        columns = ('student_uid,axis,id,position,title,priority,importance,why,status,program_id,entry,'
                   'expires_at,version,origin_code,completed_at,completion_source_code,completion_ref,'
                   'created_at,ai_suggestion_id,editor_note,entry_event_id,'
                   'link_kind,course_curi_num,course_term,course_state,eco_program_id,eco_topic_id,'
                   'link_url,link_snapshot,source_refs')
        for item in undo['items']:
            item['version'] += 1
            # 196 이전에 저장된 undo 에는 link_kind 가 없다. program 칸은 PROGRAM 이다(196 backfill 과 같은 뜻).
            if item.get('program_id') and not item.get('link_kind'):
                item['link_kind'] = 'PROGRAM'
            conn.execute(f'''INSERT INTO dc.roadmap_item({columns}) SELECT {columns}
              FROM jsonb_populate_record(NULL::dc.roadmap_item,%s)''', (Jsonb(item),))
        result = {'restored': True,
                  'roadmap': plan_dto(conn, uid, row_after, as_of(conn), capabilities_for(conn, user, student, row_after))}
    plan_event(conn, user, uid, generation, 'UNDO_GENERATION',
               {'restoredVersion': previous['version'] if previous else None, 'cancelledVersion': row['version']},
               before={'roadmapVersion': row['version'], 'aiRunId': row['ai_run_id']},
               lock_before=row['lock_version'], lock_after=row['lock_version'] + 1 if previous else None,
               reason_text='생성 직전 로드맵 복원' if previous else '첫 로드맵 생성 취소',
               transaction_id=transaction_id)
    return remember(conn, user, route, idempotency_key, digest, result)

class RequestRef(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=200)
    expectedVersion: int = Field(ge=1)
    note: str = Field(default='', max_length=2000)


class LinkRef(BaseModel):
    """0035 — 후보 하나를 가리키는 키뿐이다. 제목·연결 열은 서버가 후보 행에서 만든다(조건 2)."""
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    kind: str = Field(pattern='^(PROGRAM|COURSE|ECO_PROGRAM)$')
    ref: str = Field(min_length=1, max_length=200)


# 연결 종류 → 들어갈 수 있는 축(196 roadmap_item_link_axis 와 같다).
LINK_AXIS = {'PROGRAM': 'IAP', 'COURSE': 'CORE', 'ECO_PROGRAM': 'CORE'}
STRUCTURAL_OPS = ('addItem', 'removeItem', 'replaceItem')


class Operation(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    op: str = Field(pattern='^(setAxis|editItem|reorderItems|addItem|removeItem|replaceItem)$')
    axis: str | None = Field(default=None, pattern='^(IAP|CORE|GROWTH)$')
    headline: str | None = Field(default=None, max_length=300)
    itemId: str | None = Field(default=None, max_length=200)
    itemIds: list[str] = Field(default_factory=list, max_length=50)
    expectedItemVersion: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, max_length=200)
    why: str | None = Field(default=None, max_length=2000)
    priority: str | None = Field(default=None, pattern='^(P0|P1|P2)$')
    importance: str | None = Field(default=None, pattern='^(REQUIRED|IMPORTANT|RECOMMENDED)$')
    editorNote: str | None = Field(default=None, max_length=2000)
    link: LinkRef | None = None
    # 승인한 변경 요청에서 만든 op 만 갖는다 — 칸 사건의 원인(ROADMAP_REQUEST)으로 남긴다. 클라이언트는 못 보낸다.
    _request_id: str | None = PrivateAttr(default=None)

    @model_validator(mode='after')
    def shape(self):
        if self.op == 'setAxis' and not self.axis:
            raise ValueError('축을 지정해 주세요.')
        if self.op in ('editItem', 'removeItem', 'replaceItem') and (not self.itemId or self.expectedItemVersion is None):
            raise ValueError('칸과 버전을 지정해 주세요.')
        if self.op == 'reorderItems' and (not self.axis or not self.itemIds):
            raise ValueError('축과 칸 순서를 지정해 주세요.')
        if self.op == 'addItem':
            if not self.axis:
                raise ValueError('칸을 넣을 축을 지정해 주세요.')
            # 성장활동은 글 칸, IAP·핵심역량은 후보에서 고른 칸만 넣는다(Q11). 연결 칸 제목은 원천 값이다.
            if self.axis == 'GROWTH' and (self.link or not self.title):
                raise ValueError('성장활동 칸은 제목을 글로 씁니다.')
            if self.axis != 'GROWTH' and (not self.link or self.title is not None):
                raise ValueError('IAP·핵심역량 칸은 후보에서 골라 넣습니다.')
        if self.op == 'replaceItem' and (not self.link or self.title is not None):
            raise ValueError('교체할 후보를 골라 주세요.')
        if self.op == 'removeItem' and self.link:
            raise ValueError('삭제에는 후보를 보내지 않습니다.')
        return self


class Patch(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expectedRoadmapVersion: int = Field(ge=1)
    expectedVersion: int = Field(ge=1)
    operations: list[Operation] = Field(default_factory=list, max_length=60)
    requests: list[RequestRef] = Field(default_factory=list, max_length=100)
    note: str = Field(default='', max_length=2000)


def get_item(conn, uid, item_id, lock=True):
    row = conn.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s'
                       + (' FOR UPDATE' if lock else ''), (uid, item_id)).fetchone()
    if not row:
        fail(404, 'NOT_FOUND', '칸을 찾을 수 없습니다.')
    return row


CANDIDATE_SOURCES = {'PROGRAM': program_candidates, 'COURSE': course_candidates, 'ECO_PROGRAM': eco_candidates}


def selection_candidate(conn, uid, kind, ref, moment, pool):
    """0035 — 학생 조건에 맞고 지금 계획에 없는 후보(exclude_plan=True) 중 ref 하나. 없으면 None(Q11 a).
    pool 은 한 요청 안의 캐시다 — 강의 후보 조회(수십 ms)를 op 마다 다시 하지 않는다."""
    if kind not in pool:
        if '_ctx' not in pool:
            pool['_ctx'] = student_context(conn, uid)
        # wide = 선택 창과 같은 범위(신청한 비교과·다른 단과대학 강의 포함) — 창에서 고른 것이 저장에서 거부되지 않게.
        pool[kind] = {str(c['ref']): c for c in CANDIDATE_SOURCES[kind](conn, pool['_ctx'], moment, exclude_plan=True,
                                                                         wide=True)}
    return pool[kind].get(str(ref))


def require_candidate(conn, uid, link, axis, moment, pool):
    if LINK_AXIS[link.kind] != axis:
        fail(422, 'INVALID_FIELD', '이 축에 넣을 수 없는 종류입니다.', kind=link.kind, axis=axis)
    candidate = selection_candidate(conn, uid, link.kind, link.ref, moment, pool)
    if not candidate:
        fail(409, 'CANDIDATE_UNAVAILABLE', '학생 조건에 맞지 않거나 이미 로드맵에 있는 항목입니다. 후보를 다시 골라 주세요.',
             kind=link.kind, ref=link.ref)
    return candidate


def lock_operation_parents(conn, uid, operations):
    """조건 4 — 칸을 넣거나 지우기 전에 ops 가 가리키는 program 행(새 후보 + 바꾸거나 지울 칸의 program)을
    id 순 FOR KEY SHARE 로 먼저 잠근다(program → 칸)."""
    ids = {op.link.ref for op in operations if op.link and op.link.kind == 'PROGRAM'}
    targets = [op.itemId for op in operations if op.op in ('removeItem', 'replaceItem')]
    if targets:
        ids |= {r['program_id'] for r in conn.execute('''SELECT program_id FROM dc.roadmap_item
          WHERE student_uid=%s AND id=ANY(%s) AND program_id IS NOT NULL''', (uid, targets)).fetchall()}
    lock_link_parents(conn, ids)


LINK_COLUMNS = ('link_kind', 'program_id', 'course_curi_num', 'course_term', 'course_state', 'eco_program_id',
                'eco_topic_id', 'link_url', 'link_snapshot', 'entry', 'expires_at')


def column_value(name, value):
    return Jsonb(value) if name == 'link_snapshot' and value is not None else value


def selectable_item(conn, uid, op):
    """삭제·교체 대상 칸. 개설 자동 편입 칸은 비교과가 정본이라 여기서 못 바꾼다(§6)."""
    before = get_item(conn, uid, op.itemId)
    if before['origin_code'] == 'AUTO_PROGRAM':
        fail(409, 'INVALID_TRANSITION', '비교과 편입 칸은 프로그램에서만 바뀝니다.')
    if before['version'] != op.expectedItemVersion:
        fail(409, 'VERSION_CONFLICT', '칸이 변경됐습니다. 새로 조회한 뒤 수정하세요.', currentVersion=before['version'])
    return before


def request_cause(op):
    return ('ROADMAP_REQUEST', op._request_id) if op._request_id else None


def add_item(conn, user, uid, generation, op, transaction_id, moment, pool):
    if not conn.execute('SELECT 1 FROM dc.roadmap_axis WHERE student_uid=%s AND axis=%s', (uid, op.axis)).fetchone():
        fail(404, 'NOT_FOUND', '축을 찾을 수 없습니다.')
    if op.axis == 'GROWTH':
        values = dict.fromkeys(LINK_COLUMNS)
        values.update(title=op.title, entry='NONE')
    else:
        candidate = require_candidate(conn, uid, op.link, op.axis, moment, pool)
        values = link_values(conn, uid, candidate, moment)
        pool[op.link.kind].pop(str(op.link.ref), None)              # 같은 묶음에서 두 번 넣지 않는다
    item_id = 'rmi_' + uuid4().hex[:16]
    # 번호는 끝에 임시로 두고, 묶음이 끝나면 renumber_axis 가 BASE 1..n → AUTO 로 다시 매긴다.
    position = conn.execute('''SELECT COALESCE(max(position),0)+1 AS n FROM dc.roadmap_item
      WHERE student_uid=%s AND axis=%s''', (uid, op.axis)).fetchone()['n']
    columns = ('title',) + LINK_COLUMNS
    row = conn.execute(f'''INSERT INTO dc.roadmap_item(student_uid,axis,id,position,priority,importance,why,status,
      origin_code,created_at,{",".join(columns)}) VALUES(%s,%s,%s,%s,%s,%s,%s,'TODO','BASE',now(),
      {",".join(["%s"] * len(columns))}) RETURNING *''',
      (uid, op.axis, item_id, position, op.priority or 'P1', op.importance or 'IMPORTANT', op.why or '',
       *(column_value(c, values[c]) for c in columns))).fetchone()
    item_event(conn, user, uid, generation, item_id, 'CREATE', None, cell_dto(row), cause=request_cause(op),
               transaction_id=transaction_id)
    return item_id


def remove_item(conn, user, uid, generation, op, transaction_id):
    before = selectable_item(conn, uid, op)
    conn.execute('DELETE FROM dc.roadmap_item WHERE student_uid=%s AND id=%s', (uid, op.itemId))
    item_event(conn, user, uid, generation, op.itemId, 'REMOVE', cell_dto(before), {}, cause=request_cause(op),
               transaction_id=transaction_id)
    return before['axis']


def replace_item(conn, user, uid, generation, op, transaction_id, moment, pool):
    """같은 행을 다른 후보로 바꾼다 — id 유지, version+1(§6). 성장활동은 editItem 으로 글을 고친다."""
    before = selectable_item(conn, uid, op)
    if before['axis'] == 'GROWTH':
        fail(422, 'INVALID_FIELD', '성장활동 칸은 글로 고칩니다.')
    if before['status'] == 'DONE':
        fail(409, 'INVALID_TRANSITION', '완료된 칸은 다른 항목으로 바꿀 수 없습니다.')
    candidate = require_candidate(conn, uid, op.link, before['axis'], moment, pool)
    values = link_values(conn, uid, candidate, moment)
    pool[op.link.kind].pop(str(op.link.ref), None)
    columns = ('title',) + LINK_COLUMNS
    # 이유·AI 제안은 바뀐 항목의 것이 아니므로 비운다. 우선순위·중요도·상담 메모는 유지한다.
    after = conn.execute(f'''UPDATE dc.roadmap_item SET {",".join(c + "=%s" for c in columns)},
      why=%s,ai_suggestion_id=NULL,version=version+1 WHERE student_uid=%s AND id=%s RETURNING *''',
      (*(column_value(c, values[c]) for c in columns), op.why or '', uid, op.itemId)).fetchone()
    item_event(conn, user, uid, generation, op.itemId, 'REPLACE', cell_dto(before), cell_dto(after),
               cause=request_cause(op), transaction_id=transaction_id)
    return before['axis']


def run_operations(conn, user, uid, generation, operations, transaction_id):
    structural = any(op.op in STRUCTURAL_OPS for op in operations)
    moment = as_of(conn) if structural else None
    pool = {}
    created, touched = [], set()
    if structural:
        lock_operation_parents(conn, uid, operations)
    previous_limits = edit_cell_counts(conn, uid, moment) if structural else None
    for op in operations:
        if op.op == 'addItem':
            created.append(add_item(conn, user, uid, generation, op, transaction_id, moment, pool))
            touched.add(op.axis)
        elif op.op == 'removeItem':
            touched.add(remove_item(conn, user, uid, generation, op, transaction_id))
            pool.clear()                     # 지운 실물은 다시 후보가 된다
        elif op.op == 'replaceItem':
            touched.add(replace_item(conn, user, uid, generation, op, transaction_id, moment, pool))
            pool.clear()
        elif op.op == 'setAxis':
            before = conn.execute('SELECT * FROM dc.roadmap_axis WHERE student_uid=%s AND axis=%s FOR UPDATE',
                                  (uid, op.axis)).fetchone()
            if not before:
                fail(404, 'NOT_FOUND', '축을 찾을 수 없습니다.')
            conn.execute('''UPDATE dc.roadmap_axis SET headline=COALESCE(%s,headline),
              editor_note=COALESCE(%s,editor_note) WHERE student_uid=%s AND axis=%s''',
              (op.headline, op.editorNote, uid, op.axis))
        elif op.op == 'editItem':
            before = get_item(conn, uid, op.itemId)
            # 프로그램 칸의 정본은 비교과다. 제목·이유까지 여기서 고치면 두 벌이 된다.
            if before['origin_code'] == 'AUTO_PROGRAM':
                fail(409, 'INVALID_TRANSITION', '비교과 편입 칸은 프로그램에서만 바뀝니다.')
            if before['version'] != op.expectedItemVersion:
                fail(409, 'VERSION_CONFLICT', '칸이 변경됐습니다. 새로 조회한 뒤 수정하세요.',
                     currentVersion=before['version'])
            # 연결 칸의 제목은 원천 값이다(0034 조건 2) — 이유·메모·중요도·우선순위만 고친다.
            if before.get('link_kind') and op.title is not None and op.title != before['title']:
                fail(409, 'LINKED_TITLE_LOCKED', '연결된 칸의 제목은 비교과·강의·이뤄드림 원천에서만 바뀝니다.')
            after = conn.execute('''UPDATE dc.roadmap_item SET title=COALESCE(%s,title),
              why=COALESCE(%s,why),priority=COALESCE(%s,priority),importance=COALESCE(%s,importance),
              editor_note=COALESCE(%s,editor_note),version=version+1
              WHERE student_uid=%s AND id=%s RETURNING *''',
              (op.title, op.why, op.priority, op.importance, op.editorNote, uid, op.itemId)).fetchone()
            item_event(conn, user, uid, generation, op.itemId, 'EDIT', cell_dto(before), cell_dto(after),
                       transaction_id=transaction_id)
        else:
            rows = conn.execute('''SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND axis=%s
              AND origin_code='BASE' ORDER BY position FOR UPDATE''', (uid, op.axis)).fetchall()
            if {r['id'] for r in rows} != set(op.itemIds) or len(op.itemIds) != len(rows):
                fail(422, 'INVALID_FIELD', '이 축의 기본 칸 전체를 순서대로 보내야 합니다.')
            # 정렬 유니크가 DEFERRABLE 이라 임시 영역을 거치지 않고 한 번에 다시 쓴다.
            for position, item_id in enumerate(op.itemIds, start=1):
                conn.execute('UPDATE dc.roadmap_item SET position=%s WHERE student_uid=%s AND id=%s',
                             (position, uid, item_id))
            touched.add(op.axis)
    # 0035 §6 — 칸을 넣고 뺀 묶음은 축 규칙(범위·예정·수강 중·이뤄드림·새 칸 연결)을 통과해야 한다.
    # 글만 고친 편집에는 걸지 않는다(옛 로드맵의 편집을 새 정책으로 막지 않는다, Q10).
    if structural:
        check_axis_rules(conn, uid, moment, created_ids=created, previous_limits=previous_limits)
    for axis in sorted(touched):
        renumber_axis(conn, uid, axis)


@router.patch('/students/{identity}/roadmap')
def edit_roadmap(identity: str, body: Patch, idempotency_key: str = Header(min_length=8, max_length=200),
                 user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    route = 'PATCH /students/roadmap'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    lifecycle_lock(conn, exclusive=False)
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    row = lock_plan(conn, uid)
    if not row:
        fail(404, 'NOT_FOUND', '계획이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    transaction_id = uuid4()
    moment = as_of(conn)
    before = plan_dto(conn, uid, row, moment, {})
    # 선택형 요청(추가·교체·삭제) 승인 = 요청의 op 를 같은 run_operations 로 실행한다(§6). 반영 표시는 아래 apply_requests.
    operations = list(body.operations) + request_operations(conn, uid, row['version'], body.requests, moment)
    run_operations(conn, user, uid, row['version'], operations, transaction_id)
    row = touch(conn, user, uid)
    after = plan_dto(conn, uid, row, moment, {})
    event_id = plan_event(conn, user, uid, row['version'], 'EDIT', after, before=before,
                          lock_before=body.expectedVersion, lock_after=row['lock_version'],
                          reason_text=body.note, transaction_id=transaction_id)
    apply_requests(conn, user, uid, row['version'], body.requests, event_id, transaction_id)
    result = plan_dto(conn, uid, row, as_of(conn), capabilities_for(conn, user, student, row))
    return remember(conn, user, route, idempotency_key, digest, result)


class Transition(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expectedRoadmapVersion: int = Field(ge=1)
    expectedVersion: int = Field(ge=1)
    reason: str = Field(default='', max_length=2000)


ALLOWED_TRANSITIONS = {'review': ({'DRAFT', 'REVIEW'}, 'REVIEW', 'REVIEW'),
                       'confirm': ({'DRAFT', 'REVIEW'}, 'CONFIRMED', 'CONFIRM'),
                       'reopen': ({'REVIEW', 'CONFIRMED'}, 'DRAFT', 'REOPEN')}


@router.post('/students/{identity}/roadmap/{action}')
def transition(identity: str, action: str, body: Transition,
               idempotency_key: str = Header(min_length=8, max_length=200),
               user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    if action not in ALLOWED_TRANSITIONS:
        fail(404, 'NOT_FOUND', '알 수 없는 동작입니다.')
    route = 'POST /students/roadmap/' + action
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    lifecycle_lock(conn, exclusive=False)
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    row = lock_plan(conn, uid)
    if not row:
        fail(404, 'NOT_FOUND', '계획이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    allowed, target, event = ALLOWED_TRANSITIONS[action]
    previous = row['status_code']
    if previous not in allowed:
        fail(409, 'INVALID_TRANSITION', '지금 상태에서 할 수 없는 전이입니다.')
    if target == 'CONFIRMED':
        from .care7_cycle import year_start
        if year_start().year >= 2027:
            check_counsel_basis(conn, uid, row['counsel_request_id'])
        # 3축·축별 칸 수 범위는 DB 의 지연 제약이 최종 보증한다. 여기서는 사람이 읽을 오류로 먼저 거른다.
        # roadmap_axis 기준으로 센다 — 칸이 0개인 축도 빠지지 않는다(0034 §3-4).
        counts = conn.execute('''SELECT a.axis,count(i.id)::int AS n FROM dc.roadmap_axis a
          LEFT JOIN dc.roadmap_item i ON i.student_uid=a.student_uid AND i.axis=a.axis AND i.origin_code='BASE'
          WHERE a.student_uid=%s GROUP BY a.axis''', (uid,)).fetchall()
        if (len(counts) != 3 or any(c['axis'] not in AXIS_LIMITS or not
                AXIS_LIMITS[c['axis']]['min'] <= c['n'] <= AXIS_LIMITS[c['axis']]['max'] for c in counts)):
            fail(422, 'INVALID_AXIS_COUNT',
                 '확정하려면 3축이 있고 기본 칸이 IAP 0~5, 핵심역량 0~8, 성장활동 1~5칸이어야 합니다.')
    from .care7_cycle import annual_status
    annual_status(conn, uid)
    row = conn.execute('''UPDATE dc.roadmap SET status_code=%s,
      confirmed_at=CASE WHEN %s='CONFIRMED' THEN now() END,
      confirmed_by=CASE WHEN %s='CONFIRMED' THEN %s END,
      lock_version=lock_version+1,updated_at=now(),updated_by=%s WHERE student_uid=%s RETURNING *''',
      (target, target, target, user['intg_uid'], user['intg_uid'], uid)).fetchone()
    plan_event(conn, user, uid, row['version'], event, {'status': target}, before={'status': previous},
               lock_before=body.expectedVersion, lock_after=row['lock_version'], reason_text=body.reason)
    annual_status(conn, uid)
    result = plan_dto(conn, uid, row, as_of(conn), capabilities_for(conn, user, student, row))
    return remember(conn, user, route, idempotency_key, digest, result)


class Completion(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expectedRoadmapVersion: int = Field(ge=1)
    expectedVersion: int = Field(ge=1)
    expectedItemVersion: int = Field(ge=1)
    done: bool
    reason: str = Field(min_length=1, max_length=2000)
    evidenceRef: dict = Field(default_factory=dict)


@router.post('/students/{identity}/roadmap/items/{item_id}/completion')
def set_completion(identity: str, item_id: str, body: Completion,
                   idempotency_key: str = Header(min_length=8, max_length=200),
                   user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """수동 칸만 상담사가 닫는다. 프로그램 칸은 수료(COMPLETED)만 닫는다(spec_v1 §7.2) —
    성장일지 작성·찜·선발·출석·자기신고로는 어떤 칸도 닫히지 않는다."""
    route = 'POST /students/roadmap/items/completion'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + item_id + body.model_dump_json())
    if saved:
        return saved
    lifecycle_lock(conn, exclusive=False)
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    row = lock_plan(conn, uid)
    if not row:
        fail(404, 'NOT_FOUND', '계획이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    item = get_item(conn, uid, item_id)
    if item['program_id']:
        fail(409, 'INVALID_TRANSITION', '비교과 칸은 수료 처리로만 닫힙니다.')
    # 0034 Q12 — 연결 칸은 원천(수료·학사 이수·이뤄드림 이수)으로만, 성장활동은 학생 본인 체크로만 닫힌다.
    if item.get('link_kind'):
        fail(409, 'INVALID_TRANSITION', '연결된 칸은 원천의 이수 결과로만 닫힙니다.')
    if item['axis'] == 'GROWTH':
        fail(409, 'INVALID_TRANSITION', '성장활동 칸은 학생 본인이 완료를 체크합니다.')
    if item['version'] != body.expectedItemVersion:
        fail(409, 'VERSION_CONFLICT', '칸이 변경됐습니다.', currentVersion=item['version'])
    after = conn.execute('''UPDATE dc.roadmap_item SET status=%s,
      completed_at=CASE WHEN %s THEN now() END,completion_source_code=CASE WHEN %s THEN 'MANUAL' END,
      completion_ref=CASE WHEN %s THEN %s::jsonb END,version=version+1
      WHERE student_uid=%s AND id=%s RETURNING *''',
      ('DONE' if body.done else 'TODO', body.done, body.done, body.done,
       Jsonb({**body.evidenceRef, 'reason': body.reason}), uid, item_id)).fetchone()
    transaction_id = uuid4()
    item_event(conn, user, uid, row['version'], item_id, 'COMPLETE' if body.done else 'REOPEN',
               cell_dto(item), cell_dto(after), transaction_id=transaction_id)
    row = touch(conn, user, uid)
    plan_event(conn, user, uid, row['version'], 'ITEM_COMPLETION', cell_dto(after), before=cell_dto(item),
               cause=('ROADMAP_ITEM', item_id), lock_before=body.expectedVersion,
               lock_after=row['lock_version'], reason_text=body.reason, transaction_id=transaction_id)
    result = plan_dto(conn, uid, row, as_of(conn), capabilities_for(conn, user, student, row))
    return remember(conn, user, route, idempotency_key, digest, result)


class ItemCheck(BaseModel):
    model_config = ConfigDict(extra='forbid')
    done: bool
    expectedItemVersion: int = Field(ge=1)


@router.post('/students/{identity}/roadmap/items/{item_id}/check')
def check_item(identity: str, item_id: str, body: ItemCheck,
               idempotency_key: str = Header(min_length=8, max_length=200),
               user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """0034 §5-1 · Q12 — 성장활동 글 칸의 완료는 학생 본인이 체크한다(상담사는 보기만).
    체크 = TODO → DONE(STUDENT_CHECK), 해제는 학생이 체크한 칸만. 이미 목표 상태면 사건 없이 현재 칸(멱등).
    계획 lock_version 은 올리지 않는다 — 상담사 편집 세션을 깨지 않는다(sync_roadmap 과 같다)."""
    route = 'POST /students/roadmap/items/check'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + item_id + body.model_dump_json())
    if saved:
        return saved
    if user['kind'] != 'STUDENT':
        fail(403, 'STUDENT_ONLY', '성장활동 완료는 학생 본인만 체크합니다.')
    lifecycle_lock(conn, exclusive=False)
    # 다른 학생은 resolve_student 가 404 로 숨긴다(학생 로드맵 조회와 같은 규약).
    student = resolve_student(conn, user, identity)
    uid = student['intg_uid']
    row = lock_plan(conn, uid)
    if not row or row['status_code'] != 'CONFIRMED':
        fail(409, 'INVALID_TRANSITION', '확정된 로드맵에서만 완료를 체크할 수 있습니다.')
    item = get_item(conn, uid, item_id)
    if item['axis'] != 'GROWTH' or item['origin_code'] != 'BASE' or item['link_kind']:
        fail(409, 'INVALID_TRANSITION', '성장활동 칸만 직접 체크합니다. 다른 칸은 수료·이수 결과로 자동 완료됩니다.')
    if conn.execute('SELECT 1 FROM dc.qualification_goal(%s)',(item['title'],)).fetchone():
        fail(409, 'INVALID_TRANSITION', '증빙 승인으로만 완료할 수 있습니다.')
    target = 'DONE' if body.done else 'TODO'
    if item['status'] != target:
        if not body.done and item['completion_source_code'] != 'STUDENT_CHECK':
            fail(409, 'INVALID_TRANSITION', '상담사가 완료 처리한 칸은 해제할 수 없습니다.')
        if item['version'] != body.expectedItemVersion:
            fail(409, 'VERSION_CONFLICT', '칸이 변경됐습니다. 새로 조회해 주세요.', currentVersion=item['version'])
        after = conn.execute('''UPDATE dc.roadmap_item SET status=%s,
          completed_at=CASE WHEN %s THEN now() END,completion_source_code=CASE WHEN %s THEN 'STUDENT_CHECK' END,
          completion_ref=CASE WHEN %s THEN '{}'::jsonb END,version=version+1
          WHERE student_uid=%s AND id=%s RETURNING *''',
          (target, body.done, body.done, body.done, uid, item_id)).fetchone()
        item_event(conn, user, uid, row['version'], item_id, 'COMPLETE' if body.done else 'REOPEN',
                   cell_dto(item), cell_dto(after))
        item = after
    progress, by_axis = progress_of(conn, uid, as_of(conn))
    result = jsonable_encoder({'cell': cell_dto(item), 'progress': progress, 'byAxis': by_axis})
    return remember(conn, user, route, idempotency_key, digest, result)


class Restore(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    eventId: str = Field(min_length=1, max_length=64)
    expectedRoadmapVersion: int = Field(ge=1)
    expectedVersion: int = Field(ge=1)
    reason: str = Field(default='', max_length=2000)


@router.post('/students/{identity}/roadmap/edits/restore')
def restore_edit(identity: str, body: Restore, idempotency_key: str = Header(min_length=8, max_length=200),
                 user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """되돌리기도 새 사건이다. 원래 이력을 지우거나 과거 세대를 되살리지 않는다."""
    route = 'POST /students/roadmap/edits/restore'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    lifecycle_lock(conn, exclusive=False)
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    row = lock_plan(conn, uid)
    if not row:
        fail(404, 'NOT_FOUND', '계획이 없습니다.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    event = conn.execute('''SELECT * FROM dc.roadmap_event WHERE id=%s AND student_uid=%s''',
                         (body.eventId, uid)).fetchone()
    if not event or event['action_code'] != 'EDIT':
        fail(404, 'NOT_FOUND', '되돌릴 수정 이력을 찾을 수 없습니다.')
    if event['roadmap_version'] != row['version']:
        fail(409, 'STALE_REQUEST_TARGET', '지난 세대의 수정은 되돌릴 수 없습니다.')
    # 0035 §6 한계 — 되돌리기는 기본 칸의 글(제목·우선순위·중요도·메모)만 되돌린다. 칸을 넣고 빼고 바꾼
    # 수정은 일부만 되돌리면 계획이 어긋나므로 거부한다(조용히 일부만 되돌리지 않는다).
    if conn.execute('''SELECT EXISTS(SELECT 1 FROM dc.roadmap_item_event WHERE student_uid=%s
        AND transaction_id=%s AND action_code IN ('CREATE','REMOVE','REPLACE')) AS ok''',
                    (uid, event['transaction_id'])).fetchone()['ok']:
        fail(409, 'RESTORE_UNSUPPORTED', '칸을 추가·삭제·교체한 수정은 되돌릴 수 없습니다. 편집기에서 직접 고쳐 주세요.')
    transaction_id = uuid4()
    moment = as_of(conn)
    current = plan_dto(conn, uid, row, moment, {})
    for axis in (event['before_value'] or {}).get('axes', []):
        conn.execute('''UPDATE dc.roadmap_axis SET headline=%s,editor_note=%s
          WHERE student_uid=%s AND axis=%s''', (axis['headline'], axis['editorNote'], uid, axis['axis']))
        for cell in axis['cells']:
            if cell['origin'] != 'BASE':
                continue
            target = conn.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s FOR UPDATE',
                                  (uid, cell['id'])).fetchone()
            if not target:
                continue
            after = conn.execute('''UPDATE dc.roadmap_item SET title=%s,priority=%s,importance=%s,
              editor_note=%s,version=version+1 WHERE student_uid=%s AND id=%s RETURNING *''',
              (cell['title'], cell['priority'], cell['importance'], cell['editorNote'], uid,
               cell['id'])).fetchone()
            item_event(conn, user, uid, row['version'], cell['id'], 'EDIT', cell_dto(target), cell_dto(after),
                       cause=('ROADMAP_EVENT', str(event['id'])), transaction_id=transaction_id)
    row = touch(conn, user, uid)
    plan_event(conn, user, uid, row['version'], 'RESTORE_EDIT', plan_dto(conn, uid, row, moment, {}),
               before=current, cause=('ROADMAP_EVENT', str(event['id'])),
               lock_before=body.expectedVersion, lock_after=row['lock_version'],
               reason_text=body.reason, transaction_id=transaction_id)
    result = plan_dto(conn, uid, row, as_of(conn), capabilities_for(conn, user, student, row))
    return remember(conn, user, route, idempotency_key, digest, result)


# ── 이력·스냅샷 ──────────────────────────────────────────────────────────

@router.get('/students/{identity}/roadmap/events')
def plan_events(identity: str, page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    student = resolve_student(conn, user, identity)
    uid = student['intg_uid']
    total = conn.execute('SELECT count(*) AS n FROM dc.roadmap_event WHERE student_uid=%s', (uid,)).fetchone()['n']
    rows = conn.execute('''SELECT e.id,e.roadmap_version AS "roadmapVersion",e.action_code AS action,
      e.cause_kind AS "causeKind",e.cause_id AS "causeId",e.reason,e.occurred_at AS "occurredAt",
      p.name AS "actorName" FROM dc.roadmap_event e LEFT JOIN dc.person p ON p.intg_uid=e.actor_uid
      WHERE e.student_uid=%s ORDER BY e.occurred_at DESC,e.id LIMIT %s OFFSET %s''',
      (uid, pageSize, (page - 1) * pageSize)).fetchall()
    return dict(items=rows, totalCount=total, page=page, pageSize=pageSize)


@router.get('/students/{identity}/roadmap/snapshots')
def snapshots(identity: str, page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
              user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    # 과거 세대는 상담사 검수용이다. 학생 화면은 아직 열지 않는다(DB.md #37 미결).
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    total = conn.execute('SELECT count(*) AS n FROM dc.roadmap_snapshot WHERE student_uid=%s',
                         (uid,)).fetchone()['n']
    rows = conn.execute('''SELECT s.version,s.created_at AS "createdAt",p.name AS "actorName",
      COALESCE((s.payload->>'schemaVersion')::int,1) AS "schemaVersion",s.payload->'progress' AS progress
      FROM dc.roadmap_snapshot s LEFT JOIN dc.person p ON p.intg_uid=s.actor_uid
      WHERE s.student_uid=%s ORDER BY s.version DESC LIMIT %s OFFSET %s''',
      (uid, pageSize, (page - 1) * pageSize)).fetchall()
    return dict(items=rows, totalCount=total, page=page, pageSize=pageSize)


@router.get('/students/{identity}/roadmap/snapshots/{version}')
def snapshot_detail(identity: str, version: int, user=Depends(principal, scope='function'),
                    conn=Depends(connection, scope='function')):
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    row = conn.execute('SELECT * FROM dc.roadmap_snapshot WHERE student_uid=%s AND version=%s',
                       (student['intg_uid'], version)).fetchone()
    if not row:
        fail(404, 'NOT_FOUND', '스냅샷을 찾을 수 없습니다.')
    payload = row['payload']
    # 과거 스냅샷을 현재 프로그램·코드 라벨·유형으로 다시 그리지 않는다. 동결 payload 를 그대로 준다.
    return {'version': row['version'], 'createdAt': row['created_at'], 'payload': payload,
            'schemaVersion': payload.get('schemaVersion', 1),
            'limitations': [] if payload.get('schemaVersion') == SNAPSHOT_SCHEMA
                            else ['이 스냅샷은 구버전 payload 라 일부 항목이 없습니다.']}


# 계획 전체(축·칸)를 after/before 에 담는 사건 — 편집과 편집 되돌리기뿐이다.
FULL_PLAN_EVENTS = ('EDIT', 'RESTORE_EDIT')


@router.get('/students/{identity}/roadmap/events/{event_id}/plan')
def event_plan(identity: str, event_id: str, user=Depends(principal, scope='function'),
               conn=Depends(connection, scope='function')):
    """해당 사건이 보관한 전체 계획만 반환한다. 부분 기록을 현재/이웃 계획으로 추정하지 않는다.
    편집 외에도 비교과 편입·완료·만료가 칸을 바꾸므로, 전체 기록이 없으면 당시 상태를 보장할 수 없다."""
    student = resolve_student(conn, user, identity)
    require_plan_staff(conn, user)
    uid = student['intg_uid']
    event = conn.execute('SELECT * FROM dc.roadmap_event WHERE id::text=%s AND student_uid=%s',
                         (event_id, uid)).fetchone()
    if not event:
        fail(404, 'NOT_FOUND', '변경 이력을 찾을 수 없습니다.')
    payload = event['after_value']
    axes = payload.get('axes') if isinstance(payload, dict) else None
    if (event['action_code'] not in FULL_PLAN_EVENTS or not isinstance(axes, list)
            or any(not isinstance(a, dict) or a.get('axis') not in AXES
                   or not isinstance(a.get('cells'), list)
                   or any(not isinstance(cell, dict) for cell in a['cells']) for a in axes)):
        fail(404, 'NOT_FOUND', '이 시점의 로드맵을 정확히 복원할 기록이 부족합니다.')
    return {'eventId': str(event['id']), 'action': event['action_code'],
            'roadmapVersion': event['roadmap_version'], 'occurredAt': event['occurred_at'],
            'source': 'EVENT', 'axes': axes}


# ── 변경 요청 ────────────────────────────────────────────────────────────

REQUEST_SELECTION_OPS = ('ADD', 'REPLACE', 'REMOVE')
REQUEST_OPERATION = {'ADD': 'addItem', 'REPLACE': 'replaceItem', 'REMOVE': 'removeItem'}


class NewRequest(BaseModel):
    """0035 — 글 요청(TEXT, 기본)과 선택형 요청(ADD·REPLACE·REMOVE). 선택형은 후보 키만 받고
    제목이 없으면 서버가 원천 제목으로 짓는다. 성장활동 요청은 글뿐이다(Q13)."""
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    op: str = Field(default='TEXT', pattern='^(ADD|REPLACE|REMOVE|TEXT)$')
    title: str | None = Field(default=None, min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=4000)
    axis: str | None = Field(default=None, pattern='^(IAP|CORE|GROWTH)$')
    targetItemId: str | None = Field(default=None, max_length=200)
    link: LinkRef | None = None
    expectedRoadmapVersion: int = Field(ge=1)
    expectedVersion: int = Field(ge=1)

    @model_validator(mode='after')
    def shape(self):
        if self.op == 'TEXT' and (not self.title or self.link):
            raise ValueError('요청 제목을 입력해 주세요.')
        if self.op == 'ADD' and (not self.link or not self.axis or self.targetItemId):
            raise ValueError('추가할 축과 후보를 골라 주세요.')
        if self.op == 'REPLACE' and (not self.link or not self.targetItemId):
            raise ValueError('바꿀 칸과 후보를 골라 주세요.')
        if self.op == 'REMOVE' and (not self.targetItemId or self.link):
            raise ValueError('뺄 칸을 골라 주세요.')
        return self


def request_dto(row):
    return {'id': row['id'], 'studentId': row.get('alias'), 'studentName': row.get('student_name'),
            'studentNo': row.get('student_no'), 'studentMajor': row.get('major_label'),
            'axis': row['axis'], 'title': row['title'], 'reason': row['reason'],
            'status': row['status_code'], 'requestedAt': row['requested_at'],
            'handledAt': row['handled_at'], 'handlingNote': row['handling_note'],
            'roadmapVersion': row['roadmap_version'], 'targetItemId': row['target_item_id'],
            'appliedEventId': row['applied_event_id'], 'version': row['version'],
            # 0035: 기존 키는 그대로 두고 두 키만 더한다. 옛 요청(change_op NULL)은 글 요청이다.
            'op': row.get('change_op') or 'TEXT', 'link': row.get('change_link')}


def selection_target(conn, uid, item_id):
    """선택형 요청이 가리키는 칸 — 개설 자동 편입 칸은 대상이 아니다."""
    target = get_item(conn, uid, item_id, lock=False)
    if target['origin_code'] == 'AUTO_PROGRAM':
        fail(409, 'INVALID_TRANSITION', '비교과 편입 칸은 프로그램에서만 바뀝니다.')
    return target


def request_operations(conn, uid, roadmap_version, refs, moment):
    """승인할 선택형 요청을 op 로 바꾼다. 승인 시점에 대상 칸이 남아 있고 후보 자격(마감·학년·미신청·
    계획에 없음)이 그대로인지 다시 본다 — 아니면 409 STALE_REQUEST_TARGET(상담사는 반려할 수 있다).
    상태·버전 검사와 반영 표시는 apply_requests 가 한다. 연결 값은 실행 때 link_values 로만 만든다."""
    operations, pool = [], {}
    for entry in refs or []:
        row = conn.execute('SELECT * FROM dc.roadmap_request WHERE id=%s FOR UPDATE', (entry.id,)).fetchone()
        if not row or row['student_uid'] != uid:
            fail(404, 'NOT_FOUND', '변경 요청을 찾을 수 없습니다.')
        if row.get('change_op') not in REQUEST_SELECTION_OPS or row['status_code'] != 'REQ':
            continue
        stale = lambda message: fail(409, 'STALE_REQUEST_TARGET', message, requestId=row['id'])
        if row['roadmap_version'] is not None and row['roadmap_version'] != roadmap_version:
            stale('지난 세대의 계획을 가리키는 요청입니다.')
        target = None
        if row['target_item_id']:
            target = conn.execute('SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND id=%s',
                                  (uid, row['target_item_id'])).fetchone()
            if not target or target['origin_code'] != 'BASE':
                stale('요청한 칸이 더 이상 로드맵에 없습니다.')
        link = LinkRef(**{k: row['change_link'][k] for k in ('kind', 'ref')}) if row['change_link'] else None
        if link and not selection_candidate(conn, uid, link.kind, link.ref, moment, pool):
            stale('요청한 항목이 마감됐거나 더 이상 학생 조건에 맞지 않습니다.')
        op = Operation(op=REQUEST_OPERATION[row['change_op']], link=link,
                       axis=row['axis'] if row['change_op'] == 'ADD' else None,
                       itemId=target['id'] if target else None,
                       expectedItemVersion=target['version'] if target else None)
        op._request_id = row['id']
        operations.append(op)
    return operations


REQUEST_SELECT = '''SELECT r.*,p.alias,p.name AS student_name,s.student_no,s.major_label
 FROM dc.roadmap_request r JOIN dc.person p ON p.intg_uid=r.student_uid
 JOIN dc.student s ON s.intg_uid=r.student_uid'''


@router.post('/students/{identity}/roadmap-requests', status_code=201)
def create_request(identity: str, body: NewRequest, idempotency_key: str = Header(min_length=8, max_length=200),
                   user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    if user['kind'] != 'STUDENT':
        fail(403, 'SCOPE_DENIED', '학생 본인만 변경을 요청할 수 있습니다.')
    route = 'POST /students/roadmap-requests'
    digest, saved = idempotent(conn, user, route, idempotency_key, identity + body.model_dump_json())
    if saved:
        return saved
    student = resolve_student(conn, user, identity)
    uid = student['intg_uid']
    row = lock_plan(conn, uid, lock=False)
    if not row or not row['confirmed']:
        fail(409, 'INVALID_TRANSITION', '확정된 로드맵이 있어야 변경을 요청할 수 있습니다.')
    if not program_gate(conn, uid)['eligible']:
        fail(403, 'ANNUAL_CARE7_REQUIRED', '올해 CARE 7+ 과정을 완료한 뒤 변경을 요청해 주세요.')
    check_versions(row, body.expectedRoadmapVersion, body.expectedVersion)
    axis, title, change_link = body.axis, body.title, None
    if body.op == 'TEXT':
        if body.targetItemId:
            get_item(conn, uid, body.targetItemId, lock=False)
    else:
        # 선택형: 대상 칸·후보 자격을 지금 검증한다(학생 조건에 맞는 것만, Q11 a·Q13). 승인 때 다시 본다.
        target = selection_target(conn, uid, body.targetItemId) if body.targetItemId else None
        if target:
            if axis and axis != target['axis']:
                fail(422, 'INVALID_FIELD', '고른 칸의 축과 요청 축이 다릅니다.')
            axis = target['axis']
            if body.op == 'REPLACE' and target['status'] == 'DONE':
                fail(409, 'INVALID_TRANSITION', '완료된 칸은 다른 항목으로 바꿀 수 없습니다.')
        if axis == 'GROWTH':
            fail(422, 'TEXT_ONLY_AXIS', '성장활동 변경은 글로 요청해 주세요.')
        candidate = require_candidate(conn, uid, body.link, axis, as_of(conn), {}) if body.link else None
        if candidate:
            change_link = {'kind': candidate['kind'], 'ref': str(candidate['ref']), 'title': candidate['title']}
        if not title:
            title = {'ADD': lambda: f"추가: {candidate['title']}",
                     'REPLACE': lambda: f"교체: {target['title']} → {candidate['title']}",
                     'REMOVE': lambda: f"빼기: {target['title']}"}[body.op]()[:200]
    request_id = 'rmreq_' + uuid4().hex[:16]
    conn.execute('''INSERT INTO dc.roadmap_request(id,student_uid,axis,title,reason,status_code,requested_at,
      payload,roadmap_version,target_item_id,change_op,change_link)
      VALUES(%s,%s,%s,%s,%s,'REQ',now(),%s,%s,%s,%s,%s)''',
      (request_id, uid, axis, title, body.reason, Jsonb(jsonable_encoder(body.model_dump())),
       row['version'], body.targetItemId, body.op, Jsonb(change_link) if change_link else None))
    conn.execute('''INSERT INTO dc.roadmap_request_event(request_id,student_uid,action,status_after,
      version_after,actor_uid,transaction_id) VALUES(%s,%s,'CREATE','REQ',1,%s,%s)''',
      (request_id, uid, user['intg_uid'], uuid4()))
    created = conn.execute(REQUEST_SELECT + ' WHERE r.id=%s', (request_id,)).fetchone()
    return remember(conn, user, route, idempotency_key, digest, request_dto(created))


@router.get('/roadmap-requests')
def list_requests(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                  status: str | None = None, studentId: str | None = None,
                  collegeCode: str | None = None, deptCode: str | None = None,
                  q: str = Query('', max_length=200),
                  user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    if user['kind'] == 'STAFF':
        require_plan_staff(conn, user, REQUEST_MENU)
    condition, values = scope_condition(user, 'r.student_uid')
    where = [condition]
    if status:
        where.append('r.status_code=%s')
        values.append(status)
    if studentId:
        where.append('(p.alias=%s OR r.student_uid=%s)')
        values.extend([studentId, studentId])
    if collegeCode:
        where.append('s.college_code=%s')
        values.append(collegeCode)
    if deptCode:
        where.append('s.dept_code=%s')
        values.append(deptCode)
    if q.strip():
        where.append("concat_ws(' ',p.name,s.student_no,r.title) ILIKE %s")
        values.append('%' + q.strip().replace('%', '\\%').replace('_', '\\_') + '%')
    condition = ' AND '.join(f'({x})' for x in where)
    base = '''FROM dc.roadmap_request r JOIN dc.person p ON p.intg_uid=r.student_uid
      JOIN dc.student s ON s.intg_uid=r.student_uid WHERE ''' + condition
    total = conn.execute('SELECT count(*) AS n ' + base, values).fetchone()['n']
    summary = conn.execute(f'''SELECT count(*) FILTER(WHERE r.status_code='REQ')::int AS "REQ",
      count(*) FILTER(WHERE r.status_code='APPLIED')::int AS "APPLIED",
      count(*) FILTER(WHERE r.status_code='REJECTED')::int AS "REJECTED" ''' + base, values).fetchone()
    rows = conn.execute(REQUEST_SELECT + ' WHERE ' + condition
                        + ' ORDER BY r.requested_at DESC,r.id LIMIT %s OFFSET %s',
                        [*values, pageSize, (page - 1) * pageSize]).fetchall()
    return dict(items=[request_dto(r) for r in rows], totalCount=total, page=page, pageSize=pageSize,
                summary=summary)


@router.get('/roadmap-requests/{request_id}/events')
def request_events(request_id: str, user=Depends(principal, scope='function'),
                   conn=Depends(connection, scope='function')):
    condition, values = scope_condition(user, 'student_uid')
    if user['kind'] == 'STAFF':
        require_plan_staff(conn, user, REQUEST_MENU)
    rows = conn.execute(f'''SELECT e.action,e.status_before AS "statusBefore",e.status_after AS "statusAfter",
      e.reason,e.created_at AS "createdAt",p.name AS "actorName" FROM dc.roadmap_request_event e
      LEFT JOIN dc.person p ON p.intg_uid=e.actor_uid WHERE e.request_id=%s AND ({condition})
      ORDER BY e.created_at,e.id''', [request_id, *values]).fetchall()
    return dict(items=rows, totalCount=len(rows))


class Reject(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    requests: list[RequestRef] = Field(min_length=1, max_length=100)
    reason: str = Field(default='', max_length=2000)


@router.post('/roadmap-requests/reject')
def reject_requests(body: Reject, idempotency_key: str = Header(min_length=8, max_length=200),
                    user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """전부 반영하거나 전부 되돌린다. 일부만 처리하고 성공으로 응답하지 않는다."""
    route = 'POST /roadmap-requests/reject'
    digest, saved = idempotent(conn, user, route, idempotency_key, body.model_dump_json())
    if saved:
        return saved
    require_plan_staff(conn, user, REQUEST_MENU)
    transaction_id = uuid4()
    results = []
    for entry in sorted(body.requests, key=lambda x: x.id):
        row = conn.execute('SELECT * FROM dc.roadmap_request WHERE id=%s FOR UPDATE', (entry.id,)).fetchone()
        if not row or (user['profile'].get('role') not in ('career','psych') and not conn.execute('''SELECT 1 FROM dc.staff_student_scope
          WHERE staff_uid=%s AND student_uid=%s''', (user['intg_uid'], row['student_uid'])).fetchone()):
            fail(404, 'NOT_FOUND', '변경 요청을 찾을 수 없습니다.')
        if row['version'] != entry.expectedVersion:
            fail(409, 'VERSION_CONFLICT', '변경 요청이 이미 처리됐습니다.', currentVersion=row['version'])
        if row['status_code'] != 'REQ':
            fail(409, 'INVALID_TRANSITION', '이미 처리된 변경 요청입니다.')
        after = conn.execute('''UPDATE dc.roadmap_request SET status_code='REJECTED',handled_at=now(),
          handled_by=%s,handling_note=%s,version=version+1 WHERE id=%s RETURNING *''',
          (user['intg_uid'], entry.note or body.reason, entry.id)).fetchone()
        conn.execute('''INSERT INTO dc.roadmap_request_event(request_id,student_uid,action,status_before,
          status_after,version_before,version_after,actor_uid,reason,transaction_id)
          VALUES(%s,%s,'REJECT',%s,%s,%s,%s,%s,%s,%s)''',
          (entry.id, row['student_uid'], row['status_code'], 'REJECTED', row['version'], after['version'],
           user['intg_uid'], entry.note or body.reason, transaction_id))
        results.append(request_dto({**after, 'alias': None}))
    return remember(conn, user, route, idempotency_key, digest, {'items': results})


# ── 비교과 개설 편입 ─────────────────────────────────────────────────────
# PROCESS.md §6-4. 지금까지는 브라우저가 조회할 때마다 `prog-{id}` 칸을 가상 생성했다 —
# 그러면 아무 데도 기록이 남지 않고, 유형이 바뀌는 순간 학생이 이미 신청한 칸까지 사라진다.

def program_expiry(program):
    """추천 칸의 만료 = 신청 마감일 **다음 날 00:00 (Asia/Seoul)** 의 배타 상한.
    브라우저가 붙이던 `${endDate}T23:59:59`(타임존 없음)는 접속 시간대에 따라 경계가 흔들린다.
    필수 칸은 마감 후에도 남으므로 만료가 없다."""
    if program['roadmap_entry'] != 'RECOMMEND':
        return None
    if not program['apply_end']:
        fail(422, 'DEADLINE_REQUIRED', '추천 편입에는 신청 마감일이 필요합니다.')
    return datetime.combine(program['apply_end'] + timedelta(days=1), time(0, 0), tzinfo=SEOUL)


def linked_cells(conn, program_id):
    """그 프로그램을 가리키는 모든 칸(AUTO·생성·선택). 삭제 차단용 — program_id FK 가 걸린다."""
    return conn.execute('''SELECT count(*) AS n FROM dc.roadmap_item WHERE program_id=%s''',
                        (program_id,)).fetchone()['n']


def auto_linked_cells(conn, program_id):
    """개설 자동 편입 칸만. 편입 조건·마감 잠금용(update_program) — 생성 칸의 만료는 마감을 따라간다(0034 §3-5)."""
    return conn.execute('''SELECT count(*) AS n FROM dc.roadmap_item WHERE program_id=%s
      AND origin_code='AUTO_PROGRAM' ''', (program_id,)).fetchone()['n']


def enroll_program(conn, user, program):
    """대상 유형의 **현재 계획**에 프로그램당 IAP 자동 칸을 하나 붙인다.

    계획이 없는 학생에게 계획·축을 새로 만들지 않는다. 초안이 있으면 그 세대에 붙되
    학생 공개 여부는 계획 상태를 따른다. 부분 성공을 성공으로 응답하지 않는다 —
    한 학생이라도 실패하면 개설 전체가 롤백된다.
    """
    if program['roadmap_entry'] == 'NONE' or not program['care_types']:
        return 0
    expires = program_expiry(program)
    transaction_id = uuid4()
    # 생성·선택 칸이 이미 이 프로그램을 가리키면(origin 무관) 붙이지 않는다 — roadmap_item_program_once(196).
    targets = conn.execute('''SELECT r.student_uid,r.version FROM dc.roadmap r
      JOIN LATERAL (SELECT student_type FROM dc.current_student_type t WHERE t.student_uid=r.student_uid
                     ORDER BY decided_at DESC,id DESC LIMIT 1) t ON true
      WHERE t.student_type=ANY(%s) AND EXISTS(SELECT 1 FROM dc.roadmap_axis a
            WHERE a.student_uid=r.student_uid AND a.axis='IAP')
        AND NOT EXISTS(SELECT 1 FROM dc.roadmap_item i WHERE i.student_uid=r.student_uid
              AND i.program_id=%s)
      ORDER BY r.student_uid FOR UPDATE OF r''', (list(program['care_types']), program['id'])).fetchall()
    entry = program['roadmap_entry']
    for target in targets:
        uid = target['student_uid']
        # 자동 편입의 행위자는 프로그램을 개설한 교직원 본인이다. 시스템 계정을 만들지 않는다.
        event_id = plan_event(conn, user, uid, target['version'], 'PROGRAM_INSERT',
                              {'programId': program['id'], 'entry': entry, 'title': program['title'],
                               'expiresAt': expires, 'initiatedBy': 'SYSTEM_FANOUT'},
                              cause=('PROGRAM', program['id']), transaction_id=transaction_id)
        # IAP 기본 칸 수가 가변(0~5)이라 축의 마지막 칸 뒤에 붙인다(0034 §3-4).
        position = conn.execute('''SELECT COALESCE(max(position),0)+1 AS n FROM dc.roadmap_item
          WHERE student_uid=%s AND axis='IAP' ''', (uid,)).fetchone()['n']
        item_id = 'auto-' + program['id']
        row = conn.execute('''INSERT INTO dc.roadmap_item(student_uid,axis,id,position,title,priority,
          importance,why,status,program_id,link_kind,entry,expires_at,origin_code,entry_event_id,created_at)
          VALUES(%s,'IAP',%s,%s,%s,%s,%s,%s,'TODO',%s,'PROGRAM',%s,%s,'AUTO_PROGRAM',%s,now()) RETURNING *''',
          (uid, item_id, position, program['title'], 'P0' if entry == 'REQUIRED' else 'P1',
           'REQUIRED' if entry == 'REQUIRED' else 'RECOMMENDED',
           ('필수' if entry == 'REQUIRED' else '추천') + ' 비교과 — 로드맵에 편입된 프로그램입니다.',
           program['id'], entry, expires, event_id)).fetchone()
        item_event(conn, user, uid, target['version'], item_id, 'PROGRAM_INSERT', None, cell_dto(row),
                   cause=('PROGRAM', program['id']), transaction_id=transaction_id)
        touch(conn, user, uid)
    return len(targets)


# ── 0034 연결 칸 공통 함수(Phase 0) ──────────────────────────────────────
# 생성(Phase 1-A)·선택형 편집/요청(Phase 1-B)이 같은 함수를 쓴다. 시그니처는 Phase 1 에서 바꾸지 않는다
# (architecture-review 조건 10 — 바꿔야 하면 BLOCKED_BY_WORK_ORDER).

def edit_cell_counts(conn, uid, moment):
    """편집 전 개수만 보존한다. 설정을 낮춰도 기존 계획을 줄이거나 유지할 수 있다."""
    eco = conn.execute("""SELECT count(*)::int AS n FROM dc.roadmap_item
      WHERE student_uid=%s AND axis='CORE' AND origin_code='BASE' AND link_kind='ECO_PROGRAM'""",
      (uid,)).fetchone()['n']
    upcoming = conn.execute(f'''SELECT count(*)::int AS n FROM dc.roadmap_item i JOIN dc.program p ON p.id=i.program_id
      CROSS JOIN {PROGRAM_WINDOWS_SQL.format(p='p', now='%(now)s')}
      WHERE i.student_uid=%(uid)s AND i.axis='IAP' AND i.origin_code='BASE' AND i.status='TODO'
        AND NOT w.open_now AND w.active_start > %(now)s''', {'uid': uid, 'now': moment}).fetchone()['n']
    return {'eco': eco, 'upcoming': upcoming}


def check_axis_rules(conn, uid, moment, created_ids=(), previous_limits=None, configured_limits=None):
    """§3-4 앱 규칙: 축별 BASE 칸 수 범위 + 예정 비교과 ≤2 + 수강 중 강의 ≤2 + 이뤄드림 ≤3 +
    새로 만든 칸(created_ids)의 연결 여부(IAP·CORE 는 연결 필수, GROWTH 는 글 칸만).
    옛 글 칸(연결 없는 IAP·CORE)은 거부하지 않는다(Q10). 칸을 넣고 뺀 뒤, 같은 트랜잭션에서 부른다."""
    counts = conn.execute('''SELECT a.axis,
      count(i.id) FILTER (WHERE i.origin_code='BASE')::int AS n,
      count(i.id) FILTER (WHERE i.origin_code='BASE' AND i.course_state='ENROLLED')::int AS enrolled,
      count(i.id) FILTER (WHERE i.origin_code='BASE' AND i.link_kind='ECO_PROGRAM')::int AS eco
      FROM dc.roadmap_axis a LEFT JOIN dc.roadmap_item i ON i.student_uid=a.student_uid AND i.axis=a.axis
      WHERE a.student_uid=%s GROUP BY a.axis''', (uid,)).fetchall()
    if len(counts) != 3 or {c['axis'] for c in counts} != set(AXES):
        fail(422, 'INVALID_AXIS_COUNT', '로드맵은 3축이어야 합니다.')
    # 편집은 기본값·현재 설정·편집 전 개수 중 큰 쪽까지 허용한다. 이전 설정으로 만든 계획은
    # 유지/축소할 수 있지만 그 개수를 더 늘릴 수 없다. 새 세대에는 이전 계획의 개수를 이월하지 않는다.
    managed = configured_limits if configured_limits is not None else cell_limits(conn)
    previous_limits = previous_limits or {}
    widened = {'IAP': {**AXIS_LIMITS['IAP'], 'upcoming': max(AXIS_LIMITS['IAP']['upcoming'], managed['IAP_UPCOMING']['max'], previous_limits.get('upcoming', 0))},
               'CORE': {**AXIS_LIMITS['CORE'], 'eco': max(AXIS_LIMITS['CORE']['eco'], managed['CORE_ECO']['max'], previous_limits.get('eco', 0))},
               'GROWTH': AXIS_LIMITS['GROWTH']}
    for c in counts:
        limit = widened[c['axis']]
        if not limit['min'] <= c['n'] <= limit['max']:
            fail(422, 'INVALID_AXIS_COUNT', f"{c['axis']} 축의 기본 칸은 {limit['min']}~{limit['max']}칸이어야 합니다.",
                 axis=c['axis'], count=c['n'])
        for rule, label in (('enrolled', '수강 중 강의'), ('eco', '이뤄드림')):
            if rule in limit and c[rule] > limit[rule]:
                fail(422, 'AXIS_LIMIT_EXCEEDED', f'{label} 칸은 {limit[rule]}칸까지입니다.',
                     axis=c['axis'], rule=rule, count=c[rule])
    upcoming = conn.execute(f'''SELECT count(*)::int AS n FROM dc.roadmap_item i JOIN dc.program p ON p.id=i.program_id
      CROSS JOIN {PROGRAM_WINDOWS_SQL.format(p='p', now='%(now)s')}
      WHERE i.student_uid=%(uid)s AND i.axis='IAP' AND i.origin_code='BASE' AND i.status='TODO'
        AND NOT w.open_now AND w.active_start > %(now)s''', {'uid': uid, 'now': moment}).fetchone()['n']
    if upcoming > widened['IAP']['upcoming']:
        fail(422, 'AXIS_LIMIT_EXCEEDED', f"신청 시작 전(예정) 비교과는 {widened['IAP']['upcoming']}칸까지입니다.",
             axis='IAP', rule='upcoming', count=upcoming)
    if created_ids:
        for row in conn.execute('''SELECT id,axis,link_kind FROM dc.roadmap_item
          WHERE student_uid=%s AND id=ANY(%s)''', (uid, list(created_ids))).fetchall():
            if (row['axis'] == 'GROWTH') != (row['link_kind'] is None):
                fail(422, 'LINK_REQUIRED', 'IAP·핵심역량 칸은 비교과·강의·이뤄드림에서 고르고, 성장활동 칸은 글로 씁니다.',
                     itemId=row['id'])


def renumber_axis(conn, uid, axis):
    """축 안의 칸 번호를 BASE 1..n, 그다음 AUTO 순으로 다시 매긴다(§3-4). 칸을 넣고 빼는 모든 경로가 부른다.
    roadmap_item_slot 이 DEFERRABLE 이라 한 문장으로 다시 쓴다."""
    conn.execute('''UPDATE dc.roadmap_item i SET position=o.n FROM (
      SELECT id,row_number() OVER (ORDER BY (origin_code<>'BASE'),position,id) AS n
        FROM dc.roadmap_item WHERE student_uid=%s AND axis=%s) o
      WHERE i.student_uid=%s AND i.axis=%s AND i.id=o.id AND i.position<>o.n''', (uid, axis, uid, axis))


def lock_link_parents(conn, program_ids):
    """조건 4 — 칸을 지우거나 넣기 **전에** 고른 program 행을 id 순 FOR KEY SHARE 로 잠근다.
    신청·선발·수료(program FOR UPDATE → 칸)와 같은 「program → 칸」 순서라 교착이 없다. 잠근 id 목록을 돌려준다."""
    ids = sorted({i for i in program_ids if i})
    if not ids:
        return []
    return [r['id'] for r in conn.execute('SELECT id FROM dc.program WHERE id=ANY(%s) ORDER BY id FOR KEY SHARE',
                                          (ids,)).fetchall()]


def program_link_expiry(conn, program_id):
    """생성·선택 PROGRAM 칸의 만료 = 공고·차수 중 **마지막** 신청 마감일 다음 날 00:00 KST(§3-5). 마감이 없으면 None."""
    last = conn.execute('''SELECT max(d) AS d FROM (SELECT apply_end AS d FROM dc.program WHERE id=%s
      UNION ALL SELECT apply_end FROM dc.program_round WHERE program_id=%s) x''', (program_id, program_id)).fetchone()['d']
    return datetime.combine(last + timedelta(days=1), time(0, 0), tzinfo=SEOUL) if last else None


def active_application(conn, uid, program_id):
    """활성 신청 = 취소·탈락이 아닌 신청 행(§3-5)."""
    return conn.execute('''SELECT EXISTS(SELECT 1 FROM dc.program_apply WHERE program_id=%s AND student_uid=%s
      AND cancelled_at IS NULL AND selection_code NOT IN ('REJECTED','CANCELLED')) AS ok''',
      (program_id, uid)).fetchone()['ok']


def sync_program_hold(conn, user, uid, program_id):
    """생성·선택 PROGRAM 칸(BASE·추천·TODO)의 보류: 활성 신청이 있으면 만료 없음(NULL), 없으면
    program_link_expiry. 바뀌는 칸만 version+1 과 사건(PROGRAM_SYNC, cause=('PROGRAM_APPLY', program_id)).
    uid=None 이면 그 프로그램의 BASE 칸 전부(마감 변경 반영). AUTO 칸은 건드리지 않는다(Q15).
    호출자는 program 행을 먼저 잠근 상태여야 한다(program → 칸). 바꾼 칸 수를 돌려준다."""
    rows = conn.execute('''SELECT i.*,r.version AS roadmap_version FROM dc.roadmap_item i
      JOIN dc.roadmap r ON r.student_uid=i.student_uid
      WHERE i.program_id=%s AND i.origin_code='BASE' AND i.entry='RECOMMEND' AND i.status='TODO'
        AND (%s::text IS NULL OR i.student_uid=%s)
      ORDER BY i.student_uid,i.id FOR UPDATE OF i''', (program_id, uid, uid)).fetchall()
    expiry = program_link_expiry(conn, program_id) if rows else None
    transaction_id = uuid4()
    changed = 0
    for row in rows:
        target = None if active_application(conn, row['student_uid'], program_id) else expiry
        if row['expires_at'] == target:
            continue
        after = conn.execute('''UPDATE dc.roadmap_item SET expires_at=%s,version=version+1
          WHERE student_uid=%s AND id=%s RETURNING *''', (target, row['student_uid'], row['id'])).fetchone()
        item_event(conn, user, row['student_uid'], row['roadmap_version'], row['id'], 'PROGRAM_SYNC',
                   cell_dto(row), cell_dto(after), cause=('PROGRAM_APPLY', program_id), transaction_id=transaction_id)
        changed += 1
    return changed


def link_values(conn, uid, candidate, now):
    """후보 한 건(roadmap_candidates 의 {kind, ref, title, meta}) → 칸 열(§3-2·§3-5).
    연결 값은 **오직 여기서** 만든다(조건 2) — LLM·클라이언트가 보낸 programId·link·제목을 그대로 저장하지 않는다.
    제목은 원천 값, 실물 존재만 다시 확인하고 후보 자격(마감·학년)은 다시 따지지 않는다(§5-6).
    보류(만료 없음)는 이 시점의 신청 상태로 정한다. 돌려주는 dict 의 키는 roadmap_item 열 이름이다
    (title·link_kind·program_id·course_*·eco_*·link_url·link_snapshot(dict)·entry·expires_at)."""
    kind, ref, meta = candidate['kind'], str(candidate['ref']), candidate.get('meta') or {}
    values = dict(link_kind=kind, program_id=None, course_curi_num=None, course_term=None, course_state=None,
                  eco_program_id=None, eco_topic_id=None, link_url=None, entry='NONE', expires_at=None)
    if kind == 'PROGRAM':
        program = conn.execute('SELECT id,title,category_code FROM dc.program WHERE id=%s', (ref,)).fetchone()
        if not program:
            fail(409, 'LINK_TARGET_GONE', '비교과 프로그램을 찾을 수 없습니다.', kind=kind, ref=ref)
        held = active_application(conn, uid, program['id'])
        values.update(title=program['title'], program_id=program['id'], entry='RECOMMEND',
                      expires_at=None if held else program_link_expiry(conn, program['id']),
                      link_snapshot={'title': program['title'], 'category': program['category_code'],
                                     'applyStart': meta.get('applyStart'), 'applyEnd': meta.get('applyEnd')})
    elif kind == 'COURSE':
        subject = conn.execute('''SELECT curi_nm FROM dc.roadmap_subject WHERE curi_num=%s
          ORDER BY (use_yn='Y') DESC LIMIT 1''', (ref,)).fetchone()
        if not subject or not meta.get('term') or not meta.get('courseState'):
            fail(409, 'LINK_TARGET_GONE', '과목을 찾을 수 없습니다.', kind=kind, ref=ref)
        values.update(title=subject['curi_nm'], course_curi_num=ref, course_term=meta['term'],
                      course_state=meta['courseState'],
                      link_snapshot={'name': subject['curi_nm'], 'credits': meta.get('credits'),
                                     'comdivCode': meta.get('comdivCode'), 'comdivLabel': meta.get('comdivLabel'),
                                     'openDeptCode': meta.get('openDeptCode')})
    elif kind == 'ECO_PROGRAM':
        program_id, _, topic_id = ref.partition(':')
        topic = conn.execute('''SELECT program_id,topic_id,program_name,topic_name,category1,category2,
          signin_start_date,signin_end_date,application_url FROM dc.roadmap_eco_topic
          WHERE program_id=%s AND topic_id=%s''',
          (int(program_id), int(topic_id))).fetchone() if program_id.isdigit() and topic_id.isdigit() else None
        if not topic:
            fail(409, 'LINK_TARGET_GONE', '이뤄드림 프로그램을 찾을 수 없습니다.', kind=kind, ref=ref)
        applied = conn.execute('''SELECT EXISTS(SELECT 1 FROM dc.roadmap_eco_application WHERE student_id=%s
          AND program_id=%s AND topic_id=%s) AS ok''', (uid, topic['program_id'], topic['topic_id'])).fetchone()['ok']
        end = topic['signin_end_date']
        values.update(title=eco_title(topic['program_name'], topic['topic_name']),
                      eco_program_id=topic['program_id'], eco_topic_id=topic['topic_id'],
                      link_url=http_url(topic['application_url']), entry='RECOMMEND',
                      expires_at=None if applied or not end
                      else datetime.combine(end.date() + timedelta(days=1), time(0, 0), tzinfo=SEOUL),
                      link_snapshot={'programName': topic['program_name'], 'topicName': topic['topic_name'],
                                     'category1': topic['category1'], 'category2': topic['category2'],
                                     'signinStart': topic['signin_start_date'], 'signinEnd': end})
    else:
        fail(422, 'INVALID_FIELD', '알 수 없는 연결 종류입니다.', kind=kind)
    values['link_snapshot'] = jsonable_encoder(values['link_snapshot'])
    return values


Regenerate.model_rebuild()

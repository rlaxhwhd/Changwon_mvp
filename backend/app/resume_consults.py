"""자소서 컨설턴트 컨설팅 신청(0031 rev2 + amendment 192 — DeepResume 컨설팅 API v8).

학생이 자기 자소서로 진로취업상담사 1명에게 신청하면 서버가 Deep 에 컨설팅 신청을 만들고(컨설턴트 = 상담사,
consultant_id = 사번), 우리 쪽에는 신청·상태·이력과 알림만 남긴다. 컨설팅 의견은 Deep 에서 쓰고 Deep 에만 있다
(사용자 확정 2026-12-02). 상담사는 Deep 작업 화면을, 학생은 완료 뒤 Deep 결과 화면을 iframe 으로 연다.
Deep 에는 신청 취소 API 가 없어 취소 기능을 두지 않고, 완료는 Deep 상태를 읽어 반영한다.
Deep 을 부르는 동안 풀 커넥션을 쥐지 않는다(jobs.start_interview 와 같은 방식).
"""
import logging
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from . import deep
from .auth import principal, require_staff
from .db import connection, pool
from .jobs import ORIGIN_PATTERN, audit_document, deep_http, deep_principal, get_resume, resume_lock, sync_resume

log = logging.getLogger(__name__)
router = APIRouter()
STATUS_TIMEOUT = 5   # 목록 GET 안에서 Deep 상태를 맞출 때의 상한(초) — Deep 이 느려도 화면은 우리 목록으로 뜬다.
PAGE_SIZE = 20
STATUSES = ('REQUESTED', 'DONE', 'CANCELLED', 'REJECTED')
NOT_FOUND = '자소서 컨설팅 신청을 찾을 수 없습니다.'
OPEN_EXISTS = '이 자소서로 진행 중인 컨설팅 신청이 있습니다.'


class RequestBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    resumeId: str = Field(min_length=1, max_length=64)
    counselorId: str = Field(min_length=1, max_length=100)   # 상담사 alias(/counselor-profiles 의 id)
    message: str = Field(default='', max_length=1000)


def require_student(user):
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 본인만 이용할 수 있습니다.')


def require_deep_enabled():
    if not deep.enabled():
        raise HTTPException(503, '컨설턴트 컨설팅은 DeepResume 연동 설정 후 이용할 수 있습니다.')


def parent_origin(request):
    origin = (request.headers.get('origin') or '').lower()
    if not re.fullmatch(ORIGIN_PATTERN, origin):
        raise HTTPException(400, '컨설팅 화면을 여는 사이트 주소를 확인할 수 없습니다.')
    return origin


OPEN_DEEP_STATUSES = ('신청 완료', '컨설팅 중')   # Deep v8 문서의 진행 중 상태


def close_from_deep(open_rows, statuses):
    """진행 중 신청 {Deep 신청 id: 우리 신청 id} 가운데 Deep 이 닫은 것(컨설팅 완료 → DONE, 7일 자동 반려 → REJECTED)을
    같은 상태로 닫는다. 조건부 UPDATE 라 여러 번 불러도 한 번만 닫힌다. 닫은 건수를 돌려준다.
    이력 행위자: COMPLETE = 신청의 상담사(Deep 에서 완료를 누른 사람), REJECT = NULL(Deep 자동 반려 —
    사람이 한 일이 아니다. 195 CHECK resume_consult_event_system_actor).
    모르는 상태·Deep 목록에 없는 신청은 경고만 남긴다(Deep 신청 id·상태 문자열만) — 반려 문자열이 문서에 없어,
    다르면 신청이 조용히 REQUESTED 로 남는 것을 운영에서 알아채게 한다(Astra amendment 195)."""
    targets = {}
    for apply_id, request_id in open_rows.items():
        status = statuses.get(apply_id)
        target = deep.consult_closed(status)
        if target:
            targets[request_id] = target
        elif status is None:
            log.warning('resume consult: Deep application %s missing from Deep list', apply_id)
        elif status not in OPEN_DEEP_STATUSES:
            log.warning('resume consult: Deep application %s has unknown status %r', apply_id, status)
    if not targets:
        return 0
    closed = 0
    with pool.connection() as conn:
        for request_id, (status_code, action) in targets.items():
            row = conn.execute('''UPDATE dc.resume_consult_request SET status_code=%s,closed_at=now(),version=version+1
              WHERE id=%s AND status_code='REQUESTED' RETURNING counselor_uid''', (status_code, request_id)).fetchone()
            if row:
                conn.execute('''INSERT INTO dc.resume_consult_event(request_id,action,actor_uid) VALUES(%s,%s,%s)
                  ON CONFLICT DO NOTHING''', (request_id, action, None if action == 'REJECT' else row['counselor_uid']))
                closed += 1
    return closed


# ── 학생 ─────────────────────────────────────────────────────────────────

MINE_SELECT = '''SELECT r.id,r.resume_id,r.status_code,r.requested_at,r.closed_at,r.version,r.snapshot,r.deep_apply_id,
  p.alias AS counselor_alias FROM dc.resume_consult_request r JOIN dc.person p ON p.intg_uid=r.counselor_uid'''


def mine_dto(row):
    return {'id': row['id'], 'resumeId': row['resume_id'], 'status': row['status_code'],
            'requestedAt': row['requested_at'], 'closedAt': row['closed_at'], 'version': row['version'],
            'counselor': {'id': row['counselor_alias'], 'name': row['snapshot'].get('counselorName') or ''},
            'resume': {'title': row['snapshot']['resume'].get('title') or ''}}


def my_rows(user):
    with pool.connection() as conn:
        return conn.execute(MINE_SELECT + ' WHERE r.student_uid=%s ORDER BY r.requested_at DESC,r.id',
                            (user['intg_uid'],)).fetchall()


@router.get('/resume-consults/mine')
def my_requests(user=Depends(deep_principal)):
    require_student(user)
    rows = my_rows(user)
    open_rows = {r['deep_apply_id']: r['id'] for r in rows if r['status_code'] == 'REQUESTED'}
    if open_rows and deep.enabled():
        try:  # 진행 중 신청이 있을 때만 Deep 상태를 한 번 읽는다. 실패해도 목록은 보여 준다.
            statuses = deep.student_statuses(user, timeout=STATUS_TIMEOUT)
        except deep.DeepError:
            statuses = {}
        if statuses and close_from_deep(open_rows, statuses):
            rows = my_rows(user)
    return [mine_dto(r) for r in rows]


@router.post('/resume-consults', status_code=201)
def create(body: RequestBody, user=Depends(deep_principal)):
    require_student(user)
    require_deep_enabled()
    # 같은 자소서의 신청 전체(확인 → Deep 반영 → Deep 신청 → 기록)를 직렬화한다(Astra amendment 192).
    # Deep 은 중복 신청을 막지 않고 취소 API 도 없다 — 확인과 Deep 신청 사이가 열려 있으면 두 번 누른 신청이
    # Deep 신청 2건(1건은 고아)이 된다. 자소서 삭제·Deep 반영과 같은 잠금이라 그 사이 삭제도 끼지 못한다.
    # 잠금은 재진입 가능 — 안의 sync_resume 이 같은 잠금을 다시 잡는다. 커넥션은 잠금을 얻은 뒤 짧게만 빌린다.
    with resume_lock(body.resumeId):
        with pool.connection() as conn:
            resume = get_resume(conn, user, body.resumeId)
            if not (resume['content'] or '').strip():   # Deep 400 cover_has_no_topic 을 부르기 전에 거른다
                raise HTTPException(422, '내용이 없는 자소서는 컨설팅을 신청할 수 없습니다. 본문을 작성해 저장해 주세요.')
            counselor = conn.execute('''SELECT s.intg_uid,COALESCE(s.profile->>'displayName',p.name) AS name
              FROM dc.staff s JOIN dc.person p USING(intg_uid)
              WHERE p.alias=%s AND s.role_code='career' AND s.profile->>'empNo' ~ '^[A-Za-z0-9_.-]{1,100}$' ''',
              (body.counselorId,)).fetchone()
            if not counselor:
                raise HTTPException(422, '컨설팅할 진로취업상담사를 다시 선택해 주세요.')
            if conn.execute("SELECT 1 FROM dc.resume_consult_request WHERE resume_id=%s AND status_code='REQUESTED'",
                            (body.resumeId,)).fetchone():
                raise HTTPException(409, OPEN_EXISTS)
        try:
            synced = sync_resume(user, body.resumeId)              # Deep 자소서를 우리 현재 version 으로
            if synced['deep_synced_version'] != synced['version']:
                # 반영하는 사이 학생이 다시 저장했다 — Deep 사본과 우리 기록이 어긋나지 않게 Deep 신청 전에 멈춘다.
                raise HTTPException(409, '자소서가 방금 바뀌었습니다. 다시 신청해 주세요.')
            consultant_id = deep.consultant_id_of(counselor['intg_uid'])
            deep.consultant_token_for(counselor['intg_uid'])        # 상담사를 Deep 컨설턴트로 가입·로그인
            apply_id = deep.apply_consulting(user, consultant_id, synced['deep_cover_id'])
        except deep.DeepError as error:
            raise deep_http(error) from None
        # 새 트랜잭션. 기록하는 본문·version 은 Deep 에 보낸 그 판(synced)이다 — Deep 은 신청 때 그 사본을 컨설팅한다.
        request_id = 'rcr_' + uuid4().hex[:12]
        with pool.connection() as conn:
            student = conn.execute('''SELECT s.student_no,s.major_label,s.grade,s.college_code,s.dept_code,p.name
              FROM dc.student s JOIN dc.person p USING(intg_uid) WHERE s.intg_uid=%s''', (user['intg_uid'],)).fetchone()
            snapshot = {
                'student': {'studentNo': student['student_no'], 'name': student['name'], 'major': student['major_label'],
                            'grade': student['grade'], 'collegeCode': student['college_code'], 'deptCode': student['dept_code']},
                'resume': {'title': synced['title'], 'company': synced['company_text'] or '',
                           'jobType': synced['job_type_text'] or '', 'position': synced['position_text'] or '',
                           'categoryCode': synced['category_code']},
                'counselorName': counselor['name'],
            }
            try:
                with conn.transaction():   # savepoint — 최종 방어(다중 워커 등)에서 진 쪽을 응답 코드로 바꾼다
                    conn.execute('''INSERT INTO dc.resume_consult_request(id,resume_id,student_uid,counselor_uid,message,
                      snapshot,resume_version,resume_content,deep_apply_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                      (request_id, synced['id'], user['intg_uid'], counselor['intg_uid'], body.message, Jsonb(snapshot),
                       synced['version'], synced['content'], apply_id))
            except UniqueViolation as error:
                # 방금 만든 Deep 신청은 취소 API 가 없어 Deep 쪽에 남는다 — 운영 확인용으로 id 만 남긴다(개인정보 없음).
                log.warning('resume consult: Deep application %s left without our request (resume %s, %s)',
                            apply_id, synced['id'], error.diag.constraint_name)
                if error.diag.constraint_name == 'ux_resume_consult_open':
                    raise HTTPException(409, OPEN_EXISTS) from None
                raise HTTPException(502, 'DeepResume 컨설팅 신청 응답을 확인할 수 없습니다.') from None
            conn.execute("INSERT INTO dc.resume_consult_event(request_id,action,actor_uid) VALUES(%s,'REQUEST',%s)",
                         (request_id, user['intg_uid']))
            # Deep 은 알림을 보내지 않는다 — 우리 알림. 본문에는 학생 이름만(학번·자소서 본문 없음).
            conn.execute('''INSERT INTO dc.notification(recipient_uid,source_kind,source_id,tone,title,body,route)
              VALUES(%s,'RESUME_CONSULT',%s,'job','새 자소서 컨설팅 신청',%s,%s) ON CONFLICT DO NOTHING''',
              (counselor['intg_uid'], request_id, f"{student['name']} 학생이 자소서 컨설팅을 신청했습니다.",
               f'/counsel/resume-consults/{request_id}'))
            return mine_dto(conn.execute(MINE_SELECT + ' WHERE r.id=%s', (request_id,)).fetchone())


@router.post('/resume-consults/{request_id}/result-session', status_code=201)
def student_result(request_id: str, request: Request, user=Depends(deep_principal)):
    """완료된 컨설팅의 Deep 결과 화면(읽기 전용·PDF) iframe 주소. 결과는 Deep 에만 있다."""
    require_student(user)
    require_deep_enabled()
    origin = parent_origin(request)
    with pool.connection() as conn:
        row = conn.execute('SELECT status_code,deep_apply_id FROM dc.resume_consult_request WHERE id=%s AND student_uid=%s',
                           (request_id, user['intg_uid'])).fetchone()
    if not row:
        raise HTTPException(404, NOT_FOUND)
    try:
        return {'iframeUrl': deep.result_session(user, row['deep_apply_id'], origin)}
    except deep.DeepError as error:
        raise deep_http(error) from None


# ── 진로취업상담사 ─────────────────────────────────────────────────────────

def staff_item(row):
    student, resume = row['snapshot']['student'], row['snapshot']['resume']
    return {'id': row['id'], 'status': row['status_code'], 'requestedAt': row['requested_at'], 'closedAt': row['closed_at'],
            'student': {'name': student.get('name') or '', 'studentNo': student.get('studentNo') or '',
                        'major': student.get('major') or '', 'grade': student.get('grade')},
            'resume': {'title': resume.get('title') or '', 'company': resume.get('company') or '',
                       'position': resume.get('position') or ''},
            'message': row['message']}


def sync_counselor_open(user):
    """상담사에게 진행 중 신청이 있으면 Deep 상태를 한 번(짧은 상한) 읽어 완료·반려를 닫는다.
    Deep 이 7일 뒤 자동 반려한 신청은 상담사가 상세를 열지 않아도 목록에서 반려로 보여야 한다. 실패하면 우리 목록대로."""
    with pool.connection() as conn:
        open_rows = {r['deep_apply_id']: r['id'] for r in conn.execute('''SELECT id,deep_apply_id FROM dc.resume_consult_request
          WHERE counselor_uid=%s AND status_code='REQUESTED' ''', (user['intg_uid'],)).fetchall()}
    if not open_rows or not deep.enabled():
        return
    try:
        statuses = deep.consultant_statuses(user['intg_uid'], timeout=STATUS_TIMEOUT)
    except deep.DeepError:
        return
    close_from_deep(open_rows, statuses)


@router.get('/resume-consults')
def counselor_requests(status: str | None = None, page: int = Query(default=1, ge=1), user=Depends(deep_principal)):
    require_staff(user)
    if status is not None and status not in STATUSES:
        raise HTTPException(422, '알 수 없는 신청 상태입니다.')
    sync_counselor_open(user)   # Deep 을 부르는 동안 커넥션을 쥐지 않는다
    where, values = 'counselor_uid=%s', [user['intg_uid']]
    if status:
        where, values = where + ' AND status_code=%s', [*values, status]
    with pool.connection() as conn:
        total = conn.execute(f'SELECT count(*) AS n FROM dc.resume_consult_request WHERE {where}', values).fetchone()['n']
        # 본문(resume_content)은 목록에서 읽지 않는다.
        rows = conn.execute(f'''SELECT id,status_code,requested_at,closed_at,message,snapshot FROM dc.resume_consult_request
          WHERE {where} ORDER BY requested_at DESC,id LIMIT %s OFFSET %s''',
          [*values, PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()
    return {'items': [staff_item(r) for r in rows], 'totalCount': total, 'page': page}


def detail(conn, user, request_id, audit):
    row = conn.execute('''SELECT r.*,j.version AS current_version,j.deleted_at AS resume_deleted_at,c.label AS category_label
      FROM dc.resume_consult_request r JOIN dc.job_resume j ON j.id=r.resume_id
      LEFT JOIN dc.code_item c ON (c.group_code,c.code)=('JOB_RESUME_CATEGORY',r.snapshot->'resume'->>'categoryCode')
      WHERE r.id=%s AND r.counselor_uid=%s''', (request_id, user['intg_uid'])).fetchone()
    if not row:
        raise HTTPException(404, NOT_FOUND)
    # 취소된 신청의 본문은 상담사에게 다시 보여 주지 않는다(개인정보 최소 노출) — 감사 기록도 남기지 않는다.
    shown = row['status_code'] != 'CANCELLED'
    if shown and audit:
        audit_document(conn, user, 'resume_consult', request_id)
    events = conn.execute('''SELECT action,occurred_at FROM dc.resume_consult_event WHERE request_id=%s
      ORDER BY occurred_at,action''', (request_id,)).fetchall()
    item = staff_item(row)
    item['resume'] = {**item['resume'], 'jobType': row['snapshot']['resume'].get('jobType') or '',
                      'categoryLabel': row['category_label'] or ''}
    return {**item, 'version': row['version'], 'resumeVersion': row['resume_version'],
            'currentResume': {'changed': row['current_version'] != row['resume_version'],
                              'deleted': row['resume_deleted_at'] is not None},
            'content': row['resume_content'] if shown else None,
            'events': [{'action': e['action'], 'at': e['occurred_at']} for e in events]}


@router.get('/resume-consults/{request_id}')
def counselor_request(request_id: str, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    require_staff(user)
    return detail(conn, user, request_id, audit=True)


def my_assigned(user, request_id):
    with pool.connection() as conn:
        row = conn.execute('SELECT status_code,deep_apply_id FROM dc.resume_consult_request WHERE id=%s AND counselor_uid=%s',
                           (request_id, user['intg_uid'])).fetchone()
    if not row:
        raise HTTPException(404, NOT_FOUND)
    return row


@router.post('/resume-consults/{request_id}/deep-session', status_code=201)
def counselor_session(request_id: str, request: Request, user=Depends(deep_principal)):
    """Deep 컨설턴트 작업 화면 iframe 주소(60초·1회용). 의견·평점은 Deep 에만 저장된다."""
    require_staff(user)
    require_deep_enabled()
    origin = parent_origin(request)
    row = my_assigned(user, request_id)
    try:
        iframe_url = deep.consultant_session(user['intg_uid'], row['deep_apply_id'], origin)
    except deep.DeepError as error:
        raise deep_http(error) from None
    # Deep 작업 화면이 학생 자소서를 보여 준다 — 상세 GET 과 같은 열람 감사(주소를 받은 경우에만).
    with pool.connection() as conn:
        audit_document(conn, user, 'resume_consult', request_id)
    return {'iframeUrl': iframe_url}


@router.post('/resume-consults/{request_id}/sync')
def counselor_sync(request_id: str, user=Depends(deep_principal)):
    """Deep 상태를 읽어 「컨설팅 완료」·「반려」면 우리 신청을 닫는다(iframe finished 이벤트·상태 새로고침)."""
    require_staff(user)
    require_deep_enabled()
    row = my_assigned(user, request_id)
    if row['status_code'] == 'REQUESTED':
        try:
            statuses = deep.consultant_statuses(user['intg_uid'])
        except deep.DeepError as error:
            raise deep_http(error) from None
        close_from_deep({row['deep_apply_id']: request_id}, statuses)
    with pool.connection() as conn:
        return detail(conn, user, request_id, audit=False)

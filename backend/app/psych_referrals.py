"""Career-to-psychology handoff. No diagnosis, appointment or broad scope grant."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from .auth import principal, require_staff, student_access
from .db import connection
from .student_contact import ACADEMIC_GRADE

router = APIRouter()


def notify(conn, recipient, referral_id, action, title):
    conn.execute('''INSERT INTO dc.notification(recipient_uid,source_kind,source_id,tone,title,body,route)
      VALUES(%s,'PSYCH_REFERRAL',%s,'counsel',%s,'심리상담센터 연계 페이지에서 확인해 주세요.','/counsel/psych-referrals')''',
      (recipient, f'{referral_id}:{action}', title))


def role(conn, user):
    require_staff(user)
    row = conn.execute('''SELECT s.role_code FROM dc.staff s JOIN dc.menu_auth m
      ON m.role_code=s.role_code AND m.menu_code='counsel.7' WHERE s.intg_uid=%s''', (user['intg_uid'],)).fetchone()
    if not row or row['role_code'] not in ('career', 'psych'):
        raise HTTPException(403, '심리상담센터 연계 권한이 없습니다.')
    return row['role_code']


SELECT = '''SELECT r.id,r.status,r.version,r.created_at AS "createdAt",r.accepted_at AS "acceptedAt",
 r.completed_at AS "completedAt",r.cancelled_at AS "cancelledAt",
 p.alias AS "studentId",p.name AS "studentName",s.student_no AS "studentNo",s.major_label AS major,
 a.name AS "senderName",b.name AS "recipientName",c.label AS reason,
 r.referral_form IS NOT NULL AS "hasForm"
 FROM dc.psych_referral r JOIN dc.person p ON p.intg_uid=r.student_uid
 JOIN dc.student s ON s.intg_uid=r.student_uid JOIN dc.person a ON a.intg_uid=r.sender_uid
 JOIN dc.person b ON b.intg_uid=r.recipient_uid JOIN dc.psych_referral_reason c ON c.code=r.reason_code'''


@router.get('/psych-referrals/options')
def options(user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    kind = role(conn, user)
    return {'role': kind,
      'reasons': conn.execute('SELECT code,label FROM dc.psych_referral_reason WHERE active ORDER BY sort_order').fetchall(),
      'counselors': conn.execute("SELECT p.alias AS id,p.name FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE s.role_code='psych' ORDER BY p.name,p.alias").fetchall() if kind == 'career' else []}


# 연계 학생 검색은 별도 API 가 없다 — 담당 학생 개념이 없어(2026-10-26) 학생 목록과 같은 GET /students 를 쓴다.
@router.get('/psych-referrals')
def listing(response: Response, page: int = Query(1, ge=1), status: Literal['PENDING','IN_PROGRESS','DONE','CANCELLED'] | None = None,
            user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    kind = role(conn, user)
    response.headers['Cache-Control'] = 'no-store'
    condition = 'r.sender_uid=%s' if kind == 'career' else 'r.recipient_uid=%s'
    values = [user['intg_uid']]
    counts = conn.execute('SELECT status,count(*) AS count FROM dc.psych_referral r WHERE '+condition+' GROUP BY status', values).fetchall()
    if status:
        condition += ' AND r.status=%s'
        values.append(status)
    total = conn.execute('SELECT count(*) AS n FROM dc.psych_referral r WHERE '+condition, values).fetchone()['n']
    rows = conn.execute(SELECT+' WHERE '+condition+' ORDER BY r.created_at DESC,r.id LIMIT 20 OFFSET %s', [*values, (page-1)*20]).fetchall()
    return {'items': rows, 'totalCount': total, 'counts': {r['status']: r['count'] for r in counts}}


def student_snapshot(conn, student):
    """상담의뢰서에 찍히는 작성 시점 학생 정보 — 미리 채우기와 저장이 같은 값을 쓴다(0039).
    학사 사본 우선, 없으면 우리 쪽 dc.student·dc.person. 성별 원값은 '0'=남, 그 밖의 비어 있지 않은 값=여."""
    a = conn.execute(f'''SELECT a.name,a.student_no,a.college_name,a.dept_name,
      CASE WHEN a.sex_code='0' THEN '남' WHEN NULLIF(a.sex_code,'') IS NULL THEN NULL ELSE '여' END AS sex,
      {ACADEMIC_GRADE} AS grade FROM dc.student_login_source a WHERE a.intg_uid=%s LIMIT 1''',
      (student['intg_uid'],)).fetchone() or {}
    return {'name': a.get('name') or student['name'], 'studentNo': a.get('student_no') or student['student_no'],
            'sex': a.get('sex'), 'college': a.get('college_name'), 'dept': a.get('dept_name') or student.get('major_label'),
            'grade': a.get('grade') or student.get('grade')}


def career_only(conn, user):
    if role(conn, user) != 'career':
        raise HTTPException(403, '진로취업상담사만 연계를 요청할 수 있습니다.')


@router.get('/psych-referrals/form-prefill')
def form_prefill(response: Response, studentId: str = Query(min_length=1, max_length=200),
                 user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    career_only(conn, user)
    response.headers['Cache-Control'] = 'no-store'
    return student_snapshot(conn, student_access(conn, user, studentId))


class Manager(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['ADVISOR','HEAD','ASSISTANT','STAFF','OTHER']
    name: str = Field(default='', max_length=50)
    phone: str = Field(default='', max_length=30)


class ReferralForm(BaseModel):
    """학생상담센터 상담의뢰서 — 상담사가 학생과 함께 작성하고 학생이 서명·동의한다."""
    model_config = ConfigDict(extra='forbid')
    emergencyPhone: str = Field(default='', max_length=30)
    background: str = Field(min_length=1, max_length=2000)
    notes: str = Field(default='', max_length=2000)
    manager: Manager | None = None
    studentSignature: str = Field(min_length=1, max_length=50)
    consent: Literal[True]


class Create(BaseModel):
    model_config = ConfigDict(extra='forbid')
    studentId: str = Field(min_length=1, max_length=200)
    counselorId: str = Field(min_length=1, max_length=200)
    reasonCode: str = Field(min_length=1, max_length=40)
    form: ReferralForm


def compact(text):
    return ''.join((text or '').split())


@router.post('/psych-referrals', status_code=201)
def create(body: Create, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    career_only(conn, user)
    student = student_access(conn, user, body.studentId)
    recipient = conn.execute("SELECT s.intg_uid FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE p.alias=%s AND s.role_code='psych'", (body.counselorId,)).fetchone()
    if not recipient or not conn.execute('SELECT 1 FROM dc.psych_referral_reason WHERE code=%s AND active', (body.reasonCode,)).fetchone():
        raise HTTPException(422, '담당 심리상담사와 연계 사유를 확인해 주세요.')
    if not body.form.background.strip():
        raise HTTPException(422, '의뢰 경위를 입력해 주세요.')
    snapshot = student_snapshot(conn, student)
    if compact(body.form.studentSignature) != compact(snapshot['name']):
        raise HTTPException(422, '대상자 서명이 학생 이름과 일치하지 않습니다.')
    sender = conn.execute('SELECT name FROM dc.person WHERE intg_uid=%s', (user['intg_uid'],)).fetchone()
    form = {'student': snapshot, 'emergencyPhone': body.form.emergencyPhone.strip(), 'background': body.form.background.strip(),
            'notes': body.form.notes.strip(), 'manager': body.form.manager.model_dump() if body.form.manager else None,
            'studentSignature': body.form.studentSignature.strip(), 'senderName': sender['name'] if sender else ''}
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('psych-referral:'+student['intg_uid'],))
    if conn.execute("SELECT 1 FROM dc.psych_referral WHERE student_uid=%s AND status IN ('PENDING','IN_PROGRESS')", (student['intg_uid'],)).fetchone():
        raise HTTPException(409, '이미 접수 대기 또는 처리 중인 연계가 있습니다.')
    row = conn.execute('''INSERT INTO dc.psych_referral(student_uid,sender_uid,recipient_uid,reason_code,referral_form,consented_at)
      VALUES(%s,%s,%s,%s,%s,now()) RETURNING id''', (student['intg_uid'], user['intg_uid'], recipient['intg_uid'], body.reasonCode, Jsonb(form))).fetchone()
    conn.execute("INSERT INTO dc.psych_referral_event(referral_id,actor_uid,action) VALUES(%s,%s,'CREATE')", (row['id'], user['intg_uid']))
    notify(conn, recipient['intg_uid'], row['id'], 'CREATE', '새 심리상담센터 연계 요청이 있습니다.')
    return conn.execute(SELECT+' WHERE r.id=%s', (row['id'],)).fetchone()


class Transition(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['ACCEPT','COMPLETE','CANCEL']
    version: int = Field(ge=1)


@router.post('/psych-referrals/{referral_id}/transition')
def transition(referral_id: UUID, body: Transition, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    kind = role(conn, user)
    column = 'sender_uid' if kind == 'career' else 'recipient_uid'
    row = conn.execute(f'SELECT * FROM dc.psych_referral WHERE id=%s AND {column}=%s FOR UPDATE', (referral_id, user['intg_uid'])).fetchone()
    if not row:
        raise HTTPException(404, '연계 요청을 찾을 수 없습니다.')
    if row['version'] != body.version:
        raise HTTPException(409, '처리 상태가 변경됐습니다. 새로고침 후 다시 확인해 주세요.')
    permitted = {('psych','ACCEPT','PENDING'): ('IN_PROGRESS','accepted_at'),
                 ('psych','COMPLETE','IN_PROGRESS'): ('DONE','completed_at'),
                 ('career','CANCEL','PENDING'): ('CANCELLED','cancelled_at')}
    target = permitted.get((kind, body.action, row['status']))
    if not target:
        raise HTTPException(409, '현재 상태에서는 이 작업을 할 수 없습니다.')
    state, timestamp = target
    conn.execute(f'UPDATE dc.psych_referral SET status=%s,{timestamp}=now(),updated_at=now(),version=version+1 WHERE id=%s', (state, referral_id))
    conn.execute('INSERT INTO dc.psych_referral_event(referral_id,actor_uid,action) VALUES(%s,%s,%s)', (referral_id, user['intg_uid'], body.action))
    titles = {'ACCEPT': '심리상담센터 연계가 접수되었습니다.', 'COMPLETE': '심리상담센터 연계 처리가 완료되었습니다.', 'CANCEL': '심리상담센터 연계 요청이 취소되었습니다.'}
    notify(conn, row['recipient_uid'] if body.action == 'CANCEL' else row['sender_uid'], referral_id, body.action, titles[body.action])
    return conn.execute(SELECT+' WHERE r.id=%s', (referral_id,)).fetchone()


@router.get('/psych-referrals/{referral_id}/form')
def referral_form(referral_id: UUID, response: Response, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """서명된 상담의뢰서 열람 — 보낸 상담사·받은 심리상담사 본인만. 의뢰서 이전의 옛 연계는 404."""
    role(conn, user)
    response.headers['Cache-Control'] = 'no-store'
    row = conn.execute('''SELECT referral_form AS form,consented_at AS "consentedAt" FROM dc.psych_referral
      WHERE id=%s AND (sender_uid=%s OR recipient_uid=%s) AND referral_form IS NOT NULL''',
      (referral_id, user['intg_uid'], user['intg_uid'])).fetchone()
    if not row:
        raise HTTPException(404, '상담의뢰서를 찾을 수 없습니다.')
    return row


# C-5 진단 자동 연계(160) — 받는 사람·사유 없이 심리상담사 전원이 공유하고 누구든 접수·완료한다.
SCREENING = '''SELECT r.id,r.status,r.version,r.phq9,r.gad7,(r.phq9+r.gad7)/2.0 AS average,r.created_at AS "createdAt",
 r.accepted_at AS "acceptedAt",r.completed_at AS "completedAt",
 p.alias AS "studentId",p.name AS "studentName",s.student_no AS "studentNo",s.major_label AS major,
 a.name AS "acceptedByName",c.name AS "completedByName"
 FROM dc.psych_screening_referral r JOIN dc.person p ON p.intg_uid=r.student_uid
 JOIN dc.student s ON s.intg_uid=r.student_uid LEFT JOIN dc.person a ON a.intg_uid=r.accepted_by
 LEFT JOIN dc.person c ON c.intg_uid=r.completed_by'''


def psych_only(conn, user):
    if role(conn, user) != 'psych':
        raise HTTPException(403, '심리상담사만 진단 연계를 처리할 수 있습니다.')


@router.get('/psych-referrals/screening')
def screening_listing(response: Response, page: int = Query(1, ge=1), status: Literal['PENDING','IN_PROGRESS','DONE'] | None = None,
                      user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    psych_only(conn, user)
    response.headers['Cache-Control'] = 'no-store'
    counts = conn.execute('SELECT status,count(*) AS count FROM dc.psych_screening_referral GROUP BY status').fetchall()
    condition, values = ('WHERE r.status=%s', [status]) if status else ('', [])
    total = conn.execute('SELECT count(*) AS n FROM dc.psych_screening_referral r '+condition, values).fetchone()['n']
    rows = conn.execute(SCREENING+' '+condition+' ORDER BY r.created_at DESC,r.id LIMIT 20 OFFSET %s', [*values, (page-1)*20]).fetchall()
    return {'items': rows, 'totalCount': total, 'counts': {r['status']: r['count'] for r in counts}}


class ScreeningTransition(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['ACCEPT','COMPLETE']
    version: int = Field(ge=1)


@router.post('/psych-referrals/screening/{referral_id}/transition')
def screening_transition(referral_id: UUID, body: ScreeningTransition, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    psych_only(conn, user)
    row = conn.execute('SELECT * FROM dc.psych_screening_referral WHERE id=%s FOR UPDATE', (referral_id,)).fetchone()
    if not row:
        raise HTTPException(404, '연계를 찾을 수 없습니다.')
    if row['version'] != body.version:
        raise HTTPException(409, '처리 상태가 변경됐습니다. 새로고침 후 다시 확인해 주세요.')
    target = {('ACCEPT','PENDING'): ('IN_PROGRESS','accepted'), ('COMPLETE','IN_PROGRESS'): ('DONE','completed')}.get((body.action, row['status']))
    if not target:
        raise HTTPException(409, '현재 상태에서는 이 작업을 할 수 없습니다.')
    status, column = target
    conn.execute(f'UPDATE dc.psych_screening_referral SET status=%s,{column}_at=now(),{column}_by=%s,version=version+1 WHERE id=%s',
                 (status, user['intg_uid'], referral_id))
    conn.execute('INSERT INTO dc.psych_screening_referral_event(referral_id,actor_uid,action) VALUES(%s,%s,%s)',
                 (referral_id, user['intg_uid'], body.action))
    return conn.execute(SCREENING+' WHERE r.id=%s', (referral_id,)).fetchone()

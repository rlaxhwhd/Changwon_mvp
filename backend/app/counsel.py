import hashlib
import json
from datetime import date, datetime, time
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import staff_identity
from .auth import principal, require_staff, student_access
from .db import connection
from .gates import COUNSEL_TYPE_CODE, diagnosis_gate, employment_gate, is_care7_request
from .counsel_template import CounselTemplate, validate_template_scope, validate_completed_template, template_storage
from .psych_journal import PsychJournal, psych_storage, validate_completed_psych, validate_psych_scope
from .counsel_consent import Consent, store_consent, validate_consent

router=APIRouter()
LABELS={'REQ':'대기','CONFIRMED':'확정','DONE':'완료','NO_SHOW':'불참','CANCEL_UNKNOWN':'취소','CANCEL_STU':'취소','CANCEL_CNS':'취소'}


class Slot(BaseModel):
    model_config=ConfigDict(extra='forbid')
    date: date
    start: time
    end: time
    place: str=Field('',max_length=200)

    @model_validator(mode='after')
    def ordered(self):
        if self.start>=self.end:
            raise ValueError('종료 시각은 시작 시각보다 늦어야 합니다.')
        return self


class IntakeAnswer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    question: str=Field(min_length=1,max_length=2000)
    answer: str=Field(min_length=1,max_length=10000)


class CreateRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    type: Literal['진로취업','심리','교수']
    typeCode: Literal['CAREER','JOB','PSY','PROF'] | None=None
    careTrack: Literal['general','care7'] | None=None
    method: Literal['대면','비대면']='대면'
    topic: str=Field(min_length=1,max_length=2000)
    topicCode: str | None=Field(default=None,max_length=64)
    assignedCounselorId: str | None=None
    assignedProfessorId: str | None=None
    slot: Slot | None=None
    intake: list[IntakeAnswer]=Field(default_factory=list,max_length=30)
    # CARE 7+ 신청에서만 받는 선택 입력. 빈 문자열은 미입력으로 본다.
    desiredCompany: str | None=Field(default=None,max_length=200)
    # 신청 화면의 동의서 응답(146) — 학생 신청에 필수. 신청 행의 source_payload 에는 넣지 않는다.
    consent: Consent | None=None


class Action(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expectedVersion: int=Field(ge=1)
    slot: Slot | None=None
    reason: str=Field('',max_length=2000)
    assigneeId: str | None=None
    summary: str=Field('',max_length=20000)
    comment: str=Field('',max_length=20000)
    followUp: str=Field('',max_length=10000)
    finalType: Literal['T1','T2','T3','T4','T5','T6'] | None=None
    template: CounselTemplate | None=None
    psychJournal: PsychJournal | None=None
    expectedRecordVersion: int | None=Field(default=None,ge=0)
    expectedRoadmapVersion: int | None=Field(default=None,ge=1)
    expectedRoadmapLockVersion: int | None=Field(default=None,ge=1)


def visibility(user):
    if user['kind']=='STUDENT':
        # 심리상담·심리검사는 학생상담센터(외부 사이트)로 옮겨 학생 화면에서 모두 뺀다(2026-12-15 사용자 확정).
        # 기존 심리 기록은 심리상담사 화면에만 남는다.
        return "r.student_uid=%s AND r.legacy_type<>'심리'",[user['intg_uid']]
    kind=user['profile'].get('role')
    # 심리상담사와 진로취업상담사는 서로의 상담(신청·일지·기록)을 보지 않는다(2026-10-21 사용자 지시).
    # 진로취업상담사는 교수상담 실적을 포함해 심리 외 전체를 계속 본다.
    if kind=='psych':
        return "r.legacy_type='심리'", []
    if kind=='career':
        return "r.legacy_type<>'심리'", []
    if kind=='assistant':
        # 조교는 담당 학과 학생의 교수상담(실적 통계)만 본다 — SPEC §3-4 전담교수 상담 실적.
        return "r.legacy_type='교수' AND EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=r.student_uid)",[user['intg_uid']]
    label={'career':'진로취업','psych':'심리','professor':'교수'}.get(kind)
    if not label:
        return 'false',[]
    return ('r.legacy_type=%s AND (r.counselor_uid=%s OR EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=r.student_uid))',[label,user['intg_uid'],user['intg_uid']])


SELECT='''SELECT r.*,p.alias AS student_alias,p.name AS student_name,s.student_no,s.major_label,
 EXISTS(SELECT 1 FROM dc.advisor_assignment aa WHERE aa.student_uid=r.student_uid
   AND aa.professor_uid=r.counselor_uid AND aa.released_at IS NULL) AS is_advisee,
 a.alias AS counselor_alias,a.name AS counselor_name FROM dc.counsel_request r JOIN dc.person p ON p.intg_uid=r.student_uid
 JOIN dc.student s ON s.intg_uid=r.student_uid LEFT JOIN dc.person a ON a.intg_uid=r.counselor_uid'''


def dto(row):
    result={**row['source_payload'],'id':row['id'],'studentId':row['student_alias'],
            'studentNo':row['student_no'],'studentName':row['snapshot'].get('name',row['student_name']),
            'studentMajor':row['snapshot'].get('major',row['major_label']),
            'studentGrade':row['snapshot'].get('grade'),'studentType':row['snapshot'].get('studentType'),
            'isAdvisee':row.get('is_advisee',False),
            'studentStatus':row['snapshot'].get('enrollmentStatus','재학'),
            'type':row['legacy_type'],'typeCode':row['type_code'],'careTrack':row['care_track'],
            'status':LABELS[row['status_code']],'method':'비대면' if row['method_code']=='ONLINE' else '대면',
            'topic':row['topic'],'topicCode':row['topic_code'],'desiredCompany':row.get('desired_company'),
            'requestedAt':row['requested_at'].isoformat(),'version':row['version']}
    if row['counselor_alias']:
        result['professorId' if row['type_code']=='PROF' else 'assignedCounselorId']=row['counselor_alias']
        # 교수 목록은 현재 교수만 준다 — 목록에서 빠진 교수와의 지난 상담도 이름이 보이게 함께 싣는다.
        if row['type_code']=='PROF': result['professorName']=row.get('counselor_name')
    # 교수 발의 기록(origin=PROF_RECORD)은 상담일만 있고 예약 시각이 없다.
    if row['slot_date'] and row['slot_start']:
        result['slot']={'date':row['slot_date'].isoformat(),'start':row['slot_start'].strftime('%H:%M'),
                        'end':row['slot_end'].strftime('%H:%M'),'place':row['place'] or ''}
    if row['completed_at']:
        result['completedAt']=row['completed_at'].isoformat()
    return result


def get_request(conn,user,request_id,lock=False):
    condition,values=visibility(user)
    row=conn.execute(SELECT+f' WHERE r.id=%s AND ({condition})'+(' FOR UPDATE OF r' if lock else ''),[request_id]+values).fetchone()
    if not row:
        raise HTTPException(404,'상담 신청을 찾을 수 없습니다.')
    return row


def resolve_assignee(conn,alias,kind):
    from .department_assignments import ACTIVE_PROFESSOR_ORGS, CURRENT_FACULTY
    if not alias:
        raise HTTPException(422,'담당자를 선택해 주세요.')
    # 교수는 현재 교수(교수 목록과 같은 기준)가 대상 — 아직 로그인하지 않았으면 여기서 교직원 행을 만든다(staff_identity.ensure).
    row=staff_identity.ensure(conn,alias) if kind=='교수' else conn.execute(
        'SELECT s.*,p.alias FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE p.alias=%s OR p.intg_uid=%s',(alias,alias)).fetchone()
    if not row or row['role_code']!={'진로취업':'career','심리':'psych','교수':'professor'}[kind]:
        raise HTTPException(422,'상담 종류에 맞는 담당자를 선택해 주세요.')
    # 학사 밖 데모·고정 계정의 조직·학과 배정(ACTIVE_PROFESSOR_ORGS) 또는 현재 교수(CURRENT_FACULTY)이면서 학과가 있어야 한다.
    if kind == '교수' and (row['profile'].get('counselAccept') is False or not conn.execute(f'''
        SELECT 1 FROM ({ACTIVE_PROFESSOR_ORGS}) a JOIN dc.person p ON p.intg_uid=a.staff_uid AND p.source IS DISTINCT FROM 'academic'
          WHERE a.staff_uid=%s
        UNION ALL SELECT 1 FROM ({CURRENT_FACULTY}) u WHERE u.intg_uid=%s AND u.dept_name IS NOT NULL LIMIT 1''',
        (row['intg_uid'],row['intg_uid'])).fetchone()):
        raise HTTPException(422, '현재 상담을 신청할 수 없는 교수입니다.')
    return row


def check_slot(conn,staff_uid,student_uid,slot,exclude=''):
    for key in sorted({staff_uid,student_uid}):
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',('counsel:'+key,))
    from .counsel_operations import check_personal_schedule
    capacity=check_personal_schedule(conn,staff_uid,slot)
    # 학생 본인은 한 시각에 한 상담뿐이다. 담당자는 가능 시간대의 1시간당 인원까지 받는다.
    overlaps=conn.execute('''SELECT student_uid=%s AS mine,counselor_uid=%s AS own,slot_start,slot_end
      FROM dc.counsel_request WHERE id<>%s
      AND status_code IN ('REQ','CONFIRMED') AND slot_date=%s AND slot_start<%s AND slot_end>%s
      AND (counselor_uid=%s OR student_uid=%s)''',(student_uid,staff_uid,exclude,slot.date,slot.end,slot.start,staff_uid,student_uid)).fetchall()
    own=[o for o in overlaps if o['own']]
    # 담당자 자리는 「같은 순간에 진행 중인 건수」의 최댓값으로 센다 — 정시 1시간 슬롯이면 그 시간의 신청 수와 같고,
    # 일정 변경으로 생긴 긴 일정(13~15시)은 13시·14시 칸을 따로 본다. 인원 1이면 종전의 「겹치면 거절」과 같다.
    points={slot.start,*(o['slot_start'] for o in own if o['slot_start']>slot.start)}
    peak=max((sum(o['slot_start']<=p<o['slot_end'] for o in own) for p in points),default=0)
    student_busy=any(o['mine'] for o in overlaps)
    if student_busy or peak>=capacity:
        raise HTTPException(409,'이 시간대의 상담 인원이 모두 찼습니다.' if not student_busy and capacity>1
                            else '학생 또는 담당자의 예약 시간과 겹칩니다.')
    if datetime.combine(slot.date,slot.start,tzinfo=ZoneInfo('Asia/Seoul'))<=datetime.now(ZoneInfo('Asia/Seoul')):
        raise HTTPException(422,'미래의 상담 시간을 선택해 주세요.')


def care_gate(conn,uid):
    """판정은 gates.diagnosis_gate 한 곳에서 한다(취업 게이트와 같은 술어를 쓴다).
    이 함수는 상담 도메인의 기존 409 문구를 그대로 유지하는 얇은 껍데기다."""
    row,reasons=diagnosis_gate(conn,uid)
    if not row:
        raise HTTPException(409,'핵심 진단과 유형 확정이 필요합니다.')
    if reasons:
        if reasons[0]['code']=='PSYCH_CENTER_TYPE':
            raise HTTPException(409,reasons[0]['message'])
        raise HTTPException(409,'핵심 진단과 유형별 후속 진단을 완료해야 합니다.')
    return row


def general_gate(conn,uid):
    """일반 진로·취업 상담은 확정된 로드맵을 기준으로 받는다(2026-10-27 사용자 확정) —
    진단·CARE 7+ 상담·로드맵 확정을 보는 취업 게이트와 같은 술어를 쓴다."""
    if not employment_gate(conn,uid)['eligible']:
        raise HTTPException(409,'일반 진로·취업 상담은 CARE 7+ 상담으로 로드맵이 확정된 뒤 신청할 수 있습니다.')


def student_snapshot(conn,student):
    """신청 시점 학생 정보 — 학생 신청과 상담사 등록이 같은 모양으로 남긴다."""
    detail=student['detail'] or {}
    current=conn.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s ORDER BY decided_at DESC,id DESC LIMIT 1',(student['intg_uid'],)).fetchone()
    return {'name':student['name'],'studentNo':student['student_no'],'major':student['major_label'],
            'grade':student['grade'],'studentType':current['student_type'] if current else None,
            'enrollmentStatus':detail.get('enrollmentStatus') or '재학'}


def require_career(user):
    require_staff(user)
    if (user.get('profile') or {}).get('role')!='career':
        raise HTTPException(403,'진로취업상담사만 상담을 등록할 수 있습니다.')


def track_gates(conn,uid):
    """두 트랙의 잠금 — 학생 신청과 같은 판정(care_gate·general_gate)을 그대로 쓴다."""
    result={}
    for track,gate in (('care7',care_gate),('general',general_gate)):
        try:
            gate(conn,uid)
            result[track]={'open':True}
        except HTTPException as refused:
            result[track]={'open':False,'reason':refused.detail}
    return result


class StaffAssign(BaseModel):
    model_config=ConfigDict(extra='forbid')
    studentId: str=Field(min_length=1,max_length=64)
    careTrack: Literal['general','care7']
    method: Literal['대면','비대면']='대면'
    slot: Slot


STAFF_ASSIGN_TOPIC={'care7':'상담사 지정 CARE 7+ 상담','general':'상담사 지정 진로·취업 상담'}


@router.get('/counsel-track-gates/{student_id}')
def counsel_track_gates(student_id:str,user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    require_career(user)
    student=student_access(conn,user,student_id)
    return track_gates(conn,student['intg_uid'])


@router.post('/counsel-requests/staff',status_code=201)
def staff_assign(body:StaffAssign,idempotency_key:str=Header(min_length=8,max_length=200),user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    """상담사가 학생 상담을 잡는다 — 곧바로 확정 상태로 만들고, CONFIRM 이벤트 트리거가 학생에게 확정 알림을 보낸다.
    사전응답지·동의서는 받지 않는다(2026-10-27 사용자 지시). REQUESTED 이벤트는 남기지 않는다 — 그 트리거는 담당 상담사 본인에게 「새 신청」 알림을 보낸다."""
    require_career(user)
    route='POST /counsel-requests/staff'
    digest=hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(user['intg_uid']+route+idempotency_key,))
    saved=conn.execute('SELECT * FROM dc.idempotency WHERE actor_uid=%s AND route=%s AND key=%s',(user['intg_uid'],route,idempotency_key)).fetchone()
    if saved:
        if saved['request_hash']!=digest:
            raise HTTPException(409,'같은 요청 키로 다른 내용을 저장할 수 없습니다.')
        return saved['response']
    student=student_access(conn,user,body.studentId)
    gate=track_gates(conn,student['intg_uid'])[body.careTrack]
    if not gate['open']:
        raise HTTPException(409,gate['reason'])
    check_slot(conn,user['intg_uid'],student['intg_uid'],body.slot)
    topic=STAFF_ASSIGN_TOPIC[body.careTrack]
    payload={'type':'진로취업','careTrack':body.careTrack,'method':body.method,'topic':topic,
             'slot':{'date':body.slot.date.isoformat(),'start':body.slot.start.strftime('%H:%M'),
                     'end':body.slot.end.strftime('%H:%M'),'place':body.slot.place},'intake':[],'origin':'CNS_ASSIGN'}
    request_id=str(uuid4())
    conn.execute('''INSERT INTO dc.counsel_request(id,student_uid,counselor_uid,type_code,legacy_type,care_track,status_code,
      method_code,topic,requested_at,slot_date,slot_start,slot_end,place,intake,snapshot,source_payload)
      VALUES (%s,%s,%s,%s,'진로취업',%s,'CONFIRMED',%s,%s,now(),%s,%s,%s,%s,'[]',%s,%s)''',
      (request_id,student['intg_uid'],user['intg_uid'],COUNSEL_TYPE_CODE['진로취업'],body.careTrack,
       'ONLINE' if body.method=='비대면' else 'OFFLINE',topic,body.slot.date,body.slot.start,body.slot.end,body.slot.place,
       Jsonb(student_snapshot(conn,student)),Jsonb(payload)))
    conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',
                 (request_id,user['intg_uid'],'CONFIRM',Jsonb({'origin':'CNS_ASSIGN','action':{'slot':payload['slot']}})))
    result=dto(get_request(conn,user,request_id))
    conn.execute('INSERT INTO dc.idempotency(actor_uid,route,key,request_hash,response) VALUES (%s,%s,%s,%s,%s)',
                 (user['intg_uid'],route,idempotency_key,digest,Jsonb(result)))
    return result


@router.get('/counsel-requests')
def requests(page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=100),studentId:str|None=None,
             status:str|None=None,user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    condition,values=visibility(user)
    if studentId:
        student=student_access(conn,user,studentId)
        condition+=' AND r.student_uid=%s'
        values.append(student['intg_uid'])
    if status:
        condition+=' AND r.status_code=ANY(%s)'
        values.append([code for code,label in LABELS.items() if label==status or code==status])
    total=conn.execute('SELECT count(*) AS n FROM dc.counsel_request r WHERE '+condition,values).fetchone()['n']
    rows=conn.execute(SELECT+' WHERE '+condition+' ORDER BY r.requested_at DESC,r.id LIMIT %s OFFSET %s',values+[pageSize,(page-1)*pageSize]).fetchall()
    return dict(items=[dto(r) for r in rows],totalCount=total,page=page,pageSize=pageSize)


@router.get('/counsel-requests/{request_id}')
def request_detail(request_id:str,user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    return dto(get_request(conn,user,request_id))


@router.post('/counsel-requests',status_code=201)
def create(body:CreateRequest,idempotency_key:str=Header(min_length=8,max_length=200),user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    if user['kind']!='STUDENT':
        raise HTTPException(403,'학생 본인만 신청할 수 있습니다.')
    if body.type=='심리':
        raise HTTPException(403,'심리상담·심리검사는 학생상담센터에서 신청해 주세요.')
    route='POST /counsel-requests'
    digest=hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(user['intg_uid']+route+idempotency_key,))
    saved=conn.execute('SELECT * FROM dc.idempotency WHERE actor_uid=%s AND route=%s AND key=%s',(user['intg_uid'],route,idempotency_key)).fetchone()
    if saved:
        if saved['request_hash']!=digest:
            raise HTTPException(409,'같은 요청 키로 다른 내용을 저장할 수 없습니다.')
        return saved['response']
    student=student_access(conn,user,user['intg_uid'])
    validate_consent(body.type,body.consent)
    assignee=resolve_assignee(conn,body.assignedCounselorId or body.assignedProfessorId,body.type)
    if body.type=='진로취업' and body.careTrack not in ('general','care7'):
        raise HTTPException(422,'일반 상담 또는 CARE 7+를 선택해 주세요.')
    if body.type!='진로취업' and body.careTrack=='care7':
        raise HTTPException(422,'CARE 7+는 진로취업 상담에만 적용됩니다.')
    current_type=care_gate(conn,user['intg_uid']) if body.careTrack=='care7' else None
    if body.careTrack=='general':
        general_gate(conn,user['intg_uid'])
    if current_type and not body.topicCode:
        raise HTTPException(422,'유형별 상담 주제를 선택해 주세요.')
    topic=None
    if body.topicCode:
        # 진로취업은 상담 주제, 심리는 심리검사 신청의 검사 종류(140)다 — topic_group 생성식과 같은 갈래.
        group={'진로취업':'COUNSEL_TOPIC','심리':'PSYCH_TEST_KIND'}.get(body.type)
        topic=group and conn.execute("SELECT * FROM dc.code_item WHERE group_code=%s AND code=%s AND is_active FOR SHARE",(group,body.topicCode)).fetchone()
        if not topic:
            raise HTTPException(422,'사용 가능한 진로 상담 주제를 선택해 주세요.' if body.type=='진로취업' else '사용 가능한 심리검사를 선택해 주세요.')
        if current_type and topic['payload'].get('type')!=current_type['code']:
            raise HTTPException(422,'현재 학생 유형에 해당하는 상담 주제를 선택해 주세요.')
    desired_company=(body.desiredCompany or '').strip() or None
    if desired_company and body.careTrack!='care7':
        raise HTTPException(422,'희망기업은 CARE 7+ 상담 신청에서만 입력할 수 있습니다.')
    allowed={'진로취업':{'CAREER','JOB',None},'심리':{'PSY',None},'교수':{'PROF',None}}
    if body.typeCode not in allowed[body.type]:
        raise HTTPException(422,'상담 종류 코드가 일치하지 않습니다.')
    if body.slot:
        check_slot(conn,assignee['intg_uid'],user['intg_uid'],body.slot)
    elif body.type!='교수' or body.method!='비대면':
        raise HTTPException(422,'상담 예약 시간이 필요합니다.')
    snapshot=student_snapshot(conn,student)
    if topic:
        snapshot['topicCode']=topic['code']
        snapshot['topicLabel']=topic['label']
    request_id=str(uuid4())
    conn.execute('''INSERT INTO dc.counsel_request(id,student_uid,counselor_uid,type_code,legacy_type,care_track,status_code,
      method_code,topic,topic_code,requested_at,slot_date,slot_start,slot_end,place,intake,snapshot,source_payload,desired_company)
      VALUES (%s,%s,%s,%s,%s,%s,'REQ',%s,%s,%s,now(),%s,%s,%s,%s,%s,%s,%s,%s)''',
      (request_id,user['intg_uid'],assignee['intg_uid'],body.typeCode or COUNSEL_TYPE_CODE[body.type],body.type,body.careTrack,
       'ONLINE' if body.method=='비대면' else 'OFFLINE',body.topic,body.topicCode,body.slot.date if body.slot else None,
       body.slot.start if body.slot else None,body.slot.end if body.slot else None,body.slot.place if body.slot else None,
       Jsonb([a.model_dump() for a in body.intake]),Jsonb(snapshot),Jsonb(body.model_dump(mode='json',exclude={'consent'})),desired_company))
    store_consent(conn,request_id,user['intg_uid'],body.consent)
    conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',(request_id,user['intg_uid'],'REQUESTED',Jsonb({})))
    result=dto(get_request(conn,user,request_id))
    conn.execute('INSERT INTO dc.idempotency(actor_uid,route,key,request_hash,response) VALUES (%s,%s,%s,%s,%s)',
                 (user['intg_uid'],route,idempotency_key,digest,Jsonb(result)))
    return result


@router.post('/counsel-requests/{request_id}/{action}')
def act(request_id:str,action:Literal['confirm','cancel','reschedule','reassign','complete','noshow'],body:Action,
        user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    # Match generation's lifecycle -> plan -> counsel lock order.
    plan=None
    if action=='complete':
        from . import roadmap
        lifecycle_row=get_request(conn,user,request_id)
        roadmap.lifecycle_lock(conn,exclusive=False)
        plan=roadmap.lock_plan(conn,lifecycle_row['student_uid'])
    row=get_request(conn,user,request_id,lock=True)
    if row['version']!=body.expectedVersion:
        raise HTTPException(409,'다른 사용자가 수정했습니다. 새로 조회한 뒤 다시 시도해 주세요.')
    if row['status_code'] not in ('REQ','CONFIRMED'):
        raise HTTPException(409,'이미 종료된 상담입니다.')
    if action!='cancel':
        require_staff(user)
    if user['kind']=='STAFF' and user['profile'].get('role') not in ('career','psych') and row['counselor_uid'] not in (None,user['intg_uid']):
        raise HTTPException(403,'배정된 담당자만 상담을 처리할 수 있습니다.')
    slot=body.slot
    staff_uid=row['counselor_uid']
    if action in ('confirm','reschedule'):
        if not slot:
            raise HTTPException(422,'예약 시간이 필요합니다.')
        if not staff_uid:
            staff_uid=user['intg_uid']
        check_slot(conn,staff_uid,row['student_uid'],slot,request_id)
        conn.execute("UPDATE dc.counsel_request SET status_code='CONFIRMED',counselor_uid=%s,slot_date=%s,slot_start=%s,slot_end=%s,place=%s WHERE id=%s",
                     (staff_uid,slot.date,slot.start,slot.end,slot.place,request_id))
    elif action=='cancel':
        if not body.reason.strip():
            raise HTTPException(422,'취소 사유가 필요합니다.')
        # 예약 시각 전이면 언제든 취소할 수 있다(2026-09-28 사용자 확정) — 옛 '상담 3일 전' 제한을 없앴다.
        # 이미 시작된 상담만 막는다: 끝난 자리를 취소로 덮으면 완료·불참 처리와 어긋난다.
        # 상담사(STAFF)는 이전에도 제한이 없었다 — 여기서 새로 걸지 않는다.
        if (user['kind']=='STUDENT' and row['slot_date'] and row['slot_start']
                and datetime.combine(row['slot_date'],row['slot_start'],tzinfo=ZoneInfo('Asia/Seoul'))
                    <=datetime.now(ZoneInfo('Asia/Seoul'))):
            raise HTTPException(409,'이미 시작된 상담은 취소할 수 없습니다. 담당자에게 문의해 주세요.')
        code='CANCEL_STU' if user['kind']=='STUDENT' else 'CANCEL_CNS'
        conn.execute('UPDATE dc.counsel_request SET status_code=%s WHERE id=%s',(code,request_id))
    elif action=='noshow':
        # 불참은 약속이 있는 건에만 있다 — 대기 건은 잡힌 시간 자체가 없다.
        # 판정은 상담사가 한다(자동 만료 없음). 사유는 받지 않는다 — 처리 이력에 누가 언제가 남는다.
        if row['status_code']!='CONFIRMED':
            raise HTTPException(409,'확정된 상담만 불참으로 처리할 수 있습니다.')
        conn.execute("UPDATE dc.counsel_request SET status_code='NO_SHOW' WHERE id=%s",(request_id,))
    elif action=='reassign':
        assignee=resolve_assignee(conn,body.assigneeId,row['legacy_type'])
        if row['slot_date']:
            existing=Slot(date=row['slot_date'],start=row['slot_start'],end=row['slot_end'],place=row['place'] or '')
            check_slot(conn,assignee['intg_uid'],row['student_uid'],existing,request_id)
        conn.execute('UPDATE dc.counsel_request SET counselor_uid=%s WHERE id=%s',(assignee['intg_uid'],request_id))
    elif action=='complete':
        validate_template_scope(row,body.template)
        validate_completed_template(row,body.template,comment=body.comment)
        validate_psych_scope(row,body.psychJournal)
        validate_completed_psych(row,body.psychJournal)
        if body.psychJournal:
            body.summary=body.psychJournal.content.strip()
        existing_record=conn.execute('SELECT * FROM dc.counsel_record WHERE request_id=%s FOR UPDATE',(request_id,)).fetchone()
        if existing_record and existing_record.get('template') and not body.template:
            raise HTTPException(422,'저장된 상담 템플릿을 함께 제출해 주세요.')
        if body.expectedRecordVersion is not None and body.expectedRecordVersion != (existing_record['version'] if existing_record else 0):
            raise HTTPException(409,'상담 기록이 변경되었습니다. 다시 조회해 주세요.')
        from .counsel_template import validate_ai_journal
        validate_ai_journal(conn, row, body.template)
        if body.template:
            if body.expectedRecordVersion is None:
                raise HTTPException(422,'상담 기록 버전이 필요합니다.')
            if body.finalType and body.finalType != body.template.finalType:
                raise HTTPException(422,'최종 유형이 일치하지 않습니다.')
            body.summary=body.template.content()
            body.finalType=body.template.finalType
        if row['status_code']!='CONFIRMED' or not body.summary.strip():
            raise HTTPException(409,'확정된 상담과 상담 기록이 필요합니다.')
        # 트랙 판정은 gates 한 곳에서 한다(PROCESS.md §2-1 구현규칙 4). 여기서 care_track 을
        # 직접 비교하면 트랙이 NULL 인 진로취업 상담이 로드맵 없이 완료된 뒤 게이트에서는
        # CARE7 충족으로 계산된다 — 같은 학생이 상담은 열리고 취업은 잠긴다.
        if body.expectedRoadmapVersion is not None:
            if not plan or body.expectedRoadmapLockVersion is None:
                raise HTTPException(409,'생성한 로드맵을 다시 조회해 주세요.')
            roadmap.check_versions(plan,body.expectedRoadmapVersion,body.expectedRoadmapLockVersion)
            if plan['counsel_request_id']!=request_id:
                raise HTTPException(409,'다른 상담에서 생성된 로드맵입니다. 현재 상담에서 로드맵을 재생성해 주세요.')
            if not is_care7_request(row):
                raise HTTPException(409,'로드맵 확정은 CARE 7+ 상담에서 처리해 주세요.')
            if not plan['confirmed']:
                roadmap.transition(row['student_uid'],'confirm',roadmap.Transition(
                    expectedRoadmapVersion=body.expectedRoadmapVersion,
                    expectedVersion=body.expectedRoadmapLockVersion,
                    reason='상담 기록 저장 후 완료 처리'),uuid4().hex,user,conn)
        # 로드맵은 완료의 선행조건이 아니다(2026-09-18 프로세스 변경) — 완료 뒤 같은 화면의
        # 목표 달성 계획 카드에서 이 상담을 근거로 생성·확정한다. 게이트는 로드맵 확정을 따로 본다.
        # Only completing a new CARE 7+ consultation publishes a final type.
        # Draft saves and later journal edits must never alter this decision.
        if is_care7_request(row) and body.finalType:
            previous=conn.execute("SELECT decided_at FROM dc.current_student_type WHERE student_uid=%s AND source='counsel'",(row['student_uid'],)).fetchone()
            if previous and not conn.execute('''SELECT 1 FROM dc.diagnosis_attempt
              WHERE student_uid=%s AND test_id='ccore' AND status_code='DONE' AND completed_at>%s LIMIT 1''',
              (row['student_uid'],previous['decided_at'])).fetchone():
                raise HTTPException(409,'기존 상담 유형을 다시 확정하려면 재진단을 먼저 완료해 주세요.')
            conn.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source,actor_uid,decided_at) VALUES (%s,%s,'counsel',%s,clock_timestamp())",
                         (row['student_uid'],body.finalType,user['intg_uid']))
        conn.execute('''INSERT INTO dc.counsel_record(id,request_id,counselor_uid,summary,comment,follow_up,status_code,created_at,updated_at,snapshot,template,psych_journal)
          VALUES (%s,%s,%s,%s,%s,%s,'DONE',now(),now(),%s,%s,%s) ON CONFLICT(request_id) DO UPDATE
          SET summary=excluded.summary,comment=excluded.comment,follow_up=excluded.follow_up,template=COALESCE(excluded.template,dc.counsel_record.template),
          psych_journal=COALESCE(excluded.psych_journal,dc.counsel_record.psych_journal),status_code='DONE',updated_at=now(),version=dc.counsel_record.version+1''',
          (str(uuid4()),request_id,user['intg_uid'],body.summary,body.comment,body.followUp,Jsonb(row['snapshot']),Jsonb(template_storage(body.template,existing_record)) if body.template else None,
           Jsonb(psych_storage(body.psychJournal)) if body.psychJournal else None))
        conn.execute("UPDATE dc.counsel_request SET status_code='DONE',completed_at=now() WHERE id=%s",(request_id,))
        from .care7_cycle import annual_status
        annual_status(conn, row['student_uid'])
        from .counsel_ai import enqueue_refresh
        enqueue_refresh(conn, row, user)
    conn.execute('UPDATE dc.counsel_request SET version=version+1 WHERE id=%s',(request_id,))
    conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',
                 (request_id,user['intg_uid'],action.upper(),Jsonb({'before':dto(row),'action':body.model_dump(mode='json')})))
    return dto(get_request(conn,user,request_id))

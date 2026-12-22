from uuid import uuid4

from datetime import date, time

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal

from . import files
from .auth import principal, require_staff
from .counsel import get_request, visibility
from .db import connection
from .counsel_template import CounselTemplate, validate_template_scope, validate_completed_template, template_storage
from .psych_journal import PsychJournal, psych_storage, validate_completed_psych, validate_psych_scope
from .student_login import ensure_student

router=APIRouter()


def student_template(template):
    """학생에게도 상담일지를 보여 준다(2026-12-22 사용자 확정). AI 상담일지만 학생 비공개로 남긴다."""
    if not template:
        return None
    return {k:v for k,v in template.items() if k not in ('aiJournal','aiJournalRunId')}


def record_dto(row,student=False):
    # 학생 공개는 상담일지 대장(/admin/counsel/journals)의 진로취업 일지만이다. 교수 대면 보고서 본문은 계속 비공개다.
    hidden=student and row['legacy_type']!='진로취업'
    return {'id':row['id'],'requestId':row['request_id'],'studentId':row['student_alias'],
            'studentName':row['snapshot'].get('studentName',row['student_name']),
            'studentMajor':row['snapshot'].get('studentMajor',row['major_label']),
            'type':row['legacy_type'],'method':'비대면' if row['method_code']=='ONLINE' else '대면',
            'topic':row['topic'],'date':row['slot_date'] or row['created_at'].date(),
            'counselorId':row['counselor_alias'],'counselorName':row['counselor_name'],
            'summary':'' if hidden else row['summary'],'comment':row['comment'],
            'template':None if hidden else student_template(row.get('template')) if student else row.get('template'),
            # 학생은 심리 행을 받지 않는다(visibility) — 심리 일지 양식은 계속 교직원 전용이다.
            'psychJournal':None if student else row.get('psych_journal'),
            'followUp':'' if hidden else row['follow_up'],'status':'완료' if row['status_code']=='DONE' else '작성중',
            'createdAt':row['created_at'],'updatedAt':row['updated_at'],'version':row['version'],
            # 교수상담 분류(PROF_COUNSEL_TYPE)는 신청의 topic_code 다. 학생 발의 건은 없을 수 있다.
            'categoryCode':row['topic_code'],'origin':(row['source_payload'] or {}).get('origin','STUDENT'),
            'studentNo':row['student_no'],'studentGrade':row['snapshot'].get('grade',row['grade'])}


SELECT='''SELECT c.*,r.legacy_type,r.method_code,r.topic,r.topic_code,r.slot_date,r.source_payload,p.alias AS student_alias,
 p.name AS student_name,s.major_label,s.student_no,s.grade,a.alias AS counselor_alias,a.name AS counselor_name
 FROM dc.counsel_record c JOIN dc.counsel_request r ON r.id=c.request_id
 JOIN dc.person p ON p.intg_uid=r.student_uid JOIN dc.student s ON s.intg_uid=r.student_uid
 JOIN dc.person a ON a.intg_uid=c.counselor_uid'''


@router.get('/counsel-requests/{request_id}/record-context')
def record_context(request_id:str,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    require_staff(user)
    request=get_request(conn,user,request_id)
    latest=conn.execute('''SELECT student_type FROM dc.student_type_event
      WHERE student_uid=%s AND source<>'counsel' ORDER BY decided_at DESC,id DESC LIMIT 1''',
      (request['student_uid'],)).fetchone()
    record=conn.execute(SELECT+' WHERE c.request_id=%s',(request_id,)).fetchone()
    return {'diagnosisType':latest['student_type'] if latest else None,
            'typeLocked':request['status_code']=='DONE',
            'record':record_dto(record) if record else None}


@router.get('/counsel-records')
def records(page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=100),type:str|None=None,professorId:str|None=None,
            studentId:str|None=None,categoryCode:str|None=None,q:str=Query('',max_length=200),
            user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    condition,values=visibility(user)
    if user['kind']=='STUDENT':
        condition+=" AND c.status_code='DONE'"
    if type: condition+=' AND r.legacy_type=%s'; values.append(type)
    if professorId: condition+=' AND (a.alias=%s OR c.counselor_uid=%s)'; values+=[professorId,professorId]
    if studentId: condition+=' AND (p.alias=%s OR r.student_uid=%s)'; values+=[studentId,studentId]
    if categoryCode: condition+=' AND r.topic_code=%s'; values.append(categoryCode)
    if q.strip():
        condition+=" AND concat_ws(' ',p.name,s.student_no) ILIKE %s"; values.append('%'+q.strip().replace('%','\\%').replace('_','\\_')+'%')
    base=''' FROM dc.counsel_record c JOIN dc.counsel_request r ON r.id=c.request_id
      JOIN dc.person p ON p.intg_uid=r.student_uid JOIN dc.student s ON s.intg_uid=r.student_uid
      JOIN dc.person a ON a.intg_uid=c.counselor_uid WHERE '''+condition
    total=conn.execute('SELECT count(*) AS n'+base,values).fetchone()['n']
    rows=conn.execute(SELECT+' WHERE '+condition+' ORDER BY c.updated_at DESC,c.id LIMIT %s OFFSET %s',values+[pageSize,(page-1)*pageSize]).fetchall()
    return dict(items=[record_dto(r,user['kind']=='STUDENT') for r in rows],totalCount=total,page=page,pageSize=pageSize)


class ProfessorRecord(BaseModel):
    '''교수가 학생 신청 없이 남기는 지도학생 상담기록 — 신청(DONE)+기록을 한 트랜잭션에 만든다(0003 D3).'''
    model_config=ConfigDict(extra='forbid')
    studentId:str
    categoryCode:str
    method:Literal['대면','비대면']
    date:date
    summary:str=Field(min_length=1,max_length=20000)
    title:str=Field(default='상담보고서',min_length=1,max_length=200)
    start:time | None=None
    end:time | None=None
    place:str=Field(default='',max_length=200)
    fileIds:list[str]=Field(default_factory=list,max_length=10)
    publicComment:str=Field(default='',max_length=20000)

    @model_validator(mode='after')
    def valid_times(self):
        if (self.start is None)!=(self.end is None) or (self.start and self.start>=self.end):
            raise ValueError('상담 시작·종료 시각을 올바르게 입력하세요.')
        if not self.summary.strip() or not self.title.strip():
            raise ValueError('제목과 상담내용을 입력하세요.')
        return self


class PsychRecord(BaseModel):
    '''심리상담사가 학생 신청 없이 남기는 심리상담 기록(추가 심리상담신청) — 교수 발의 기록과 같은 방식.'''
    model_config=ConfigDict(extra='forbid')
    studentId:str
    topic:str=Field(min_length=1,max_length=200)
    method:Literal['대면','비대면']
    date:date
    summary:str=Field(min_length=1,max_length=20000)


def direct_record(conn,user,route,idempotency_key,student,*,type_code,legacy_type,topic,topic_code,method,day,summary,origin,
                  title=None,start=None,end=None,place='',file_ids=(),public_comment=''):
    '''상담사 발의 기록 — 신청(DONE)+기록+REQUESTED/COMPLETE 이벤트를 한 트랜잭션에 만든다.'''
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(user['intg_uid']+route+idempotency_key,))
    saved=conn.execute('SELECT response FROM dc.idempotency WHERE actor_uid=%s AND route=%s AND key=%s',(user['intg_uid'],route,idempotency_key)).fetchone()
    if saved: return saved['response']
    snapshot={**student['roster'],**(student['detail'] or {})}
    snapshot={k:snapshot.get(k) for k in ('name','studentNo','major','grade','studentType','enrollmentStatus')}
    snapshot.update(name=student['name'],studentNo=student['student_no'],major=student['major_label'],grade=student['grade'])
    request_id=str(uuid4())
    conn.execute('''INSERT INTO dc.counsel_request(id,student_uid,counselor_uid,type_code,legacy_type,status_code,method_code,topic,topic_code,
      requested_at,slot_date,intake,snapshot,source_payload,completed_at,slot_start,slot_end,place)
      VALUES (%s,%s,%s,%s,%s,'DONE',%s,%s,%s,%s,%s,'[]',%s,%s,%s,%s,%s,%s)''',
      (request_id,student['intg_uid'],user['intg_uid'],type_code,legacy_type,'ONLINE' if method=='비대면' else 'OFFLINE',topic,topic_code,
       day,day,Jsonb(snapshot),Jsonb({'origin':origin,'method':method,'date':day.isoformat(),'reportTitle':title}),day,start,end,place))
    conn.execute('''INSERT INTO dc.counsel_record(id,request_id,counselor_uid,summary,comment,follow_up,status_code,created_at,updated_at,snapshot)
      VALUES (%s,%s,%s,%s,%s,'','DONE',now(),now(),%s)''',(str(uuid4()),request_id,user['intg_uid'],summary.strip(),public_comment.strip(),Jsonb(snapshot)))
    for kind in ('REQUESTED','COMPLETE'):
        conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',
                     (request_id,user['intg_uid'],kind,Jsonb({'origin':origin})))
    if file_ids:
        from . import files
        for file_id in set(file_ids):
            files.claim(conn,user,file_id,'COUNSEL_REQUEST',request_id,'COUNSEL_ATTACHMENT')
    result=record_dto(conn.execute(SELECT+' WHERE c.request_id=%s',(request_id,)).fetchone())
    conn.execute('INSERT INTO dc.idempotency(actor_uid,route,key,request_hash,response) VALUES (%s,%s,%s,%s,%s)',
                 (user['intg_uid'],route,idempotency_key,request_id,Jsonb(jsonable_encoder(result))))
    return result


@router.post('/counsel-records/professor',status_code=201)
def professor_record(body:ProfessorRecord,idempotency_key:str=Header(alias='Idempotency-Key',min_length=1,max_length=200),
                     user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    require_staff(user)
    if user['profile'].get('role')!='professor':
        raise HTTPException(403,'교수만 지도학생 상담기록을 남길 수 있습니다.')
    # 입력 검증을 학생 행 생성보다 먼저(0033).
    category=conn.execute("SELECT code,label FROM dc.code_item WHERE group_code='PROF_COUNSEL_TYPE' AND code=%s AND is_active",(body.categoryCode,)).fetchone()
    if not category:
        raise HTTPException(422,'상담 분류 코드가 올바르지 않습니다.')
    # 0033: 범위 안 학사 재학·휴학생은 첫 로그인 전이어도 서비스 행을 만들어 기록한다.
    student=ensure_student(conn,body.studentId,user['intg_uid'])
    if not student:
        raise HTTPException(404,'지도학생을 찾을 수 없습니다.')
    return direct_record(conn,user,'counsel-records/professor',idempotency_key,student,type_code='PROF',legacy_type='교수',
                         topic=category['label'],topic_code=category['code'],method=body.method,day=body.date,summary=body.summary,origin='PROF_RECORD',
                         title=body.title.strip(),start=body.start,end=body.end,place=body.place.strip(),file_ids=body.fileIds,
                         public_comment=body.summary if body.method=='비대면' else '')


@router.post('/counsel-records/psych',status_code=201)
def psych_record(body:PsychRecord,idempotency_key:str=Header(alias='Idempotency-Key',min_length=1,max_length=200),
                 user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    '''심리상담은 전교 대상이라 담당 학과 범위를 묻지 않는다 — 기록이 생기면 그 학생은 상담사 열람 범위(student_access)에 들어온다.'''
    require_staff(user)
    if user['profile'].get('role')!='psych':
        raise HTTPException(403,'심리상담사만 심리상담 기록을 남길 수 있습니다.')
    student=conn.execute('SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid) WHERE p.alias=%s OR s.intg_uid=%s',
                         (body.studentId,body.studentId)).fetchone()
    if not student:
        raise HTTPException(404,'학생을 찾을 수 없습니다.')
    return direct_record(conn,user,'counsel-records/psych',idempotency_key,student,type_code='PSY',legacy_type='심리',
                         topic=body.topic.strip(),topic_code=None,method=body.method,day=body.date,summary=body.summary,origin='PSY_RECORD')


# ── 지도학생 독려 — 상담기록이 아니라 알림이다(0003 Astra ③). dc.notification 에 쌓고 최근 시각을 읽는다.
class Nudge(BaseModel):
    model_config=ConfigDict(extra='forbid')
    studentId:str


@router.post('/advisor-nudges',status_code=201)
def send_nudge(body:Nudge,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    require_staff(user)
    if user['profile'].get('role') not in ('professor','assistant'):
        raise HTTPException(403,'교수·조교만 독려할 수 있습니다.')
    student=conn.execute('''SELECT p.intg_uid,p.alias FROM dc.person p WHERE (p.alias=%s OR p.intg_uid=%s) AND p.kind='STUDENT'
      AND EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=p.intg_uid)''',(body.studentId,body.studentId,user['intg_uid'])).fetchone()
    if not student:
        raise HTTPException(404,'담당 학생을 찾을 수 없습니다.')
    row=conn.execute('''INSERT INTO dc.notification(recipient_uid,source_kind,source_id,tone,title,body,route)
      VALUES (%s,'ADVISOR_NUDGE',%s,'counsel',%s,%s,'/counsel/professor') RETURNING id,occurred_at''',
      (student['intg_uid'],str(uuid4()),'지도교수 상담을 신청해 주세요',f"{user['name']} 선생님이 상담을 권유했습니다.")).fetchone()
    return {'id':str(row['id']),'studentId':student['alias'],'professorId':user['alias'],'by':user['alias'],'sentAt':row['occurred_at']}


@router.get('/advisor-nudges')
def latest_nudges(user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    '''담당 범위 학생별 최근 독려 시각.'''
    require_staff(user)
    rows=conn.execute('''SELECT DISTINCT ON (n.recipient_uid) p.alias AS student_id,n.occurred_at AS sent_at
      FROM dc.notification n JOIN dc.person p ON p.intg_uid=n.recipient_uid
      WHERE n.source_kind='ADVISOR_NUDGE' AND EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=n.recipient_uid)
      ORDER BY n.recipient_uid,n.occurred_at DESC''',(user['intg_uid'],)).fetchall()
    return {'items':[{'studentId':r['student_id'],'sentAt':r['sent_at']} for r in rows]}


class RecordWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expectedVersion:int=Field(ge=0)
    summary:str=Field(max_length=20000)
    comment:str=Field(max_length=20000)
    followUp:str=Field('',max_length=10000)
    status:Literal['작성중','완료']
    template:CounselTemplate | None=None
    psychJournal:PsychJournal | None=None


@router.put('/counsel-requests/{request_id}/record')
def save_record(request_id:str,body:RecordWrite,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    require_staff(user)
    request=get_request(conn,user,request_id,lock=True)
    existing=conn.execute('SELECT * FROM dc.counsel_record WHERE request_id=%s FOR UPDATE',(request_id,)).fetchone()
    if user['profile'].get('role') not in ('career','psych') and request['counselor_uid']!=user['intg_uid'] and (not existing or existing['counselor_uid']!=user['intg_uid']):
        raise HTTPException(403,'담당자만 상담 기록을 작성할 수 있습니다.')
    if (existing['version'] if existing else 0)!=body.expectedVersion:
        raise HTTPException(409,'다른 사용자가 기록을 변경했습니다. 다시 조회해 주세요.')
    validate_template_scope(request,body.template)
    validate_psych_scope(request,body.psychJournal)
    if existing and existing.get('template') and not body.template:
        raise HTTPException(422,'저장된 상담 템플릿을 함께 제출해 주세요.')
    if existing and existing.get('psych_journal') and not body.psychJournal:
        raise HTTPException(422,'저장된 상담일지 양식을 함께 제출해 주세요.')
    if request['status_code']=='DONE' and body.template:
        fixed_type=(existing.get('template') or {}).get('finalType') if existing else None
        if body.template.finalType != fixed_type:
            raise HTTPException(409,'완료된 상담의 최종 유형은 변경할 수 없습니다. 재진단 후 새 CARE 7+ 상담에서 확정해 주세요.')
    summary=body.template.content() if body.template else body.psychJournal.content.strip() if body.psychJournal else body.summary.strip()
    if body.status=='완료':
        validate_completed_template(request,body.template,comment=body.comment,type_locked=request['status_code']=='DONE')
        validate_completed_psych(request,body.psychJournal)
        from .counsel_template import validate_ai_journal
        validate_ai_journal(conn, request, body.template)
    if request['status_code']=='DONE' and body.status!='완료':
        raise HTTPException(409,'완료된 상담의 기록은 수정 저장으로 저장해 주세요.')
    if body.status=='완료' and not (summary and body.comment.strip()):
        raise HTTPException(422,'상담내용과 공개 코멘트를 입력해 주세요.')
    conn.execute('''INSERT INTO dc.counsel_record(id,request_id,counselor_uid,summary,comment,follow_up,status_code,created_at,updated_at,snapshot,template,psych_journal)
      VALUES (%s,%s,%s,%s,%s,%s,%s,now(),now(),%s,%s,%s) ON CONFLICT(request_id) DO UPDATE SET
      summary=excluded.summary,comment=excluded.comment,follow_up=excluded.follow_up,status_code=excluded.status_code,
      template=COALESCE(excluded.template,dc.counsel_record.template),
      psych_journal=COALESCE(excluded.psych_journal,dc.counsel_record.psych_journal),updated_at=now(),version=dc.counsel_record.version+1''',
      (str(uuid4()),request_id,user['intg_uid'],summary,body.comment.strip(),body.followUp.strip(),
       'DONE' if body.status=='완료' else 'DRAFT',Jsonb(request['snapshot']),Jsonb(template_storage(body.template,existing)) if body.template else None,
       Jsonb(psych_storage(body.psychJournal)) if body.psychJournal else None))
    conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',
                 (request_id,user['intg_uid'],'RECORD_UPDATED',Jsonb({'before':{k:existing[k] for k in ('summary','comment','follow_up','version','template','psych_journal')} if existing else None,
                  'after':body.model_dump()})))
    from .counsel_ai import enqueue_refresh
    if body.status=='완료':
        enqueue_refresh(conn, request, user)
    return record_dto(conn.execute(SELECT+' WHERE c.request_id=%s',(request_id,)).fetchone())


# ── 상담일지 첨부파일 ──────────────────────────────────────────────────────────
# 교수 상담보고서와 같은 보관소(dc.file_object, owner_kind=COUNSEL_REQUEST, slot=COUNSEL_ATTACHMENT)를 쓴다.
# 올리는 즉시 상담 신청에 붙이고 지우면 논리삭제한다 — 일지 저장·완료 요청과 따로 움직여 버전 충돌을 만들지 않는다.
# 학생은 첨부를 보지 않는다(2026-12-22 사용자 확정) — 네 경로 모두 교직원 전용이다.
ATTACHMENT_LIMIT=10
FILE_PREFIX='/api/v1/counsel-files/'


def journal_request(conn,user,request_id,lock=False,write=False):
    require_staff(user)
    request=get_request(conn,user,request_id,lock=lock)
    # 교수 상담은 교수 상담보고서 경로(/professor-counsel-files)가 첨부를 소유한다.
    if request['legacy_type'] not in ('진로취업','심리'):
        raise HTTPException(404,'상담 신청을 찾을 수 없습니다.')
    if write and user['profile'].get('role') not in ('career','psych') and request['counselor_uid']!=user['intg_uid']:
        raise HTTPException(403,'담당자만 첨부파일을 관리할 수 있습니다.')
    return request


def attachment_rows(conn,request_id):
    return conn.execute("""SELECT * FROM dc.file_object WHERE owner_kind='COUNSEL_REQUEST' AND slot='COUNSEL_ATTACHMENT'
      AND owner_id=%s AND state='READY' ORDER BY uploaded_at,id""",(request_id,)).fetchall()


@router.get('/counsel-requests/{request_id}/attachments')
def attachments(request_id:str,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    journal_request(conn,user,request_id)
    return {'items':[files.file_dto(row,FILE_PREFIX) for row in attachment_rows(conn,request_id)]}


# POST /counsel-requests/{id}/{action} 이 먼저 등록돼 있어 같은 모양의 경로를 못 쓴다 — 업로드만 /counsel-files 로 받는다.
@router.post('/counsel-files',status_code=201)
async def upload_attachment(request:Request,requestId:str=Query(min_length=1,max_length=100),name:str=Query(min_length=1,max_length=300),
                            user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    request_id=requestId
    # 본문만 비동기로 받고 DB·파일 쓰기는 스레드에서 한다 — 이벤트 루프를 막지 않는다.
    return await run_in_threadpool(store_attachment,conn,user,request_id,name,await files.read_body(request))


def store_attachment(conn,user,request_id,name,data):
    # 신청 행을 잠가 동시 업로드가 개수 한도를 함께 넘지 못하게 한다.
    journal_request(conn,user,request_id,lock=True,write=True)
    if len(attachment_rows(conn,request_id))>=ATTACHMENT_LIMIT:
        raise HTTPException(422,f'첨부파일은 최대 {ATTACHMENT_LIMIT}개입니다.')
    row=files.store(conn,user,'COUNSEL_ATTACHMENT',name,data)
    files.claim(conn,user,row['id'],'COUNSEL_REQUEST',request_id,'COUNSEL_ATTACHMENT')
    conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',
                 (request_id,user['intg_uid'],'ATTACHMENT_ADDED',Jsonb({'fileId':row['id'],'name':row['original_name']})))
    return files.file_dto(row,FILE_PREFIX)


@router.delete('/counsel-requests/{request_id}/attachments/{file_id}',status_code=204)
def remove_attachment(request_id:str,file_id:str,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    journal_request(conn,user,request_id,lock=True,write=True)
    row=files.get_file(conn,file_id,lock=True)
    if row['owner_kind']!='COUNSEL_REQUEST' or row['slot']!='COUNSEL_ATTACHMENT' or row['owner_id']!=request_id:
        raise HTTPException(404,'파일을 찾을 수 없습니다.')
    files.discard(conn,user,file_id)
    conn.execute('INSERT INTO dc.counsel_event(request_id,actor_uid,kind,payload) VALUES (%s,%s,%s,%s)',
                 (request_id,user['intg_uid'],'ATTACHMENT_REMOVED',Jsonb({'fileId':file_id,'name':row['original_name']})))
    return Response(status_code=204)


@router.get('/counsel-files/{file_id}')
def download_attachment(file_id:str,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    require_staff(user)
    row=files.get_file(conn,file_id)
    if row['owner_kind']!='COUNSEL_REQUEST' or row['slot']!='COUNSEL_ATTACHMENT' or not row['owner_id']:
        raise HTTPException(404,'파일을 찾을 수 없습니다.')
    journal_request(conn,user,row['owner_id'])
    return files.stream(row)

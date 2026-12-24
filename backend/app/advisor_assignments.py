from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from . import staff_identity
from .auth import principal, require_staff
from .db import connection
from .student_contact import ACADEMIC_GRADE, ACADEMIC_STATUS, STUDENT_ENROLLED
from .student_login import ensure_student
from .students import roster, scope

router=APIRouter(prefix='/advisor-assignments')


def fail(status,code,message):
    raise HTTPException(status,detail={'code':code,'message':message})


def staff_role(conn,user):
    require_staff(user)
    row=conn.execute('SELECT role_code FROM dc.staff WHERE intg_uid=%s',(user['intg_uid'],)).fetchone()
    return row['role_code'] if row else None


def dto(row):
    snap=row['snapshot'] or {}
    return {'id':str(row['id']),'studentId':row['student_alias'],'professorId':row['professor_alias'],
            'professorName':snap.get('professorName',row['professor_name']),
            'assignedAt':row['assigned_on'].isoformat(),'status':'active' if row['released_at'] is None else 'released',
            'by':row['by_alias'],'snapshot':{k:snap.get(k) for k in ('studentNo','name','major','grade','status')},
            'releasedAt':row['released_at'].isoformat() if row['released_at'] else None}


SELECT='''SELECT a.*,sp.alias student_alias,pp.alias professor_alias,pp.name professor_name,bp.alias by_alias
FROM dc.advisor_assignment a JOIN dc.person sp ON sp.intg_uid=a.student_uid
JOIN dc.person pp ON pp.intg_uid=a.professor_uid JOIN dc.person bp ON bp.intg_uid=a.assigned_by_uid'''


@router.get('')
def assignments(professorId:str|None=None,studentId:str|None=None,active:bool=True,
                page:int=Query(1,ge=1),pageSize:int=Query(50,ge=1,le=100),
                user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    role=staff_role(conn,user); where=[]; values=[]
    if role=='professor': professorId=user['intg_uid']
    if professorId:
        where.append('(pp.alias=%s OR a.professor_uid=%s)'); values += [professorId,professorId]
    if studentId:
        where.append('(sp.alias=%s OR a.student_uid=%s)'); values += [studentId,studentId]
    if active: where.append('a.released_at IS NULL')
    where.append('EXISTS(SELECT 1 FROM dc.staff_student_scope x WHERE x.staff_uid=%s AND x.student_uid=a.student_uid)')
    values.append(user['intg_uid']); condition=' AND '.join(where)
    count=conn.execute(f'SELECT count(*) n FROM ({SELECT}) q WHERE {condition.replace("a.","q.").replace("pp.alias","q.professor_alias").replace("sp.alias","q.student_alias")}',values).fetchone()['n']
    rows=conn.execute(SELECT+f' WHERE {condition} ORDER BY a.assigned_on DESC,a.id LIMIT %s OFFSET %s',values+[pageSize,(page-1)*pageSize]).fetchall()
    return {'items':[dto(x) for x in rows],'totalCount':count,'page':page,'pageSize':pageSize}


# 0033: 목록·집계 모집단 = 범위 안 학사 학생 중 재학·휴학(규칙 8) 또는 활성 배정이 있는 학생.
# 배정 뒤 졸업·제적한 학생도 해제할 수 있도록 활성 배정은 학적과 무관하게 남긴다.
# 자리표시자 = 교직원 uid, 학적 집합(STUDENT_ENROLLED).
ROSTER_CTE=f'''WITH roster AS MATERIALIZED (
  SELECT a.intg_uid, COALESCE(p.alias, a.intg_uid) AS id, a.student_no, a.name,
    COALESCE(NULLIF(a.dept_name,''),'소속 미등록') AS major_label, a.college_name,
    {ACADEMIC_GRADE} AS grade, {ACADEMIC_STATUS} AS status,
    aa.id AS assignment_id, aa.assigned_on, aa.professor_uid
  FROM dc.student_login_source a
  LEFT JOIN dc.person p ON p.intg_uid=a.intg_uid AND p.kind='STUDENT'
  LEFT JOIN dc.advisor_assignment aa ON aa.student_uid=a.intg_uid AND aa.released_at IS NULL
  WHERE EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=a.intg_uid)
    AND (a.hofc_sta_cd = ANY(%s) OR aa.id IS NOT NULL)
)'''
# 서비스 행이 없는 학사 학생의 서비스 지표 기본값 — 키 집합은 students.roster() 그대로.
SERVICE_DEFAULTS={'detail':None,'star':False,'student_type':None,'tier':None,'gpa':None,'progress':0,
                  'program_count':0,'counsel_count':0,'has_roadmap':False}


def roster_filter(request,user,conn,professorId,tab='all',year=None,q=''):
    role=staff_role(conn,user)
    # 학사 원천에서 상담사의 전체 범위는 재학·휴학 전원이 된다 — 화면 진입점(조교·교수)만 연다.
    if role not in ('assistant','professor'):
        fail(403,'OUT_OF_SCOPE','교수·조교만 전담교수 배정 현황을 조회할 수 있습니다.')
    if role=='professor': professorId=user['intg_uid']
    where=['true']; values=[user['intg_uid'],list(STUDENT_ENROLLED)]
    if professorId:
        where.append('(professor_uid=%s OR professor_uid IN (SELECT intg_uid FROM dc.person WHERE alias=%s))')
        values += [professorId,professorId]
    if tab=='assigned': where.append('assignment_id IS NOT NULL')
    elif tab=='unassigned': where.append('assignment_id IS NULL')
    elif tab!='all': fail(400,'INVALID_TAB','지원하지 않는 탭입니다.')
    year_filter=request.query_params.get('filters.year') or year
    if year_filter: where.append('extract(year from assigned_on)::text=%s'); values.append(str(year_filter))
    for field,column in {'major':'major_label','grade':'grade::text','status':'status'}.items():
        value=request.query_params.get(f'filters.{field}')
        if value: where.append(f'{column}=%s'); values.append(value)
    # 학과명 비교는 기존 부채(규칙 7) 그대로 — dc.student.major_label 도 같은 학사 dept_name 출신이다.
    departments=request.query_params.getlist('departments')
    if departments: where.append('major_label=ANY(%s)'); values.append(departments)
    if q.strip():
        where.append("concat_ws(' ',name,student_no) ILIKE %s")
        values.append('%'+q.strip().replace('%','\\%').replace('_','\\_')+'%')
    return ' AND '.join(f'({x})' for x in where),values


@router.get('/roster')
def advisor_roster(request:Request,tab:str='all',professorId:str|None=None,year:int|None=None,
                   q:str=Query('',max_length=200),
                   page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=100),
                   user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    condition,values=roster_filter(request,user,conn,professorId,tab,year,q)
    order='(r.assignment_id IS NOT NULL),r.assigned_on DESC NULLS LAST,r.student_no,r.intg_uid'
    # count 와 페이지는 한 문장(같은 스냅샷). 서비스 지표·교수 이름은 페이지 행에만 붙인다.
    result=conn.execute(ROSTER_CTE+f''', filtered AS MATERIALIZED (SELECT * FROM roster WHERE {condition}
    ), paged AS MATERIALIZED (SELECT * FROM filtered r ORDER BY {order} LIMIT %s OFFSET %s)
    SELECT (SELECT count(*) FROM filtered) AS total,
      COALESCE((SELECT jsonb_agg(jsonb_build_object('a',to_jsonb(r),'v',to_jsonb(v),
        'professor_alias',pp.alias,'professor_name',pp.name) ORDER BY {order})
        FROM paged r LEFT JOIN dc.student_list v ON v.intg_uid=r.intg_uid
        LEFT JOIN dc.person pp ON pp.intg_uid=r.professor_uid),'[]'::jsonb) AS items''',
      values+[pageSize,(page-1)*pageSize]).fetchone()
    items=[]
    for entry in result['items']:
        a=entry['a']
        item=roster({**SERVICE_DEFAULTS,**(entry['v'] or {}),'alias':a['id'],'student_no':a['student_no'],'name':a['name'],
                     'major_label':a['major_label'],'grade':a['grade'],'status':a['status'],'college_name':a['college_name']})
        item['advisor']=({'professorId':entry['professor_alias'],'professorName':entry['professor_name'],
          'assignedAt':a['assigned_on']} if a['assigned_on'] else None)
        items.append(item)
    return {'items':items,'totalCount':result['total'],'page':page,'pageSize':pageSize}


@router.get('/summary')
def advisor_summary(request:Request,professorId:str|None=None,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    condition,values=roster_filter(request,user,conn,professorId)
    row=conn.execute(ROSTER_CTE+f''', filtered AS MATERIALIZED (SELECT * FROM roster WHERE {condition})
    SELECT count(*) "all",count(assignment_id) assigned,count(*)-count(assignment_id) unassigned,
      array_agg(DISTINCT extract(year from assigned_on)::text) FILTER(WHERE assignment_id IS NOT NULL) years,
      array_agg(DISTINCT major_label) FILTER(WHERE major_label IS NOT NULL) majors,
      array_agg(DISTINCT grade) FILTER(WHERE grade IS NOT NULL) grades,
      array_agg(DISTINCT status) FILTER(WHERE status IS NOT NULL) statuses,
      (SELECT COALESCE(jsonb_agg(jsonb_build_object('id',pp.alias,'name',pp.name,'count',c.n) ORDER BY pp.name,pp.alias),'[]'::jsonb)
        FROM (SELECT professor_uid,count(*) n FROM filtered WHERE assignment_id IS NOT NULL GROUP BY professor_uid) c
        JOIN dc.person pp ON pp.intg_uid=c.professor_uid) professors
    FROM filtered''',values).fetchone()
    # options(0033) — 학과·학년·학적 선택지를 같은 모집단에서. 나머지 키는 그대로.
    return {'all':row['all'],'assigned':row['assigned'],'unassigned':row['unassigned'],
            'years':sorted(row['years'] or [],reverse=True),'professors':row['professors'],
            'options':{'majors':row['majors'] or [],'grades':row['grades'] or [],'statuses':row['statuses'] or []}}


def counsel_base(request,user,conn):
    role=staff_role(conn,user)
    if role not in ('assistant','professor'):
        fail(403,'OUT_OF_SCOPE','교수·조교만 지도학생 상담 현황을 조회할 수 있습니다.')
    where,values=scope(request,user)
    if role=='professor':
        where.append('a.professor_uid=%s'); values.append(user['intg_uid'])
    condition=' AND '.join(f'({part})' for part in where)
    # 0033: 학년·학적·학과·단대 표시와 필터는 학사 값 — dc.student 는 첫 행 생성 값에서 멈추고 학적이 늘 「재학」이다.
    return f'''WITH assigned AS (
      SELECT v.intg_uid,v.alias,v.student_no,v.name,COALESCE(ac.academic_major,v.major_label) major_label,
        COALESCE(ac.academic_grade,v.grade) grade,COALESCE(ac.academic_status,v.status) status,
        COALESCE(ac.academic_college,v.college_name) college_name,
        a.professor_uid,pp.alias professor_id,pp.name professor_name
      FROM dc.student_list v JOIN dc.advisor_assignment a ON a.student_uid=v.intg_uid AND a.released_at IS NULL
      JOIN dc.person pp ON pp.intg_uid=a.professor_uid
      LEFT JOIN LATERAL (SELECT NULLIF(a.dept_name,'') academic_major,{ACADEMIC_GRADE} academic_grade,
        {ACADEMIC_STATUS} academic_status,a.college_name academic_college
        FROM dc.student_login_source a WHERE a.intg_uid=v.intg_uid LIMIT 1) ac ON true
      WHERE {condition}
    ), records AS (
      SELECT r.student_uid,c.counselor_uid,count(*) record_count,
        count(*) FILTER(WHERE r.method_code='ONLINE') online_count,
        max(COALESCE(r.slot_date,c.created_at::date)) last_date,
        (array_agg(r.topic_code ORDER BY COALESCE(r.slot_date,c.created_at::date) DESC,c.created_at DESC,c.id DESC))[1] category
      FROM dc.counsel_record c JOIN dc.counsel_request r ON r.id=c.request_id
      JOIN assigned a ON a.intg_uid=r.student_uid AND a.professor_uid=c.counselor_uid
      WHERE r.legacy_type='교수' GROUP BY r.student_uid,c.counselor_uid
    ), status AS (
      SELECT a.*,COALESCE(r.record_count,0) record_count,COALESCE(r.online_count,0) online_count,r.last_date,r.category
      FROM assigned a LEFT JOIN records r ON r.student_uid=a.intg_uid AND r.counselor_uid=a.professor_uid
    ) ''',values


@router.get('/counsel-summary')
def counsel_summary(request:Request,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    base,values=counsel_base(request,user,conn)
    rows=conn.execute(base+'''SELECT professor_id AS "professorId",professor_name AS "professorName",
      string_agg(DISTINCT major_label,' · ' ORDER BY major_label) AS "professorMajor",
      string_agg(DISTINCT major_label,' · ' ORDER BY major_label) AS dept,
      COALESCE(string_agg(DISTINCT college_name,' · ' ORDER BY college_name),'—') AS college,
      count(*) AS "adviseeCount",sum(online_count)::int AS "onlineCount",
      sum(record_count-online_count)::int AS "offlineCount",sum(record_count)::int AS "recordCount",
      count(*) FILTER(WHERE record_count=0) AS "noneCount",max(last_date) AS "lastDate"
      FROM status GROUP BY professor_id,professor_name ORDER BY professor_name,professor_id''',values).fetchall()
    return {'professors':[dict(row) for row in rows]}


@router.get('/counsel-status')
def counsel_status(request:Request,tab:str='all',q:str=Query('',max_length=200),
                   page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=100),
                   user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    base,values=counsel_base(request,user,conn)
    where=['true']
    if tab=='none': where.append('record_count=0')
    elif tab!='all': fail(400,'INVALID_TAB','지원하지 않는 탭입니다.')
    for field,column in {'professorId':'professor_id','status':'status'}.items():
        value=request.query_params.get(f'filters.{field}')
        if value: where.append(f'{column}=%s'); values.append(value)
    if q.strip():
        where.append("concat_ws(' ',name,student_no) ILIKE %s")
        values.append('%'+q.strip().replace('%','\\%').replace('_','\\_')+'%')
    condition=' AND '.join(where)
    total=conn.execute(base+f'SELECT count(*) n FROM status WHERE {condition}',values).fetchone()['n']
    rows=conn.execute(base+f'''SELECT alias AS "studentId",student_no AS "studentNo",name,major_label AS major,
      grade,status,professor_id AS "professorId",professor_name AS "professorName",
      record_count AS "recordCount",last_date AS "lastDate",category AS "lastCategoryCode",
      (SELECT max(occurred_at) FROM dc.notification n WHERE n.recipient_uid=s.intg_uid AND n.source_kind='ADVISOR_NUDGE') AS "nudgedAt"
      FROM status s WHERE {condition} ORDER BY (record_count>0),last_date NULLS FIRST,student_no
      LIMIT %s OFFSET %s''',values+[pageSize,(page-1)*pageSize]).fetchall()
    return {'items':[dict(row) for row in rows],'totalCount':total,'page':page,'pageSize':pageSize}


@router.get('/professor-stats')
def professor_stats(deptCode:str|None=Query(None,max_length=20),professorId:str|None=Query(None,max_length=100),
                    dateFrom:date|None=None,dateTo:date|None=None,
                    page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=2000),
                    user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    """조교 「전담교수 상담실적」(현행 CoAs020L) — 담당 학과 교수 전원의 교수상담 실적.
    현행처럼 지도학생 여부와 무관하게 그 교수의 교수상담 전체를 센다. 온라인·오프라인 = 완료(DONE),
    미참여 = 신청 상태로 남은 건(현행 STATUS='0001' → REQ·CONFIRMED). 기간은 상담일(없으면 신청일).
    학과 범위는 세션의 담당 학과(코드)만 — 현행의 HAKBU_CD 파라미터 신뢰(S8)를 되풀이하지 않는다."""
    departments,codes=assistant_departments(conn,user,deptCode)
    values={'codes':codes,'from':dateFrom,'to':dateTo,'prof':professorId,'limit':pageSize,'offset':(page-1)*pageSize}
    rows=conn.execute(f'''WITH {PROFESSORS}, counts AS (
      SELECT r.counselor_uid,
        count(*) FILTER(WHERE r.status_code='DONE' AND r.method_code='ONLINE') AS online,
        count(*) FILTER(WHERE r.status_code='DONE' AND r.method_code='OFFLINE') AS offline,
        count(*) FILTER(WHERE r.status_code IN ('REQ','CONFIRMED')) AS absent
      FROM dc.counsel_request r
      WHERE r.legacy_type='교수' AND r.counselor_uid IN (SELECT intg_uid FROM prof)
        AND (%(from)s::date IS NULL OR COALESCE(r.slot_date,r.requested_at::date)>=%(from)s::date)
        AND (%(to)s::date IS NULL OR COALESCE(r.slot_date,r.requested_at::date)<=%(to)s::date)
      GROUP BY r.counselor_uid)
      SELECT count(*) OVER() AS total,p.alias,p.name,p.college_name,p.dept_name,
        COALESCE(c.online,0)::int AS online,COALESCE(c.offline,0)::int AS offline,COALESCE(c.absent,0)::int AS absent
      FROM prof p LEFT JOIN counts c ON c.counselor_uid=p.intg_uid
      WHERE %(prof)s::text IS NULL OR p.alias=%(prof)s::text
      ORDER BY p.college_name,p.dept_name,p.name,p.alias LIMIT %(limit)s OFFSET %(offset)s''',values).fetchall()
    options=conn.execute(f'WITH {PROFESSORS} SELECT alias AS id,name FROM prof ORDER BY name,alias',values).fetchall()
    return {'departments':[dict(d) for d in departments],'professors':[dict(o) for o in options],
            'items':[{'professorId':r['alias'],'professorName':r['name'],'college':r['college_name'] or '',
                      'dept':r['dept_name'] or '','online':r['online'],'offline':r['offline'],
                      'total':r['online']+r['offline'],'absent':r['absent']} for r in rows],
            'totalCount':rows[0]['total'] if rows else 0,'page':page,'pageSize':pageSize}


@router.get('/professor-stats/details')
def professor_stat_details(deptCode:str|None=Query(None,max_length=20),professorId:str|None=Query(None,max_length=100),
                           dateFrom:date|None=None,dateTo:date|None=None,q:str=Query('',max_length=100),
                           page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=5000),
                           user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    """조교 「전담교수 상담실적 — 학생 참여자 리스트」(현행 상세내역). 완료(DONE)된 교수상담 한 건이 한 행.
    학생 표시는 신청 시점 스냅샷(이름·학번·학년·학과), 단과대학은 학사 사본. 전담여부 = 상담일에 그 교수에게 배정돼 있었나."""
    departments,codes=assistant_departments(conn,user,deptCode)
    term=q.strip().replace('%','\\%').replace('_','\\_')
    values={'codes':codes,'from':dateFrom,'to':dateTo,'prof':professorId,'q':f'%{term}%' if term else None,
            'limit':pageSize,'offset':(page-1)*pageSize}
    rows=conn.execute(f'''WITH {PROFESSORS}, items AS (
      SELECT p.alias,p.name AS professor_name,COALESCE(r.slot_date,r.requested_at::date) AS counsel_date,
        r.id,r.method_code,r.topic_code,
        COALESCE(r.snapshot->>'name',st.name) AS student_name,COALESCE(r.snapshot->>'studentNo',st.student_no) AS student_no,
        r.snapshot->>'grade' AS grade,COALESCE(NULLIF(r.snapshot->>'major',''),src.dept_name) AS dept,src.college_name,
        EXISTS(SELECT 1 FROM dc.advisor_assignment a WHERE a.student_uid=r.student_uid AND a.professor_uid=r.counselor_uid
          AND a.assigned_on<=COALESCE(r.slot_date,r.requested_at::date)
          AND (a.released_at IS NULL OR a.released_at::date>COALESCE(r.slot_date,r.requested_at::date))) AS advisee
      FROM dc.counsel_request r JOIN prof p ON p.intg_uid=r.counselor_uid
      LEFT JOIN dc.student_list st ON st.intg_uid=r.student_uid
      LEFT JOIN LATERAL (SELECT s.college_name,NULLIF(s.dept_name,'') dept_name FROM dc.student_login_source s
        WHERE s.intg_uid=r.student_uid LIMIT 1) src ON true
      WHERE r.legacy_type='교수' AND r.status_code='DONE'
        AND (%(prof)s::text IS NULL OR p.alias=%(prof)s::text)
        AND (%(from)s::date IS NULL OR COALESCE(r.slot_date,r.requested_at::date)>=%(from)s::date)
        AND (%(to)s::date IS NULL OR COALESCE(r.slot_date,r.requested_at::date)<=%(to)s::date))
      SELECT count(*) OVER() AS total,* FROM items
      WHERE %(q)s::text IS NULL OR concat_ws(' ',student_name,student_no) ILIKE %(q)s::text
      ORDER BY professor_name,alias,student_name,counsel_date,id LIMIT %(limit)s OFFSET %(offset)s''',values).fetchall()
    options=conn.execute(f'WITH {PROFESSORS} SELECT alias AS id,name FROM prof ORDER BY name,alias',values).fetchall()
    return {'departments':[dict(d) for d in departments],'professors':[dict(o) for o in options],
            'items':[{'id':str(r['id']),'professorId':r['alias'],'professorName':r['professor_name'],
                      'college':r['college_name'] or '','dept':r['dept'] or '','grade':r['grade'] or '',
                      'studentName':r['student_name'] or '','studentNo':r['student_no'] or '',
                      'categoryCode':r['topic_code'],'method':r['method_code'],'advisee':r['advisee'],
                      'date':r['counsel_date'].isoformat() if r['counsel_date'] else None} for r in rows],
            'totalCount':rows[0]['total'] if rows else 0,'page':page,'pageSize':pageSize}


def assistant_departments(conn,user,deptCode):
    """조교 세션의 담당 학과(코드)와 조회 범위 — 학과 파라미터는 담당 학과 안에서만 받는다(현행 S8 반복 금지)."""
    if staff_role(conn,user)!='assistant':
        fail(403,'OUT_OF_SCOPE','조교만 전담교수 상담실적을 조회할 수 있습니다.')
    departments=conn.execute('''SELECT DISTINCT d.dept_code AS code,d.dept_name AS name,d.college_name AS college
      FROM dc.department_academic_grant g JOIN dc.department d ON d.dept_code=g.dept_code
      WHERE g.staff_uid=%s ORDER BY d.dept_name,d.dept_code''',(user['intg_uid'],)).fetchall()
    codes=[d['code'] for d in departments]
    if deptCode:
        if deptCode not in codes: fail(403,'OUT_OF_SCOPE','담당 학과만 조회할 수 있습니다.')
        codes=[deptCode]
    return departments,codes


# 교수 = ① 학사 재직 전임 교원(현행과 같은 직급 1001·1002·1003 — 강사·명예교수 등 제외, 학사 소속 학과)
#      + ② 관리자가 「교수학과배정」에서 그 학과에 등록한 재직 교원(직급 무관) + ③ 학사 밖 데모·고정 계정(학과 배정).
# 상담사 권한을 받은 교원은 뺀다. 여러 경로로 잡혀도 한 사람은 한 행(소속 학과 우선)이다.
# 배정의 staff_uid 는 등록 후보에 따라 사번(department_staff_candidates) 또는 intg_uid(dc.staff)다.
# 학사에 intg_uid 가 빈 재직 교원(주로 강사)이 있어 사람 구분은 COALESCE(intg_uid,사번)으로 한다.
PROFESSORS='''prof AS MATERIALIZED (
      SELECT DISTINCT ON (COALESCE(intg_uid,alias)) intg_uid,alias,name,college_name,dept_name FROM (
        SELECT 1 AS priority,a.intg_uid,a.emp_no AS alias,a.name,a.college_name,a.dept_name
        FROM dc.academic_staff a LEFT JOIN dc.staff s ON s.intg_uid=a.intg_uid
        WHERE a.user_ty_cd='0002' AND a.rank_code IN ('1001','1002','1003') AND a.dept_code=ANY(%(codes)s)
          AND COALESCE(s.role_code,'professor')='professor'
        UNION ALL
        SELECT 2,a.intg_uid,a.emp_no,a.name,d.college_name,d.dept_name
        FROM dc.department_staff_assignment m JOIN dc.academic_staff a ON m.staff_uid IN (a.emp_no,a.intg_uid)
        JOIN dc.department d ON d.college_code=m.college_code AND d.dept_code=m.dept_code
        LEFT JOIN dc.staff s ON s.intg_uid=a.intg_uid
        WHERE m.role_code='professor' AND m.is_active AND m.dept_code=ANY(%(codes)s)
          AND a.user_ty_cd='0002' AND COALESCE(s.role_code,'professor')='professor'
        UNION ALL
        SELECT 3,g.staff_uid,p.alias,p.name,d.college_name,d.dept_name
        FROM dc.department_academic_grant g JOIN dc.staff s ON s.intg_uid=g.staff_uid AND s.role_code='professor'
        JOIN dc.person p ON p.intg_uid=g.staff_uid AND p.source IS DISTINCT FROM 'academic'
        JOIN dc.department d ON d.dept_code=g.dept_code WHERE g.dept_code=ANY(%(codes)s)) found
      ORDER BY COALESCE(intg_uid,alias),priority,dept_name,alias)'''


class AssignBody(BaseModel):
    studentId:str
    professorId:str
    assignedAt:date


@router.post('',status_code=201)
def assign(body:AssignBody,idempotency_key:str=Header(alias='Idempotency-Key',min_length=1,max_length=200),
           user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    if staff_role(conn,user)!='assistant': fail(403,'OUT_OF_SCOPE','조교만 배정할 수 있습니다.')
    # 입력 검증을 학생 행 생성보다 먼저 — 실패해도 같은 트랜잭션이라 만든 행은 롤백되지만 의도를 드러낸다.
    # 학사 재직 교원은 첫 로그인 전이어도 배정할 수 있다 — 교직원 행을 여기서 만든다(staff_identity.ensure).
    professor=staff_identity.ensure(conn,body.professorId)
    if not professor or professor['role_code']!='professor':
        fail(422,'INVALID_PROFESSOR','등록된 교수만 배정할 수 있습니다.')
    # 0033: 범위 안 학사 재학·휴학생은 첫 로그인 전이어도 서비스 행을 만들어 배정한다.
    student=ensure_student(conn,body.studentId,user['intg_uid'])
    if not student:
        fail(403,'OUT_OF_SCOPE','담당 학과 학생만 배정할 수 있습니다.')
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('advisor:'||%s,0))",(student['intg_uid'],))
    existing=conn.execute("SELECT a.*,sp.alias student_alias,pp.alias professor_alias,pp.name professor_name,bp.alias by_alias FROM dc.advisor_assignment a JOIN dc.person sp ON sp.intg_uid=a.student_uid JOIN dc.person pp ON pp.intg_uid=a.professor_uid JOIN dc.person bp ON bp.intg_uid=a.assigned_by_uid WHERE a.id=md5('advisor-request:'||%s)::uuid",(idempotency_key,)).fetchone()
    if existing: return dto(existing)
    # 학적은 학사 값 — 휴학생이 「재학」으로 박제되지 않게. 학사 행이 없을 때만 서비스 값.
    academic=conn.execute(f'SELECT {ACADEMIC_STATUS} AS status FROM dc.student_login_source a WHERE a.intg_uid=%s LIMIT 1',
                          (student['intg_uid'],)).fetchone()
    snapshot={'studentNo':student['student_no'],'name':student['name'],'major':student['major_label'],
              'grade':student['grade'],'status':academic['status'] if academic else (student['detail'] or {}).get('enrollmentStatus','재학'),
              'professorName':professor['name']}
    try:
        row=conn.execute('''INSERT INTO dc.advisor_assignment(id,student_uid,professor_uid,assigned_by_uid,assigned_on,snapshot)
          VALUES(md5('advisor-request:'||%s)::uuid,%s,%s,%s,%s,%s) RETURNING *''',
          (idempotency_key,student['intg_uid'],professor['intg_uid'],user['intg_uid'],body.assignedAt,Jsonb(snapshot))).fetchone()
    except UniqueViolation: fail(409,'ALREADY_ASSIGNED','이미 전담교수가 배정된 학생입니다.')
    return dto({**row,'student_alias':student['alias'],'professor_alias':professor['alias'],'professor_name':professor['name'],'by_alias':user['alias']})


class ReleaseBody(BaseModel):
    reason:str|None=Field(default=None,max_length=500)


@router.post('/{assignment_id}/release')
def release(assignment_id:UUID,body:ReleaseBody,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    if staff_role(conn,user)!='assistant': fail(403,'OUT_OF_SCOPE','조교만 해제할 수 있습니다.')
    current=conn.execute('SELECT * FROM dc.advisor_assignment WHERE id=%s',(assignment_id,)).fetchone()
    if not current: fail(404,'NOT_FOUND','배정을 찾을 수 없습니다.')
    if not conn.execute('SELECT 1 FROM dc.staff_student_scope WHERE staff_uid=%s AND student_uid=%s',(user['intg_uid'],current['student_uid'])).fetchone():
        fail(403,'OUT_OF_SCOPE','담당 학과 학생만 해제할 수 있습니다.')
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('advisor:'||%s,0))",(current['student_uid'],))
    row=conn.execute('''UPDATE dc.advisor_assignment SET released_at=now(),released_by_uid=%s,release_reason=%s
      WHERE id=%s AND released_at IS NULL RETURNING *''',(user['intg_uid'],body.reason,assignment_id)).fetchone()
    if not row: fail(409,'ALREADY_RELEASED','이미 해제된 배정입니다.')
    return {'id':str(row['id']),'releasedAt':row['released_at'].isoformat()}

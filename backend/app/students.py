from .care7_participation import PARTICIPANT
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from .auth import principal, require_staff, student_access, is_counselor
from .db import connection
from .settings import settings
from .jobs import can_manage
from .administration import is_administrator

router=APIRouter()
# Retired classifications. Preserve response keys for older clients without
# continuing to classify students under the superseded GPA/activity rules.
HIGH = 'false'
CORE = 'false'


def profile(conn,row):
    # First academic login has no diagnosis, plan or activity history. Supply empty
    # collections required by the portal, never another student's fixture results.
    initial = dict(phone='', language='', enrollmentStatus='', phases=[], strengthWeakness=[],
                   typeScores={}, targetCompany={}, gapItems=[],
                   recommendations=dict(programs=[],activities=[],certs=[]), insight='',
                   priority=dict(high=0,medium=0,low=0), jobField='', jobSkills=[], jobs=[],
                   finalRoadmap=None, scoreInputs={})
    data={**initial,**(row['detail'] or {}),'id':row['alias'],'studentNo':row['student_no'],'name':row['name'],
          'major':row['major_label'],'grade':row['grade']}
    data.pop('counselRequests',None)
    current=conn.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s ORDER BY decided_at DESC,id DESC LIMIT 1',(row['intg_uid'],)).fetchone()
    data['studentType']=current['student_type'] if current else None
    gpa=conn.execute('SELECT * FROM dc.student_gpa(%s)',(row['intg_uid'],)).fetchone()
    data['gpa']=gpa['gpa']
    data['gpaSource']=gpa['source']
    # 0023 rev3 — 정책 미설정(legacy_detail)인데 detail 평점이 없으면 학사 평점으로 채운다.
    # 마이페이지·포트폴리오 문서(growth.profile_dto·apply_academic)와 같은 값이 된다. 정책 활성 결과는 건드리지 않는다.
    if gpa['source']=='legacy_detail' and gpa['gpa'] is None:
        academic_gpa=conn.execute('SELECT academic_gpa FROM dc.academic_student_details WHERE intg_uid=%s',(row['intg_uid'],)).fetchone()
        if academic_gpa and academic_gpa['academic_gpa'] is not None:
            data['gpa']=str(academic_gpa['academic_gpa'])
            data['gpaSource']='academic'
    # 계획의 축·칸은 전용 API(/students/{id}/roadmap)만 내려준다. 여기서 함께 실으면
    # 초안·검토중 계획과 AI 근거가 권한 검사 없이 새어 나가고 정본이 두 벌이 된다.
    # roadmapOutcome 은 생성 provider 의 입력이라 화면에 내려보내지 않는다.
    data.pop('roadmapAxes',None)
    data.pop('roadmapOutcome',None)
    # ★ targetRole/targetCompany 는 **지우지 않는다.** 화면은 이 둘을 필수로 읽고
    #   (students.ts targetCompanySummary · RoadmapStatus · RoadmapEditorPanel ·
    #    studentDetail · counselChatbot), 타입도 필수라 tsc 가 잡아 주지 않는다.
    #   빼면 계획이 없는 학생(jiwoo)에서 두 SPA 가 부팅 중에 죽는다.
    #   확정된 계획이 있을 때만 그 값으로 **덮어쓴다** — 초안의 목표는 새어 나가지 않는다.
    roadmap=conn.execute('SELECT * FROM dc.roadmap WHERE student_uid=%s AND confirmed',(row['intg_uid'],)).fetchone()
    if roadmap:
        data['targetRole']=roadmap['target_role']
        data['targetCompany']=roadmap['target_company']
    data.setdefault('targetRole','')
    data.setdefault('targetCompany',{})
    data['hasRoadmap']=bool(roadmap)
    if row['detail'] is None:
        organization = conn.execute('''SELECT college_name,dept_name FROM dc.department
          WHERE college_code=%s AND dept_code=%s''', (row['college_code'],row['dept_code'])).fetchone()
        data['collegeName'] = organization['college_name'] if organization else ''
    # 이행률은 목록 뷰·상세 API 와 같은 SQL 함수가 센다. 화면이 칸 배열을 받아 세지 않는다.
    data['progress']=conn.execute('SELECT pct FROM dc.roadmap_progress(%s,now())',(row['intg_uid'],)).fetchone()['pct']
    # 0029 — 교과·비교과 원점수는 따로 내린다(합산 없음). 키 집합을 모든 학생에서 같게 하려고
    # 아래 개발 fixture 분기(일찍 return)보다 먼저 넣는다.
    data['courseCompetencyScores']=None
    data['programCompetencyScores']=None
    # Raw accumulated points are not a general 100-point scoring policy.
    # Only the explicitly supplied development fixture uses them as graph scores.
    examples=[]
    if settings.environment=='development':
        examples=conn.execute('''SELECT e.competency_code,e.score
          FROM dc.development_core_competency_score e JOIN dc.person p ON p.intg_uid=e.student_uid
          WHERE e.student_uid=%s AND p.source='fixture' AND p.kind='STUDENT' ''',(row['intg_uid'],)).fetchall()
    if len(examples)==5:
        data['coreCompetencyScores']={s['competency_code']:s['score'] for s in examples}
        data['coreCompetencySource']='DEVELOPMENT_CARE7_TEST'
        return data
    # 0029 핵심역량 원점수 두 종류(사용자 확정 2026-11-30, 187). 환산·목표선·합산 없음 — 화면이 탭마다
    # 본인 최고 축 기준으로 그린다. 교과 = 이수 강좌마다 학점 × 평점 × 강의계획서 반영비율 합(189, 학교 산출식),
    # 비교과 = 이뤄드림 지급 합.
    # 대상 제외는 뷰가 판정하고, 여기선 5행·5코드만 방어 확인한다.
    course=conn.execute('SELECT competency_code,score FROM dc.student_core_competency_course WHERE student_uid=%s',(row['intg_uid'],)).fetchall()
    program=conn.execute('SELECT competency_code,score FROM dc.student_core_competency_program WHERE student_uid=%s',(row['intg_uid'],)).fetchall()
    for key,rows in (('courseCompetencyScores',course),('programCompetencyScores',program)):
        values={r['competency_code']:float(r['score']) for r in rows}
        if len(rows)==5 and len(values)==5:
            data[key]=values
    if data['courseCompetencyScores'] is not None or data['programCompetencyScores'] is not None:
        data['coreCompetencyScores']=None
        data['coreCompetencySource']=None
        return data
    scores=conn.execute('''SELECT competency_code,accumulated_points
      FROM dc.student_core_competency_points WHERE student_uid=%s''',(row['intg_uid'],)).fetchall()
    fixture=conn.execute('''SELECT bool_and(a.source_system='DEVELOPMENT_CARE7_TEST') AS yes
      FROM dc.student_core_competency_activity c
      LEFT JOIN dc.core_competency_allocation a ON a.id=c.allocation_id
      WHERE c.student_uid=%s''',(row['intg_uid'],)).fetchone()['yes']
    data['coreCompetencyScores']=None
    data['coreCompetencySource']=None
    if settings.environment=='development' and fixture and len(scores)==5 and all(0<=s['accumulated_points']<=100 for s in scores):
        data['coreCompetencyScores']={s['competency_code']:s['accumulated_points'] for s in scores}
        data['coreCompetencySource']='DEVELOPMENT_CARE7_TEST'
    return data


@router.get('/bootstrap/profiles')
def profiles(user=Depends(principal,scope='function'),conn=Depends(connection,scope='function')):
    if user['kind']=='STUDENT':
        condition='s.intg_uid=%s'
        values=[user['intg_uid']]
    elif is_counselor(user):
        condition, values = 'true', []
    else:
        # Match student_access: intake owners can open their applicants even when
        # the student's academic department has no service-directory mapping.
        condition='''(EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=s.intg_uid)
          OR EXISTS(SELECT 1 FROM dc.counsel_request q WHERE q.counselor_uid=%s AND q.student_uid=s.intg_uid))'''
        values=[user['intg_uid'],user['intg_uid']]
    # Student existence and access do not depend on optional JSON history.
    rows=conn.execute('SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid) WHERE '+condition+' ORDER BY p.alias',values).fetchall()
    students=[]
    owners=[]
    for row in rows:
        data=profile(conn,row)
        # The signed-in student's bootstrap must include their own full profile,
        # even when optional detail contains only academic fields and no history.
        if user['kind']=='STUDENT' or 'phases' in (row['detail'] or {}) or row['detail'] is None:
            students.append(data)
        else:
            owners.append(data)
    # Lightweight name marker, using the same membership and access scope as the roster.
    # One query for all markers, not one STAR detail request per rendered name.
    star_condition,star_values=condition,values
    if user['kind']=='STAFF' and (can_manage(conn,user,'students.1') or is_administrator(conn,user)):
        star_condition,star_values='true',[]
    star_rows=conn.execute('''SELECT s.intg_uid,p.alias,s.student_no
      FROM dc.star_track st JOIN dc.student s ON s.intg_uid=st.student_uid
      JOIN dc.person p ON p.intg_uid=s.intg_uid WHERE '''+star_condition,star_values).fetchall()
    star_keys=sorted({key for row in star_rows for key in row.values() if key})
    return {'students':students,'counselOwners':owners,'starStudentKeys':star_keys}


def scope(request,user):
    require_staff(user)
    where=['EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=v.intg_uid)']
    values=[user['intg_uid']]
    if is_counselor(user):
        where, values = ['true'], []
    if request.query_params.get('filters.roadmapReady') == 'Y':
        from .care7_cycle import year_start
        from .gates import CAREER_REQUEST, CARE7_TRACK
        start = year_start()
        # Filter before pagination and reuse it for metadata. A completed general
        # or psychological consultation is not a CARE7 roadmap basis.
        where.append(f'''EXISTS (
          SELECT 1 FROM dc.student_type_code rule
          JOIN LATERAL (
            SELECT max(completed_at) AS at FROM dc.diagnosis_attempt
            WHERE student_uid=v.intg_uid AND test_id='ccore' AND status_code='DONE'
              AND completed_at IS NOT NULL AND (%s OR (started_at >= %s AND completed_at >= %s))
          ) core ON core.at IS NOT NULL
          JOIN LATERAL (
            SELECT max(completed_at) AS at FROM dc.diagnosis_attempt
            WHERE student_uid=v.intg_uid AND test_id=lower(rule.follow_up_test) AND status_code='DONE'
              AND completed_at IS NOT NULL AND (%s OR (started_at >= %s AND completed_at >= core.at))
          ) followup ON followup.at IS NOT NULL
          WHERE rule.code=v.student_type
            AND NOT EXISTS (SELECT 1 FROM dc.diagnosis_retake q WHERE q.student_uid=v.intg_uid
              AND q.status='APPROVED' AND q.test_id IN ('ccore',lower(rule.follow_up_test)))
            AND EXISTS (SELECT 1 FROM dc.counsel_request c
              WHERE student_uid=v.intg_uid AND {CAREER_REQUEST} AND {CARE7_TRACK} AND status_code='DONE'
                AND (%s OR completed_at >= greatest(core.at,followup.at))
                AND NOT EXISTS (
                  SELECT 1 FROM dc.diagnosis_retake q JOIN dc.diagnosis_attempt a ON a.id=q.completed_attempt_id
                  LEFT JOIN dc.roadmap r ON r.student_uid=q.student_uid
                  WHERE q.student_uid=v.intg_uid AND q.test_id='ccore' AND q.status='COMPLETED'
                    AND (r.student_uid IS NULL OR NOT r.confirmed OR r.version IS NOT DISTINCT FROM q.roadmap_version)
                    AND (c.completed_at IS NULL OR c.completed_at <= a.completed_at)
                )))''')
        values.extend([start.year < 2027, start, start, start.year < 2027, start, start.year < 2027])
    departments=request.query_params.getlist('departments')
    if departments:
        where.append('major_label=ANY(%s)')
        values.append(departments)
    ids=request.query_params.getlist('studentIds')
    if ids:
        where.append('(alias=ANY(%s) OR intg_uid=ANY(%s))')
        values.extend([ids,ids])
    if request.query_params.get('emptyStudentIds')=='true':
        where.append('false')
    professor=request.query_params.get('professorId')
    if professor:
        where.append('''EXISTS(SELECT 1 FROM dc.advisor_assignment aa JOIN dc.person ap ON ap.intg_uid=aa.professor_uid
          WHERE aa.student_uid=v.intg_uid AND aa.released_at IS NULL AND (ap.alias=%s OR aa.professor_uid=%s))''')
        values.extend([professor,professor])
    return where,values


def roster(row):
    detail=row['detail'] or {}
    return {'id':row['alias'],'studentNo':row['student_no'],'name':row['name'],'star':row['star'],
            'major':row['major_label'],'grade':row['grade'],'studentType':row['student_type'],
            'tier':row['tier'],'status':row['status'],'gpa':row['gpa'],'progress':row['progress'],
            'phone':detail.get('phone'),'language':detail.get('language'),
            'competencyScore':detail.get('competencyScore'),'typeScores':detail.get('typeScores'),
            'targetRole':detail.get('targetRole'),'targetCompanySummary':detail.get('targetCompanySummary'),
            'roadmapSummary':detail.get('roadmapSummary'),'programCount':row['program_count'],
            'counselCount':row['counsel_count'],'hasRoadmap':row['has_roadmap'],
            'hasDetail':row['detail'] is not None,'collegeName':row.get('college_name')}


@router.get('/students')
def students(request:Request,page:int=Query(1,ge=1),pageSize:int=Query(20,ge=1,le=100),
             q:str=Query('',max_length=200),sort:str='name',user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    where,values=scope(request,user)
    for field,column in {'major':'major_label','grade':'grade::text','studentType':'student_type','tier':'tier','status':'status'}.items():
        value=request.query_params.get(f'filters.{field}')
        if value:
            where.append(f'{column}=%s')
            values.append(value)
    focus=request.query_params.get('filters.focus')
    if focus in ('high','core','star','care7'):
        where.append({'high':HIGH,'core':CORE,'star':'star','care7':PARTICIPANT}[focus])
    if q.strip():
        where.append("concat_ws(' ',name,student_no,major_label,type_label) ILIKE %s")
        values.append('%'+q.strip().replace('%','\\%').replace('_','\\_')+'%')
    condition=' AND '.join(f'({x})' for x in where)
    order={'name':'name,student_no','-name':'name DESC,student_no','studentNo':'student_no',
           'grade':'grade,student_no','-progress':'progress DESC,student_no'}.get(sort,'name,student_no')
    count=conn.execute('SELECT count(*) AS n FROM dc.student_list v WHERE '+condition,values).fetchone()['n']
    rows=conn.execute(f'''SELECT v.* FROM dc.student_list v WHERE {condition}
      ORDER BY {order} LIMIT %s OFFSET %s''',values+[pageSize,(page-1)*pageSize]).fetchall()
    return dict(items=[roster(row) for row in rows],totalCount=count,page=page,pageSize=pageSize)


@router.get('/students/metadata')
def metadata(request:Request,user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    where,values=scope(request,user)
    condition=' AND '.join(f'({x})' for x in where)
    row=conn.execute(f'''SELECT count(*) AS total,count(*) FILTER(WHERE tier='하위') AS "focusCount",
      count(*) FILTER(WHERE {HIGH}) AS "highRiskCount",count(*) FILTER(WHERE {CORE}) AS "coreCareCount",
      count(*) FILTER(WHERE star) AS "starCount",count(*) FILTER(WHERE {PARTICIPANT}) AS "care7Count",
      array_agg(DISTINCT major_label ORDER BY major_label) AS majors,
      array_agg(DISTINCT grade ORDER BY grade) AS grades,
      array_agg(DISTINCT student_type) FILTER(WHERE student_type IS NOT NULL) AS types,
      array_agg(DISTINCT tier) FILTER(WHERE tier IS NOT NULL) AS tiers,
      array_agg(DISTINCT status) AS statuses FROM dc.student_list v WHERE {condition}''',values).fetchone()
    return {'summary':{k:row[k] for k in ('total','focusCount','highRiskCount','coreCareCount','starCount','care7Count')},
            'options':{k:row[k] or [] for k in ('majors','grades','types','tiers','statuses')}}


@router.get('/students/summary')
def summary(request:Request,groupBy:str,user=Depends(principal,scope='function'),conn=Depends(connection,scope='function'), *, care7_only=False):
    columns={'type':('student_type','type_label'),'grade':('grade::text','grade::text'),
             'college':('college_code','college_name')}
    if groupBy not in columns:
        raise HTTPException(400,detail={'code':'INVALID_GROUP_BY','message':'지원하지 않는 집계 기준입니다.'})
    where,values=scope(request,user)
    if care7_only:
        where.append(PARTICIPANT)
    condition=' AND '.join(f'({x})' for x in where)
    key,label=columns[groupBy]
    missing='미정' if groupBy=='type' else '기타'
    rows=conn.execute(f'''SELECT {key} AS key,COALESCE({label},%s) AS label,count(*) AS count,
      COALESCE(round(avg(progress),1),0) AS "avgProgress" FROM dc.student_list v WHERE {condition}
      GROUP BY {key},{label} ORDER BY {key} NULLS LAST''',[missing]+values).fetchall()
    if groupBy=='type':
        found={x['key']:dict(x) for x in rows}
        codes=conn.execute('SELECT code,label FROM dc.student_type_code ORDER BY code').fetchall()
        rows=[found.get(x['code'],{'key':x['code'],'label':x['label'],'count':0,'avgProgress':0}) for x in codes]+([found[None]] if None in found else [])
    risk=conn.execute(f'''SELECT count(*) FILTER(WHERE grade<>1) AS base,
      count(*) FILTER(WHERE {HIGH}) AS high,count(*) FILTER(WHERE {CORE}) AS core,
      count(*) FILTER(WHERE star) AS star,count(*) AS total FROM dc.student_list v WHERE {condition}''',values).fetchone()
    return {'total':risk['total'],'groups':[dict(x) for x in rows],
            'risk':{k:risk[k] for k in ('base','high','core','star')}}


@router.get('/students/{identity}')
def student(identity:str,user=Depends(principal, scope='function'),conn=Depends(connection, scope='function')):
    row=student_access(conn,user,identity)
    data=profile(conn,row)
    data['enrollmentStatus']=data.get('enrollmentStatus') or '재학'
    # Counselor notes and intake are retrieved through their separately scoped endpoints.
    data.pop('counselRequests',None)
    return data

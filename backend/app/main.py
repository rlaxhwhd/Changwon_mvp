from contextlib import asynccontextmanager
import asyncio
from contextlib import suppress
from pathlib import Path

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse

from .qualifications import router as qualifications_router
from .academic import router as academic_router
from .quests import router as quests_router
from .chatbot import router as chatbot_router
from .ai_comments import router as ai_comments_router
from .counsel_ai import router as counsel_ai_router, refresh_worker
from .student_login import router as student_login_router
from .staff_login import router as staff_login_router
from .resume_consults import router as resume_consults_router
from .academic_directory import router as academic_directory_router
from .department_assignments import router as department_assignments_router
from .company_members import router as company_members_router
from .plus_auth import router as plus_auth_router
from .plus_boards import router as plus_boards_router
from .plus_files import router as plus_files_router
from .plus_programs import router as plus_programs_router
from .plus_admin import router as plus_admin_router
from .students import router as students_router
from .lounge import router as lounge_router
from .academic_students import router as academic_students_router
from .counsel import router as counsel_router
from .counsel_dashboard import router as counsel_dashboard_router
from .counsel_surveys import router as counsel_surveys_router
from .stats import router as stats_router
from .stats_kpi import router as stats_kpi_router
from .psych_referrals import router as psych_referrals_router
from .counsel_records import router as record_router
from .psych_tests import router as psych_tests_router
from .psych_extra_requests import router as psych_extra_requests_router
from .administration import router as administration_router
from .access_control import router as access_control_router
from .source_sync import router as source_sync_router
from .metadata import router as metadata_router
from .diagnosis import router as diagnosis_router
from .diagnosis_retake import router as diagnosis_retake_router
from .hrtest_sync import router as hrtest_router
from .programs import router as programs_router
from .survey import router as survey_router
from .survey_forms import router as survey_forms_router
from .blacklists import router as blacklists_router
from .student_notes import router as student_notes_router
from .jobs import router as jobs_router
from .roadmap import router as roadmap_router
from .roadmap_selection import router as roadmap_selection_router
from .growth import router as growth_router
from .student_portfolio import router as student_portfolio_router
from .missions import router as missions_router
from .counsel_operations import router as counsel_operations_router
from .communications import router as communications_router
from .staff import router as staff_router
from .advisor_assignments import router as advisor_assignments_router
from .professor_counsel_manage import router as professor_counsel_manage_router, file_router as professor_counsel_files_router
from .db import pool
from .settings import settings
from .auth import validate_development_token
from .demo_access import router as demo_access_router
from .employment_report import router as employment_report_router
from .work24 import router as work24_router
from .job_recommendations import router as job_recommendations_router
from .content_images import router as content_images_router
from .db import connection


@asynccontextmanager
async def lifespan(app):
    if settings.environment != 'development' or not settings.development_identity:
        raise RuntimeError('Production authentication is not configured; deployment is restricted to SSH development access.')
    if not settings.development_token_file or not Path(settings.development_token_file).is_file():
        raise RuntimeError('DC_DEVELOPMENT_TOKEN_FILE is required.')
    pool.open(wait=True)
    worker = asyncio.create_task(refresh_worker())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
        pool.close()


app = FastAPI(title='DREAMCATCH API', version='1.0.0', lifespan=lifespan)
app.include_router(demo_access_router)
app.include_router(hrtest_router, prefix='/api/v1')


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith(('/api/v1/auth/company/', '/api/v1/plus/auth/')):
        # Never echo submitted passwords in validation responses.
        return JSONResponse(status_code=422,content={'detail':[
            {key:error[key] for key in ('type','loc','msg')} for error in exc.errors()
        ]})
    return await request_validation_exception_handler(request,exc)

app.include_router(qualifications_router, prefix='/api/v1')
app.include_router(academic_router, prefix='/api/v1')
app.include_router(quests_router, prefix='/api/v1')
app.include_router(chatbot_router, prefix='/api/v1')
app.include_router(ai_comments_router, prefix='/api/v1')
app.include_router(counsel_ai_router, prefix='/api/v1')
app.include_router(student_login_router, prefix='/api/v1')
app.include_router(staff_login_router, prefix='/api/v1')
app.include_router(resume_consults_router, prefix='/api/v1')
app.include_router(academic_directory_router, prefix='/api/v1')
app.include_router(department_assignments_router, prefix='/api/v1')
app.include_router(company_members_router, prefix='/api/v1')
app.include_router(plus_auth_router, prefix='/api/v1')
app.include_router(plus_files_router, prefix='/api/v1')
app.include_router(plus_boards_router, prefix='/api/v1')
app.include_router(plus_programs_router, prefix='/api/v1')
app.include_router(plus_admin_router, prefix='/api/v1')
app.include_router(students_router, prefix='/api/v1')
app.include_router(lounge_router, prefix='/api/v1')
app.include_router(academic_students_router, prefix='/api/v1')
app.include_router(counsel_router, prefix='/api/v1')
app.include_router(counsel_dashboard_router, prefix='/api/v1')
app.include_router(counsel_surveys_router, prefix='/api/v1')
app.include_router(stats_router, prefix='/api/v1')
app.include_router(stats_kpi_router, prefix='/api/v1')
app.include_router(psych_referrals_router, prefix='/api/v1')
app.include_router(record_router, prefix='/api/v1')
app.include_router(psych_tests_router, prefix='/api/v1')
app.include_router(psych_extra_requests_router, prefix='/api/v1')
app.include_router(administration_router, prefix='/api/v1')
app.include_router(access_control_router, prefix='/api/v1')
app.include_router(source_sync_router, prefix='/api/v1')
app.include_router(metadata_router, prefix='/api/v1')
app.include_router(diagnosis_router, prefix='/api/v1')
app.include_router(diagnosis_retake_router, prefix='/api/v1')
app.include_router(programs_router, prefix='/api/v1')
app.include_router(survey_router, prefix='/api/v1')
app.include_router(survey_forms_router, prefix='/api/v1')
app.include_router(blacklists_router, prefix='/api/v1')
app.include_router(student_notes_router, prefix='/api/v1')
app.include_router(jobs_router, prefix='/api/v1')
app.include_router(roadmap_router, prefix='/api/v1')
app.include_router(roadmap_selection_router, prefix='/api/v1')
app.include_router(growth_router, prefix='/api/v1')
app.include_router(student_portfolio_router, prefix='/api/v1')
app.include_router(missions_router, prefix='/api/v1')
app.include_router(counsel_operations_router, prefix='/api/v1')
app.include_router(communications_router, prefix='/api/v1')
app.include_router(staff_router, prefix='/api/v1')
app.include_router(advisor_assignments_router, prefix='/api/v1')
app.include_router(professor_counsel_manage_router, prefix='/api/v1')
app.include_router(professor_counsel_files_router, prefix='/api/v1')
app.include_router(employment_report_router, prefix='/api/v1')
app.include_router(work24_router, prefix='/api/v1')
app.include_router(job_recommendations_router, prefix='/api/v1')
app.include_router(content_images_router, prefix='/api/v1')


@app.get('/api/v1/health')
def health():
    with pool.connection() as conn:
        conn.execute('SELECT 1')
    return {'status':'ok','storage':'postgresql'}


@app.get('/api/v1/development/identities')
def development_identities(x_dc_token:str=Header(default=''),x_dc_identity:str=Header(default=''),conn=Depends(connection,scope='function')):
    validate_development_token(x_dc_token)
    students=conn.execute("SELECT p.alias AS id,p.name,s.major_label AS major,s.grade FROM dc.person p JOIN dc.student s USING(intg_uid) WHERE p.source='fixture' AND s.detail ? 'phases' ORDER BY p.alias").fetchall()
    # 데모 계정 전체 + 사번으로 로그인한 학사 교직원 본인 한 명(228). 학사 교직원 전원을 전환 목록에 싣지 않는다.
    # 조교의 담당 학과는 프로필이 아니라 실제 열람 범위(학사 소속 + 배정)에서 읽는다 — 학사 조교 프로필에는 목록이 없다.
    staff=conn.execute("""SELECT p.alias AS id,p.name,s.role_code AS role,s.profile||CASE WHEN s.role_code='assistant'
        THEN jsonb_build_object('departments',(SELECT COALESCE(jsonb_agg(DISTINCT d.dept_name),'[]'::jsonb)
          FROM dc.department_academic_grant g JOIN dc.department d USING(college_code,dept_code) WHERE g.staff_uid=s.intg_uid))
        ELSE '{}'::jsonb END AS profile
      FROM dc.staff s JOIN dc.person p USING(intg_uid)
      WHERE s.profile ? 'roleLabel' AND (p.source<>'academic' OR (p.alias=%s AND s.role_code<>'staff'))
      ORDER BY p.source='academic' DESC,s.profile->>'empNo' NULLS LAST,p.alias""",(x_dc_identity,)).fetchall()
    return {'students':students,'staff':[{**x['profile'],'id':x['id'],'name':x['name'],'role':x['role']} for x in staff]}

"""비교과 운영 — 신청·선발·출석·수료를 각각 다른 시점의 사실로 다룬다.

수료(COMPLETED)만 로드맵 칸을 닫는다(spec_v1 §7.2). 선발·출석은 닫지 않는다.
벌점은 합계를 저장하지 않고 부여·회수 행을 쌓아 합으로 읽는다.
"""
import base64
import hashlib
import re
from datetime import date, datetime, time
from tempfile import SpooledTemporaryFile
from urllib.parse import quote
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response, StreamingResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .auth import is_counselor, principal, require_staff, student_access
from .html_security import clean_html
from .upload_security import safe_image_url
from .xlsx_export import workbook_sheets
from .administration import administrator, audit
from .blacklists import managed_student, reason_problems, student_sheet
from .db import connection
from .gates import program_gate
from .jobs import MENU_PREDICATE
from .student_contact import ACADEMIC_GRADE, ACADEMIC_STATUS
from . import files
from .program_content import ApplicationQuestion, attachments_of, sync_attachments, validate_answers
from .program_managers import manager_dto, managers_of, notify_application, resolve_managers, sync_managers, with_phones
from .survey_forms import current_form_id
# 로드맵 쓰기는 전부 roadmap.py 가 한다 — 칸을 두 모듈에서 만들면 규칙이 갈린다.
from .roadmap import auto_linked_cells, enroll_program, lifecycle_lock, linked_cells, program_expiry, sync_program_hold
from .roadmap_candidates import PROGRAM_OPEN_SQL

router = APIRouter()


@router.post('/program-files', status_code=201)
async def upload_program_file(request: Request,
                              slot: str = Query(pattern='^(PROGRAM_ATTACHMENT|PROGRAM_APPLICATION_ATTACHMENT)$'),
                              name: str = Query(min_length=1, max_length=300),
                              user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    if slot == 'PROGRAM_ATTACHMENT':
        require_staff(user)
    elif user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 본인만 신청 첨부파일을 올릴 수 있습니다.')
    row = files.store(conn, user, slot, name, await files.read_body(request))
    return files.file_dto(row, '/api/v1/program-files/')


@router.get('/program-files/{file_id}')
def download_program_file(file_id: str, user=Depends(principal, scope='function'),
                          conn=Depends(connection, scope='function')):
    row = files.get_file(conn, file_id)
    if row['owner_kind'] not in ('PROGRAM', 'PROGRAM_APPLICATION'):
        raise HTTPException(404, '파일을 찾을 수 없습니다.')
    if row['owner_id'] is None:
        if row['uploaded_by'] != user['intg_uid']:
            raise HTTPException(404, '파일을 찾을 수 없습니다.')
    elif row['owner_kind'] == 'PROGRAM':
        require_published(get_program(conn, row['owner_id']), user)
    else:
        program_id, _, student_uid = row['owner_id'].partition(':')
        application = conn.execute('SELECT student_uid FROM dc.program_apply WHERE program_id=%s AND student_uid=%s',
                                   (program_id, student_uid)).fetchone()
        if not application:
            raise HTTPException(404, '파일을 찾을 수 없습니다.')
        student_access(conn, user, application['student_uid'])
        if user['kind'] == 'STAFF' and not is_counselor(user) and not conn.execute(
                'SELECT 1 FROM dc.staff_student_scope WHERE staff_uid=%s AND student_uid=%s',
                (user['intg_uid'], student_uid)).fetchone():
            raise HTTPException(404, '파일을 찾을 수 없습니다.')
    return files.stream(row)

NOSHOW_POINTS = 10
SEOUL = ZoneInfo('Asia/Seoul')
ACADEMIC_NOW = f'SELECT {ACADEMIC_GRADE} AS grade,{ACADEMIC_STATUS} AS status FROM dc.student_login_source a'
WRITABLE = ('title,summary,detail,category_code,status_code,apply_start,apply_end,run_start,run_end,sessions,'
            'manager,fiscal_year,location,image,capacity,pinned,roadmap_entry,care_types,satisfaction_survey,'
            'competency_survey,competency_areas,include_in_stats,'
            'middle_category_code,target_statuses,target_grades,notice_at,apply_start_time,apply_end_time,'
            'run_start_time,run_end_time,application_questions,selection_method,selection_capacity,'
            'certificate_issued,completion_hours')
# 프로그램이 선택한 게시본. 해당 종류의 응답이 들어오면 고정한다.
PIN_COLUMNS = 'competency_form_id,satisfaction_form_id'
# 유효 신청 수 — 학생 목록의 인기순 정렬용 합계(학생은 신청자 명단을 못 보므로 서버가 센다).
APPLY_COUNT = '''COALESCE((SELECT c.applied FROM dc.program_application_counts c WHERE c.program_id=program.id),0) AS apply_count'''
PROGRAM_COLUMNS = 'id,' + WRITABLE + ',' + PIN_COLUMNS + ',created_at,version,' + APPLY_COUNT


def today():
    return datetime.now(SEOUL).date()


def require_published(program, user):
    if user['kind'] == 'STUDENT' and program['notice_at'] and program['notice_at'] > datetime.now(SEOUL):
        raise HTTPException(404, '프로그램을 찾을 수 없습니다.')


def application_window(program):
    now = datetime.now(SEOUL)
    start, end = program['apply_start'], program['apply_end']
    if start and now < datetime.combine(start, program['apply_start_time'] or time.min, SEOUL):
        raise HTTPException(409, '아직 신청 기간이 시작되지 않았습니다.')
    if end and now > datetime.combine(end, program['apply_end_time'] or time.max, SEOUL):
        raise HTTPException(409, '신청이 마감된 프로그램입니다.')


def round_dto(row):
    return {
        'round': row['round_no'], 'startDate': row['apply_start'], 'startTime': row['apply_start_time'],
        'endDate': row['apply_end'], 'endTime': row['apply_end_time'],
        'runStartDate': row['run_start'], 'runStartTime': row['run_start_time'],
        'runEndDate': row['run_end'], 'runEndTime': row['run_end_time'],
        'location': row['location'], 'capacity': row['capacity'],
        'selectionCapacity': row['selection_capacity'], 'selectionMethod': row['selection_method'],
        # 차수별 인원 — 명단 권한과 무관한 합계라 학생 공고의 「모집인원/정원」에도 쓴다.
        'applyCount': row['applied'], 'selectedCount': row['selected'],
        'createdBy': row['creator_name'], 'createdAt': row['created_at'],
    }


def rounds_of(conn, program_ids):
    """2차부터의 차수. 1차는 공고 행 자체라 여기 없다(154)."""
    grouped = {pid: [] for pid in program_ids}
    if not program_ids:
        return grouped
    for row in conn.execute('''SELECT r.*,p.name AS creator_name,
      count(a.student_uid) FILTER(WHERE a.cancelled_at IS NULL AND a.selection_code<>'CANCELLED') AS applied,
      count(a.student_uid) FILTER(WHERE a.cancelled_at IS NULL AND a.selection_code='SELECTED') AS selected
      FROM dc.program_round r LEFT JOIN dc.person p ON p.intg_uid=r.created_by
      LEFT JOIN dc.program_apply a ON a.program_id=r.program_id AND a.round_no=r.round_no
      WHERE r.program_id=ANY(%s) GROUP BY r.program_id,r.round_no,p.name ORDER BY r.program_id,r.round_no''',
      (program_ids,)).fetchall():
        grouped[row['program_id']].append(round_dto(row))
    return grouped


# 포스터를 base64 그대로 JSON에 실으면 목록이 커진다 — 22건에 1.5MB, 6연결 20 rps(2026-12-19 측정).
# 목록·상세는 주소만 주고 이미지는 /programs/{id}/image 로 따로 받는다. 버전을 붙여 브라우저 캐시를 쓴다.
IMAGE_DATA = re.compile(r'data:image/(png|jpeg|gif|webp);base64,(.+)', re.I | re.S)
IMAGE_REF = re.compile(r'/api/v1/programs/([^/?]+)/image(?:\?v=\d+)?')


def image_ref(row):
    image = row['image']
    if image and IMAGE_DATA.fullmatch(image):
        return f"/api/v1/programs/{row['id']}/image?v={row['version']}"
    return image


def stored_image(conn, value):
    """수정·복사 화면은 받은 이미지 주소를 그대로 돌려보낸다 — 우리 이미지 주소면 저장된 원본으로 되돌린다."""
    match = IMAGE_REF.fullmatch(value or '')
    if not match:
        return value
    row = conn.execute('SELECT image FROM dc.program WHERE id=%s', (match[1],)).fetchone()
    if not row or not row['image']:
        raise HTTPException(422, '썸네일 이미지를 다시 선택해 주세요.')
    return row['image']


def program_dto(row, applicants, attachments=None, managers=None, rounds=None):
    return {
        'id': row['id'], 'title': row['title'], 'desc': row['summary'], 'detail': row['detail'],
        'category': row['category_code'], 'status': row['status_code'],
        'middleCategory': row['middle_category_code'],
        'targetStatuses': row['target_statuses'], 'targetGrades': row['target_grades'],
        'careTypes': row['care_types'], 'roadmapEntry': row['roadmap_entry'],
        'startDate': row['apply_start'], 'endDate': row['apply_end'],
        'runStartDate': row['run_start'], 'runEndDate': row['run_end'],
        'sessions': row['sessions'], 'manager': row['manager'], 'fiscalYear': row['fiscal_year'],
        'capacity': row['capacity'], 'image': image_ref(row), 'location': row['location'],
        'selectionMethod': row['selection_method'], 'selectionCapacity': row['selection_capacity'],
        'pinned': row['pinned'], 'satisfactionSurvey': row['satisfaction_survey'],
        'competencySurvey': row['competency_survey'], 'competencyAreas': row['competency_areas'],
        # 이 프로그램이 붙잡은 설문지 — 수정 화면의 영역 선택지가 최신이 아니라 이 버전을 따라야 한다.
        'competencyFormId': row['competency_form_id'], 'satisfactionFormId': row['satisfaction_form_id'],
        'includeInStats': row['include_in_stats'], 'certificateIssued': row['certificate_issued'],
        'completionHours': float(row['completion_hours']) if row['completion_hours'] is not None else None,
        'createdAt': row['created_at'], 'version': row['version'], 'applicants': applicants, 'applyCount': row['apply_count'],
        'noticeAt': row['notice_at'], 'startTime': row['apply_start_time'], 'endTime': row['apply_end_time'],
        'runStartTime': row['run_start_time'], 'runEndTime': row['run_end_time'],
        'applicationQuestions': row['application_questions'], 'attachments': attachments or [],
        'managerIds': [manager['alias'] for manager in managers or []],
        # 공고의 담당자명·연락처 — 학생은 교직원 명단을 받지 않으므로 서버가 실어 준다.
        'managers': [manager_dto(manager) for manager in managers or []],
        'rounds': rounds or [],
    }


def applicant_dto(row):
    snapshot = row['snapshot'] or {}
    return {
        'studentId': row['alias'], 'studentName': snapshot.get('studentName') or row['name'],
        'studentMajor': snapshot.get('studentMajor') or row['major_label'],
        'studentNo':row.get('student_no'), 'studentGrade':row.get('grade'),
        'studentStatus':row.get('student_status'), 'studentType':row.get('student_type'),
        'appliedAt': row['applied_at'], 'canceledAt': row['cancelled_at'],
        'attendance': row['attendance_code'], 'round': row['round_no'],
        'selectionStatus': row['selection_code'], 'selectedAt': row['selected_at'],
        'outcomeStatus': row['outcome_code'], 'absencePoints': row['absence_points'],
        # 선발 판단에 쓰는 값이라 행에 실어 보낸다 — 화면이 학생마다 다시 묻지 않게.
        'penaltyTotal': row.get('penalty_total') or 0, 'version': row['version'],
        # 조사 제출 여부(O/X). 목록 조회에서만 채운다 — 쓰기 응답은 None 으로 온다.
        'surveyPre': row.get('survey_pre'), 'surveyPost': row.get('survey_post'),
        'surveySatisfaction': row.get('survey_satisfaction'),
        'applicationAnswers': snapshot.get('applicationAnswers', []),
    }


def applicant_scope(user):
    """학생은 자기 신청만, 상담사(career·psych)는 전 학생, 그 밖의 교직원은 담당 범위의 학생만 본다.
    상담사는 로스터·학생 추가 피커에서 전 학생을 고른다 — 학사 미러 학생은 staff_student_scope 에
    없어 추가·선착순 선발된 신청자가 두 탭 모두에서 사라졌다(2026-11-03, 채용 jobs.scope_condition 과 같은 규칙)."""
    if user['kind'] == 'STUDENT':
        return 'a.student_uid=%s', [user['intg_uid']]
    if is_counselor(user):
        return 'true', []
    return ('EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=a.student_uid)',
            [user['intg_uid']])


def applicants_of(conn, user, program_ids):
    if not program_ids:
        return {}
    condition, values = applicant_scope(user)
    rows = conn.execute(f'''SELECT a.*,p.alias,p.name,s.major_label,s.student_no,s.grade,
      COALESCE(s.detail->>'enrollmentStatus','재학') AS student_status,
      (SELECT e.student_type FROM dc.current_student_type e WHERE e.student_uid=s.intg_uid ORDER BY e.decided_at DESC,e.id DESC LIMIT 1) AS student_type,
      t.total AS penalty_total,
      EXISTS(SELECT 1 FROM dc.survey_response r WHERE r.program_id=a.program_id AND r.student_uid=a.student_uid AND r.phase='PRE') AS survey_pre,
      EXISTS(SELECT 1 FROM dc.survey_response r WHERE r.program_id=a.program_id AND r.student_uid=a.student_uid AND r.phase='POST') AS survey_post,
      EXISTS(SELECT 1 FROM dc.survey_response r WHERE r.program_id=a.program_id AND r.student_uid=a.student_uid AND r.phase='SATISFACTION') AS survey_satisfaction
      FROM dc.program_apply a JOIN dc.person p ON p.intg_uid=a.student_uid
      JOIN dc.student s ON s.intg_uid=a.student_uid
      LEFT JOIN dc.penalty_total t ON t.student_uid=a.student_uid
      WHERE a.program_id=ANY(%s) AND ({condition}) ORDER BY a.applied_at,p.alias''',
      [program_ids, *values]).fetchall()
    grouped = {pid: [] for pid in program_ids}
    for row in rows:
        grouped[row['program_id']].append(applicant_dto(row))
    return grouped


@router.get('/programs/mine')
def my_programs(page: int = Query(1, ge=1), pageSize: int = Query(100, ge=1, le=100),
                user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """Authenticated student's history, including cancellations; no other applicants or large HTML."""
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 본인의 신청 내역만 조회할 수 있습니다.')
    uid = user['intg_uid']
    total = conn.execute('SELECT count(*) AS n FROM dc.program_apply WHERE student_uid=%s',
                         (uid,)).fetchone()['n']
    # 장소·운영기간은 신청한 차수의 것이다(2차부터는 program_round).
    rows = conn.execute('''SELECT p.id,p.title,p.summary,p.category_code,p.manager,
      COALESCE(r.location,p.location) AS location,COALESCE(r.run_start,p.run_start) AS run_start,
      COALESCE(r.run_end,p.run_end) AS run_end,p.sessions,a.round_no,
      a.applied_at,a.cancelled_at,a.selection_code,a.outcome_code,a.attendance_code,
      (p.competency_survey AND cardinality(p.competency_areas)>0) AS competency_survey,p.satisfaction_survey,
      EXISTS(SELECT 1 FROM dc.survey_response r WHERE r.program_id=p.id AND r.student_uid=a.student_uid AND r.phase='PRE') AS survey_pre,
      EXISTS(SELECT 1 FROM dc.survey_response r WHERE r.program_id=p.id AND r.student_uid=a.student_uid AND r.phase='POST') AS survey_post,
      EXISTS(SELECT 1 FROM dc.survey_response r WHERE r.program_id=p.id AND r.student_uid=a.student_uid AND r.phase='SATISFACTION') AS survey_satisfaction
      FROM dc.program_apply a JOIN dc.program p ON p.id=a.program_id
      LEFT JOIN dc.program_round r ON r.program_id=a.program_id AND r.round_no=a.round_no
      WHERE a.student_uid=%s ORDER BY a.applied_at DESC,p.id LIMIT %s OFFSET %s''',
      (uid, pageSize, (page-1)*pageSize)).fetchall()
    return {'totalCount': total, 'items': [{
        'id': r['id'], 'title': r['title'], 'description': r['summary'],
        'category': r['category_code'], 'manager': r['manager'], 'location': r['location'],
        'startDate': r['run_start'], 'endDate': r['run_end'], 'sessions': r['sessions'], 'round': r['round_no'],
        'appliedAt': r['applied_at'], 'cancelledAt': r['cancelled_at'],
        'selection': r['selection_code'], 'outcome': r['outcome_code'], 'attendance': r['attendance_code'],
        # 조사 안내용 — 열림 여부의 정본은 /programs/{id}/survey/{phase} 가 판정한다.
        'competencySurvey': r['competency_survey'], 'satisfactionSurvey': r['satisfaction_survey'],
        'surveyPre': r['survey_pre'], 'surveyPost': r['survey_post'], 'surveySatisfaction': r['survey_satisfaction'],
    } for r in rows]}


@router.get('/programs')
def programs(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
             q: str = Query('', max_length=200), category: str | None = None, status: str | None = None,
             recommended: bool = False,
             user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    where, values = ['true'], []
    if user['kind'] == 'STUDENT':
        where.append('(notice_at IS NULL OR notice_at <= now())')
    if recommended:
        if user['kind'] != 'STUDENT':
            raise HTTPException(403, '본인의 맞춤 프로그램만 조회할 수 있습니다.')
        where.append('''(SELECT student_type FROM dc.current_student_type WHERE student_uid=%s
          ORDER BY decided_at DESC,id DESC LIMIT 1)=ANY(care_types)''')
        values.append(user['intg_uid'])
        # 참가대상 학년도 맞춘다. 학년을 지정하지 않은 프로그램은 전 학년 대상이다.
        where.append('''(cardinality(target_grades)=0 OR
          (SELECT grade::text FROM dc.student WHERE intg_uid=%s)=ANY(target_grades))''')
        values.append(user['intg_uid'])
        # 접수가 남은 차수가 하나라도 있으면 아직 신청할 수 있다(1차는 공고 행, 2차부터 program_round).
        # 로드맵 IAP 후보와 같은 판정 조각을 쓴다(0034).
        where.append("status_code='RECRUITING' AND " + PROGRAM_OPEN_SQL.format(p='program', now='now()'))
    if category:
        where.append('category_code=%s')
        values.append(category)
    if status:
        where.append('status_code=%s')
        values.append(status)
    if q.strip():
        where.append("concat_ws(' ',title,summary,location,manager) ILIKE %s")
        values.append('%' + q.strip().replace('%', '\\%').replace('_', '\\_') + '%')
    condition = ' AND '.join(f'({x})' for x in where)
    total = conn.execute('SELECT count(*) AS n FROM dc.program WHERE ' + condition, values).fetchone()['n']
    ordering = 'apply_end ASC NULLS LAST,id' if recommended else 'pinned DESC,created_at DESC,id'
    rows = conn.execute(f'''SELECT {PROGRAM_COLUMNS} FROM dc.program WHERE {condition}
      ORDER BY {ordering} LIMIT %s OFFSET %s''',
      [*values, pageSize, (page - 1) * pageSize]).fetchall()
    grouped = applicants_of(conn, user, [r['id'] for r in rows])
    attached = attachments_of(conn, [r['id'] for r in rows])
    managers = managers_of(conn, [r['id'] for r in rows])
    rounds = rounds_of(conn, [r['id'] for r in rows])
    return dict(items=[program_dto(r, grouped[r['id']], attached[r['id']], managers[r['id']], rounds[r['id']]) for r in rows],
                totalCount=total, page=page, pageSize=pageSize)


def get_program(conn, program_id, lock=False):
    row = conn.execute(f'SELECT {PROGRAM_COLUMNS} FROM dc.program WHERE id=%s'
                       + (' FOR UPDATE' if lock else ''), (program_id,)).fetchone()
    if not row:
        raise HTTPException(404, '프로그램을 찾을 수 없습니다.')
    return row


@router.get('/programs/statistics')
def statistics(user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    require_staff(user)
    # 통계 제외로 표시된 프로그램은 모수에서 뺀다.
    summary = conn.execute('''SELECT count(*)::int AS programs,
      count(*) FILTER(WHERE status_code='RECRUITING')::int AS recruiting,
      COALESCE(sum(capacity),0)::int AS capacity FROM dc.program WHERE include_in_stats''').fetchone()
    rows = conn.execute('''SELECT p.id,p.title,p.category_code,p.status_code,p.capacity,
      COALESCE(c.applied,0) AS applied,COALESCE(c.selected,0) AS selected,
      COALESCE(c.attended,0) AS attended,COALESCE(c.completed,0) AS completed,COALESCE(c.absent,0) AS absent
      FROM dc.program p LEFT JOIN dc.program_application_counts c ON c.program_id=p.id
      WHERE p.include_in_stats ORDER BY p.created_at DESC,p.id''').fetchall()
    return {'summary': {**summary, 'applied': sum(r['applied'] for r in rows),
                        'completed': sum(r['completed'] for r in rows)},
            'programs': rows}


# 프로그램 관리의 학생상태. 화면 필터(src_admin/data/programManageFilter.ts)와 같은 판정이다.
# 신청은 취소를 뺀 전체, 선발은 결과가 난 학생까지 선발된 학생 전부다(사용자 확정 2026-11-06).
LIVE_APPLY = "a.cancelled_at IS NULL AND a.selection_code<>'CANCELLED'"
STUDENT_STATES = {
    'APPLIED': LIVE_APPLY,
    'PENDING': LIVE_APPLY + " AND a.selection_code='PENDING'",
    'SELECTED': LIVE_APPLY + " AND a.selection_code='SELECTED'",
    'REJECTED': LIVE_APPLY + " AND a.selection_code='REJECTED'",
    'CANCELLED': f'NOT ({LIVE_APPLY})',
    'COMPLETED': LIVE_APPLY + " AND a.outcome_code='COMPLETED'",
    'NOT_COMPLETED': LIVE_APPLY + " AND a.outcome_code='NOT_COMPLETED'",
    'ATTENDED': LIVE_APPLY + " AND a.outcome_code='ATTENDED'",
    'ABSENT_3': LIVE_APPLY + " AND a.outcome_code='ABSENT' AND a.absence_points=3",
    'ABSENT_2': LIVE_APPLY + " AND a.outcome_code='ABSENT' AND a.absence_points=2",
    'ABSENT_1': LIVE_APPLY + " AND a.outcome_code='ABSENT' AND a.absence_points=1",
}
EXPORT_TITLE = '비교과프로그램 관리(선발학생) 목록'
EXPORT_HEADER = ['번호', '프로그램명', '차수', '운영기간', '이름', '학번', '대학', '학과', '학년(선발기준)', '학적/구분(선발기준)',
                 '학년(현재기준)', '학적/구분(현재기준)', '휴대전화', 'EMAIL', '상태', '신청일', '성별', '첨부파일', '지원동기',
                 '모집경로', '개인정보동의여부', '개인정보제3자제공동의']
CONSENT_LABEL = {'yes': '예', 'no': '아니오'}
# 학생 1명 1줄 명단에서 신청과 무관한 칸 — 이름·학번·대학·학과·현재 학년·현재 학적·휴대전화·EMAIL·성별.
DISTINCT_STUDENT_COLUMNS = {EXPORT_HEADER.index(h) for h in
                            ('이름', '학번', '대학', '학과', '학년(현재기준)', '학적/구분(현재기준)', '휴대전화', 'EMAIL', '성별')}


class StudentExportBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    programIds: list[str] = Field(min_length=1, max_length=100000)
    # 비어 있으면 취소까지 포함한 모든 학생이다.
    statuses: list[str] = Field(default_factory=list, max_length=len(STUDENT_STATES))
    # 학생 1명 1줄(통계 「수료인원(순인원)」 명단). 신청마다 다른 칸은 한 칸에 줄바꿈으로 나란히 적는다.
    distinct: bool = False

    @model_validator(mode='after')
    def known_statuses(self):
        if set(self.statuses) - set(STUDENT_STATES):
            raise ValueError('학생상태 코드를 확인해 주세요.')
        return self


def export_period(row):
    def moment(day, clock):
        return ' '.join(part for part in (day and day.strftime('%Y.%m.%d'), clock and clock.strftime('%H:%M')) if part)
    start, end = moment(row['run_start'], row['run_start_time']), moment(row['run_end'], row['run_end_time'])
    return f'{start} ~ {end}' if start or end else ''


def export_state(row, labels):
    if row['cancelled_at'] or row['selection_code'] == 'CANCELLED':
        return labels['PROGRAM_SELECTION', 'CANCELLED']
    if not row['outcome_code']:
        return labels['PROGRAM_SELECTION', row['selection_code']]
    label = labels['PROGRAM_OUTCOME', row['outcome_code']]
    return f"{label}(벌점{row['absence_points']}점)" if row['absence_points'] else label


def export_row(number, row, labels):
    snapshot, consents = row['snapshot'] or {}, row['consents'] or {}
    answers = snapshot.get('applicationAnswers') or []
    return [number, row['title'], row['round_no'], export_period(row),
            snapshot.get('studentName') or row['name'], snapshot.get('studentNo') or row['student_no'],
            row['college_name'] or '', snapshot.get('studentMajor') or row['major_label'] or '',
            # 스냅샷이 없는 옛 신청은 현재값으로 채운다.
            snapshot.get('grade') or row['grade'] or '', snapshot.get('studentStatus') or row['student_status'],
            row['grade'] or '', row['student_status'], row['mobile'] or '', row['email'] or '',
            export_state(row, labels), row['applied_at'].astimezone(SEOUL).strftime('%Y.%m.%d %H:%M'),
            # 학사 성별 원값: '0' 남 · 그 외 여 · 없음은 빈칸.
            ('남' if row['sex_code'] == '0' else '여') if row['sex_code'] else '',
            'Y' if any(answer.get('files') for answer in answers) else 'N',
            row['motive'] or '', row['apply_path'] or '',
            CONSENT_LABEL.get(consents.get('agreeCollect'), ''), CONSENT_LABEL.get(consents.get('agree3rd') or next(
                (a.get('value') for a in answers if (a.get('question') or {}).get('type') == 'THIRD_PARTY'), None), '')]


@router.post('/programs/export')
def export_students(body: StudentExportBody, user=Depends(principal, scope='function'),
                    conn=Depends(connection, scope='function')):
    """프로그램 관리의 학생 명단. 연락처가 들어 있어 목록 응답에 싣지 않고, 그 메뉴를 가진 상담사에게만 내준다.
    메뉴만 보면 관리자가 교수에게 메뉴를 열었을 때 담당 범위 없이 전 학생 명단이 나간다."""
    uid = user['intg_uid']
    if not is_counselor(user) or not conn.execute(MENU_PREDICATE, ('programs.1', uid, uid)).fetchone()['ok']:
        raise HTTPException(403, '프로그램 관리 권한이 없습니다.')
    labels = {(r['group_code'], r['code']): r['label'] for r in conn.execute(
        "SELECT group_code,code,label FROM dc.code_item WHERE group_code IN ('PROGRAM_SELECTION','PROGRAM_OUTCOME')").fetchall()}
    states = ' OR '.join(f'({STUDENT_STATES[code]})' for code in dict.fromkeys(body.statuses)) or 'true'
    ids = list(dict.fromkeys(body.programIds))
    with conn.cursor(name='program_student_export') as cursor:
        # 운영기간은 신청한 차수의 것이다. 시각은 차수에 비어 있어도 1차 값으로 메우지 않는다.
        cursor.execute(f'''SELECT a.student_uid,g.title,a.round_no,a.snapshot,a.consents,a.motive,a.apply_path,a.applied_at,
          a.cancelled_at,a.selection_code,a.outcome_code,a.absence_points,p.name,s.student_no,s.major_label,
          COALESCE(h.grade,s.grade) AS grade,COALESCE(h.status,s.detail->>'enrollmentStatus','재학') AS student_status,
          d.college_name,x.sex_code,
          COALESCE(x.mobile,s.detail->>'phone') AS mobile,COALESCE(x.email,s.detail->>'email') AS email,
          COALESCE(r.run_start,g.run_start) AS run_start,COALESCE(r.run_end,g.run_end) AS run_end,
          CASE WHEN r.program_id IS NULL THEN g.run_start_time ELSE r.run_start_time END AS run_start_time,
          CASE WHEN r.program_id IS NULL THEN g.run_end_time ELSE r.run_end_time END AS run_end_time
          FROM unnest(%s::text[]) WITH ORDINALITY o(id,ord) JOIN dc.program_apply a ON a.program_id=o.id
          JOIN dc.program g ON g.id=a.program_id
          JOIN dc.person p ON p.intg_uid=a.student_uid JOIN dc.student s ON s.intg_uid=a.student_uid
          LEFT JOIN dc.program_round r ON r.program_id=a.program_id AND r.round_no=a.round_no
          LEFT JOIN dc.department d ON (d.college_code,d.dept_code)=(s.college_code,s.dept_code)
          LEFT JOIN dc.academic_student_details x ON x.intg_uid=a.student_uid
          LEFT JOIN LATERAL ({ACADEMIC_NOW} WHERE a.intg_uid=s.intg_uid LIMIT 1) h ON true
          WHERE {states} ORDER BY o.ord,a.round_no,a.applied_at,a.student_uid''', (ids,))

        def rows():
            nonlocal total
            for total, row in enumerate(cursor, start=1):
                yield export_row(total, row, labels)

        def distinct_rows():
            # 학생별로 모은다(처음 나온 순서). 학생 칸은 첫 신청 값, 신청 칸은 신청 순서대로 줄바꿈으로 잇는다.
            nonlocal total
            grouped = {}
            for row in cursor:
                grouped.setdefault(row['student_uid'], []).append(export_row(0, row, labels))
            for total, applications in enumerate(grouped.values(), start=1):
                first = applications[0]
                yield [total, *(first[i] if i in DISTINCT_STUDENT_COLUMNS else
                                '\n'.join(str(app[i]) for app in applications) for i in range(1, len(first)))]
        total = 0
        output = workbook_sheets([(EXPORT_TITLE, EXPORT_HEADER, distinct_rows() if body.distinct else rows(), EXPORT_TITLE)])
    # 연락처가 든 명단이라 누가 언제 받았는지 남긴다. 학번·연락처는 넣지 않는다.
    audit(conn, user, 'program_student_export', 'students', None,
          {'programCount': len(ids), 'statuses': body.statuses, 'distinct': body.distinct, 'rowCount': total}, '학생 명단 엑셀 다운로드')

    def chunks():
        try:
            while chunk := output.read(64*1024):
                yield chunk
        finally:
            output.close()
    return StreamingResponse(chunks(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': "attachment; filename*=UTF-8''"+quote('비교과_관리_학생.xlsx'), 'Cache-Control': 'no-store'})


@router.get('/programs/{program_id}')
def program_detail(program_id: str, user=Depends(principal, scope='function'),
                   conn=Depends(connection, scope='function')):
    row = get_program(conn, program_id)
    require_published(row, user)
    return full_dto(conn, user, row)


@router.get('/programs/{program_id}/image')
def program_image(program_id: str, user=Depends(principal, scope='function'),
                  conn=Depends(connection, scope='function')):
    row = conn.execute('SELECT image,notice_at FROM dc.program WHERE id=%s', (program_id,)).fetchone()
    if not row:
        raise HTTPException(404, '프로그램을 찾을 수 없습니다.')
    require_published(row, user)
    match = IMAGE_DATA.fullmatch(row['image'] or '')
    if not match:
        raise HTTPException(404, '이미지가 없습니다.')
    # 주소에 프로그램 버전이 붙어 있어 내용이 바뀌면 주소도 바뀐다 → 오래 캐시해도 된다.
    return Response(base64.b64decode(match[2]), media_type='image/' + match[1].lower(),
                    headers={'Cache-Control': 'private, max-age=31536000, immutable', 'X-Content-Type-Options': 'nosniff'})


def full_dto(conn, user, row):
    pid = [row['id']]
    return program_dto(row, applicants_of(conn, user, pid)[row['id']], attachments_of(conn, pid)[row['id']],
                       managers_of(conn, pid)[row['id']], rounds_of(conn, pid)[row['id']])


def survey_response_locks(conn, program_id):
    # 신청자 조회 권한에 따른 일부 목록이 아닌 전체 응답의 존재 여부로 판정한다.
    return conn.execute('''SELECT
      EXISTS(SELECT 1 FROM dc.survey_response WHERE program_id=%s AND phase IN ('PRE','POST')) AS competency,
      EXISTS(SELECT 1 FROM dc.survey_response WHERE program_id=%s AND phase='SATISFACTION') AS satisfaction''',
      (program_id, program_id)).fetchone()


@router.get('/programs/{program_id}/survey-locks')
def program_survey_locks(program_id: str, user=Depends(principal, scope='function'),
                         conn=Depends(connection, scope='function')):
    require_staff(user)
    get_program(conn, program_id)
    return survey_response_locks(conn, program_id)


def check_periods(*periods):
    """접수·운영 기간 — (시작일, 종료일, 시작시각, 종료시각) 묶음마다 같은 규칙을 본다."""
    for start, end, start_time, end_time in periods:
        if any(value is not None and value.tzinfo is not None for value in (start_time, end_time)):
            raise ValueError('접수·운영 시간은 한국 시간으로 입력해 주세요.')
        if (start_time and not start) or (end_time and not end):
            raise ValueError('시간과 날짜를 함께 입력해 주세요.')
        if start == end and start_time and end_time and start_time > end_time:
            raise ValueError('종료 시각은 시작 시각 이후여야 합니다.')


class RoundBody(BaseModel):
    """2차부터의 차수 1건. 읽기 전용 DTO 칸(applyCount·createdBy 등)을 그대로 돌려보내도 무시한다."""
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    round: int = Field(ge=2, le=999)
    startDate: date
    endDate: date
    startTime: time | None = None
    endTime: time | None = None
    runStartDate: date | None = None
    runEndDate: date | None = None
    runStartTime: time | None = None
    runEndTime: time | None = None
    location: str = Field(default='', max_length=200)
    capacity: int = Field(ge=0, le=100000)
    selectionCapacity: int | None = Field(default=None, ge=0, le=100000)
    selectionMethod: str = Field(default='REVIEW', pattern='^(REVIEW|FIRST_COME)$')

    @model_validator(mode='after')
    def consistent(self):
        label = f'{self.round}차'
        if self.selectionCapacity is not None and self.selectionCapacity > self.capacity:
            raise ValueError(f'{label} 선발 인원은 모집 인원을 초과할 수 없습니다.')
        if self.endDate < self.startDate:
            raise ValueError(f'{label} 신청 마감일은 시작일 이후여야 합니다.')
        if self.runEndDate and self.runStartDate and self.runEndDate < self.runStartDate:
            raise ValueError(f'{label} 운영 종료일은 시작일 이후여야 합니다.')
        check_periods((self.startDate, self.endDate, self.startTime, self.endTime),
                      (self.runStartDate, self.runEndDate, self.runStartTime, self.runEndTime))
        return self


class ProgramBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    desc: str = Field(default='', max_length=2000)
    detail: str | None = Field(default=None, max_length=2000000)
    category: str = Field(min_length=1, max_length=64)
    middleCategory: str | None = Field(default=None, max_length=64)
    targetStatuses: list[str] = Field(default_factory=list, max_length=30)
    targetGrades: list[str] = Field(default_factory=list, max_length=30)
    status: str = Field(default='RECRUITING', pattern='^(RECRUITING|CLOSED|ENDED)$')
    careTypes: list[str] = Field(default_factory=list, max_length=6)
    roadmapEntry: str = Field(default='NONE', pattern='^(NONE|RECOMMEND|REQUIRED)$')
    startDate: date | None = None
    endDate: date | None = None
    runStartDate: date | None = None
    runEndDate: date | None = None
    sessions: int = Field(default=1, ge=1, le=999)
    manager: str = Field(default='', max_length=5000)
    managerIds: list[str] | None = Field(default=None, max_length=50)
    # 담당자별 연락처(id → 번호). 생략하면 저장된 번호를 유지한다.
    managerPhones: dict[str, str] | None = Field(default=None, max_length=50)
    # Read-only DTO field accepted for compatibility with existing full-object updates.
    managers: list[dict] = Field(default_factory=list, max_length=50, exclude=True)
    fiscalYear: str = Field(default='', max_length=10)
    capacity: int = Field(ge=0, le=100000)
    selectionMethod: str = Field(default='REVIEW', pattern='^(REVIEW|FIRST_COME)$')
    selectionCapacity: int | None = Field(default=None, ge=0, le=100000)
    image: str | None = Field(default=None, max_length=2000000)
    location: str = Field(default='', max_length=200)
    pinned: bool = False
    satisfactionSurvey: bool = False
    competencySurvey: bool = False
    competencyFormId: int | None = Field(default=None, gt=0)
    satisfactionFormId: int | None = Field(default=None, gt=0)
    competencyAreas: list[str] = Field(default_factory=list, max_length=100)
    includeInStats: bool = True
    certificateIssued: bool = True
    completionHours: float | None = Field(default=None, ge=0, le=9999)
    noticeAt: datetime | None = None
    startTime: time | None = None
    endTime: time | None = None
    runStartTime: time | None = None
    runEndTime: time | None = None
    applicationQuestions: list[ApplicationQuestion] = Field(default_factory=list, max_length=30)
    attachmentFileIds: list[str] | None = Field(default=None, max_length=20)
    # Read-only DTO field accepted for compatibility with existing full-object updates.
    attachments: list[dict] = Field(default_factory=list, max_length=20, exclude=True)
    # 2차부터의 차수. 생략하면 저장된 차수를 유지한다(옛 클라이언트). 총회차는 1 + 차수 수로 서버가 맞춘다.
    rounds: list[RoundBody] | None = Field(default=None, max_length=998)

    @model_validator(mode='after')
    def consistent(self):
        if self.selectionCapacity is not None and self.selectionCapacity > self.capacity:
            raise ValueError('선발 인원은 모집 인원을 초과할 수 없습니다.')
        if self.noticeAt is not None and self.noticeAt.tzinfo is None:
            raise ValueError('공고일시에는 시간대가 필요합니다.')
        check_periods((self.startDate, self.endDate, self.startTime, self.endTime),
                      (self.runStartDate, self.runEndDate, self.runStartTime, self.runEndTime))
        if self.rounds is not None and len({r.round for r in self.rounds}) != len(self.rounds):
            raise ValueError('차수 번호가 중복되었습니다.')
        if len({q.id for q in self.applicationQuestions}) != len(self.applicationQuestions):
            raise ValueError('질문 ID가 중복되었습니다.')
        self.desc = clean_html(self.desc) if '<' in self.desc else self.desc
        if self.detail is not None:
            self.detail = clean_html(self.detail)
        if self.image:
            self.image = safe_image_url(self.image)
        if self.endDate and self.startDate and self.endDate < self.startDate:
            raise ValueError('신청 마감일은 시작일 이후여야 합니다.')
        if self.runEndDate and self.runStartDate and self.runEndDate < self.runStartDate:
            raise ValueError('운영 종료일은 시작일 이후여야 합니다.')
        if set(self.careTypes) - {'T1', 'T2', 'T3', 'T4', 'T5', 'T6'}:
            raise ValueError('학생 유형 코드를 확인해 주세요.')
        if self.roadmapEntry != 'NONE' and not self.careTypes:
            raise ValueError('로드맵에 편입하려면 대상 유형을 선택해야 합니다.')
        return self


class ProgramUpdate(ProgramBody):
    expectedVersion: int = Field(ge=1)


def program_values(body: ProgramBody):
    return (body.title, body.desc, body.detail, body.category, body.status, body.startDate, body.endDate,
            body.runStartDate, body.runEndDate, body.sessions, body.manager, body.fiscalYear, body.location,
            body.image, body.capacity, body.pinned, body.roadmapEntry, body.careTypes, body.satisfactionSurvey,
            body.competencySurvey, body.competencyAreas, body.includeInStats,
            body.middleCategory, body.targetStatuses, body.targetGrades, body.noticeAt,
            body.startTime, body.endTime, body.runStartTime, body.runEndTime,
            Jsonb([q.model_dump() for q in body.applicationQuestions]),body.selectionMethod,body.selectionCapacity,
            body.certificateIssued, body.completionHours)


def check_category(conn, code):
    if not conn.execute("SELECT 1 FROM dc.code_item WHERE group_code='PROGRAM_CATEGORY' AND code=%s AND is_active",
                        (code,)).fetchone():
        raise HTTPException(422, '사용 가능한 비교과 분류를 선택해 주세요.')


def check_program_options(conn, body, before=None):
    for field, column, group, label in (
        ('category', 'category_code', 'PROGRAM_CATEGORY', '대분류'),
        ('middleCategory', 'middle_category_code', 'PROGRAM_MIDDLE_CATEGORY', '중분류'),
        ('targetStatuses', 'target_statuses', 'PROGRAM_TARGET_STATUS', '참가대상 구분'),
        ('targetGrades', 'target_grades', 'PROGRAM_TARGET_GRADE', '참가대상 학년'),
    ):
        value = getattr(body, field)
        codes = value if isinstance(value, list) else [value] if value else []
        old = before[column] if before else []
        old_codes = old if isinstance(old, list) else [old] if old else []
        for code in codes:
            row = conn.execute('SELECT is_active FROM dc.code_item WHERE group_code=%s AND code=%s',
                               (group, code)).fetchone()
            if not row or (not row['is_active'] and code not in old_codes):
                raise HTTPException(422, f'사용 가능한 {label} 코드를 선택해 주세요.')


def check_competency_areas(conn, body, before=None, form_id=None):
    """역량 영역은 그 프로그램이 붙잡은 설문지가 담은 영역이어야 한다.
    이미 골라 둔 코드는 통과시킨다 — 설문지 밖 영역을 가진 옛 프로그램이 저장만 해도 막히면 안 된다."""
    if form_id is None:
        form_id = before['competency_form_id'] if before else current_form_id(conn, 'COMPETENCY')
    old_codes = list(before['competency_areas']) if before else []
    # 사전 응답이 들어온 뒤 영역을 바꾸면 사전·사후 짝이 깨져 향상률이 왜곡된다. 그때부터 고정이다.
    if before and set(body.competencyAreas) != set(old_codes) and conn.execute(
            "SELECT 1 FROM dc.survey_response WHERE program_id=%s AND phase IN ('PRE','POST') LIMIT 1",
            (before['id'],)).fetchone():
        raise HTTPException(422, '역량 조사 응답이 있어 조사 영역을 바꿀 수 없습니다.')
    for code in body.competencyAreas:
        if code in old_codes and before and form_id == before['competency_form_id']:
            continue
        if not conn.execute('SELECT 1 FROM dc.survey_form_area WHERE form_id=%s AND area_code=%s',
                            (form_id, code)).fetchone():
            raise HTTPException(422, '게시된 설문지에 있는 영역만 선택할 수 있습니다.')


def selected_form_id(conn, body, kind, before=None):
    field, column, enabled = (
        ('competencyFormId', 'competency_form_id', body.competencySurvey) if kind == 'COMPETENCY'
        else ('satisfactionFormId', 'satisfaction_form_id', body.satisfactionSurvey))
    # 구버전 클라이언트가 필드를 생략하면 기존 고정본(신규는 최신 게시본)을 유지한다.
    form_id = (getattr(body, field) if field in body.model_fields_set
               else before[column] if before else current_form_id(conn, kind))
    if form_id is None:
        if enabled:
            raise HTTPException(422, '실시할 조사의 게시된 설문 버전을 선택해 주세요.')
        return None
    if not conn.execute("SELECT 1 FROM dc.survey_form WHERE id=%s AND kind=%s AND status='PUBLISHED'",
                        (form_id, kind)).fetchone():
        raise HTTPException(422, '조사 종류에 맞는 게시된 설문 버전을 선택해 주세요.')
    return form_id


@router.post('/programs', status_code=201)
def create_program(body: ProgramBody, user=Depends(principal, scope='function'),
                   conn=Depends(connection, scope='function')):
    require_staff(user)
    managers = with_phones(conn, body, resolve_managers(conn, body))
    if managers:
        body.manager = ', '.join(row['name'] for row in managers)
    check_program_options(conn, body)
    pins = [selected_form_id(conn, body, kind) for kind in ('COMPETENCY', 'SATISFACTION')]
    check_competency_areas(conn, body, form_id=pins[0])
    # 개설은 여러 학생의 계획을 한 번에 건드린다 → lifecycle 을 exclusive 로 먼저 잡는다.
    # sync_roadmap 안에서 뒤늦게 잡으면 기존 호출부의 program 락과 역전된다.
    lifecycle_lock(conn, exclusive=True)
    body.sessions = 1 + len(body.rounds or [])
    body.image = stored_image(conn, body.image)
    # 선택한 게시본을 저장한다. 이후 최신 버전이 게시되어도 자동으로 바뀌지 않는다.
    columns = ['id', *WRITABLE.split(','), *PIN_COLUMNS.split(','), 'created_by', 'updated_by']
    row = conn.execute(f'''INSERT INTO dc.program({",".join(columns)})
      VALUES({",".join(["%s"] * len(columns))}) RETURNING {PROGRAM_COLUMNS}''',
      ('prog_' + uuid4().hex[:12], *program_values(body), *pins, user['intg_uid'], user['intg_uid'])).fetchone()
    program_expiry(row)
    enroll_program(conn, user, row)
    sync_attachments(conn, user, row['id'], body.attachmentFileIds)
    sync_managers(conn, row['id'], managers)
    sync_rounds(conn, user, row, body.rounds or [])
    return full_dto(conn, user, row)


@router.put('/programs/{program_id}')
def update_program(program_id: str, body: ProgramUpdate, user=Depends(principal, scope='function'),
                   conn=Depends(connection, scope='function')):
    require_staff(user)
    lifecycle_lock(conn, exclusive=True)
    before = get_program(conn, program_id, lock=True)
    # A client predating these fields must not silently erase saved notice/question data.
    for field, column in (('noticeAt', 'notice_at'), ('startTime', 'apply_start_time'),
                          ('endTime', 'apply_end_time'), ('selectionMethod', 'selection_method'),
                          ('selectionCapacity', 'selection_capacity'), ('runStartTime', 'run_start_time'),
                          ('runEndTime', 'run_end_time'), ('applicationQuestions', 'application_questions'),
                          ('certificateIssued', 'certificate_issued'), ('completionHours', 'completion_hours')):
        if field not in body.model_fields_set:
            value = before[column]
            setattr(body, field, [ApplicationQuestion(**q) for q in value] if field == 'applicationQuestions' else value)
    try:
        body.consistent()
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    check_program_options(conn, body, before)
    if before['version'] != body.expectedVersion:
        raise HTTPException(409, '다른 담당자가 변경했습니다. 새로 조회한 뒤 수정하세요.')
    managers = with_phones(conn, body, resolve_managers(conn, body, before), before)
    if managers:
        body.manager = ', '.join(row['name'] for row in managers)
    pins = [selected_form_id(conn, body, kind, before) for kind in ('COMPETENCY', 'SATISFACTION')]
    if pins != [before['competency_form_id'], before['satisfaction_form_id']]:
        # 제출도 같은 program 행을 FOR UPDATE로 잠근다. 잠금 획득 뒤 응답을 다시 검사한다.
        locks = survey_response_locks(conn, program_id)
        for index, (key, column) in enumerate((('competency', 'competency_form_id'), ('satisfaction', 'satisfaction_form_id'))):
            if locks[key] and pins[index] != before[column]:
                raise HTTPException(422, '이미 응답이 있어 해당 조사의 설문 버전을 바꿀 수 없습니다.')
    check_competency_areas(conn, body, before, form_id=pins[0])
    # 이미 학생 계획에 붙어 있는 프로그램의 **편입 조건**은 바꾸지 않는다. 소급 삭제·소급 완료·
    # 유형 승급 시 회수의 규칙이 아직 없기 때문이다. apply_end 를 함께 막는 이유는
    # 그것이 추천 칸의 만료 그 자체이기 때문이다. 생성·선택 칸(BASE)은 세지 않는다 — 그 만료는
    # roadmap.sync_program_hold 가 마감을 따라가므로 마감 연장을 막을 이유가 없다(0034 §3-5, 아래 sync_program_hold).
    if auto_linked_cells(conn, program_id) and (
            before['roadmap_entry'] != body.roadmapEntry
            or sorted(before['care_types']) != sorted(body.careTypes)
            or before['apply_end'] != body.endDate):
        raise HTTPException(409, '이미 로드맵에 편입된 프로그램의 편입 조건·마감일은 바꿀 수 없습니다.')
    # 공고 행의 인원·방식은 1차 것이다. 다른 차수의 선발자는 그 차수 정원으로 따로 센다.
    selected = round_count(conn, program_id, 1, 'SELECTED')
    if (body.selectionCapacity if body.selectionCapacity is not None else body.capacity) < selected:
        raise HTTPException(422, f'이미 선발된 {selected}명보다 적은 정원으로 줄일 수 없습니다.')
    body.sessions = 1 + (len(body.rounds) if body.rounds is not None else conn.execute(
        'SELECT count(*) AS n FROM dc.program_round WHERE program_id=%s', (program_id,)).fetchone()['n'])
    body.image = stored_image(conn, body.image)
    assignments = ','.join(f'{column}=%s' for column in WRITABLE.split(','))
    row = conn.execute(f'''UPDATE dc.program SET {assignments},competency_form_id=%s,satisfaction_form_id=%s,
      version=version+1,updated_at=now(),updated_by=%s
      WHERE id=%s RETURNING {PROGRAM_COLUMNS}''',
      (*program_values(body), *pins, user['intg_uid'], program_id)).fetchone()
    program_expiry(row)
    enroll_program(conn, user, row)
    sync_attachments(conn, user, program_id, body.attachmentFileIds)
    sync_managers(conn, program_id, managers)
    # 저장하지 않았던 예전 선착순 선택은 복구할 수 없다. 관리자가 명시적으로 방식을
    # 바꾼 때만 기존 대기를 신청 순으로 선발한다. 일반 수정은 수동 결정을 되돌리지 않는다.
    if before['selection_method'] != 'FIRST_COME' and row['selection_method'] == 'FIRST_COME':
        select_waiting(conn, user, round_of(conn, row, 1))
    if body.rounds is not None:
        sync_rounds(conn, user, row, body.rounds)
    # 0034 §3-5 — 공고·차수 마감이 바뀌면 이 프로그램의 생성·선택 칸(BASE) 만료가 따라간다. AUTO 칸은 위에서 409 로 막는다.
    sync_program_hold(conn, user, None, program_id)
    return full_dto(conn, user, row)


def certificate_dto(row):
    return {'number': f"{row['cert_year']}-{row['cert_seq']}", 'issuedAt': row['issued_at'], **row['snapshot']}


@router.post('/programs/{program_id}/certificates/{student_id}')
def issue_certificate(program_id: str, student_id: str, user=Depends(principal, scope='function'),
                      conn=Depends(connection, scope='function')):
    """참여인증서 — 수료자만. 처음 받을 때 그 해의 다음 번호를 1회 매기고 발급 시점 내용을 남긴다(205).
    다시 받으면 같은 번호·같은 내용이다. PDF 는 화면이 이 값으로 그린다."""
    student = student_access(conn, user, student_id)
    if user['kind'] != 'STUDENT':
        require_staff(user)
    saved = conn.execute('SELECT * FROM dc.program_certificate WHERE program_id=%s AND student_uid=%s',
                         (program_id, student['intg_uid'])).fetchone()
    if saved:
        return certificate_dto(saved)
    program = get_program(conn, program_id)
    apply = conn.execute('SELECT * FROM dc.program_apply WHERE program_id=%s AND student_uid=%s',
                         (program_id, student['intg_uid'])).fetchone()
    if not apply or apply['cancelled_at'] or apply['outcome_code'] != 'COMPLETED':
        raise HTTPException(409, '수료한 학생만 참여인증서를 받을 수 있습니다.')
    if not program['certificate_issued']:
        raise HTTPException(409, '인증서를 발급하지 않는 프로그램입니다.')
    target = round_of(conn, program, apply['round_no'])
    sessions = conn.execute('SELECT count(*) AS n FROM dc.program_round WHERE program_id=%s', (program_id,)).fetchone()['n']
    snap = apply['snapshot'] or {}
    period = lambda d: d.isoformat() if d else ''
    snapshot = {
        # 다회차 공고는 현행 증서처럼 제목 뒤에 회차를 붙인다.
        'programTitle': program['title'] + (f" ({apply['round_no']}회차)" if sessions else ''),
        'runStart': period(target['run_start']), 'runEnd': period(target['run_end']),
        'studentName': snap.get('studentName') or student['name'],
        'studentMajor': snap.get('studentMajor') or student['major_label'] or '',
        'studentNo': snap.get('studentNo') or student['student_no'] or '',
        'completionHours': float(program['completion_hours']) if program['completion_hours'] is not None else None,
    }
    year = datetime.now(SEOUL).year
    conn.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (f'program_certificate:{year}',))
    seq = conn.execute('SELECT COALESCE(max(cert_seq),0)+1 AS n FROM dc.program_certificate WHERE cert_year=%s',
                       (year,)).fetchone()['n']
    row = conn.execute('''INSERT INTO dc.program_certificate(program_id,student_uid,cert_year,cert_seq,issued_by,snapshot)
      VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT (program_id,student_uid) DO NOTHING RETURNING *''',
      (program_id, student['intg_uid'], year, seq, user['intg_uid'], Jsonb(snapshot))).fetchone()
    # 같은 학생의 동시 요청이 먼저 넣었으면 그 행을 돌려준다.
    return certificate_dto(row or conn.execute('SELECT * FROM dc.program_certificate WHERE program_id=%s AND student_uid=%s',
                                               (program_id, student['intg_uid'])).fetchone())


@router.delete('/programs/{program_id}', status_code=204)
def delete_program(program_id: str, user=Depends(principal, scope='function'),
                   conn=Depends(connection, scope='function')):
    require_staff(user)
    lifecycle_lock(conn, exclusive=True)
    get_program(conn, program_id, lock=True)
    # 이수·수료 이력이 붙은 프로그램은 지우지 않는다. 통계와 로드맵 근거가 사라진다.
    if conn.execute('SELECT 1 FROM dc.program_apply WHERE program_id=%s AND outcome_code IS NOT NULL',
                    (program_id,)).fetchone():
        raise HTTPException(409, '이수 결과가 있는 프로그램은 삭제할 수 없습니다. 상태를 종료로 바꾸세요.')
    # roadmap_item.program_id FK 가 걸린 칸이 있으면 DELETE 가 IntegrityError 로 500 이 됐다.
    if linked_cells(conn, program_id):
        raise HTTPException(409, {'code': 'PROGRAM_IN_ROADMAP',
                                  'message': '로드맵에 편입된 프로그램은 삭제할 수 없습니다.'})
    # Preserve referenced history instead of allowing a FK failure to become a 500.
    for table in ('survey_response', 'program_wishlist', 'core_competency_allocation'):
        if conn.execute(f'SELECT 1 FROM dc.{table} WHERE program_id=%s LIMIT 1', (program_id,)).fetchone():
            raise HTTPException(409, '설문·관심 등록·역량 배점 이력이 있는 프로그램은 삭제할 수 없습니다.')
    sync_attachments(conn, user, program_id, [])
    conn.execute("""UPDATE dc.file_object SET state='DELETED',deleted_at=now(),deleted_by=%s
      WHERE owner_kind='PROGRAM_APPLICATION' AND state='READY' AND owner_id IN
      (SELECT program_id || ':' || student_uid FROM dc.program_apply WHERE program_id=%s)""",
      (user['intg_uid'], program_id))
    conn.execute('DELETE FROM dc.program_apply WHERE program_id=%s', (program_id,))
    conn.execute('DELETE FROM dc.program WHERE id=%s', (program_id,))


# ── 신청 ────────────────────────────────────────────────────────────────

def record(conn, user, program_id, student_uid, action, before, after, reason=''):
    conn.execute('''INSERT INTO dc.program_apply_event(program_id,student_uid,action,before_value,after_value,
      reason,changed_by) VALUES(%s,%s,%s,%s,%s,%s,%s)''',
      (program_id, student_uid, action, Jsonb(jsonable_encoder(before)) if before else None,
       Jsonb(jsonable_encoder(after)), reason, user['intg_uid']))


SURVEY_NOTICE = {
    'PRE': ('선발 축하드립니다 — 사전 역량 진단을 진행해 주세요', '프로그램 시작 전까지 사전 역량 진단 설문에 응답해야 사후 결과와 비교할 수 있습니다.'),
    'POST': ('수료 확인 — 사후 역량 진단을 진행해 주세요', '수료가 확정되었습니다. 사후 역량 진단 설문에 응답해 주세요.'),
    'SATISFACTION': ('수료 확인 — 만족도 조사를 진행해 주세요', '프로그램 만족도 조사에 응답해 주세요.'),
}


def notify_survey(conn, program, student_uid, phase):
    """조사 창이 열리는 사건(선발·수료)에 학생 알림 1건. 같은 학생·프로그램·단계는 한 번만(UNIQUE)."""
    if phase == 'SATISFACTION':
        if not program['satisfaction_survey'] or not conn.execute('''SELECT 1 FROM dc.code_item a
          JOIN dc.code_item i ON i.group_code='SURVEY_ITEM' AND i.payload->>'areaKey'=a.code AND i.is_active
          WHERE a.group_code='SURVEY_AREA' AND a.is_active AND a.payload->>'group'='SATISFACTION' LIMIT 1''').fetchone():
            return
    elif not program['competency_survey'] or not program['competency_areas']:
        return
    title, body = SURVEY_NOTICE[phase]
    conn.execute('''INSERT INTO dc.notification(recipient_uid,source_kind,source_id,tone,title,body,route)
      VALUES(%s,'PROGRAM_SURVEY',%s,'program',%s,%s,%s) ON CONFLICT DO NOTHING''',
      (student_uid, f"{program['id']}:{phase}", f"[{program['title']}] {title}", body,
       f"/program/{program['id']}/survey/{phase}"))


def get_application(conn, program_id, student_uid, lock=True):
    # 잠금 대상이 흐려지지 않게 집계 뷰는 조인하지 않는다(벌점은 목록 DTO 가 싣는다).
    row = conn.execute('''SELECT a.*,p.alias,p.name,s.major_label FROM dc.program_apply a
      JOIN dc.person p ON p.intg_uid=a.student_uid JOIN dc.student s ON s.intg_uid=a.student_uid
      WHERE a.program_id=%s AND a.student_uid=%s''' + (' FOR UPDATE OF a' if lock else ''),
      (program_id, student_uid)).fetchone()
    if not row:
        raise HTTPException(404, '신청 내역을 찾을 수 없습니다.')
    return row


def selection_limit(program):
    return program['selection_capacity'] if program['selection_capacity'] is not None else program['capacity']


def change_selection(conn, user, program, before, selection, reason=''):
    """수동·자동 선발의 이력·시각·사전 설문 알림을 같은 트랜잭션에서 처리한다.

    호출자는 program 행 잠금 아래에서 정원을 확인해야 한다.
    """
    if before['outcome_code'] and selection != 'SELECTED':
        raise HTTPException(409, '이수 결과가 있는 신청은 선발을 해제할 수 없습니다. 결과를 먼저 되돌리세요.')
    row = conn.execute('''UPDATE dc.program_apply SET selection_code=%s,
      selected_at=CASE WHEN %s='SELECTED' THEN COALESCE(selected_at,now()) ELSE NULL END,
      version=version+1,updated_at=now(),updated_by=%s WHERE program_id=%s AND student_uid=%s RETURNING *''',
      (selection, selection, user['intg_uid'], program['id'], before['student_uid'])).fetchone()
    after = applicant_dto({**row, 'alias': before['alias'], 'name': before['name'],
                           'major_label': before['major_label']})
    record(conn, user, program['id'], before['student_uid'], 'SELECTION', applicant_dto(before), after, reason)
    # 0034 §3-5 — 탈락·취소면 생성 칸의 만료를 되살리고, 다시 활성이면 보류한다(호출자가 program 행을 잠갔다).
    sync_program_hold(conn, user, before['student_uid'], program['id'])
    if selection == 'SELECTED':
        notify_survey(conn, program, before['student_uid'], 'PRE')
    return after


ROUND_FIELDS = ('apply_start', 'apply_start_time', 'apply_end', 'apply_end_time', 'run_start', 'run_start_time',
                'run_end', 'run_end_time', 'location', 'capacity', 'selection_capacity', 'selection_method')


def round_of(conn, program, round_no):
    """신청·선발 판정에 쓰는 차수 — 1차는 공고 행, 2차부터는 program_round 값을 공고 위에 덮는다.
    제목·설문 설정 등 나머지는 공고 것을 그대로 쓴다(선발 알림·설문이 공고 단위다)."""
    if round_no == 1:
        return {**program, 'round_no': 1}
    row = conn.execute('SELECT * FROM dc.program_round WHERE program_id=%s AND round_no=%s',
                       (program['id'], round_no)).fetchone()
    if not row:
        raise HTTPException(404, f'{round_no}차를 찾을 수 없습니다.')
    return {**program, **{key: row[key] for key in ROUND_FIELDS}, 'round_no': round_no}


def round_count(conn, program_id, round_no, selection=None):
    """차수의 유효 신청 수(취소 제외). selection 을 주면 그 선발 상태만 센다 — program_application_counts 와 같은 기준."""
    return conn.execute('''SELECT count(*) AS n FROM dc.program_apply WHERE program_id=%s AND round_no=%s
      AND cancelled_at IS NULL AND selection_code<>'CANCELLED' AND (%s::text IS NULL OR selection_code=%s)''',
      (program_id, round_no, selection, selection)).fetchone()['n']


def sync_rounds(conn, user, program, rounds):
    """2차부터의 차수를 요청 목록으로 맞춘다. 호출자는 공고 행을 잠근다.
    신청자가 있는 차수는 지우지 않고, 선발자보다 적은 선발 정원으로 줄이지 않는다."""
    program_id = program['id']
    before = {row['round_no']: row for row in conn.execute(
        'SELECT * FROM dc.program_round WHERE program_id=%s FOR UPDATE', (program_id,)).fetchall()}
    wanted = {r.round: r for r in rounds}
    for round_no in sorted(set(before) - set(wanted)):
        if conn.execute('SELECT 1 FROM dc.program_apply WHERE program_id=%s AND round_no=%s LIMIT 1',
                        (program_id, round_no)).fetchone():
            raise HTTPException(409, f'{round_no}차에 신청자가 있어 삭제할 수 없습니다.')
        conn.execute('DELETE FROM dc.program_round WHERE program_id=%s AND round_no=%s', (program_id, round_no))
    for round_no, r in sorted(wanted.items()):
        if round_no in before:
            selected = round_count(conn, program_id, round_no, 'SELECTED')
            if (r.selectionCapacity if r.selectionCapacity is not None else r.capacity) < selected:
                raise HTTPException(422, f'{round_no}차에 이미 선발된 {selected}명보다 적은 정원으로 줄일 수 없습니다.')
        values = (r.startDate, r.startTime, r.endDate, r.endTime, r.runStartDate, r.runStartTime,
                  r.runEndDate, r.runEndTime, r.location, r.capacity, r.selectionCapacity, r.selectionMethod)
        conn.execute(f'''INSERT INTO dc.program_round(program_id,round_no,{",".join(ROUND_FIELDS)},created_by)
          VALUES(%s,%s,{",".join(["%s"] * len(ROUND_FIELDS))},%s)
          ON CONFLICT(program_id,round_no) DO UPDATE SET
            {",".join(f"{key}=EXCLUDED.{key}" for key in ROUND_FIELDS)},updated_by=%s,updated_at=now()
          WHERE ({",".join(f"program_round.{key}" for key in ROUND_FIELDS)})
            IS DISTINCT FROM ({",".join(f"EXCLUDED.{key}" for key in ROUND_FIELDS)})''',
          (program_id, round_no, *values, user['intg_uid'], user['intg_uid']))
        # 1차와 같은 규칙 — 심사에서 선착순으로 명시적으로 바꾼 때만 그 차수의 기존 대기를 선발한다.
        if round_no in before and before[round_no]['selection_method'] != 'FIRST_COME' and r.selectionMethod == 'FIRST_COME':
            select_waiting(conn, user, round_of(conn, program, round_no))


def select_waiting(conn, user, program):
    """선착순 신청·방식 변경 시 그 차수의 기존 대기를 신청 순으로 편입한다.
    program 은 round_of() 가 만든 차수 값이다. 호출자는 공고 행을 잠근다."""
    round_no = program['round_no']
    remaining = max(0, selection_limit(program) - round_count(conn, program['id'], round_no, 'SELECTED'))
    if not remaining:
        return {}
    rows = conn.execute('''SELECT a.*,p.alias,p.name,s.major_label FROM dc.program_apply a
      JOIN dc.person p ON p.intg_uid=a.student_uid JOIN dc.student s ON s.intg_uid=a.student_uid
      WHERE a.program_id=%s AND a.round_no=%s AND a.selection_code='PENDING' AND a.cancelled_at IS NULL
        AND a.outcome_code IS NULL
      ORDER BY a.applied_at,a.student_uid LIMIT %s FOR UPDATE OF a''', (program['id'], round_no, remaining)).fetchall()
    return {before['student_uid']: change_selection(conn, user, program, before, 'SELECTED', '선착순 신청 순 자동 선발')
            for before in rows}


def insert_application(conn, user, program_id, student, round_no, path='', route_code=None, motive='',
                       consents=None, answers=(), reason=''):
    """신청 행과 APPLY 이력을 남긴다. 호출자가 공고 행을 잠그고 정원·중복을 판정한다."""
    # 학년·학적은 학사가 정본이다. 학사 행이 없는 픽스처 학생만 dc.student 로 대신한다.
    academic = conn.execute(ACADEMIC_NOW + ' WHERE a.intg_uid=%s LIMIT 1', (student['intg_uid'],)).fetchone() or {}
    snapshot = {'studentName': student['name'], 'studentMajor': student['major_label'],
                'studentNo': student['student_no'], 'grade': academic.get('grade') or student['grade'],
                'studentStatus': academic.get('status') or (student.get('detail') or {}).get('enrollmentStatus') or '재학',
                'path': path, 'routeCode': route_code, 'motive': motive, 'applicationAnswers': list(answers)}
    row = conn.execute('''INSERT INTO dc.program_apply(program_id,student_uid,applied_at,snapshot,apply_path,
      apply_route_code,motive,consents,updated_by,round_no) VALUES(%s,%s,now(),%s,%s,%s,%s,%s,%s,%s) RETURNING *''',
      (program_id, student['intg_uid'], Jsonb(snapshot), path, route_code, motive,
       Jsonb(consents or {}), user['intg_uid'], round_no)).fetchone()
    result = applicant_dto({**row, 'alias': student['alias'], 'name': student['name'],
                            'major_label': student['major_label']})
    record(conn, user, program_id, student['intg_uid'], 'APPLY', None, result, reason)
    # 0034 §3-5 — 신청한 학생의 생성 비교과 칸은 마감이 지나도 남는다(보류). 호출자가 program 행을 잠갔다.
    sync_program_hold(conn, user, student['intg_uid'], program_id)
    return result


class ApplyBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    studentId: str | None = None
    path: str = Field(default='', max_length=500)
    # 지원경로 — PROGRAM_APPLY_ROUTE 코드. 주면 라벨을 path 에도 남긴다(155).
    routeCode: str | None = Field(default=None, max_length=40)
    motive: str = Field(default='', max_length=2000)
    consents: dict = Field(default_factory=dict)
    answers: dict[str, str | list[str]] = Field(default_factory=dict, max_length=30)
    # 신청할 차수. 차수가 하나뿐인 공고는 1차다.
    round: int = Field(default=1, ge=1, le=999)


@router.post('/programs/{program_id}/applications', status_code=201)
def apply(program_id: str, body: ApplyBody, idempotency_key: str = Header(min_length=8, max_length=200),
          user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    route = 'POST /programs/applications'
    digest = hashlib.sha256((program_id + body.model_dump_json()).encode()).hexdigest()
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',
                 (user['intg_uid'] + route + idempotency_key,))
    saved = conn.execute('SELECT * FROM dc.idempotency WHERE actor_uid=%s AND route=%s AND key=%s',
                         (user['intg_uid'], route, idempotency_key)).fetchone()
    if saved:
        if saved['request_hash'] != digest:
            raise HTTPException(409, '같은 요청 키로 다른 내용을 저장할 수 없습니다.')
        return saved['response']
    if user['kind'] == 'STUDENT':
        if body.studentId and body.studentId not in (user['alias'], user['intg_uid']):
            raise HTTPException(403, '본인 신청만 등록할 수 있습니다.')
        # 역량강화(비교과)는 확정된 로드맵 뒤에 열린다(PROCESS.md §2). 재생성 중에는 계획이
        # DRAFT 라 여기서 잠긴다 — 판정은 gates.py 한 곳에서만 한다(CLAUDE.md 13조).
        gate = program_gate(conn, user['intg_uid'])
        if not gate['eligible']:
            raise HTTPException(403, gate['reasons'][0]['message'])
        student = student_access(conn, user, user['intg_uid'])
    else:
        require_staff(user)
        student = student_access(conn, user, body.studentId or '')
    program = get_program(conn, program_id, lock=True)
    require_published(program, user)
    if program['status_code'] != 'RECRUITING':
        raise HTTPException(409, '모집 중인 프로그램이 아닙니다.')
    # 대상 진단유형을 정한 프로그램은 그 유형의 학생만 신청한다. 유형은 상담에서 바뀐다.
    if user['kind'] == 'STUDENT' and program['care_types']:
        current = conn.execute('''SELECT student_type FROM dc.current_student_type WHERE student_uid=%s
          ORDER BY decided_at DESC,id DESC LIMIT 1''', (student['intg_uid'],)).fetchone()
        if not current or current['student_type'] not in program['care_types']:
            raise HTTPException(403, '이 프로그램의 대상 진단유형이 아닙니다. 상담을 통해 진단유형을 확인해 주세요.')
    # 기간·정원·선발 방식은 고른 차수의 것이다. 신청은 학생당 공고 하나라 차수도 하나만 고른다.
    target = round_of(conn, program, body.round)
    application_window(target)
    if conn.execute('SELECT 1 FROM dc.program_apply WHERE program_id=%s AND student_uid=%s',
                    (program_id, student['intg_uid'])).fetchone():
        raise HTTPException(409, '이미 신청한 프로그램입니다.')
    if target['selection_method'] == 'FIRST_COME':
        # FOR UPDATE가 기다린 동안 다른 신청이 커밋될 수 있다. 잠금 SELECT에 딸린
        # 집계 스냅샷을 재사용하지 않고 잠금 획득 후 새 statement로 정원을 읽는다.
        if round_count(conn, program_id, body.round) >= target['capacity']:
            raise HTTPException(409, f"모집 정원 {target['capacity']}명이 마감되었습니다.")
    # 신청 시점 학적을 복사해 둔다(CLAUDE.md 규칙 2) — 학과 개편 뒤에도 명단이 흔들리지 않는다.
    answer_snapshot, answer_files = validate_answers(conn, user, program, body.answers)
    path = body.path
    if body.routeCode is not None:
        route_item = conn.execute('''SELECT label FROM dc.code_item
          WHERE group_code='PROGRAM_APPLY_ROUTE' AND code=%s AND is_active''', (body.routeCode,)).fetchone()
        if not route_item:
            raise HTTPException(422, '지원경로를 목록에서 골라 주세요.')
        path = route_item['label']
    result = insert_application(conn, user, program_id, student, body.round, path=path, route_code=body.routeCode,
                                motive=body.motive, consents=body.consents, answers=answer_snapshot)
    for file_id in sorted(answer_files):
        files.claim(conn, user, file_id, 'PROGRAM_APPLICATION', program_id + ':' + student['intg_uid'], 'PROGRAM_APPLICATION_ATTACHMENT')
    if target['selection_method'] == 'FIRST_COME':
        # 빈 자리가 생긴 뒤 새 신청이 들어와도 기존 대기보다 앞서 선발되지 않는다.
        result = select_waiting(conn, user, target).get(student['intg_uid'], result)
    notify_application(conn, program, student)
    conn.execute('INSERT INTO dc.idempotency(actor_uid,route,key,request_hash,response) VALUES(%s,%s,%s,%s,%s)',
                 (user['intg_uid'], route, idempotency_key, digest, Jsonb(jsonable_encoder(result))))
    return result


class Bulk(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    studentIds: list[str] = Field(min_length=1, max_length=500)
    reason: str = Field(default='', max_length=1000)


class SelectionBody(Bulk):
    selection: str = Field(pattern='^(PENDING|SELECTED|REJECTED|CANCELLED)$')


class OutcomeBody(Bulk):
    outcome: str | None = Field(default=None, pattern='^(COMPLETED|NOT_COMPLETED|ATTENDED|ABSENT)$')
    absencePoints: int = Field(default=0, ge=0, le=3)

    @model_validator(mode='after')
    def points_belong_to_absence(self):
        if self.absencePoints and self.outcome != 'ABSENT':
            raise ValueError('벌점은 불참 결과에만 부여합니다.')
        if self.outcome == 'ABSENT' and not self.absencePoints:
            raise ValueError('불참 처리에는 벌점을 지정해야 합니다.')
        return self


def resolve_students(conn, user, ids):
    require_staff(user)
    return [student_access(conn, user, identity) for identity in ids]


def penalty(conn, user, student_uid, kind, points, reason, program):
    conn.execute('''INSERT INTO dc.penalty_entry(student_uid,kind,points,reason,program_id,program_title,created_by)
      VALUES(%s,%s,%s,%s,%s,%s,%s)''',
      (student_uid, kind, points, reason, program['id'], program['title'], user['intg_uid']))


def waive_program_penalty(conn, user, student_uid, program, reason):
    """이 프로그램으로 부여된 벌점의 미상쇄분만 되돌린다. 이력은 지우지 않는다."""
    outstanding = conn.execute('''SELECT COALESCE(sum(points),0)::int AS n FROM dc.penalty_entry
      WHERE student_uid=%s AND program_id=%s''', (student_uid, program['id'])).fetchone()['n']
    if outstanding > 0:
        penalty(conn, user, student_uid, 'WAIVE', -outstanding, reason, program)


def sync_roadmap(conn, user, student_uid, program_id, completed, apply_row=None):
    """수료만 로드맵 칸을 닫는다(spec_v1 §7.2). 선발·출석으로는 닫지 않는다.

    무엇을 근거로 닫혔는지도 함께 남긴다 — 근거 없는 DONE 은 나중에 감사할 수 없다.
    수료 철회는 같은 트랜잭션에서 TODO 로 되돌리고 이전 이력은 지우지 않는다."""
    target = 'DONE' if completed else 'TODO'
    reference = {'programId': program_id, 'studentUid': student_uid,
                 'round': (apply_row or {}).get('round_no'),
                 'outcome': (apply_row or {}).get('outcome_code')} if completed else None
    generation = conn.execute('SELECT version FROM dc.roadmap WHERE student_uid=%s',
                              (student_uid,)).fetchone()
    for item in conn.execute('''SELECT * FROM dc.roadmap_item WHERE student_uid=%s AND program_id=%s
      AND status<>%s FOR UPDATE''', (student_uid, program_id, target)).fetchall():
        after = conn.execute('''UPDATE dc.roadmap_item SET status=%s,version=version+1,
          completed_at=CASE WHEN %s THEN now() END,
          completion_source_code=CASE WHEN %s THEN 'PROGRAM_OUTCOME' END,
          completion_ref=CASE WHEN %s THEN %s::jsonb END
          WHERE student_uid=%s AND id=%s RETURNING *''',
          (target, completed, completed, completed, Jsonb(reference) if completed else None,
           student_uid, item['id'])).fetchone()
        conn.execute('''INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,
          after_value,schema_version,roadmap_version,action_code,cause_kind,cause_id,item_version_before,
          item_version_after,transaction_id) VALUES(%s,%s,%s,%s,%s,2,%s,%s,'PROGRAM',%s,%s,%s,%s)''',
          (student_uid, item['id'], user['intg_uid'], Jsonb(jsonable_encoder(item)),
           Jsonb(jsonable_encoder(after)), (generation or {}).get('version'),
           'COMPLETE' if completed else 'REOPEN', program_id, item['version'], after['version'],
           uuid4()))


@router.post('/programs/{program_id}/applications/selection')
def set_selection(program_id: str, body: SelectionBody, user=Depends(principal, scope='function'),
                  conn=Depends(connection, scope='function')):
    program = get_program(conn, program_id, lock=True)
    students = resolve_students(conn, user, body.studentIds)
    if body.selection == 'SELECTED':
        # 선발 정원은 차수마다 따로다 — 고른 학생을 차수별로 묶어 그 차수 정원과 비교한다.
        uids = [s['intg_uid'] for s in students]
        for group in conn.execute('''SELECT round_no,count(*) AS n FROM dc.program_apply
          WHERE program_id=%s AND student_uid=ANY(%s) GROUP BY round_no ORDER BY round_no''', (program_id, uids)).fetchall():
            target = round_of(conn, program, group['round_no'])
            already = conn.execute('''SELECT count(*) AS n FROM dc.program_apply WHERE program_id=%s AND round_no=%s
              AND selection_code='SELECTED' AND cancelled_at IS NULL AND student_uid<>ALL(%s)''',
              (program_id, group['round_no'], uids)).fetchone()['n']
            if already + group['n'] > selection_limit(target):
                prefix = f"{group['round_no']}차 " if group['round_no'] > 1 else ''
                raise HTTPException(409, f"{prefix}선발 정원 {selection_limit(target)}명을 넘겨 선발할 수 없습니다.")
    results = []
    for student in students:
        before = get_application(conn, program_id, student['intg_uid'])
        results.append(change_selection(conn, user, program, before, body.selection, body.reason))
    return results


@router.post('/programs/{program_id}/applications/outcome')
def set_outcome(program_id: str, body: OutcomeBody, user=Depends(principal, scope='function'),
                conn=Depends(connection, scope='function')):
    lifecycle_lock(conn, exclusive=False)
    program = get_program(conn, program_id, lock=True)
    results = []
    for student in resolve_students(conn, user, body.studentIds):
        before = get_application(conn, program_id, student['intg_uid'])
        if before['selection_code'] != 'SELECTED':
            raise HTTPException(409, '선발된 학생에게만 이수 결과를 남길 수 있습니다.')
        row = conn.execute('''UPDATE dc.program_apply SET outcome_code=%s,absence_points=%s,version=version+1,
          updated_at=now(),updated_by=%s WHERE program_id=%s AND student_uid=%s RETURNING *''',
          (body.outcome, body.absencePoints, user['intg_uid'], program_id, student['intg_uid'])).fetchone()
        # 불참 tier 는 바뀔 수 있다. 먼저 이 프로그램 벌점을 상쇄하고 새 tier 로 다시 부여한다.
        waive_program_penalty(conn, user, student['intg_uid'], program, f"{program['title']} 결과 정정 — 벌점 회수")
        if body.outcome == 'ABSENT':
            penalty(conn, user, student['intg_uid'], 'NOSHOW', body.absencePoints,
                    f"{program['title']} 불참 (벌점 {body.absencePoints}점)", program)
        sync_roadmap(conn, user, student['intg_uid'], program_id, body.outcome == 'COMPLETED', row)
        after = applicant_dto({**row, 'alias': student['alias'], 'name': student['name'],
                               'major_label': student['major_label']})
        record(conn, user, program_id, student['intg_uid'], 'OUTCOME', applicant_dto(before), after, body.reason)
        if body.outcome == 'COMPLETED':
            notify_survey(conn, program, student['intg_uid'], 'POST')
            notify_survey(conn, program, student['intg_uid'], 'SATISFACTION')
        results.append(after)
    return results


def roster_round(text):
    """'2'·'2.0'(숫자 셀)·'2차' → 2."""
    match = re.fullmatch(r'([0-9]+)(?:\.0+)?차?', text)
    return int(match[1]) if match else None


@router.post('/programs/{program_id}/applications/upload', status_code=201)
async def upload_applications(program_id: str, request: Request,
                              selection: str = Query('PENDING', pattern='^(PENDING|SELECTED)$'),
                              user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """엑셀(차수·학번)로 명단을 등록한다. 본문만 비동기로 받고 해석·DB 는 스레드에서 한다."""
    return await run_in_threadpool(import_applications, program_id, selection, await files.read_body(request), user, conn)


def import_applications(program_id, selection, data, user, conn):
    """담당자가 명단을 직접 넣는 경로라 모집 상태·기간·신청 질문은 보지 않고 정원만 지킨다.
    SELECTED 면 이미 신청한 학생도 선발로 올린다. 한 행이라도 틀리면 아무것도 저장하지 않는다."""
    require_staff(user)
    program = get_program(conn, program_id, lock=True)
    rounds = {1, *(r['round_no'] for r in conn.execute(
        'SELECT round_no FROM dc.program_round WHERE program_id=%s', (program_id,)).fetchall())}
    parsed = student_sheet(conn, data, ['차수'],
                           lambda c: [] if roster_round(c['차수']) in rounds else ['차수(없는 차수)'])
    existing = {r['student_uid']: r for r in conn.execute(
        'SELECT * FROM dc.program_apply WHERE program_id=%s AND student_uid=ANY(%s)',
        (program_id, [uid for uid, _ in parsed])).fetchall()}
    errors, added, promoted, skipped = [], [], [], 0
    for uid, cells in parsed:
        round_no, before = roster_round(cells['차수']), existing.get(uid)
        if not before:
            added.append((uid, round_no))
        elif before['round_no'] != round_no:
            errors.append(dict(row=cells['_row'], message=f"이미 {before['round_no']}차에 신청한 학생"))
        elif before['cancelled_at'] or before['selection_code'] == 'CANCELLED':
            errors.append(dict(row=cells['_row'], message='신청을 취소한 학생'))
        elif selection == 'SELECTED' and before['selection_code'] != 'SELECTED':
            promoted.append((uid, round_no))
        else:
            skipped += 1
    if errors:
        raise HTTPException(422, dict(message=f'{len(errors)}개 행에 오류가 있어 저장하지 않았습니다.', errors=errors[:200]))
    touched = sorted({round_no for _, round_no in added + promoted})
    for round_no in touched:
        target = round_of(conn, program, round_no)
        prefix = f'{round_no}차 ' if round_no > 1 else ''
        if selection == 'SELECTED':
            count = sum(r == round_no for _, r in added + promoted)
            if round_count(conn, program_id, round_no, 'SELECTED') + count > selection_limit(target):
                raise HTTPException(409, f'{prefix}선발 정원 {selection_limit(target)}명을 넘겨 선발할 수 없습니다.')
        elif target['selection_method'] == 'FIRST_COME':
            count = sum(r == round_no for _, r in added)
            if round_count(conn, program_id, round_no) + count > target['capacity']:
                raise HTTPException(409, f"{prefix}모집 정원 {target['capacity']}명을 넘겨 등록할 수 없습니다.")
    for uid, round_no in sorted(added):
        insert_application(conn, user, program_id, student_access(conn, user, uid), round_no, reason='엑셀 업로드')
    if selection == 'SELECTED':
        for uid, _ in sorted(added + promoted):
            change_selection(conn, user, program, get_application(conn, program_id, uid), 'SELECTED', '엑셀 업로드')
    else:
        for round_no in touched:
            target = round_of(conn, program, round_no)
            if target['selection_method'] == 'FIRST_COME':
                select_waiting(conn, user, target)
    return dict(registered=len(added) + len(promoted), skipped=skipped)


@router.get('/programs/{program_id}/applications/files.zip')
def application_files(program_id: str, selected: bool = Query(False), round_no: int = Query(0, alias='round', ge=0, le=999),
                      user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """신청 첨부파일 묶음 — 화면 탭(선발 여부)과 차수 필터가 보는 학생의 파일만 담는다. round=0 은 전체 차수."""
    require_staff(user)
    program = get_program(conn, program_id)
    condition, values = applicant_scope(user)
    rows = conn.execute(f'''SELECT f.id,f.original_name,s.student_no,p.name FROM dc.program_apply a
      JOIN dc.file_object f ON f.owner_kind='PROGRAM_APPLICATION' AND f.state='READY'
        AND f.owner_id=a.program_id||':'||a.student_uid
      JOIN dc.person p ON p.intg_uid=a.student_uid JOIN dc.student s ON s.intg_uid=a.student_uid
      WHERE a.program_id=%s AND (a.selection_code='SELECTED')=%s AND (%s=0 OR a.round_no=%s) AND ({condition})
      ORDER BY s.student_no,f.uploaded_at,f.id''', [program_id, selected, round_no, round_no, *values]).fetchall()
    if not rows:
        raise HTTPException(404, '내려받을 첨부파일이 없습니다.')
    output = SpooledTemporaryFile(max_size=4*1024*1024, mode='w+b')
    try:
        with ZipFile(output, 'w', ZIP_DEFLATED) as book:
            used = set()
            for row in rows:
                path = files.location(row['id'])
                if not path.is_file():
                    raise HTTPException(404, f"파일 본문이 없습니다: {row['original_name']}")
                name = f"{row['student_no']}_{row['name']}_{files.safe_name(row['original_name'])}"
                entry, copy = name, 1
                while entry in used:  # 한 학생이 같은 이름으로 낸 파일이 서로 덮이지 않게 한다.
                    copy += 1
                    entry = f'{copy}_{name}'
                used.add(entry)
                book.write(path, entry)
        output.seek(0)
    except BaseException:
        output.close()
        raise

    def chunks():
        try:
            while chunk := output.read(64*1024):
                yield chunk
        finally:
            output.close()
    filename = re.sub(r'[\\/:*?"<>|]', '_', program['title']) + '_첨부파일.zip'
    return StreamingResponse(chunks(), media_type='application/zip',
        headers={'Content-Disposition': "attachment; filename*=UTF-8''"+quote(filename), 'Cache-Control': 'no-store'})


class AttendanceBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    attendance: str = Field(pattern='^(UNKNOWN|PRESENT|NO_SHOW)$')
    reason: str = Field(default='', max_length=1000)


@router.put('/programs/{program_id}/applications/{identity}/attendance')
def set_attendance(program_id: str, identity: str, body: AttendanceBody,
                   user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    program = get_program(conn, program_id, lock=True)
    require_staff(user)
    student = student_access(conn, user, identity)
    before = get_application(conn, program_id, student['intg_uid'])
    if before['attendance_code'] == body.attendance:
        return applicant_dto(before)
    row = conn.execute('''UPDATE dc.program_apply SET attendance_code=%s,version=version+1,updated_at=now(),
      updated_by=%s WHERE program_id=%s AND student_uid=%s RETURNING *''',
      (body.attendance, user['intg_uid'], program_id, student['intg_uid'])).fetchone()
    if body.attendance == 'NO_SHOW':
        penalty(conn, user, student['intg_uid'], 'NOSHOW', NOSHOW_POINTS,
                f"{program['title']} 노쇼 (신청 후 미참여)", program)
    elif before['attendance_code'] == 'NO_SHOW':
        waive_program_penalty(conn, user, student['intg_uid'], program,
                              f"{program['title']} 출석 정정 — 노쇼 벌점 회수")
    after = applicant_dto({**row, 'alias': student['alias'], 'name': student['name'],
                           'major_label': student['major_label']})
    record(conn, user, program_id, student['intg_uid'], 'ATTENDANCE', applicant_dto(before), after, body.reason)
    return after


@router.post('/programs/{program_id}/applications/remove')
def remove_applications(program_id: str, body: Bulk, user=Depends(principal, scope='function'),
                        conn=Depends(connection, scope='function')):
    lifecycle_lock(conn, exclusive=False)
    program = get_program(conn, program_id, lock=True)
    for student in resolve_students(conn, user, body.studentIds):
        before = get_application(conn, program_id, student['intg_uid'])
        waive_program_penalty(conn, user, student['intg_uid'], program,
                              f"{program['title']} 신청 삭제 — 벌점 회수")
        sync_roadmap(conn, user, student['intg_uid'], program_id, False)
        conn.execute('DELETE FROM dc.program_apply WHERE program_id=%s AND student_uid=%s',
                     (program_id, student['intg_uid']))
        sync_program_hold(conn, user, student['intg_uid'], program_id)
        record(conn, user, program_id, student['intg_uid'], 'REMOVE', applicant_dto(before),
               {'removed': True}, body.reason)
    return {'removed': len(body.studentIds)}


@router.delete('/programs/{program_id}/applications/mine', status_code=204)
def cancel_own(program_id: str, user=Depends(principal, scope='function'),
               conn=Depends(connection, scope='function')):
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 본인만 취소할 수 있습니다.')
    program = get_program(conn, program_id, lock=True)
    before = get_application(conn, program_id, user['intg_uid'])
    if before['selection_code'] == 'SELECTED':
        raise HTTPException(409, '선발된 신청은 담당자에게 취소를 요청해 주세요.')
    row = conn.execute('''UPDATE dc.program_apply SET selection_code='CANCELLED',cancelled_at=now(),
      version=version+1,updated_at=now(),updated_by=%s WHERE program_id=%s AND student_uid=%s RETURNING *''',
      (user['intg_uid'], program_id, user['intg_uid'])).fetchone()
    record(conn, user, program_id, user['intg_uid'], 'CANCEL', applicant_dto(before),
           {**applicant_dto(before), 'selectionStatus': row['selection_code']}, '학생 본인 취소')
    sync_program_hold(conn, user, user['intg_uid'], program_id)


@router.get('/programs/{program_id}/applications/{identity}/events')
def application_events(program_id: str, identity: str, page: int = Query(1, ge=1),
                       pageSize: int = Query(20, ge=1, le=100),
                       user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    student = student_access(conn, user, identity)
    total = conn.execute('SELECT count(*) AS n FROM dc.program_apply_event WHERE program_id=%s AND student_uid=%s',
                         (program_id, student['intg_uid'])).fetchone()['n']
    rows = conn.execute('''SELECT * FROM dc.program_apply_event WHERE program_id=%s AND student_uid=%s
      ORDER BY changed_at DESC,id LIMIT %s OFFSET %s''',
      (program_id, student['intg_uid'], pageSize, (page - 1) * pageSize)).fetchall()
    return dict(items=rows, totalCount=total, page=page, pageSize=pageSize)


# ── 벌점 · 블랙리스트 ────────────────────────────────────────────────────

PENALTY_SELECT = '''SELECT p.alias AS "studentId",p.name AS "studentName",s.major_label AS "studentMajor",
 s.student_no AS "studentNo",d.college_name AS college,t.total,t.entry_count AS "entryCount",t.last_at AS "lastAt"
 FROM dc.penalty_total t JOIN dc.person p ON p.intg_uid=t.student_uid
 JOIN dc.student s ON s.intg_uid=t.student_uid
 LEFT JOIN dc.department d ON (d.college_code,d.dept_code)=(s.college_code,s.dept_code)'''


# 검색 범위는 화면의 select 와 1:1이다. 임의 컬럼명을 받지 않는다.
SEARCH_SCOPE = {'name': 'p.name', 'studentNo': 's.student_no', 'major': 's.major_label'}


def penalty_filter(user, majors, minPoints, q, scope=None, college='', dept=''):
    where = ['t.total>0']
    values = []
    if majors:
        where.append('s.major_label=ANY(%s)')
        values.append(list(majors))
    # 단과대학·학과는 코드로 거른다(공용 CollegeDeptFilter, 규칙 7).
    for column, value in (('s.college_code', college), ('s.dept_code', dept)):
        if value:
            where.append(f'{column}=%s')
            values.append(value)
    if minPoints:
        where.append('t.total>=%s')
        values.append(minPoints)
    if q.strip():
        column = SEARCH_SCOPE.get(scope or '', "concat_ws(' ',p.name,s.student_no,s.major_label)")
        where.append(f'{column} ILIKE %s')
        values.append('%' + q.strip().replace('%', '\\%').replace('_', '\\_') + '%')
    return ' AND '.join(f'({x})' for x in where), values


@router.get('/penalties')
def penalties(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
              q: str = Query('', max_length=200), major: list[str] = Query(default=[]),
              minPoints: int = Query(0, ge=0), searchScope: str | None = None,
              college: str = Query('', max_length=20), dept: str = Query('', max_length=20),
              user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    if searchScope and searchScope not in SEARCH_SCOPE:
        raise HTTPException(422, '검색 범위를 확인해 주세요.')
    condition, values = penalty_filter(user, major, minPoints, q, searchScope, college, dept)
    total = conn.execute(f'SELECT count(*) AS n FROM ({PENALTY_SELECT} WHERE {condition}) v',
                         values).fetchone()['n']
    rows = conn.execute(f'{PENALTY_SELECT} WHERE {condition} ORDER BY t.total DESC,p.name LIMIT %s OFFSET %s',
                        [*values, pageSize, (page - 1) * pageSize]).fetchall()
    return dict(items=rows, totalCount=total, page=page, pageSize=pageSize)


@router.get('/penalties/summary')
def penalty_summary(user=Depends(administrator, scope='function'), conn=Depends(connection, scope='function')):
    condition, values = penalty_filter(user, [], 0, '')
    row = conn.execute(f'''SELECT count(*)::int AS total,COALESCE(sum(v.total),0)::int AS "totalPoints"
      FROM ({PENALTY_SELECT} WHERE {condition}) v''', values).fetchone()
    return row


@router.get('/penalties/{identity}')
def penalty_detail(identity: str, user=Depends(principal, scope='function'),
                   conn=Depends(connection, scope='function')):
    if user['kind'] == 'STUDENT':
        student = student_access(conn, user, identity)
    else:
        administrator(user, conn)
        student = managed_student(conn, identity)
    entries = conn.execute('''SELECT id,kind,points,reason,program_id AS "programId",program_title AS "programTitle",
      created_at AS at,created_by AS by FROM dc.penalty_entry WHERE student_uid=%s ORDER BY created_at,id''',
      (student['intg_uid'],)).fetchall()
    college = conn.execute('SELECT college_name FROM dc.department WHERE (college_code,dept_code)=(%s,%s)',
                           (student['college_code'], student['dept_code'])).fetchone()
    return {'studentId': student['alias'], 'studentName': student['name'],
            'studentMajor': student['major_label'], 'studentNo': student['student_no'],
            'college': college['college_name'] if college else None,
            'total': sum(e['points'] for e in entries), 'entries': entries}


class PenaltyBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    points: int = Field(ge=1, le=100)
    reason: str = Field(min_length=1, max_length=1000)
    kind: str = Field(pattern='^(MANUAL|WAIVE)$')


@router.post('/penalties/{identity}/entries', status_code=201)
def add_penalty(identity: str, body: PenaltyBody, user=Depends(administrator, scope='function'),
                conn=Depends(connection, scope='function')):
    student = managed_student(conn, identity)
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('penalty:' + student['intg_uid'],))
    total = conn.execute('SELECT COALESCE(sum(points),0)::int AS n FROM dc.penalty_entry WHERE student_uid=%s',
                         (student['intg_uid'],)).fetchone()['n']
    if body.kind == 'WAIVE' and body.points > total:
        raise HTTPException(422, f'차감할 수 있는 벌점은 {total}점입니다.')
    conn.execute('''INSERT INTO dc.penalty_entry(student_uid,kind,points,reason,created_by)
      VALUES(%s,%s,%s,%s,%s)''', (student['intg_uid'], body.kind,
      -body.points if body.kind == 'WAIVE' else body.points, body.reason, user['intg_uid']))
    return penalty_detail(identity, user, conn)


def upload_points(text):
    """'10'·'10.0'(숫자 셀) → 10. 개별 부여(PenaltyBody)와 같은 1~100 한도."""
    if not re.fullmatch(r'[0-9]+(\.0+)?', text) or not 1 <= int(float(text)) <= 100:
        return None
    return int(float(text))


@router.post('/penalties/upload', status_code=201)
async def upload_penalties(request: Request, user=Depends(administrator, scope='function'),
                           conn=Depends(connection, scope='function')):
    """엑셀(학번·벌점·사유)로 여러 학생에게 수동 벌점을 한 번에 부여한다 — 행마다 MANUAL 이력 한 건.
    본문만 비동기로 받고 해석·DB 는 스레드에서 한다."""
    return await run_in_threadpool(import_penalties, await files.read_body(request), user, conn)


def import_penalties(data, user, conn):
    check = lambda c: ([] if upload_points(c['벌점']) else ['벌점(1~100 정수)']) + reason_problems(c['사유'])
    parsed = student_sheet(conn, data, ['벌점', '사유'], check)
    for uid, _ in sorted(parsed, key=lambda p: p[0]):  # 개별 부여와 같은 학생별 잠금, 순서 고정으로 교착 방지
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('penalty:' + uid,))
    conn.execute('''INSERT INTO dc.penalty_entry(student_uid,kind,points,reason,created_by)
      SELECT x.uid,'MANUAL',x.points,x.reason,%s FROM jsonb_to_recordset(%s) AS x(uid text,points int,reason text)''',
      (user['intg_uid'], Jsonb([dict(uid=uid, points=upload_points(c['벌점']), reason=c['사유']) for uid, c in parsed])))
    return dict(inserted=len(parsed))

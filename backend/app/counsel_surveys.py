"""월별 상담 만족도 조사(236) — 상담사가 월 1건씩 등록하고, 그 달에 상담을 완료한 학생이 한 번 응답한다.

익명 조사다. 제출 여부(participant)와 답변(response·answer)을 따로 저장하고 둘을 잇는 값을 남기지 않는다.
익명 범위는 화면·API 를 쓰는 상담사·관리자다. DB 에 직접 접속하는 운영자는 트랜잭션 정보(xmin)로 이을 수 있다.
점수·의견은 마감한 뒤 응답이 MIN_RESPONSES 명 이상이면 공개한다. 진행 중에는 참여 수만 준다.
대상은 진로취업상담(CAREER·JOB)을 그 달에 1회 이상 완료한 학생이다. 심리·교수·집단상담은 세지 않는다.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from .administration import is_administrator
from .auth import principal, student_access
from .db import connection
from .programs import today
from .survey import SubmitBody, score_summary

router = APIRouter()
MIN_RESPONSES = 1  # 2026-12-24 사용자 확정 — 응답이 1명이어도 결과를 본다

COUNSEL_DAY = "COALESCE(r.slot_date,(r.completed_at AT TIME ZONE 'Asia/Seoul')::date)"
COUNSELED = "r.status_code='DONE' AND r.type_code IN ('CAREER','JOB')"
# 학생 %(uid)s 가 조사 s 의 달에 상담을 완료했는가.
ELIGIBLE = f'''EXISTS(SELECT 1 FROM dc.counsel_request r WHERE r.student_uid=%(uid)s AND {COUNSELED}
  AND {COUNSEL_DAY}>=s.survey_month AND {COUNSEL_DAY}<s.survey_month+interval '1 month')'''


def manager(user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    role = conn.execute('SELECT role_code FROM dc.staff WHERE intg_uid=%s', (user['intg_uid'],)).fetchone()
    if user['kind'] == 'STUDENT' or not ((role and role['role_code'] == 'career') or is_administrator(conn, user)):
        raise HTTPException(403, '상담 만족도 조사를 관리할 권한이 없습니다.')
    return user


def student(user=Depends(principal, scope='function')):
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생 본인만 조사에 응답할 수 있습니다.')
    return user


def status_of(row, day):
    return 'SCHEDULED' if day < row['opens_on'] else 'OPEN' if day <= row['closes_on'] else 'CLOSED'


def base_dto(row, day):
    month = row['survey_month']
    return {'id': row['id'], 'month': month.strftime('%Y-%m'), 'title': f'{month.year}년 {month.month}월 상담 만족도 조사',
            'opensOn': row['opens_on'], 'closesOn': row['closes_on'], 'status': status_of(row, day)}


def survey_or_404(conn, survey_id, lock=''):
    row = conn.execute(f'SELECT * FROM dc.counsel_survey WHERE id=%s {lock}', (survey_id,)).fetchone()
    if not row:
        raise HTTPException(404, '상담 만족도 조사를 찾을 수 없습니다.')
    return row


# ── 학생 ────────────────────────────────────────────────────────────────

def student_surveys(conn, uid, day):
    """시작된 조사 전부 + 내가 대상인지·제출했는지. 화면 카드와 할 일이 함께 쓴다."""
    return conn.execute(f'''SELECT s.id,s.survey_month,s.opens_on,s.closes_on,p.submitted_on,{ELIGIBLE} AS eligible
      FROM dc.counsel_survey s
      LEFT JOIN dc.counsel_survey_participant p ON p.survey_id=s.id AND p.student_uid=%(uid)s
      WHERE s.opens_on<=%(day)s ORDER BY s.survey_month DESC''', {'uid': uid, 'day': day}).fetchall()


def student_dto(row, day):
    return {**base_dto(row, day), 'eligible': row['eligible'], 'submittedOn': row['submitted_on']}


def remind(conn, uid):
    """진행 중인데 아직 내지 않은 조사를 하루 한 번 알린다. 알림 배지 조회가 부르므로 예약 작업이 필요 없다."""
    day = today()
    conn.execute(f'''INSERT INTO dc.notification(recipient_uid,source_kind,source_id,tone,title,body,route)
      SELECT %(uid)s,'COUNSEL_SURVEY',s.id||':'||%(key)s::text,'counsel',
        extract(month FROM s.survey_month)::int||'월 상담 만족도 조사에 참여해 주세요',
        to_char(s.closes_on,'MM.DD')||'까지 응답할 수 있습니다.','/counsel/satisfaction/'||s.id
      FROM dc.counsel_survey s
      WHERE %(day)s BETWEEN s.opens_on AND s.closes_on
        AND NOT EXISTS(SELECT 1 FROM dc.notification n WHERE n.recipient_uid=%(uid)s
          AND n.source_kind='COUNSEL_SURVEY' AND n.source_id=s.id||':'||%(key)s::text)
        AND NOT EXISTS(SELECT 1 FROM dc.counsel_survey_participant p WHERE p.survey_id=s.id AND p.student_uid=%(uid)s)
        AND {ELIGIBLE}
      ON CONFLICT DO NOTHING''', {'uid': uid, 'day': day, 'key': day.isoformat()})


@router.get('/my/counsel-surveys')
def my_surveys(user=Depends(student, scope='function'), conn=Depends(connection, scope='function')):
    day = today()
    return {'items': [student_dto(row, day) for row in student_surveys(conn, user['intg_uid'], day)]}


@router.get('/my/counsel-surveys/{survey_id}')
def my_survey(survey_id: int, user=Depends(student, scope='function'), conn=Depends(connection, scope='function')):
    day = today()
    row = next((r for r in student_surveys(conn, user['intg_uid'], day) if r['id'] == survey_id), None)
    if not row:
        raise HTTPException(404, '상담 만족도 조사를 찾을 수 없습니다.')
    questions = survey_or_404(conn, survey_id)['questions']
    return {**student_dto(row, day), 'areas': [
        {**area, 'items': [{**item, 'value': None} for item in area['items']]} for area in questions]}


@router.post('/my/counsel-surveys/{survey_id}', status_code=201)
def submit(survey_id: int, body: SubmitBody, user=Depends(student, scope='function'),
           conn=Depends(connection, scope='function')):
    uid = student_access(conn, user, user['intg_uid'])['intg_uid']
    survey = survey_or_404(conn, survey_id, 'FOR SHARE')  # 제출 중 기간 변경·삭제·결과 공개를 막는다
    day = today()  # 잠금을 기다리는 사이 마감됐을 수 있어 잠근 뒤에 본다
    if status_of(survey, day) != 'OPEN':
        raise HTTPException(409, '응답 기간이 아닙니다.')
    if not conn.execute(f'SELECT {ELIGIBLE} AS ok FROM dc.counsel_survey s WHERE s.id=%(id)s',
                        {'uid': uid, 'id': survey_id}).fetchone()['ok']:
        raise HTTPException(403, '해당 월에 진로취업상담을 완료한 학생만 응답할 수 있습니다.')
    kinds = {item['code']: item['kind'] for area in survey['questions'] for item in area['items']}
    scale = {code for code, kind in kinds.items() if kind == 'SCALE'}
    if not set(body.answers) <= set(kinds) or not scale <= set(body.answers):
        raise HTTPException(422, '모든 문항에 응답해야 합니다.')
    rows = []
    for code, value in body.answers.items():
        if code in scale:
            if not isinstance(value, int) or not 1 <= value <= 5:
                raise HTTPException(422, '응답은 1~5점이어야 합니다.')
            rows.append((code, value, None))
        else:
            if not isinstance(value, str) or len(value) > 2000:
                raise HTTPException(422, '의견은 2,000자 이내의 글로 적어 주세요.')
            if value.strip():
                rows.append((code, None, value.strip()))
    if not conn.execute('''INSERT INTO dc.counsel_survey_participant(survey_id,student_uid,submitted_on)
      VALUES(%s,%s,%s) ON CONFLICT DO NOTHING RETURNING survey_id''', (survey_id, uid, day)).fetchone():
        raise HTTPException(409, '이미 제출한 조사입니다.')
    response_id = conn.execute('INSERT INTO dc.counsel_survey_response(survey_id) VALUES(%s) RETURNING id',
                               (survey_id,)).fetchone()['id']
    conn.cursor().executemany('''INSERT INTO dc.counsel_survey_answer(response_id,item_code,value,text_value)
      VALUES(%s,%s,%s,%s)''', [(response_id, *row) for row in rows])
    return {'id': survey_id, 'submittedOn': day}


# ── 상담사·시스템관리자 ─────────────────────────────────────────────────────

def score_100(conn, where, params):
    """100점 환산 — 응답자마다 영역 평균의 평균을 내고 응답자 수로 나눈다(KPI 산출식). where 는 조사 s 의 조건.

    영역은 등록 때 저장한 questions 로 가른다(코드관리를 바꿔도 지난 점수는 그대로다). 공개 전 조사는 넣지 않는다.
    """
    # 마감 직전에 시작한 제출이 끝나길 기다린다 — 공개한 뒤 늦은 응답이 더해지면 그 차이로 답이 드러난다.
    ids = [r['id'] for r in conn.execute(f'''SELECT s.id FROM dc.counsel_survey s WHERE {where} AND s.closes_on<%s
      ORDER BY s.id FOR UPDATE''', [*params, today()]).fetchall()]  # 아래 집계는 여기서 잠근 조사만 본다
    row = conn.execute('''WITH item AS (
        SELECT s.id AS survey_id,q->>'key' AS area,i->>'code' AS code FROM dc.counsel_survey s
        CROSS JOIN jsonb_array_elements(s.questions) q CROSS JOIN jsonb_array_elements(q->'items') i
        WHERE s.id=ANY(%s)
          AND (SELECT count(*) FROM dc.counsel_survey_response r WHERE r.survey_id=s.id)>=%s),
      area AS (
        SELECT a.response_id,item.area,avg(a.value) AS mean FROM item
        JOIN dc.counsel_survey_response r ON r.survey_id=item.survey_id
        JOIN dc.counsel_survey_answer a ON a.response_id=r.id AND a.item_code=item.code AND a.value IS NOT NULL
        GROUP BY 1,2),
      person AS (SELECT response_id,avg(mean) AS mean FROM area GROUP BY 1)
      SELECT round(avg(mean)*20,1) AS score FROM person''', [ids, MIN_RESPONSES]).fetchone()
    return float(row['score']) if row['score'] is not None else None


LIST = f'''WITH counseled AS (
    SELECT date_trunc('month',{COUNSEL_DAY})::date AS month,count(DISTINCT r.student_uid)::int AS targets
    FROM dc.counsel_request r WHERE {COUNSELED}
      AND (%(month)s::date IS NULL OR ({COUNSEL_DAY}>=%(month)s::date AND {COUNSEL_DAY}<%(month)s::date+interval '1 month'))
    GROUP BY 1)
  SELECT s.*,COALESCE(c.targets,0) AS targets,
    (SELECT count(*)::int FROM dc.counsel_survey_participant p WHERE p.survey_id=s.id) AS responses
  FROM dc.counsel_survey s LEFT JOIN counseled c ON c.month=s.survey_month'''


def manage_dto(row, day):
    return {**base_dto(row, day), 'version': row['version'], 'targets': row['targets'], 'responses': row['responses']}


def managed(conn, survey):
    return manage_dto(conn.execute(LIST+' WHERE s.id=%(id)s', {'id': survey['id'], 'month': survey['survey_month']}).fetchone(),
                      today())


def published(dto):
    return dto['status'] == 'CLOSED' and dto['responses'] >= MIN_RESPONSES


def audit(conn, survey_id, before, after, reason, user):
    conn.execute('''INSERT INTO dc.admin_event(entity,entity_id,before_value,after_value,reason,changed_by)
      VALUES('counsel_survey',%s,%s,%s,%s,%s)''',
      (str(survey_id), Jsonb(jsonable_encoder(before)) if before else None, Jsonb(jsonable_encoder(after)),
       reason, user['intg_uid']))


class SurveyPeriod(BaseModel):
    model_config = ConfigDict(extra='forbid')
    opensOn: date
    closesOn: date


class SurveyCreate(SurveyPeriod):
    month: str = Field(pattern=r'^20\d{2}-(0[1-9]|1[0-2])$')


class SurveyUpdate(SurveyPeriod):
    expectedVersion: int = Field(ge=1)


def check_period(month, body):
    if body.opensOn < month:
        raise HTTPException(422, '시작일은 조사 월의 1일보다 빠를 수 없습니다.')
    if body.closesOn < body.opensOn:
        raise HTTPException(422, '마감일은 시작일보다 빠를 수 없습니다.')


@router.get('/counsel-surveys')
def list_surveys(user=Depends(manager, scope='function'), conn=Depends(connection, scope='function')):
    day = today()
    return {'items': [manage_dto(row, day) for row in conn.execute(
        LIST+' ORDER BY s.survey_month DESC', {'month': None}).fetchall()]}


@router.post('/counsel-surveys', status_code=201)
def create_survey(body: SurveyCreate, user=Depends(manager, scope='function'),
                  conn=Depends(connection, scope='function')):
    month = date.fromisoformat(body.month+'-01')
    check_period(month, body)
    questions = []
    for row in conn.execute('''SELECT a.code AS key,a.label AS area_label,i.code,i.label,i.payload->>'kind' AS kind
      FROM dc.code_item a JOIN dc.code_item i ON (i.up_group_code,i.up_code)=(a.group_code,a.code)
      WHERE a.group_code='COUNSEL_SURVEY_AREA' AND i.group_code='COUNSEL_SURVEY_ITEM' AND a.is_active AND i.is_active
      ORDER BY a.sort_order,a.code,i.sort_order,i.code''').fetchall():
        if not questions or questions[-1]['key'] != row['key']:
            questions.append({'key': row['key'], 'label': row['area_label'], 'items': []})
        questions[-1]['items'].append({'code': row['code'], 'prompt': row['label'], 'kind': row['kind']})
    if not questions:
        raise HTTPException(409, '사용 중인 상담 만족도 문항이 없습니다.')
    row = conn.execute('''INSERT INTO dc.counsel_survey(survey_month,opens_on,closes_on,questions,created_by)
      VALUES(%s,%s,%s,%s,%s) ON CONFLICT(survey_month) DO NOTHING RETURNING *''',
      (month, body.opensOn, body.closesOn, Jsonb(questions), user['intg_uid'])).fetchone()
    if not row:
        raise HTTPException(409, f'{month.year}년 {month.month}월 조사는 이미 등록되어 있습니다.')
    audit(conn, row['id'], None, row, '상담 만족도 조사 등록', user)
    return managed(conn, row)


def locked_version(conn, survey_id, expected):
    row = survey_or_404(conn, survey_id, 'FOR UPDATE')
    if row['version'] != expected:
        raise HTTPException(409, '다른 사용자가 먼저 변경했습니다. 다시 조회해 주세요.')
    return row


@router.patch('/counsel-surveys/{survey_id}')
def update_survey(survey_id: int, body: SurveyUpdate, user=Depends(manager, scope='function'),
                  conn=Depends(connection, scope='function')):
    before = locked_version(conn, survey_id, body.expectedVersion)
    check_period(before['survey_month'], body)
    if published(managed(conn, before)):  # 다시 열면 공개된 결과와의 차이로 새 응답을 알 수 있다
        raise HTTPException(409, '결과가 공개된 조사는 기간을 바꿀 수 없습니다.')
    after = conn.execute('''UPDATE dc.counsel_survey SET opens_on=%s,closes_on=%s,version=version+1
      WHERE id=%s RETURNING *''', (body.opensOn, body.closesOn, survey_id)).fetchone()
    audit(conn, survey_id, before, after, '상담 만족도 조사 기간 변경', user)
    return managed(conn, after)


@router.delete('/counsel-surveys/{survey_id}')
def delete_survey(survey_id: int, expectedVersion: int = Query(ge=1), user=Depends(manager, scope='function'),
                  conn=Depends(connection, scope='function')):
    before = locked_version(conn, survey_id, expectedVersion)
    if conn.execute('SELECT 1 FROM dc.counsel_survey_participant WHERE survey_id=%s LIMIT 1', (survey_id,)).fetchone():
        raise HTTPException(409, '응답이 있는 조사는 삭제할 수 없습니다. 마감일을 바꿔 닫아 주세요.')
    conn.execute('DELETE FROM dc.counsel_survey WHERE id=%s', (survey_id,))
    audit(conn, survey_id, before, {'deleted': True}, '상담 만족도 조사 삭제', user)
    return {'deleted': True}


@router.get('/counsel-surveys/{survey_id}/stats')
def survey_stats(survey_id: int, user=Depends(manager, scope='function'), conn=Depends(connection, scope='function')):
    """문항별 평균·분포, 영역·전체 평균, 의견 목록. 누가 응답했는지는 주지 않는다. 공개 전이면 참여 수만 준다."""
    survey = survey_or_404(conn, survey_id, 'FOR UPDATE')  # 진행 중인 제출을 기다린다(score_100 과 같은 이유)
    dto = managed(conn, survey)
    dto = {**dto, 'published': published(dto), 'minResponses': MIN_RESPONSES}
    if not dto['published']:
        return {**dto, 'score': None, 'total': score_summary([]), 'areas': [], 'comments': []}
    scores, texts = {}, {}
    # 응답 id 는 무작위라 이 순서에서 제출 순서를 알 수 없다.
    for row in conn.execute('''SELECT a.item_code,a.value,a.text_value FROM dc.counsel_survey_response r
      JOIN dc.counsel_survey_answer a ON a.response_id=r.id WHERE r.survey_id=%s ORDER BY r.id''', (survey_id,)).fetchall():
        if row['value'] is not None:
            scores.setdefault(row['item_code'], []).append(row['value'])
        else:
            texts.setdefault(row['item_code'], []).append(row['text_value'])
    areas, comments, every = [], [], []
    for area in survey['questions']:
        items, values = [], []
        for item in area['items']:
            if item['kind'] == 'TEXT':
                comments.append({'code': item['code'], 'prompt': item['prompt'], 'answers': texts.get(item['code'], [])})
                continue
            mine = scores.get(item['code'], [])
            items.append({**item, **score_summary(mine)})
            values += mine
        if items:
            areas.append({'key': area['key'], 'label': area['label'], 'items': items, **score_summary(values)})
            every += values
    return {**dto, 'score': score_100(conn, 's.id=%s', [survey_id]),
            'total': score_summary(every), 'areas': areas, 'comments': comments}

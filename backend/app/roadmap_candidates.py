"""로드맵 연결 칸 후보 (0034 work-order rev2 §4).

생성(0034)과 선택 창·변경 요청(0035)이 **같은 함수**를 쓴다. 후보는 전부 순위대로 돌려주고,
LLM 에 보낼 만큼 자르는 일은 생성기가 한다. exclude_plan=True 면 현재 계획에 이미 연결된 실물을 뺀다
(0035 선택 창·요청). 생성·재생성은 계획을 통째로 갈아끼우므로 False 다.

후보 한 건 = {kind, ref, title, meta, rank}. ref 는 PROGRAM=program.id · COURSE=과목번호 ·
ECO_PROGRAM='{program_id}:{topic_id}'. 학년·학적 판정은 student_contact 상수와 학사 stu_schgr 로만 한다(CLAUDE.md 8조).
학생 값(성적·평점)은 후보에 넣지 않는다.
"""
import re
from zoneinfo import ZoneInfo

from .student_contact import ACADEMIC_GRADE, ACADEMIC_LEVEL, COMPLETED, ENROLLED, GRADUATED, LEAVE

SEOUL = ZoneInfo('Asia/Seoul')

# ── 비교과(dc.program) 신청 창 ─────────────────────────────────────────────
# 학생 목록 「맞춤」 필터(programs.py)와 후보가 같은 판정을 쓴다 — 공고(1차) 또는 차수 중 하나라도 마감 전.
# {p} = program 테이블 별칭, {now} = 판정 시각 SQL 식.
PROGRAM_OPEN_SQL = """({p}.apply_end IS NULL OR
  ({p}.apply_end + COALESCE({p}.apply_end_time,'23:59:59.999999'::time)) AT TIME ZONE 'Asia/Seoul' >= {now}
  OR EXISTS(SELECT 1 FROM dc.program_round r WHERE r.program_id={p}.id AND
    (r.apply_end + COALESCE(r.apply_end_time,'23:59:59.999999'::time)) AT TIME ZONE 'Asia/Seoul' >= {now}))"""

# 신청 창(공고 + 차수)을 한 줄로 요약한다. open_now = 지금 열린 창이 있다, active_start = 아직 끝나지 않은
# 창 중 가장 이른 시작(= 지금 창 또는 다음 창 · 시작일이 없는 창이면 NULL), active_start_date·last_end_date = 표시용 날짜.
# 「예정」 = open_now 가 아니고 active_start 가 미래. 후보와 roadmap.check_axis_rules 가 같은 식을 쓴다.
PROGRAM_WINDOWS_SQL = """LATERAL (
  SELECT COALESCE(bool_or(x.s <= {now} AND {now} <= x.e), false) AS open_now,
         NULLIF(min(x.s) FILTER (WHERE x.e >= {now}), '-infinity'::timestamptz) AS active_start,
         (array_agg(x.start_date ORDER BY x.s) FILTER (WHERE x.e >= {now}))[1] AS active_start_date,
         (array_agg(x.end_date ORDER BY x.e DESC))[1] AS last_end_date
    FROM (SELECT {p}.apply_start AS start_date, {p}.apply_end AS end_date,
                 COALESCE(({p}.apply_start + COALESCE({p}.apply_start_time,'00:00'::time)) AT TIME ZONE 'Asia/Seoul',
                          '-infinity'::timestamptz) AS s,
                 COALESCE(({p}.apply_end + COALESCE({p}.apply_end_time,'23:59:59.999999'::time)) AT TIME ZONE 'Asia/Seoul',
                          'infinity'::timestamptz) AS e
          UNION ALL
          SELECT r.apply_start, r.apply_end,
                 (r.apply_start + COALESCE(r.apply_start_time,'00:00'::time)) AT TIME ZONE 'Asia/Seoul',
                 (r.apply_end + COALESCE(r.apply_end_time,'23:59:59.999999'::time)) AT TIME ZONE 'Asia/Seoul'
            FROM dc.program_round r WHERE r.program_id={p}.id) x) w"""

# ── 학생 학적 → 각 원천의 대상 코드 ─────────────────────────────────────────
# dc.program.target_statuses(PROGRAM_TARGET_STATUS)
PROGRAM_STATUS = {ENROLLED: 'ENROLLED', LEAVE: 'LEAVE', COMPLETED: 'GRADUATED_COMPLETED',
                  GRADUATED: 'GRADUATED_COMPLETED'}
# 이뤄드림 target_status — 업체 명세 docs/program_view.xlsx 「프로그램·주제 뷰」 24 target_status:
# 「콤마 구분 코드 (ENROLLEE 재학, ABSENCE 휴학, GRADUATE 졸업, COMPLETE 수료 등)」. 작업지시서 §4 는 재학·휴학·수료만 잇는다.
ECO_STATUS = {ENROLLED: 'ENROLLEE', LEAVE: 'ABSENCE', COMPLETED: 'COMPLETE'}
# 이뤄드림 target_role — 같은 명세 23 target_role 은 「신청대상 - 대상구분, 콤마 구분 코드」뿐이고 값 목록이 없다
# (명세 개요: 「신청대상(target_*) 프로그램 설정값 그대로이며 * 는 전체 대상」).
# 실측 분포(로컬 사본 348행: 빈 값 231 · GRADUATE_ENROLLEE 계열 · GRADUATE · PROFESSOR/EMPLOYEE)로 추정한 규칙이다 —
# 학부생 = 빈 값/NULL, 대학원생 = GRADUATE_ENROLLEE 포함, '*' = 전체. 업체 확인 전(architecture-review 위험 7).
ECO_ROLE_ALL = '*'
ECO_ROLE_GRADUATE = 'GRADUATE_ENROLLEE'
# 이뤄드림 「신청 가능」 상태 — 업체 status(표시값) 중 작업지시서 Q7 이 고른 두 값.
ECO_OPEN_STATUSES = ('접수중', '신청/운영중')

# ── 이수구분(COMDIV_CD) 묶음 — 이 모듈 한 곳에만 둔다(§4) ─────────────────────
MAJOR_COMDIV = ('I1', 'J1', 'c1', 'K1', 'P1', 'X1', 'C1', 'E1')
SECOND_COMDIV = MAJOR_COMDIV + ('M1', 'N1', 'V1', 'a1', 'e1', 'f1', 'O1', 'W1', 'g1', 'n1')
# 교양 = 숫자 코드 전부 ∪ 아래 문자 코드.
LIBERAL_LETTER_COMDIV = ('A1', 'B1', 'D1')
# 전공 필수 — 순위에서 먼저(교과과정 req_yn='Y' 도 같다).
REQUIRED_COMDIV = ('I1', 'f1', 'V1', 'W1')
# 교직·자유선택은 후보에서 뺀다(수강 중 칸 포함).
EXCLUDED_COMDIV = ('Q1', 'L1')
# 부·복수·융합 등 이수 상태 — 01 승인·02 이수중만 활성으로 본다(NULL 은 제외, architecture-review 위험 8).
ACTIVE_MAJOR_STAT = ('01', '02')
# 이수 판정(finish_yn='Y' 이고 성적 F(9)·U 아님)은 뷰 dc.roadmap_student_course.passed 가 한다(196 ⑨) —
# API 역할은 성적 값을 읽지 않는다.


def terms(now):
    """KST 기준 (이번 학기, 다음 학기). 3~8월=그해 1학기, 9~12월=그해 2학기, 1·2월=전년도 2학기.
    다음 학기: 1→같은 해 2, 2→다음 해 1. 계절학기(smt 3·4)는 후보가 아니다."""
    local = now.astimezone(SEOUL)
    if 3 <= local.month <= 8:
        current = (local.year, 1)
    elif local.month >= 9:
        current = (local.year, 2)
    else:
        current = (local.year - 1, 2)
    upcoming = (current[0], 2) if current[1] == 1 else (current[0] + 1, 1)
    return current, upcoming


def term_label(term):
    return f'{term[0]}-{term[1]}'


# ── 학생 문맥 ──────────────────────────────────────────────────────────────

def student_context(conn, uid) -> dict:
    """후보 판정에 필요한 학생 값. 학사 행이 없는 fixture 학생은 dc.student.grade·학적 재학으로 대신한다
    (강의 후보는 0건). 학년은 stu_schgr(5 이상 그대로), dc_v_usr_inf.grade(평점)는 쓰지 않는다."""
    row = conn.execute(f'''SELECT {ACADEMIC_GRADE} AS grade, a.hofc_sta_cd AS hofc,
      COALESCE(a.univ_cd,'00') AS grad_div, ({ACADEMIC_LEVEL})='대학원' AS graduate,
      u.hakbu_cd, u.major_cd, d.curri_year
      FROM dc.student_login_source a
      LEFT JOIN LATERAL (SELECT x.hakbu_cd,x.major_cd FROM dc.roadmap_student_academic x
                          WHERE x.intg_uid=a.intg_uid LIMIT 1) u ON true
      LEFT JOIN LATERAL (SELECT x.curri_year FROM dc.academic_student_details x
                          WHERE x.intg_uid=a.intg_uid LIMIT 1) d ON true
      WHERE a.intg_uid=%s LIMIT 1''', (uid,)).fetchone()
    student_type = conn.execute('''SELECT student_type FROM dc.current_student_type WHERE student_uid=%s
      ORDER BY decided_at DESC,id DESC LIMIT 1''', (uid,)).fetchone()
    student_type = student_type['student_type'] if student_type else None
    if not row:
        fixture = conn.execute('SELECT grade FROM dc.student WHERE intg_uid=%s', (uid,)).fetchone()
        return {'uid': uid, 'academic': False, 'grade': fixture['grade'] if fixture else None,
                'hofc': ENROLLED, 'programStatus': PROGRAM_STATUS[ENROLLED], 'ecoStatus': ECO_STATUS[ENROLLED],
                'gradDiv': '00', 'graduate': False, 'ownCodes': [], 'curriYear': None, 'secondCodes': [],
                'studentType': student_type}
    second = conn.execute('''SELECT DISTINCT major_code FROM dc.academic_student_majors
      WHERE student_uid=%s AND status_code=ANY(%s) AND major_code IS NOT NULL ORDER BY 1''',
      (uid, list(ACTIVE_MAJOR_STAT))).fetchall()
    return {'uid': uid, 'academic': True, 'grade': row['grade'], 'hofc': row['hofc'],
            'programStatus': PROGRAM_STATUS.get(row['hofc']), 'ecoStatus': ECO_STATUS.get(row['hofc']),
            'gradDiv': row['grad_div'], 'graduate': bool(row['graduate']),
            'ownCodes': [c for c in dict.fromkeys((row['hakbu_cd'], row['major_cd'])) if c],
            'curriYear': row['curri_year'], 'secondCodes': [r['major_code'] for r in second],
            'studentType': student_type}


# ── A. IAP — 드림캐치 비교과 ────────────────────────────────────────────────

def program_candidates(conn, ctx, now, exclude_plan=False, wide=False):
    """모집중·공개됨·(공고 또는 차수) 마감 전·대상 학년·학적이 맞고 그 학생의 신청 행이 없는(취소 포함 —
    PK 때문에 재신청 불가) 비교과. 진단유형은 순서에만 반영한다.
    wide=True(선택 창·요청, 2026-12-18 사용자 확정) = 이미 신청한 비교과도 포함한다(meta.applied)."""
    plan = ('''AND NOT EXISTS(SELECT 1 FROM dc.roadmap_item i
      WHERE i.student_uid=%(uid)s AND i.program_id=p.id)''' if exclude_plan else '')
    applied_sql = 'EXISTS(SELECT 1 FROM dc.program_apply a WHERE a.program_id=p.id AND a.student_uid=%(uid)s)'
    not_applied = '' if wide else 'AND NOT ' + applied_sql
    rows = conn.execute(f'''SELECT p.id,p.title,p.category_code,
      (%(stype)s::text IS NOT NULL AND %(stype)s::text=ANY(p.care_types)) AS care_match,
      w.open_now,w.active_start,w.active_start_date,w.last_end_date,{applied_sql} AS applied
      FROM dc.program p CROSS JOIN {PROGRAM_WINDOWS_SQL.format(p='p', now='%(now)s')}
      WHERE p.status_code='RECRUITING' AND (p.notice_at IS NULL OR p.notice_at <= %(now)s)
        AND {PROGRAM_OPEN_SQL.format(p='p', now='%(now)s')}
        AND (cardinality(p.target_grades)=0 OR %(grade)s::text=ANY(p.target_grades))
        AND (cardinality(p.target_statuses)=0 OR %(pstatus)s::text=ANY(p.target_statuses))
        {not_applied}
        {plan}
      ORDER BY care_match DESC, w.open_now DESC, w.active_start NULLS LAST, p.id''',
      {'uid': ctx['uid'], 'now': now, 'stype': ctx['studentType'], 'pstatus': ctx['programStatus'],
       'grade': None if ctx['grade'] is None else str(ctx['grade'])}).fetchall()
    return [{'kind': 'PROGRAM', 'ref': r['id'], 'title': r['title'], 'rank': index,
             'meta': {'category': r['category_code'], 'careMatch': r['care_match'],
                      'upcoming': (not r['open_now']) and r['active_start'] is not None and r['active_start'] > now,
                      'applyStart': r['active_start_date'], 'applyEnd': r['last_end_date'],
                      'applied': r['applied']}}
            for index, r in enumerate(rows, start=1)]


# ── B. 핵심역량 — 학사 개설 강좌 ─────────────────────────────────────────────

COURSE_SQL = '''WITH lect AS (
  SELECT o.curi_num,o.comdiv_cd,o.open_dept_cd,o.target_dept_cd,o.target_grade,o.lect_goal,
         CASE WHEN o.year=%(cur_y)s AND o.smt=%(cur_s)s THEN 'CUR' ELSE 'NEXT' END AS slot
    FROM dc.roadmap_lecture_open o
   WHERE o.grad_div=%(gd)s AND COALESCE(o.open_stat,'')<>'03'
     AND ((o.year=%(cur_y)s AND o.smt=%(cur_s)s) OR (o.year=%(src_y)s AND o.smt=%(src_s)s))
), scoped AS (
  -- 소속 전공(1) = 학생 학과가 연 과목이거나 학생 학과 교과과정에 있는 과목. 대상학과 목록으로만 맞는 다른 학과
  -- 전공(4)은 범위가 넓어 무관한 과목(예: 성악 실기)이 섞이므로 따로 두고 교양 뒤로 보낸다(로컬 검증 2026-12-03).
  SELECT l.*, CASE
      WHEN l.comdiv_cd=ANY(%(major)s) AND (l.open_dept_cd=ANY(%(own)s)
           OR EXISTS(SELECT 1 FROM dc.roadmap_curriculum c WHERE c.curri_year=%(curri_year)s
                      AND c.curi_num=l.curi_num AND c.dept_cd=ANY(%(own)s))) THEN 1
      WHEN l.comdiv_cd=ANY(%(second_comdiv)s) AND (l.open_dept_cd=ANY(%(second)s)
           OR string_to_array(replace(l.target_dept_cd,' ',''),',') && %(second)s::text[]) THEN 2
      WHEN l.comdiv_cd=ANY(%(major)s)
           AND string_to_array(replace(l.target_dept_cd,' ',''),',') && %(own)s::text[] THEN 4
      WHEN l.comdiv_cd ~ '^[0-9]+$' OR l.comdiv_cd=ANY(%(liberal)s) THEN 3
      -- 5 = 그 밖의 개설 강의(선택 창·요청만, wide). 교직·자유선택은 여기서도 뺀다.
      WHEN %(wide)s AND COALESCE(l.comdiv_cd,'')<>ALL(%(excluded)s) THEN 5 END AS grp
    FROM lect l
), enrolled AS (
  SELECT DISTINCT ON (s.curi_num) s.curi_num,s.comdiv_cd FROM dc.roadmap_student_course s
   WHERE s.intg_uid=%(uid)s AND s.year=%(cur_y)s AND s.smt=%(cur_s)s
     AND (s.finish_yn IS NULL OR s.finish_yn<>'Y') AND COALESCE(s.comdiv_cd,'')<>ALL(%(excluded)s)
   ORDER BY s.curi_num
), cand AS (
  SELECT e.curi_num,1 AS pri,'ENROLLED' AS state,%(cur_term)s AS term,e.comdiv_cd,
         x.grp,x.open_dept_cd,x.target_grade,x.lect_goal
    FROM enrolled e LEFT JOIN LATERAL (SELECT * FROM scoped y WHERE y.curi_num=e.curi_num AND y.slot='CUR'
                                        ORDER BY y.grp NULLS LAST LIMIT 1) x ON true
  UNION ALL
  SELECT y.curi_num,CASE y.slot WHEN 'NEXT' THEN 2 ELSE 3 END,
         CASE y.slot WHEN 'NEXT' THEN %(next_state)s ELSE 'OPEN' END,
         CASE y.slot WHEN 'NEXT' THEN %(next_term)s ELSE %(cur_term)s END,
         y.comdiv_cd,y.grp,y.open_dept_cd,y.target_grade,y.lect_goal
    FROM scoped y WHERE y.grp IS NOT NULL AND %(recommend_open)s  -- 마지막 학기 = 수강 중만(final_semester)
), best AS (
  SELECT DISTINCT ON (c.curi_num) c.* FROM cand c
   WHERE NOT EXISTS(SELECT 1 FROM dc.roadmap_student_course s WHERE s.intg_uid=%(uid)s
           AND s.curi_num=c.curi_num AND s.passed)
     {plan}
   -- wide 의 5(그 밖의 강의)는 같은 과목의 다른 행(전공·교양 등)이 있으면 지지 않게 뒤로(수강 중은 그대로 먼저).
   ORDER BY c.curi_num,(c.pri<>1 AND c.grp=5),c.pri,c.grp NULLS LAST,c.open_dept_cd
), ranked AS (
  SELECT b.*,j.curi_nm,j.cdt_num,cd.code_nm AS comdiv_label,cur.req,cur.gap,
         CASE WHEN replace(b.target_grade,',','') ~ '^[01]{{4}}$' AND replace(b.target_grade,',','')<>'0000'
                   AND %(grade)s::int IS NOT NULL
              THEN substr(replace(b.target_grade,',',''),
                          least(CASE WHEN b.term=%(next_term)s AND b.state<>'ENROLLED' THEN %(next_grade)s::int
                                     ELSE %(grade)s::int END,4),1)='1' END AS grade_fit
    FROM best b
    LEFT JOIN LATERAL (SELECT s.curi_nm,s.cdt_num FROM dc.roadmap_subject s WHERE s.curi_num=b.curi_num
                        ORDER BY (s.use_yn='Y') DESC LIMIT 1) j ON true
    LEFT JOIN LATERAL (SELECT x.code_nm FROM dc.roadmap_comdiv_code x WHERE x.code=b.comdiv_cd
                        ORDER BY (x.use_yn='Y') DESC,x.sort_no LIMIT 1) cd ON true
    LEFT JOIN LATERAL (SELECT bool_or(c.req_yn='Y') AS req,
                              min(abs(c.rec_grade - CASE WHEN b.term=%(next_term)s AND b.state<>'ENROLLED'
                                                         THEN %(next_grade)s::int ELSE %(grade)s::int END)) AS gap
                         FROM dc.roadmap_curriculum c
                        WHERE c.curri_year=%(curri_year)s AND c.curi_num=b.curi_num AND c.dept_cd=ANY(%(codes)s)) cur ON true
)
SELECT * FROM ranked
 ORDER BY (state='ENROLLED') DESC, COALESCE(grp,9),
          CASE WHEN grp IN (1,2) THEN NOT (comdiv_cd=ANY(%(required)s) OR COALESCE(req,false)) END,
          CASE WHEN grp IN (1,2) THEN gap END NULLS LAST,
          CASE WHEN grp IN (4,5) THEN open_dept_cd END,
          (grade_fit IS FALSE),
          CASE WHEN grp=3 THEN comdiv_cd END, curi_nm, curi_num'''


def final_semester(conn, ctx, current):
    """학부 마지막 학기(2학기이고 학년 ≥ 학과 교과과정 연한)면 수강 중인 강의만 후보로 둔다 — 다음 학기는 졸업,
    이번 학기 미수강 강의는 이미 들을 수 없다(2026-12-23 사용자 확정. 1학기는 2학기 추천 유지).
    연한 = 소속 학과 교과과정의 최대 권장학년(5년제 학과 5), 자료가 없으면 4. 대학원은 연한 자료가 없어 그대로 둔다."""
    if ctx['graduate'] or ctx['grade'] is None or current[1] != 2:
        return False
    years = conn.execute('SELECT max(rec_grade) AS n FROM dc.roadmap_curriculum WHERE dept_cd=ANY(%s)',
                         (ctx['ownCodes'],)).fetchone()['n'] if ctx['ownCodes'] else None
    return ctx['grade'] >= max(years or 4, 4)


def course_candidates(conn, ctx, now, exclude_plan=False, wide=False):
    """이번 학기 + 다음 학기 개설 과목(다음 학기 자료가 없으면 작년 같은 학기 = 「개설 예정」) 중
    소속 전공·부/복수전공·교양 범위, 이수한 과목 제외, 과목 단위로 묶어 순위대로. 계절학기 제외.
    학부 마지막 학기(final_semester)는 수강 중인 강의만 돌려준다(개설 강의 추천 없음).
    wide=True(선택 창·요청, 2026-12-18 사용자 확정) = 다른 단과대학 개설 강의도 맨 뒤에 붙인다(scope OTHER).
    생성기는 wide 를 쓰지 않는다 — 자동 생성 범위는 그대로다."""
    if not ctx['academic']:
        return []
    current, upcoming = terms(now)
    recommend_open = not final_semester(conn, ctx, current)
    has_next = recommend_open and conn.execute('''SELECT EXISTS(SELECT 1 FROM dc.roadmap_lecture_open WHERE year=%s AND smt=%s
      AND grad_div=%s AND COALESCE(open_stat,'')<>'03') AS ok''',
      (str(upcoming[0]), str(upcoming[1]), ctx['gradDiv'])).fetchone()['ok']
    source = upcoming if has_next else (upcoming[0] - 1, upcoming[1])
    grade = ctx['grade']
    plan = ('''AND NOT EXISTS(SELECT 1 FROM dc.roadmap_item i WHERE i.student_uid=%(uid)s
           AND i.link_kind='COURSE' AND i.course_curi_num=c.curi_num)''' if exclude_plan else '')
    rows = conn.execute(COURSE_SQL.format(plan=plan), {
        'uid': ctx['uid'], 'gd': ctx['gradDiv'],
        'cur_y': str(current[0]), 'cur_s': str(current[1]), 'src_y': str(source[0]), 'src_s': str(source[1]),
        'cur_term': term_label(current), 'next_term': term_label(upcoming),
        'next_state': 'OPEN' if has_next else 'PLANNED',
        'own': ctx['ownCodes'], 'second': ctx['secondCodes'], 'codes': ctx['ownCodes'] + ctx['secondCodes'],
        'major': list(MAJOR_COMDIV), 'second_comdiv': list(SECOND_COMDIV), 'liberal': list(LIBERAL_LETTER_COMDIV),
        'required': list(REQUIRED_COMDIV), 'excluded': list(EXCLUDED_COMDIV),
        'grade': grade, 'next_grade': None if grade is None else grade + (1 if upcoming[1] == 1 else 0),
        'curri_year': ctx['curriYear'], 'wide': wide, 'recommend_open': recommend_open}).fetchall()
    scopes = {1: 'MAJOR', 2: 'SECOND', 3: 'LIBERAL', 4: 'OPEN_MAJOR', 5: 'OTHER'}
    # 선택 창 필터·표시용 개설 단과대학·학과(dc.department). 교양은 여러 학과가 개설해 학과가 의미 없으므로
    # 「교양」 아래 교양 영역(이수구분)으로 묶는다.
    codes = sorted({r['open_dept_cd'] for r in rows if r['open_dept_cd']})
    depts = {d['dept_code']: d for d in conn.execute('''SELECT DISTINCT ON (dept_code) dept_code,college_code,
      college_name,dept_name FROM dc.department WHERE dept_code=ANY(%s)
      ORDER BY dept_code,is_active DESC''', (codes,)).fetchall()} if codes else {}

    def org(r):
        if r['grp'] == 3:
            return 'LIBERAL', '교양', f"LIBERAL:{r['comdiv_cd']}", r['comdiv_label'] or '교양'
        d = depts.get(r['open_dept_cd']) or {}
        return d.get('college_code'), d.get('college_name'), r['open_dept_cd'], d.get('dept_name')

    return [{'kind': 'COURSE', 'ref': r['curi_num'], 'title': r['curi_nm'] or r['curi_num'], 'rank': index,
             'meta': {'curiNum': r['curi_num'], 'term': r['term'], 'courseState': r['state'],
                      'scope': scopes.get(r['grp']), 'comdivCode': r['comdiv_cd'], 'comdivLabel': r['comdiv_label'],
                      'credits': float(r['cdt_num']) if r['cdt_num'] is not None else None,
                      'openDeptCode': r['open_dept_cd'],
                      'required': bool(r['comdiv_cd'] in REQUIRED_COMDIV or r['req']),
                      'goal': r['lect_goal'], 'targetGrades': target_grades(r['target_grade']),
                      **dict(zip(('collegeCode', 'collegeName', 'deptCode', 'deptName'), org(r)))}}
            for index, r in enumerate(rows, start=1)]


def target_grades(value):
    """개설 대상 학년 원값('1,1,1,1'·'0111' = 학년별 비트, 'A'·'0000'·빈 값 = 전 학년) → [학년]. [] 는 전 학년."""
    bits = (value or '').replace(',', '').strip()
    if not re.fullmatch('[01]{4}', bits) or bits in ('0000', '1111'):
        return []
    return [i + 1 for i, b in enumerate(bits) if b == '1']


# ── C. 이뤄드림 — 토픽 단위 ──────────────────────────────────────────────────

def http_url(value):
    value = (value or '').strip()
    return value if value.lower().startswith(('http://', 'https://')) and len(value) <= 2048 else None


def eco_title(program_name, topic_name):
    """프로그램명(+토픽명이 프로그램명과 다르면 「· 토픽명」)."""
    name = program_name or ''
    topic = (topic_name or '').strip()
    return name + (' · ' + topic if topic and topic != name else '')


def eco_candidates(conn, ctx, now, exclude_plan=False, wide=False):  # wide 는 호출 형식만 맞춘다
    """접수중·신청/운영중, 공개·미삭제, 신청 마감 전, 학년·학적·대상구분이 맞고 그 학생의 해당 토픽
    신청 행이 없는 이뤄드림 토픽. 마감 빠른 순."""
    role = (f"(t.target_role='{ECO_ROLE_ALL}' OR '{ECO_ROLE_GRADUATE}'=ANY(string_to_array(replace(t.target_role,' ',''),',')))"
            if ctx['graduate'] else
            f"(NULLIF(btrim(t.target_role),'') IS NULL OR t.target_role='{ECO_ROLE_ALL}')")
    plan = ('''AND NOT EXISTS(SELECT 1 FROM dc.roadmap_item i WHERE i.student_uid=%(uid)s
        AND i.link_kind='ECO_PROGRAM' AND i.eco_program_id=t.program_id AND i.eco_topic_id=t.topic_id)'''
            if exclude_plan else '')
    rows = conn.execute(f'''SELECT t.program_id,t.topic_id,t.program_name,t.topic_name,t.category1,t.category2,
      t.signin_start_date,t.signin_end_date,t.application_url,left(t.essential_skills,120) AS essential_skills
      FROM dc.roadmap_eco_topic t
      WHERE t.status=ANY(%(statuses)s) AND t.is_public='TRUE' AND t.is_deleted IS DISTINCT FROM 'TRUE'
        AND t.signin_end_date >= (%(now)s::timestamptz AT TIME ZONE 'Asia/Seoul')
        AND (t.target_grade='*' OR %(grade)s::text=ANY(string_to_array(replace(t.target_grade,' ',''),',')))
        AND (t.target_status='*' OR %(estatus)s::text=ANY(string_to_array(replace(t.target_status,' ',''),',')))
        AND {role}
        AND NOT EXISTS(SELECT 1 FROM dc.roadmap_eco_application a WHERE a.student_id=%(uid)s
              AND a.program_id=t.program_id AND a.topic_id=t.topic_id)
        {plan}
      ORDER BY t.signin_end_date, t.program_id, t.topic_id''',
      {'uid': ctx['uid'], 'now': now, 'statuses': list(ECO_OPEN_STATUSES), 'estatus': ctx['ecoStatus'],
       'grade': None if ctx['grade'] is None else str(ctx['grade'])}).fetchall()
    out = []
    for index, r in enumerate(rows, start=1):
        out.append({'kind': 'ECO_PROGRAM', 'ref': f"{r['program_id']}:{r['topic_id']}",
                    'title': eco_title(r['program_name'], r['topic_name']), 'rank': index,
                    'meta': {'programId': r['program_id'], 'topicId': r['topic_id'], 'programName': r['program_name'],
                             'topicName': r['topic_name'], 'category1': r['category1'], 'category2': r['category2'],
                             'signinStart': r['signin_start_date'], 'signinEnd': r['signin_end_date'],
                             'url': http_url(r['application_url']), 'essentialSkills': r['essential_skills']}})
    return out

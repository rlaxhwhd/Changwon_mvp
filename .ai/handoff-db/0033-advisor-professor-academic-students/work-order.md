# 0033 작업지시서 — 전담교수 배정·교수 상담을 학사 학생 기준으로 (rev2, Astra 교정 2026-12-02 · rev1 팀장 2026-12-02)

상태: **ASTRA_APPROVED (조건부)** — 조건은 `architecture-review.md` §3. 승인 revision = **rev2**(이 문서).
Sol 은 rev2 §3 을 그대로 구현한다. **마이그레이션 없음**(API·화면만). 격리 테스트 DB 에서 계약 테스트를 먼저 통과시킨 뒤 로컬에 반영한다.

> rev2 표기: 〔rev2〕 = Astra 가 추가·교정한 곳. 교정 이유는 `architecture-review.md` §2.

## 1. 사용자 지시 (원문, 2026-12-02)

0032 완료 보고의 「전담교수 배정·교수 상담 화면은 기록 자체가 `dc.student` 행을 요구해 그대로다(41명)」에 대해:

> 안돼 로그인 안해도 되어야해 학사기준으로 변경

해석: 조교·교수가 **한 번도 로그인하지 않은 학사 학생**에게도 전담교수를 배정하고, 교수가 상담기록·독려를 남길 수 있어야 한다. 목록·집계도 학사 학생 기준이다.

## 2. 확인한 사실

| 항목 | 사실 | 근거 |
|---|---|---|
| 측정(조교 김하늘) | 학생관리(`/academic-students`) 학사 459명 · **전담교수 배정(`/advisor-assignments/roster`·`/summary`) 「학생 7명」** · 지도학생 상담현황(`/counsel-summary`·`/counsel-status`) 「학생 2명 · 미배정 5명」 | ego-browser round-06(숫자만) |
| 측정(교수 박지훈) | 학생관리 학사 394명 · 지도학생(`/students?professorId=`) 0명 · 홈 학년별 배정·미배정(`/professor-counsel/home` `grades`)은 `dc.student_list` 기준 | ego-browser, `professor_counsel_manage.py:137` |
| 열람 범위 | `dc.staff_student_scope` 는 이미 `department_academic_student_scope`(학사 학생, 179) 를 포함한다 — 범위 자체는 학사 기준이다. `org_assignment` 분기만 `dc.student` 조인 | `pg_get_viewdef` |
| 〔rev2〕 범위의 학적 | `department_academic_student_scope` 는 `user_ty_cd='0001'` 만 거르고 **학적은 거르지 않는다** — 졸업·제적·수료도 범위에 든다. 조교 범위 최대 1,864명 중 재학 459·재학+휴학 660, 교수 범위 최대 1,629명 중 재학 398·재학+휴학 587(로컬 집계, 교수 22·조교 2명) | Astra 집계 |
| 〔rev2〕 `dc.student` 의 학적 | `dc.student_list.status` = `COALESCE(detail->>'enrollmentStatus','재학')` — 학사 로그인 학생은 `detail` 이 NULL 이라 **휴학·졸업도 「재학」으로 보인다**(지금 41명 중 4명이 학사 졸업). 학년·학과도 첫 로그인 값에서 멈춘다 | 뷰 정의·집계 |
| 목록이 `dc.student` 인 곳 | `advisor_assignments.py` `advisor_roster`·`advisor_summary`(FROM `dc.student_list`), `counsel_base`(배정된 학생 — 배정 시 학생 행이 생기면 그대로 동작), `professor_counsel_manage.py` `home` grades, `BASE`(상담 요청이 있는 학생 — 그대로) | 원본 |
| 쓰기가 `dc.student` 를 요구 | `advisor_assignments.assign`(L185: `dc.student JOIN dc.person`), `counsel_records.professor_record`(L148) | 원본 |
| 〔rev2〕 쓰기가 아닌 것 | `send_nudge`(`/advisor-nudges`)는 `dc.person` 만 요구하고, 화면 진입점은 `AssistantAdvisorRecords` 의 `counsel-status` 행(= **활성 배정 학생**)뿐이다 — 배정 때 행이 생기므로 **변경 불필요**. `student_basic`(`GET /professor-counsel/students/{id}`)은 **읽기**다 — GET 에서 행을 만들지 않는다 | 원본·grep |
| 〔rev2〕 FK 폭 | `dc.student(intg_uid)` 를 FK 로 거는 표가 **50개 이상**(배정·상담신청·진단·로드맵·알림 대상 `dc.person` 등). FK 를 학사 쪽으로 옮기는 대안은 범위가 과하다 → 쓰기 시점 서비스 행 생성이 유일한 현실적 경로 | `\d dc.student` |
| 학생 선택 | 교수 상담기록 작성(`ProfessorReportEditor`)의 학생 선택은 공용 `StudentPicker` → `queryStudentRoster`(`/students`, `dc.student`). 같은 피커를 상담신청·집단상담·비교과 상세·추가 심리상담·심리 연계도 쓴다 — **이번 범위는 교수 상담기록만**. 고른 뒤 `GET /professor-counsel/students/{id}` 로 연락처를 읽는다 | grep |
| 학생 행 생성 함수 | `student_login.enroll_student(conn, source)` — `dc.student_login_source` 한 행으로 `dc.person`(alias=intg_uid, kind STUDENT, source academic/local)·`dc.student` 를 `ON CONFLICT DO NOTHING` 으로 만든다. 학생별 `pg_advisory_xact_lock('student-login:'+uid)`. 로그인 세션은 만들지 않는다. 호출자는 지금 `login` 하나(graft) | `student_login.py:25-46` |
| 〔rev2〕 생성 충돌 | 학사 학생 중 `student_no` 가 다른 uid 의 `dc.student` 와 겹침 0 · `intg_uid` 가 다른 사람의 alias 와 겹침 0 · 교직원 `dc.person` 과 겹침 0 · 재학·휴학생의 (단대,학과) 미매핑 0 · 학년 형식 위반 0 | Astra 집계 |
| 〔rev2〕 헤더 인증 | `principal` 은 `kind=STUDENT AND source<>'fixture'` 인 사람의 헤더 로그인을 401 로 막는다 — 미리 만든 학생 행으로 학생을 사칭할 수 없다 | `auth.py:34` |
| 0032 선례 | 진단현황은 첫 로그인 전 학생을 `alias or intg_uid` 로 가리키고 `hasAccount`(= `dc.person` 존재)를 내려 쓰기(권유)를 막았다 | 0032 C |
| 재학생 상수 | `student_contact.ENROLLED='0001'`·`ACADEMIC_STATUS`·`ACADEMIC_GRADE`·`SEX_LABEL`. 학생관리 전체는 `dc.student_login_source` + `dc.academic_student_details` | 0032 |
| 〔rev2〕 마이그레이션 번호 | 193·194 = 0032, 195 = 다른 세션(0031). **0033 은 마이그레이션을 쓰지 않는다** | `backend/migrations/` |

## 3. 설계 (rev2 — Sol 구현 대상)

### A. 쓰기 = 범위 안 학사 재학·휴학생이면 서비스 학생 행을 그 자리에서 만든다

#### A-1. 공용 함수 `student_login.ensure_student(conn, identity, staff_uid)` 〔rev2 구체화〕

`enroll_student` 바로 아래에 둔다(생성 규칙이 로그인과 한 곳).

```python
# 교직원 쓰기 전용(0033): 범위 안 학사 재학·휴학생이면 로그인과 같은 enroll_student 로 서비스 행을 만든다.
# 범위 밖·학사 없음·재학/휴학 아님 → None(호출부가 기존 403/404 로 바꾼다). GET 에서 부르지 않는다.
SERVICE_STUDENT = 'SELECT s.*,p.alias,p.name FROM dc.student s JOIN dc.person p USING(intg_uid) WHERE '

def ensure_student(conn, identity, staff_uid):
    row = conn.execute(SERVICE_STUDENT + 'p.alias=%s OR s.intg_uid=%s', (identity, identity)).fetchone()
    uid = row['intg_uid'] if row else identity
    if not conn.execute('SELECT 1 FROM dc.staff_student_scope WHERE staff_uid=%s AND student_uid=%s',
                        (staff_uid, uid)).fetchone():
        return None
    if row:
        return row
    sources = conn.execute('''SELECT * FROM dc.student_login_source
      WHERE intg_uid=%s AND hofc_sta_cd = ANY(%s) LIMIT 2''', (uid, list(STUDENT_ENROLLED))).fetchall()
    if len(sources) != 1:
        return None
    enroll_student(conn, sources[0])
    return conn.execute(SERVICE_STUDENT + 's.intg_uid=%s', (uid,)).fetchone()
```

- 〔rev2〕 **범위 검사 → 학사 조회 → 생성** 순서. 범위 밖이면 학사 존재 여부도 묻지 않는다(존재 비노출, 0022·0032 와 같음). 범위 밖 학생의 행은 절대 생기지 않는다.
- 〔rev2〕 생성 대상 학적 = **재학(0001)·휴학(0002)**(CLAUDE.md 규칙 8 `STUDENT_ENROLLED`). 졸업·제적·수료·NULL 은 None. 이미 행이 있는 학생은 학적과 무관하게 지금처럼 쓴다(기존 동작 유지). → `architecture-review.md` §8 Q2.
- 〔rev2〕 학적 집합은 `student_contact.py` 에 `STUDENT_ENROLLED = ('0001','0002')` 상수를 하나 더해(주석: CLAUDE.md 규칙 8 — 재학·휴학) 쓰고 SQL 에는 `= ANY(%s)` 로 넘긴다(리터럴 금지). B 의 목록도 같은 상수를 쓴다. `student_contact` 는 import 가 없는 모듈이라 순환 없음.
- 잠금: `enroll_student` 의 `student-login:` xact 잠금 → 호출부의 `advisor:`·idempotency 잠금 순. 로그인은 `student-login:` 하나만 잡으므로 순환이 없다. 같은 학생의 동시 배정 둘은 `student-login:` 에서 줄 서고 `ON CONFLICT DO NOTHING` 으로 행은 하나, 활성 배정은 `uq_advisor_assignment_active` 로 하나(두 번째 409).
- 트랜잭션: 요청 커넥션(`connection` 의존성) 한 트랜잭션 — 이후 단계가 403/404/409/422 로 끝나면 만든 행도 롤백된다. 그래도 **입력 검증(교수·분류 코드)을 `ensure_student` 보다 먼저** 둬서 의도를 코드에 드러낸다.
- 나중에 그 학생이 로그인하면 `login` → `enroll_student` 가 `ON CONFLICT DO NOTHING` 으로 기존 행을 그대로 쓰고 세션만 만든다. 받은 독려 알림·교수 상담기록(완료)·전담교수가 그대로 보인다.

#### A-2. 호출부 〔rev2 교정 — 4곳 → 2곳〕

| 엔드포인트 | 변경 |
|---|---|
| `POST /advisor-assignments`(`assign`) | 역할 검사 → **교수 검증(422)** → `ensure_student(conn, body.studentId, user uid)` → None 이면 지금과 같은 `403 OUT_OF_SCOPE` → `advisor:` 잠금 → idempotency → INSERT. 〔rev2〕 `snapshot.status` 를 `detail.enrollmentStatus` 기본 「재학」 대신 학사 학적(`ACADEMIC_STATUS`, `dc.student_login_source` 한 행 점조회; 없으면 지금 식)으로 — 휴학생이 「재학」으로 박제되지 않게 |
| `POST /counsel-records/professor`(`professor_record`) | 역할 검사 → **분류 코드 검증(422)** → `ensure_student(...)` → None 이면 지금과 같은 `404 지도학생을 찾을 수 없습니다` → `direct_record` 그대로 |
| `POST /advisor-nudges` | 〔rev2〕 **변경 없음** — 대상은 활성 배정 학생뿐(배정 때 행 생성) |
| `GET /professor-counsel/students/{id}`(`student_basic`) | 〔rev2〕 **행을 만들지 않는다.** A-3 |

#### A-3. `student_basic` 읽기 대체 〔rev2 추가〕

교수 피커가 학사 학생(id = intg_uid)을 고른 직후 부른다. 지금은 `student_access`(= `dc.student` 필요)라 미로그인 학생에서 404.

- `professor(user)` 유지 → uid 해석: `dc.person`(kind STUDENT) alias/intg_uid 로 찾고 없으면 identity 그대로 → `staff_may_read(conn,user,uid)`(= `student_access` 의 교수 판정과 같은 SQL) 실패 시 404.
- 값: 서비스 값(`person.profile`·`student.detail` 의 phone/email/sex·gender)이 비어 있으면 학사 값으로 채운다 — `growth.academic_contact(conn, uid)` 의 `mobile`·`email`, 성별은 `dc.academic_student_details.sex_code` 로 `SEX_LABEL`(「없음」이면 `''`). 서비스 행도 학사 행도 없으면 404.
- 응답 키 `phone, email, sex`(모두 문자열) 불변. `academic_contact` docstring 의 「호출처」에 이 범위 검사 뒤 경로를 더한다.
- 노출 범위: 같은 교수는 이미 `/academic-students/{id}` 상세에서 같은 학사 연락처를 본다 — 새 노출 없음.

### B. 목록·집계 = 학사 학생

#### B-1. `advisor_roster`·`advisor_summary` 〔rev2 구체화〕

- 〔rev2〕 역할: `staff_role in ('assistant','professor')` 가 아니면 `403 OUT_OF_SCOPE`(`counsel_base` 와 같음). 지금은 상담사도 `scope()`=`true` 로 부를 수 있는데, 학사 원천에서는 재학·휴학 11,138명 전체가 되므로 막는다(화면 진입점은 조교 `/assistant/advisor`·교수 summary 뿐).
- **모집단** = 범위 안 학사 학생 중 `hofc_sta_cd = ANY(STUDENT_ENROLLED)` **또는 활성 배정이 있는 학생**. 〔rev2〕 뒤쪽 조건은 배정 뒤 졸업·제적한 학생이 목록에서 사라져 해제할 수 없게 되는 것을 막는다.
- 원천 CTE(두 엔드포인트 공통, `ROSTER_CTE` 상수 하나):

```sql
WITH roster AS MATERIALIZED (
  SELECT a.intg_uid, COALESCE(p.alias, a.intg_uid) AS id, a.student_no, a.name,
    COALESCE(NULLIF(a.dept_name,''),'소속 미등록') AS major_label, a.college_name,
    {ACADEMIC_GRADE} AS grade, {ACADEMIC_STATUS} AS status,
    aa.id AS assignment_id, aa.assigned_on, aa.professor_uid
  FROM dc.student_login_source a
  LEFT JOIN dc.person p ON p.intg_uid=a.intg_uid AND p.kind='STUDENT'
  LEFT JOIN dc.advisor_assignment aa ON aa.student_uid=a.intg_uid AND aa.released_at IS NULL
  WHERE EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=a.intg_uid)
    AND (a.hofc_sta_cd = ANY(%s) OR aa.id IS NOT NULL)
)
```

- 필터(지금 키 그대로, 대상 열만 학사로): `professorId`(교수는 본인 강제) → `professor_uid` 또는 `pp.alias`, `tab` → `assignment_id IS [NOT] NULL`, `filters.year`/`year` → `extract(year from assigned_on)`, `filters.major` → `major_label`, `filters.grade` → `grade::text`, `filters.status` → `status`, `departments` → `major_label = ANY(%s)`(지금과 같은 학과명 비교 — 기존 부채 유지, `dc.student.major_label` 도 같은 학사 `dept_name` 에서 왔다), `q` → `concat_ws(' ',name,student_no) ILIKE`.
- **roster 응답**: count 와 페이지를 **한 문장**(`filtered AS MATERIALIZED` → `paged AS MATERIALIZED ... LIMIT/OFFSET` → `SELECT (SELECT count(*) FROM filtered), jsonb_agg(...)`, `academic_students.students` 와 같은 형태)으로. 정렬 `(assignment_id IS NOT NULL), assigned_on DESC NULLS LAST, student_no, intg_uid`. 서비스 지표는 **페이지 행에만** `LEFT JOIN dc.student_list v ON v.intg_uid=paged.intg_uid`, 교수 이름은 `LEFT JOIN dc.person pp ON pp.intg_uid=paged.professor_uid`.
- **행 DTO**: 키 집합은 지금 `students.roster()` + `advisor` 그대로(새 키 없음).
  - 학사: `id`(= `COALESCE(alias, intg_uid)`), `studentNo`, `name`, `major`, `grade`, `status`, `collegeName`.
  - 서비스(행 없으면 기본값): `studentType`·`tier`·`gpa`·`phone`·`language`·`competencyScore`·`typeScores`·`targetRole`·`targetCompanySummary`·`roadmapSummary` → `null`, `progress`·`programCount`·`counselCount` → `0`, `star`·`hasRoadmap`·`hasDetail` → `false`.
  - `advisor`: 지금과 같은 `{professorId, professorName, assignedAt}` 또는 `null`.
  - 〔rev2〕 `hasAccount` 는 넣지 않는다 — 쓰기가 미로그인 학생에게도 되므로 화면이 가를 일이 없다.
- **summary 응답**: 지금 키(`all, assigned, unassigned, years, professors`) + 〔rev2〕 **`options: {majors: string[], grades: number[], statuses: string[]}`**(같은 roster CTE 의 정렬된 고유값, NULL 제외) 한 키 추가. 같은 roster CTE 위에서 한 문장. `professors` 는 지금처럼 `pp.alias id, pp.name, count`.
  - 이유: `AssistantAdvisor` 의 학과·학년 선택지가 지금 `getRosterFilterOptions`(= `/students/metadata`, `dc.student`)에서 와서 학사 목록과 맞지 않는다. `/academic-students/metadata` 는 `departments` 를 받지 않는다.

#### B-2. 교수 홈 `grades` 〔rev2 구체화〕

```sql
SELECT {ACADEMIC_GRADE} AS grade, count(aa.id) AS assigned, count(*)-count(aa.id) AS unassigned
FROM dc.student_login_source a
LEFT JOIN dc.advisor_assignment aa ON aa.student_uid=a.intg_uid AND aa.released_at IS NULL
WHERE a.hofc_sta_cd=%s   -- student_contact.ENROLLED: 지금 v.status='재학' 의미 그대로(재학만)
  AND EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=a.intg_uid
             AND g.source<>'advisor_assignment')
GROUP BY 1 ORDER BY 1
```

응답 shape(`grade, assigned, unassigned`) 불변. 학년 NULL 은 지금처럼 한 묶음으로 나온다(로컬 재학생 학년 형식 위반 0).

#### B-3. `counsel_base`(지도학생 상담현황) 〔rev2 추가 — 작게〕

모집단(활성 배정 학생)은 그대로다 — 배정에는 행이 있으므로. 다만 표시·필터 값 `grade`·`status`·`major_label`·`college_name` 을 학사 값으로: `assigned` CTE 에 `LEFT JOIN dc.student_login_source a ON a.intg_uid=v.intg_uid` 를 더하고 `COALESCE(학사식, v.열)`. 이유: 이번에 휴학생도 배정할 수 있게 되므로, `v.status`(= 「재학」 고정)로는 「휴학」 필터·표시가 틀린다. 응답 키·타입 불변.

#### B-4. `BASE`(교수 상담 목록·통계) — 〔rev2 확인〕 **변경 없음.** 상담 요청이 있는 학생은 행이 있다(FK).

### C. 교수 상담기록 작성의 학생 선택 〔rev2 결정〕

- `StudentPicker` 에 prop **`source?: 'service' | 'academic'`(기본 `'service'`)** 하나를 더한다. `'academic'` 이면 목록 `queryAcademicStudents`(`/academic-students`), 선택지 `fetchAcademicStudentMetadata()`(`/academic-students/metadata`)를 쓰고 `departments`·`professorId` 는 보내지 않는다. 필터 키(`major`·`grade`·`status`)·`Paginated<RosterStudent>`·`RosterMetadata` 타입은 두 원천이 같다.
- `ProfessorReportEditor` 만 `<StudentPicker source="academic" …>`. 나머지 5개 사용처는 건드리지 않는다.
- 범위: 교수는 `/academic-students` 에서 `authorize()` 가 범위 모드(`staff_student_scope`)라 담당 범위의 학사 학생만 보인다. 기본 `enrolledOnly` → `filters.status=재학`.
- 고른 행의 `id` = intg_uid → `GET /professor-counsel/students/{id}`(A-3) → 저장 `POST /counsel-records/professor`(A-2, `s.intg_uid=%s` 로 매칭).
- 학생정보 보기(`StudentDetailModal role="professor"`)는 이미 미로그인 학사 학생을 지원한다(`AcademicStudentContent`, `hasServiceProfile`) — 변경 없음.

### D. 프론트 로더 〔rev2 추가〕

- `src_admin/data/advisorAssigns.ts`: `AdvisorSummary` 에 `options` 를 더하고 `getAdvisorFilterOptions(departments)` 를 낸다(없으면 빈 배열).
- `AssistantAdvisor.tsx`: `getRosterFilterOptions(departments)` → `getAdvisorFilterOptions(departments)`. 그 밖의 화면 로직·문구 그대로(「담당 학과 학생 {counts.all}명」은 이제 학사 기준).
- `professorCounselManage.ts`·홈 화면: shape 불변이라 변경 없음.

### E. 문서

`docs/STUDENT_LOGIN.md`(서비스 학생 행은 첫 로그인 **또는 범위 안 교직원의 배정·교수 상담기록**에서 생긴다), `DB.md` 해당 절, `SPEC.md` 전담교수 배정·교수 상담 절의 모집단 문장. CLAUDE.md 의 「우리 쪽 행은 첫 로그인 때 생긴다」 문장 갱신은 팀장 판단. `DB_SCHEMA.md` 는 스키마 변경이 없어 손대지 않는다.

## 4. 검증 〔rev2 교정〕

- 격리 DB 계약 테스트(`tests/test_advisor_assignment_picker.py`·`test_professor_counsel_manage.py` 확장 또는 `test_advisor_academic_students.py` 신설 — 픽스처는 합성 학사 행):
  1. **배정**: 범위 안·학사 재학·서비스 행 없음 → 201, `dc.person`·`dc.student` 각 +1(`source='academic'`, `alias=intg_uid`), DTO `studentId`=intg_uid, `snapshot.status`=학사 학적. 같은 `Idempotency-Key` 재요청 → 같은 id·행 수 불변. 다른 키 → 409 `ALREADY_ASSIGNED`·행 수 불변.
  2. **휴학생** 배정 201 · **졸업생**(행 없음) 403 + 행 0 · **범위 밖** 학사 재학생 403 + 행 0 · **잘못된 교수** 422 + 행 0(롤백).
  3. **교수 상담기록**: 범위 안 미로그인 재학생 → 201(신청 DONE + 기록 + 이벤트 2 + 학생 행) · 같은 키 재요청 같은 응답 · 범위 밖 404 + 행 0 · 잘못된 분류 422 + 행 0.
  4. **나중 로그인**: 위 학생이 `/auth/student/login` → 200, 같은 `id`, `dc.student` 행 1개 그대로, 본인 `/counsel-records` 에 그 기록(완료)이 보인다.
  5. **동시성**: 서비스 행 없는 같은 학생에게 서로 다른 키로 배정 2건을 별도 커넥션에서 동시에 → 201 하나·409 하나, `dc.student` 1행. (스레드 테스트가 어려우면 두 번째 커넥션이 `student-login:` 잠금에서 기다리는지 `pg_locks` 로 확인)
  6. **roster**: `totalCount` = 범위 안 재학·휴학 ∪ 활성 배정(졸업 후에도 배정이 있으면 포함), 서비스 행 없는 학생 행의 `id`=intg_uid·`hasDetail=false`·`studentType=null`·`progress=0`, **키 집합이 지금과 같음**, `status` 학사값(휴학 → 「휴학」), `filters.status=재학`·`tab`·`departments`·`q`·`year` 동작, 교수는 본인 배정만.
  7. **summary**: `all = assigned + unassigned`, `options` 키 3개·정렬·NULL 없음, 나머지 키 불변. 상담사 역할 → 403.
  8. **교수 홈 grades**: 범위(advisor_assignment 가지 제외) 안 학사 **재학**생 수 = Σ(assigned+unassigned), 서비스 행 없는 학생 포함, 휴학 제외.
  9. **student_basic**: 서비스 행 없는 범위 안 학생 → 200(학사 연락처), 범위 밖 404, **호출 전후 `dc.student` 행 수 같음**(GET 은 만들지 않는다).
  10. **counsel-status**: 배정된 휴학생 `status=휴학`, `filters.status=휴학` 으로 걸러짐.
- 회귀: 기준선 10 failed 와 같은 집합(기존 실패 4건 제외 규칙 유지). `npx.cmd tsc -b` 0.
- 로컬 반영(`npm run docker:up`, 마이그레이션 없음) 후 ego-browser:
  - 조교: `/assistant/advisor` — 요약·목록 숫자가 학사 기준(재학 기본 필터 기준 459 근처)인지, `summary`·`roster` 호출 수·시간·크기, 미로그인 학생 배정 성공 → 지도학생 상담현황에 그 학생 등장 → 독려 성공.
  - 교수: 홈 학년별 숫자, 상담기록 작성에서 미로그인 학생 검색·선택(연락처 채워짐)·저장.
  - 상담사(career) 부팅 `/bootstrap/profiles` 의 시간·크기를 **배정 전후** 기록(§ `architecture-review.md` §5 위험 1).
  - 콘솔 0·실패 요청 0. 학생 값·학번은 출력·기록하지 않는다(건수·시간·크기만).
- 서버 반영 없음.

# 0033 architecture-review — 전담교수 배정·교수 상담을 학사 학생 기준으로

- 리뷰어: Astra(DB 설계 리뷰) · 2026-12-02
- 대상: `work-order.md` rev1(팀장) → **rev2 로 직접 교정**
- **판정: ASTRA_APPROVED — 조건부(APPROVED WITH CONDITIONS)**. 승인 revision = **rev2**. 조건은 §3. 사용자 확인 항목(§8)은 모두 비차단 — 기본값으로 진행.
- **마이그레이션 없음.** API(`student_login`·`advisor_assignments`·`counsel_records`·`professor_counsel_manage`·`student_contact`)와 화면(`StudentPicker`·`ProfessorReportEditor`·`advisorAssigns.ts`·`AssistantAdvisor.tsx`)만.
- DB 에 적용한 것 없음. 로컬 `dreamcatch-dev-db` 에서 읽기 집계와 `BEGIN → SET LOCAL jit=off → EXPLAIN ANALYZE → ROLLBACK` 측정만 했다(교직원 uid 는 psql `\gset` 로 화면에 찍지 않음, 임시 SQL 파일은 컨테이너에서 지움). 출력은 건수·시간뿐 — 학번·이름·개별 값 없음. Oracle·업체 접속 없음. 다른 세션 파일(0031·195)은 건드리지 않았다.
- 확인한 원본: `backend/app/student_login.py`·`auth.py`·`advisor_assignments.py`·`counsel_records.py`·`professor_counsel_manage.py`·`students.py`(`profiles`·`scope`·`roster`)·`academic_students.py`·`student_contact.py`·`stats.py`(`population`)·`sms.py`·`care7_participation.py`·`counsel.py`(`visibility`)·`db.py`·`growth.academic_contact`, 마이그레이션 194, `src_admin/components/StudentPicker.tsx`·`ProfessorReportEditor.tsx`·`StudentDetailView.tsx`, `src_admin/data/advisorAssigns.ts`·`profCounselRecords.ts`·`academicStudents.ts`·`staffPageData.ts`, `src_admin/pages/AssistantAdvisor.tsx`·`AssistantAdvisorRecords.tsx`·`DiagnosisStatus.tsx`, `App.tsx` 라우트, 뷰 정의(`staff_student_scope`·`department_academic_student_scope`·`student_login_source`·`student_list`), `\d dc.student`·`\d dc.person`(FK), 인덱스.
- 도구: graft `graft_trace_calls` 로 `enroll_student` 호출자(= `login` 하나)를 확인했고, `StudentPicker` 는 graft 에 호출 간선이 없어 grep 으로 6개 사용처를 확인했다. Atlas 기억 도구는 이 세션에 없어 조회·저장하지 않았다. ECC `database-reviewer` 는 별도 호출하지 않았다(같은 렌즈로 직접 검토).

## 1. 사실 검증 결과(rev1 §2)

| rev1 사실 | 판정 | 보충 |
|---|---|---|
| 범위 = 학사 기준 | 맞음 | **누락:** 학사 범위 가지는 학적을 거르지 않는다 — 조교 최대 1,864명(재학 459·재학+휴학 660), 교수 최대 1,629명(재학 398·재학+휴학 587). 목록은 학적을 걸어야 한다 |
| 목록이 `dc.student` 인 곳 | 맞음 | 보강: `dc.student_list.status` 는 `detail` 이 NULL 인 학사 로그인 학생을 전부 「재학」으로 낸다(41명 중 학사 졸업 4명) — 학적 표시는 학사 값이어야 한다 |
| 쓰기가 `dc.student` 를 요구(4곳) | **부분 틀림** | `assign`·`professor_record` 2곳만. `send_nudge` 는 `dc.person` 만 요구하고 화면 진입점이 배정 학생 행뿐 → 배정 때 이미 행이 있다. `student_basic` 은 GET — 읽기에서 행을 만들면 안 된다 |
| `enroll_student` | 맞음 | 호출자 `login` 하나(graft). 충돌(학번·alias·교직원 겹침, 학과 미매핑, 학년 형식) 모두 0 |
| 상담사 `bootstrap/profiles` 부작용 | 맞음 — **비용 확인** | 상담사는 `dc.student` 전원을 `profile()`(학생당 쿼리 약 8~10개, DB 시간 ≈1.4ms)로 돈다 → §5 위험 1 |
| 개인통계 `mine` 부작용 | 맞음 | `mine` = 「내 범위의 `dc.student`」. 생성된 학생이 범위의 개인통계에 들어온다 → §8 고지 |
| `counsel_base`·`BASE` 그대로 | 맞음 | `BASE` 그대로. `counsel_base` 모집단은 그대로지만 표시 학적이 틀려 작게 고친다(rev2 B-3) |

## 2. 교정한 설계와 근거

1. **쓰기 경로 = 쓰기 시점 서비스 행 생성(채택).** `dc.student(intg_uid)` 를 FK 로 거는 표가 50개가 넘는다(배정·상담신청·진단·로드맵·알림·채용…). FK 를 `dc.person` 이나 학사로 옮기는 대안은 50+ 표·뷰·조인을 바꾸는 대공사이고, 학사 행은 동기화가 지우고 다시 넣는 사본이라 FK 대상으로 부적절하다. 「학사 uid 를 그대로 키로 쓰는 별도 배정 표」 대안은 배정·상담 이력이 학생 로그인 뒤 두 벌이 된다. → `enroll_student` 재사용이 가장 단순하고, 로그인과 생성 규칙이 한 함수다.
2. **생성 순서 = 범위 → 학사 → 생성.** 범위 밖은 학사 존재도 묻지 않는다(존재 비노출). 범위 밖 학생의 행은 생기지 않는다. 생성 학적은 재학·휴학(규칙 8)만 — 졸업·제적 학생에게 서비스 계정을 새로 만들지 않는다. 이미 행이 있는 학생은 지금 동작 그대로.
3. **호출부 4 → 2.** `send_nudge` 는 배정 학생에게만 화면에서 불리고, 배정 때 행이 생기므로 바꿀 필요가 없다. `student_basic` 은 GET 이라 학사 연락처로 대체한다(rev2 A-3) — GET 이 쓰기를 하면 열람만으로 계정이 생기고, 캐시·프리페치·재시도가 쓰기를 일으킨다.
4. **동시성.** 같은 학생 동시 배정: `student-login:` xact 잠금에서 줄 서고 `ON CONFLICT DO NOTHING` 으로 행 1개, `uq_advisor_assignment_active` 로 활성 배정 1개(두 번째 409). 잠금 순서는 `student-login:` → `advisor:`/idempotency 로 고정, 로그인은 앞의 것 하나만 잡아 순환 없음. 재시도(같은 Idempotency-Key)는 이미 만든 행을 찾고 저장된 응답을 돌려준다. 실패한 요청은 같은 트랜잭션이라 만든 행까지 롤백된다(`connection` 의존성 = psycopg 풀 컨텍스트, 예외 시 롤백).
5. **나중 로그인.** `login` 이 같은 `enroll_student` 를 부르므로 `ON CONFLICT DO NOTHING` → 기존 행 사용, 세션만 만든다. 헤더 인증은 `kind=STUDENT AND source<>'fixture'` 를 401 로 막아 미리 만든 행으로 사칭할 수 없다. 학년·학과는 생성 시점 값에서 멈춘다 — 첫 로그인 때와 같은 기존 성질(그래서 목록 표시는 학사 값을 쓴다).
6. **목록 모집단 = 범위 ∩ (재학·휴학 ∪ 활성 배정).** 활성 배정 조건이 없으면 배정 뒤 졸업한 학생이 목록에서 사라져 해제할 수 없다. 교수 홈 `grades` 는 지금 의미(「재학생」, `v.status='재학'`)를 그대로 학사 재학(0001)으로.
7. **DTO 식별자.** `id = COALESCE(person.alias, intg_uid)` — 학사 학생은 생성 후에도 alias = intg_uid 라 **생성 전후로 id 가 바뀌지 않는다**(화면 선택 상태·내보내기 선택이 안 깨짐). fixture 학생만 alias 가 다르다. `hasAccount` 는 넣지 않는다(쓰기가 막히지 않으므로 화면이 가를 일이 없다). 키 집합은 지금 `roster()` 와 같게, 서비스 값은 페이지 행에만 붙인다.
8. **summary `options` 한 키 추가.** 조교 화면의 학과·학년 선택지가 `/students/metadata`(서비스 학생)에서 와서 학사 목록과 어긋난다. `/academic-students/metadata` 는 `departments` 를 받지 않아 재사용할 수 없다. 같은 roster CTE 에서 함께 뽑으면 추가 요청 0, 비용 ≈0(R2 측정에 포함).
9. **역할 제한.** roster·summary 를 조교·교수만으로 — 학사 원천에서 상담사의 `scope()=true` 는 11,138명 전체가 된다. 라우트·로더는 이미 조교·교수뿐(`App.tsx`, `staffPageData.ts`)이라 화면 영향 없음.
10. **피커 = prop 하나.** `StudentPicker` 의 다른 5개 사용처(상담신청·집단상담·비교과·추가 심리상담·심리 연계)는 서비스 학생 전제 기능이라 그대로 두고, `source='academic'` 일 때만 `/academic-students`(교수는 `authorize()` 범위 모드)로 바꾼다. 응답 타입이 같아 렌더 코드는 그대로.
11. **`counsel_base` 표시 학적.** 이번에 휴학생도 배정할 수 있게 되므로 「재학」 고정 표시·필터가 눈에 띄게 틀린다 — 학사 값 COALESCE 로 고친다. 모집단·키 불변.
12. **마이그레이션 불필요.** 표·제약·인덱스 변경이 없다. 필요한 인덱스(`ix_dc_v_usr_inf_intg_uid`·`ix_dc_v_usr_inf_hakbu_cd`·`uq_advisor_assignment_active`·`student_pkey`·`person_pkey`)가 모두 있다.

## 3. 필수 조건 (Sol·팀장 — 하나라도 빠지면 승인 무효)

1. `ensure_student` 는 rev2 A-1 순서(범위 → 학사 재학·휴학 1행 → `enroll_student`) 그대로. 범위 밖·졸업 학생에게 행 0 을 테스트로 증명.
2. GET 엔드포인트(`student_basic` 포함)에서 `ensure_student`/`enroll_student` 를 부르지 않는다.
3. 학적 집합은 `student_contact.STUDENT_ENROLLED`(재학·휴학)·`ENROLLED`(재학) 상수로만 — SQL 리터럴 금지(규칙 8).
4. roster·summary 응답의 기존 키·타입 불변. 추가는 summary `options` 하나뿐. roster count 와 페이지는 한 문장(같은 스냅샷).
5. 서비스 지표(`dc.student_list`)는 **페이지 행에만** 조인 — 모집단 전체에 조인하지 않는다.
6. `StudentPicker` 변경은 `source` prop 하나, 기본값은 지금 동작. 다른 5개 사용처 diff 0.
7. 로컬 검증에 상담사 `/bootstrap/profiles` 시간·크기를 배정 전후로 기록(§5 위험 1).
8. 학생 값 비출력 — 테스트·로그·보고서·`implementation.md` 모두 건수·시간·크기만.

## 4. 예상 주요 query 와 인덱스 대응표

측정: 로컬 PG, 0032 정리 후(`dc_v_usr_inf` 36,692행), warm, `jit=off`(앱과 같음). 범위 = 가장 큰 조교(1,864명)·교수(1,629명).

| query | 경로·인덱스 | 실측 |
|---|---|---|
| 범위 전개(`staff_student_scope`, 조교 1인) | 학과 가지 `ix_dc_v_usr_inf_hakbu_cd` Index Scan + UNION HashAggregate | ≈5~10ms(아래 모두에 포함) |
| roster count+page 한 문장(R1, MATERIALIZED roster → filtered → paged 20, 페이지에만 `student_list`) | `dc_v_usr_inf` seq 36.7k + Hash Join 범위, 활성 배정 Hash Left Join | **25~32ms** |
| 같은 내용, 범위 CTE 를 먼저 만들어 학생 뷰에 Nested Loop(A1·A3) | 행마다 학생 뷰 점조회 | 60~72ms — R1 형태 권장 |
| summary + options 한 문장(R2) | R1 과 같은 roster CTE | **22~26ms** |
| 교수 홈 grades(학사, 재학) | `dc_v_usr_inf` seq(재학 8.3k 필터) + Hash Join 범위 | **15.6ms** (지금 `student_list` 판 18.4ms) |
| 쓰기 범위 점검(`staff_student_scope` staff+student 점조회) | 같은 뷰, 학생 조건 push-down | 4.2ms |
| 생성(`enroll_student`) | `person_pkey`·`student_pkey`·`dc.department` pkey | 점 INSERT 2건 |
| `profile()` 1명(상담사 부팅) | `student_gpa`·`roadmap_progress`·역량 3뷰·유형 | DB ≈1.4ms + 왕복 8~10회 |

새 인덱스 없음. `dc_v_usr_inf` seq 는 0032 A-3 이후 36.7k행·≈12ms 라 부분 인덱스 이득이 없다(0032 §2-9 에서 같은 시험 기각).

## 5. 위험·rollback 검토

| 위험 | 판단 |
|---|---|
| 1. 상담사 `/bootstrap/profiles` 증가 | 상담사는 `dc.student` 전원을 학생당 쿼리 8~10개로 돈다(N+1). 배정은 한 명씩(일괄 UI 없음)이라 증가는 점진적이지만, 조교 2명이 범위 재학·휴학생을 모두 배정하면 최대 +1,320행 → 부팅 수 초 증가 추정. **학생 로그인이 늘어도 똑같이 생기는 기존 구조 문제**라 0033 차단 사유는 아니다 — 조건 7 로 측정하고, §9 후속 권고 |
| 2. 「로그인 학생」 의미 변화 | `dc.student` = 「로그인했거나 교직원이 배정·교수상담을 기록한 학생」. 상담사 `/students` 목록·개인통계 `mine`·진단현황 `hasAccount`(「첫 로그인 전」 표시)가 생성된 학생을 로그인 학생처럼 다룬다. KPI·전체통계(0032, 학사 기준)·`student_contact`(「account creation is not participation」)는 영향 없음. §8 고지 |
| 3. 다른 쓰기 경로 노출 | 생성된 학생은 상담사 피커·학생 상세(`student_access`, 범위)에 나타나 상담신청·집단상담 등 다른 쓰기가 가능해진다 — 로그인 학생과 같은 권한 규칙이라 새 권한 구멍은 없다 |
| 4. 알림 | 교수 독려는 `dc.notification` 행일 뿐(문자·푸시 없음), 학생이 로그인하면 보인다. 문자(`sms.dispatch_student_sms`)는 `dc.student` 존재를 확인하지만 독려 경로에서 부르지 않는다 |
| 5. 동시 로그인 | 배정 트랜잭션이 `student-login:` 잠금을 커밋까지 쥔다 → 같은 학생의 로그인이 그동안(수십 ms) 기다린다. 무해 |
| 6. 교직원과 같은 uid | `enroll_student` 가 409 를 낸다(로컬 겹침 0). 호출부는 그대로 전파 |
| 7. 학과명 필터 | `departments` 는 지금처럼 학과명 비교(기존 부채). `dc.student.major_label` 도 같은 학사 `dept_name` 출신이라 생성 전후 결과가 같다 |

**Rollback**
- 코드: 커밋 되돌리기(마이그레이션 없음). summary `options` 는 추가 키라 옛 화면이 무시한다.
- 데이터: 생성된 `dc.person`·`dc.student` 행은 **남긴다** — 배정·상담기록이 FK 로 참조하고, 로그인 때 만들어지는 행과 구별되지 않는 정상 행이다(옛 코드에서도 그대로 동작). 지워야 한다면 참조 행이 없는 것만 대상인데, 생성 표지가 없어 로그인 학생과 가를 수 없다 → 지우지 않는 것이 rollback 계획이다.

## 6. JSON 호환성 테스트 항목

- `GET /advisor-assignments/roster`: `items[*]` 키 집합 = 지금 `students.roster()` 키 + `advisor` (추가·삭제 0). `id`·`studentNo`·`name`·`major`·`status` 문자열, `grade` int|null, `progress`·`programCount`·`counselCount` int, `star`·`hasRoadmap`·`hasDetail` bool, `advisor` 객체|null. `totalCount`·`page`·`pageSize` 불변.
- `GET /advisor-assignments/summary`: `all, assigned, unassigned`(int), `years`(string[] 내림차순), `professors`([{id,name,count}]) 불변 + `options{majors:string[], grades:int[], statuses:string[]}`.
- `POST /advisor-assignments`: 응답 `dto()` 키 불변, `snapshot.status` 는 학사 학적 라벨.
- `POST /counsel-records/professor`: `record_dto` 키 불변.
- `GET /professor-counsel/home`: `grades[*]` = `{grade:int|null, assigned:int, unassigned:int}` 불변.
- `GET /professor-counsel/students/{id}`: `{phone, email, sex}` 문자열 불변.
- `GET /advisor-assignments/counsel-status`·`counsel-summary`: 키 불변(값만 학사 학적).

## 7. Sol 실행 순서

1. graft 로 `enroll_student`·`advisor_roster`·`advisor_summary`·`counsel_base`·`home`·`student_basic`·`StudentPicker`·`getRosterFilterOptions` 호출자를 다시 확인. `backend/migrations/` 를 보고 0033 이 번호를 쓰지 않음을 재확인.
2. `student_contact.STUDENT_ENROLLED` → `student_login.ensure_student` → 테스트 1·2·5.
3. `assign`·`professor_record` 호출부 → 테스트 1~4.
4. `student_basic` 학사 대체 → 테스트 9.
5. `advisor_roster`·`advisor_summary`(공통 CTE, 역할 제한, `options`) → 테스트 6·7.
6. 교수 홈 `grades` → 테스트 8. `counsel_base` 학적 표시 → 테스트 10.
7. 프론트: `StudentPicker` `source` prop + `ProfessorReportEditor`, `advisorAssigns.ts` `options` + `AssistantAdvisor.tsx`. `npx.cmd tsc -b`.
8. 전체 회귀(기준선 10 failed 동일).
9. 문서(rev2 E).
10. 팀장 확인 후 `npm run docker:up` → ego-browser(rev2 §4) → `implementation.md`·`verification.md`.

## 8. 사용자 결정·확인이 필요한 업무 의미 (모두 비차단 — 기본값으로 진행)

- **Q1 전담교수 배정 목록의 대상 학적.** 기본값 = **재학 + 휴학**(CLAUDE.md 규칙 8 `STUDENT_ENROLLED`) + 이미 배정된 학생(졸업해도 해제할 수 있게). 화면 기본 필터는 지금처럼 「재학」이라 첫 화면 숫자는 재학 기준이고, 상단 「담당 학과 학생 N명」은 휴학 포함 수다. 재학만 원하면 상수 하나만 바뀐다. 교수 홈 학년별 숫자는 지금 의미대로 재학만.
- **Q2 계정이 없는 졸업·제적·수료생에게도 배정·교수 상담기록을 남겨야 하나.** 기본값 = **아니오**(재학·휴학만 서비스 행을 만든다). 이미 로그인한 적 있는 학생은 학적과 무관하게 지금처럼 된다.
- **고지(결정 아님):** 배정·교수 상담기록을 남긴 학생은 로그인 전이어도 「서비스 학생」이 된다 — 상담사 학생 목록·부팅 데이터, 개인통계(`mine`), 진단현황의 「첫 로그인 전」 표시(→ 권유 버튼으로 바뀜)에 로그인 학생처럼 나타난다. 우리 DB 에는 「실제로 로그인했는가」 표지가 없다(세션은 만료 시 지워짐). 이 구분이 필요하면 별도 지시서로 첫 로그인 시각 열을 둔다.

## 9. 비차단 권고

- `/bootstrap/profiles` 의 상담사 경로는 `dc.student` 전원 × 학생당 쿼리 8~10개다. 로그인 학생이 수천 명이 되면 0033 과 무관하게 부팅이 수십 초가 된다 — 페이지 단위 조회나 집합 SQL 로 바꾸는 별도 지시서를 권한다.
- 「첫 로그인 시각」(`dc.student.first_login_at` 등) 표지가 생기면 진단현황 `hasAccount`·개인통계 `mine` 이 「실제 로그인 학생」 의미를 되찾는다(Q 고지 참조).
- `departments` 학과명 비교는 규칙 7(코드 쌍 식별) 위반 부채다. 조교 담당 학과를 (단대, 학과) 코드로 내려 주는 정리는 별도 작업.

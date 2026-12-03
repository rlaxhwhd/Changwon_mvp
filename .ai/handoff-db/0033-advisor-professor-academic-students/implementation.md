# 0033 implementation — 전담교수 배정·교수 상담을 학사 학생 기준으로

상태: **IMPLEMENTED_FOR_LEAD_REVIEW** (구현 2026-12-03, 대상 = work-order rev2 / ASTRA_APPROVED 조건부)
사용자 답: Q1 기본값(재학+휴학 ∪ 활성 배정, 화면 기본 필터 재학, 교수 홈 학년별은 재학만), Q2 기본값(졸업·제적·수료 미로그인 학생은 행 생성 안 함).

**마이그레이션 없음.** `backend/migrations/` 마지막 번호는 195(다른 세션)이고 0033 은 번호를 쓰지 않았다. 학생 값(이름·학번·점수)은 이 문서·테스트 출력·측정 출력 어디에도 남기지 않았다 — 건수·상태 코드·시간·크기만.

## 1. 변경 파일

| 파일 | 변경 (rev2 절) |
|---|---|
| `backend/app/student_contact.py` | `STUDENT_ENROLLED = ('0001','0002')` 상수 추가 (A-1, 조건 3) |
| `backend/app/student_login.py` | `SERVICE_STUDENT`·`ensure_student(conn, identity, staff_uid)` — 범위 → 학사 재학·휴학 1행 → `enroll_student` 순서 그대로 (A-1, 조건 1) |
| `backend/app/advisor_assignments.py` | `assign`: 교수 검증(422) → `ensure_student` → None 이면 403 → `advisor:` 잠금 → idempotency → INSERT, `snapshot.status` = 학사 학적(없으면 기존 식) (A-2). `ROSTER_CTE`·`roster_filter`·`advisor_roster`·`advisor_summary` 재작성: 조교·교수만(그 외 403), 모집단 = 범위 ∩ (재학·휴학 ∪ 활성 배정), roster count+page 한 문장, `dc.student_list`·교수 이름은 페이지 행에만, summary 에 `options` 한 키 (B-1, 조건 4·5). `counsel_base` 의 학과·학년·학적·단대 = 학사 값 COALESCE (B-3) |
| `backend/app/counsel_records.py` | `professor_record`: 분류 코드 검증(422) → `ensure_student` → None 이면 404 → `direct_record` 그대로 (A-2) |
| `backend/app/professor_counsel_manage.py` | 홈 `grades` = 학사 재학(`ENROLLED`) 기준 (B-2). `student_basic` = 행 생성 없는 읽기 대체: `dc.person`(STUDENT) 해석 → `staff_may_read` → 서비스 값 비면 `academic_contact` 연락처·`SEX_LABEL` 성별, 둘 다 없으면 404 (A-3, 조건 2). `student_access` import 제거(이 파일에서 더 안 씀) |
| `backend/app/growth.py` | `academic_contact` docstring 호출처에 `student_basic` 추가 (A-3) |
| `src_admin/components/StudentPicker.tsx` | `source?: 'service' \| 'academic'`(기본 `'service'`) prop 하나. academic 이면 `/academic-students`·`/academic-students/metadata`, `departments`·`professorId` 미전송 (C, 조건 6) |
| `src_admin/components/ProfessorReportEditor.tsx` | `<StudentPicker source="academic" …>` (C). 다른 5개 사용처 diff 0 |
| `src_admin/data/advisorAssigns.ts` | `AdvisorSummary.options`, `getAdvisorFilterOptions(departments)` (D) |
| `src_admin/pages/AssistantAdvisor.tsx` | `getRosterFilterOptions` → `getAdvisorFilterOptions` (D) |
| `src_admin/App.tsx` | `/assistant/advisor` 라우트 로더에서 `'roster'` 제거 — 편차 §5-2 |
| `backend/tests/test_advisor_academic_students.py` | 신규 계약 테스트 9개 (§2) |
| `backend/tests/test_roster_scaling.py` | 기존 테스트 픽스처 보정 — 편차 §5-1 |
| `docs/STUDENT_LOGIN.md`·`DB.md`(0032 문단 뒤 새 문단, #57 행 미변경)·`SPEC.md`(②전담교수 배정 표) | 모집단·행 생성 시점 기록 (E). CLAUDE.md 문장은 팀장 판단으로 남겨 둠 |

## 2. 테스트

신규 `tests/test_advisor_academic_students.py` (합성 학사 행, 롤백 트랜잭션; 동시성 시험만 커밋 후 정리):

| 테스트 | rev2 §4 항목 |
|---|---|
| `test_assign_creates_service_row_once_and_is_idempotent` | 1 — 201, person·student 각 +1(`source=academic`, `alias=intg_uid`), `studentId`=intg_uid, `snapshot.status` 학사값, 같은 키 같은 id, 다른 키 409 `ALREADY_ASSIGNED`·행 수 불변 |
| `test_assign_status_scope_and_validation_guards` | 2 — 휴학 201(`휴학`), 졸업(행 없음) 403+행 0, 범위 밖 403+행 0, 잘못된 교수 422+행 0 |
| `test_professor_record_for_student_before_first_login_and_later_login` | 3·4 — 201(신청 DONE·기록 1·이벤트 2·행 생성), 같은 키 같은 응답, 범위 밖·졸업 404, 잘못된 분류 422, 모두 행 0. 이어서 학생 로그인 200·같은 id·행 1개, 본인 `/counsel-records` 에 완료 기록 |
| `test_concurrent_first_assignments_create_one_student` | 5 — 두 커넥션: 두 번째가 `student-login:` advisory 잠금에서 기다리는 것을 `pg_locks` 로 확인 → 첫 번째 커밋 → 두 번째 409, `dc.student` 1행·활성 배정 1건. 끝에 합성 행만 정리(잔여 0 확인) |
| `test_roster_population_keys_and_filters` | 6 — 모집단(재학·휴학·졸업+배정, 졸업 무배정·범위 밖 제외), 키 집합 = `roster()`+`advisor`, 미로그인 행 기본값, 학사 학적, `filters.status/grade/year`·`tab`·`departments`·`q`·페이지, 교수는 본인 배정만, 상담사 403 |
| `test_summary_counts_options_and_role` | 7 — `all=assigned+unassigned`, `options` 3키·정렬·NULL 없음, 나머지 키 불변, 상담사 403 |
| `test_professor_home_grades_count_academic_enrolled_students` | 8 — 학사 재학만(미로그인 포함, 휴학·졸업·범위 밖 제외), 배정 후 반영 |
| `test_student_basic_reads_academic_contact_without_creating_rows` | 9 — 미로그인 학생 200(학사 연락처·성별), 값 없음 → 빈 문자열, 범위 밖·없는 학생 404, `dc.student` 행 수 불변 |
| `test_counsel_status_shows_academic_enrollment` | 10 — 배정 휴학생 `status=휴학`, `filters.status=휴학` 으로 걸러짐 |

실행 결과
- 대상 묶음(격리 DB `run_regression.py` 생성 DB 재사용): 신규 9 + `test_roster_scaling`·`test_advisor_assignment_picker`·`test_professor_counsel_manage`·`test_staff_academic_scope`·`test_student_login` → **36 passed**.
- 전체 회귀(새 격리 DB `dc_regression_20261203000057_be2a6c_test`): **10 failed, 1064 passed, 2 skipped**. FAILED 집합은 기준선(`dc_regression_20261202052314_7e72ad_test`, 10 failed)과 **diff 0** — 신규 실패 없음.
- `npx.cmd tsc -b` → exit 0.

## 3. 로컬 반영

`npm run docker:up`·`docker:migrate` 는 쓰지 않았다(다른 세션의 미커밋 마이그레이션 적용 방지). `.env.docker.local` 의 `DC_LOCAL_AI_ENABLED=true` 라 `-f compose.ai.yaml` 포함:
`docker compose --env-file .env.docker.local -f compose.yaml -f compose.ai.yaml build api web` → `up -d --no-deps --wait api web` → api·web healthy. DB·rag 등 다른 컨테이너는 건드리지 않았다.

## 4. 측정 (로컬 Docker, API 직접 호출, 건수·시간·크기만)

조교 `asst_kim`(담당 2학과), warm 기준. before = 변경 전 이미지, after = 반영 후.

| 호출 | before | after |
|---|---|---|
| `/advisor-assignments/summary` 2학과 | 41ms · 164B · all 7 | 43ms · 277B · all 660(재학+휴학) · options 포함 |
| 같은 summary 학과 1 / 학과 2 | 35ms·113B / 32ms·113B | 31ms·211B / 34ms·205B |
| `/roster` 기본(재학, 10행) | 44ms · 3,482B · total 7 | 44ms · 4,395B · total **459** |
| `/roster` 학적 전체 | 42ms · total 7 | 48ms · total 660 |
| `/counsel-status` | 36ms · 534B · total 2 | 40ms · 534B · total 2 |

`/assistant/advisor` 진입 호출 수: `roster` 로더(`/students/metadata` × 학과 범위 3회)가 빠져 3회 감소(편차 §5-2). 브라우저(ego-browser) 네트워크 측정은 하지 않았다 — 팀장 검증 단계.

교수(범위 최대 교수): 홈 200·35ms·506B·학년 4행·재학 398명. 피커 원천 `/academic-students?filters.status=재학` 200·78ms·total 398. `student_basic`(미로그인 학생) 200·21ms·키 `email,phone,sex`·연락처 채워짐·`dc.student` 수 불변, 없는 학생 404. 웹 `/admin/`·`/admin/assistant/advisor` 200.

**상담사 `/bootstrap/profiles`(조건 7, career_kim, warm min):**

| 시점 | `dc.student` | 시간 | 크기 |
|---|---|---|---|
| 변경 전 이미지 | 41 | 151ms | 65,349B |
| 반영 후·배정 전 | 41 | 150~177ms | 65,349B |
| 미로그인 재학생 1명 배정 후 | 42 | 158ms | 66,102B (+753B/명) |

배정은 API 로 1건(201·42ms, 서비스 행 생성 1, `snapshot.status`=재학, counsel-status total 2→3) 한 뒤 **해제**(200)했다. 해제 기록과 생성된 `dc.person`·`dc.student` 1행은 로컬 DB 에 남는다(rev2 §5 rollback 계획대로 지우지 않음). 1명당 +≈750B·시간 차이는 측정 잡음 수준. Astra §5 위험 1의 최악(+1,320행) 추정 ≈ +1MB·학생당 쿼리 8~10개 — 부팅 N+1 은 §9 후속 권고 그대로.

## 5. 편차·판단

1. **`tests/test_roster_scaling.py::test_advisor_server_filters_and_counsel_counts` 픽스처 보정.** 격리 DB 의 fixture 학생(chaewon)은 학사 행이 없어(로컬 DB 에는 `local_usr_inf` 가 있음) rev2 모집단(학사 학생)에서 빠지고 테스트가 IndexError 로 실패했다. 서비스 전용 학생을 모집단에 다시 넣는 것은 rev2 B-1 과 다르므로, 테스트 트랜잭션 안에서 그 학생에게 학사 재학 행(`add_academic_user(local=True)`)을 주도록 고쳤다. 단언은 그대로.
2. **`src_admin/App.tsx` `/assistant/advisor` 로더에서 `'roster'` 제거.** rev2 D 에 없는 변경이다. 이 화면이 `/students/metadata` 를 쓰던 유일한 이유(`getRosterFilterOptions`)가 D 로 사라져 로더가 고아가 됐다(화면의 `collegeOf` 는 `departments` 로더 소유). 되돌리려면 그 한 단어만 복원하면 된다. `/assistant/advisor/records` 의 `roster` 로더는 그대로.
3. `roster_filter` 는 work order 의 `professorId` 조건을 `(professor_uid=%s OR professor_uid IN (SELECT intg_uid FROM dc.person WHERE alias=%s))` 로 썼다 — 모집단 전체에 `dc.person` 조인을 걸지 않으려는 것으로 의미는 같다. 기존 `scope()` 가 받던 `studentIds`·`emptyStudentIds`·`filters.roadmapReady` 는 배정 목록에서 받지 않는다(화면이 보내지 않음, rev2 필터 목록에 없음).
4. `counsel_base` 의 학사 값은 `LEFT JOIN LATERAL (… FROM dc.student_login_source a WHERE a.intg_uid=v.intg_uid LIMIT 1)` 로 붙였다 — 기존 `scope()` 조건의 비한정 열(`intg_uid`·`major_label`)과 이름이 겹치지 않게.
5. 동시성 시험은 HTTP 대신 `assign` 함수를 두 psycopg 커넥션으로 직접 불렀다(같은 트랜잭션 의미, 잠금 대기를 `pg_locks` 로 확인).
6. Graft MCP(`graft-changwon`)가 이 세션에서 연결 실패해 호출자 확인은 grep 으로 했다(`StudentPicker` 6곳, `enroll_student` 호출자 `login`+신규 `ensure_student`, 배정·상담 엔드포인트 테스트 3파일). Atlas 기억 도구 없음 — 조회·저장 안 함.

## 6. 남은 제한

- ego-browser 화면 검증(조교 배정→상담현황→독려, 교수 상담기록 작성 피커·저장, 콘솔 0·실패 요청 0)은 하지 않았다 — 팀장 검증 단계.
- `dc.student` 의미 변화(배정·교수 상담기록을 받은 미로그인 학생이 상담사 목록·부팅·개인통계 `mine`·진단현황 `hasAccount` 에 로그인 학생처럼 나타남)는 rev2 §8 고지 그대로, 실제 로그인 표지는 없다.
- `departments` 학과명 비교(규칙 7 부채), 상담사 부팅 N+1 은 범위 밖(§9 권고).
- 커밋·푸시·서버 배포 안 함.

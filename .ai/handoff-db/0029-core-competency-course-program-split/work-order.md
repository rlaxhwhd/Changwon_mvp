# 0029 작업지시서 — 핵심역량 교과·비교과 분리 (교과 = 강의계획서 배정 누적) (rev2, Astra 교정 2026-11-30 · rev1 팀장 2026-11-30)

상태: **ASTRA_APPROVED (조건부)** — 조건은 `architecture-review.md` §3. 승인 revision = **rev2**(이 문서).
Sol 은 rev2 §3 을 그대로 구현한다. 187 은 격리 테스트 DB 에서 먼저 검증한 뒤 로컬에 적용한다. 승인 전·격리 검증 전에는 로컬을 포함해 어떤 DB 에도 적용하지 않는다.

> rev2 표기: 〔rev2〕 = Astra 가 추가·교정한 곳. 교정 이유는 `architecture-review.md` §2.

## 1. 사용자 지시 (원문, 2026-11-30)

> 1. 아 그러면 전공역량은 이 프로젝트에서 그냥 빼버리자
> 1-1. 강의계획서에 있는게 핵심5대역량 맞는거같애 사실 5대핵심역량이 2종류래 교과, 비교과 즉, 이뤄드림 측이 비교과 핵심역량이고 교과측이 전산원에서 준 이거야
> 그래서 계산을 아마 학생들 수강이력보고 들은 강의별로 역량점수 배정된거 합쳐서 누적시키는거 같아

이어서 질문에 답한 결정:

| 질문 | 사용자 답 |
|---|---|
| 강의계획서 수치 크기 | 「수치 그대로 누적방식으로 하고 나의 5대 핵심역량 카드에 하단에 탭버튼을 둬서 교과, 비교과 나누고 그래프 표시도 다르게 하자 그리고 비교과의 경우 점수도 그대로 표시되게 해주고 합산해서 보여주는 그래프 방식 하지말자」 |
| 넣을 수강 | **이수 완료만** (`finish_yn='Y'`) |
| 그래프 | **둘 다 레이더, 색만 다르게** |
| 적용 화면 | **4곳 모두 같은 탭** (학생 메인 · AI 라운지 · 마이페이지 포트폴리오 · 교직원 학생상세 GAP 탭) |

해석:
- 0026(2026-11-27)의 「교과 + 비교과 = 한 점수」를 **대체**한다. 합산 점수·합산 그래프는 없앤다.
- 교과 = Σ(학생이 이수한 강좌의 강의계획서 역량 배정 점수). 강좌마다 5개 역량 합이 100이라 축 하나가 수백 점이 된다. **환산·정규화하지 않는다.**
- 비교과 = 이뤄드림 지급 점수 그대로(프로그램 마일리지를 비율로 나눈 값, 0.1·0.6 같은 소수).
- 교과 점수 원천은 더 이상 `DC_V_STU_CAP_INF`(21학번까지만 있는 옛 점수)가 아니다.
- 전공역량(`DC_V_CAP_INF` `MAJOR` 385개)은 다루지 않는다. 문서 정리는 팀장이 이미 했다(`haksa.md`, `docs/CORE_COMPETENCY_DB.md` 머리).
- 〔rev2〕 같은 강좌번호를 여러 번 이수(Y)한 행도 **각각 더한다**(사용자 정의 「들은 강의별로 … 합쳐서」 문자 그대로. 재수강 구분 열 `chk_recuri` 는 이수 행 전부 NULL 이라 구분 불가). 업무 확인은 `architecture-review.md` §8 Q1 — 결정 전까지 이 기본값으로 구현한다.

## 2. 확인한 사실

| 항목 | 사실 | 근거 |
|---|---|---|
| 강의계획서 원본 | `REQUEST.LECTURE_PLAN@V_BRDB` 148,190행, `ACE_ABILITY1~5` NUMBER. 2022~2026 매년 약 5,200강좌에 값. 값 0~100 | 2026-11-30 팀장 읽기 전용 조회 1회(메타·건수만) |
| 우리 사본 | `academic.dc_v_lect_cap_inf`(176, 0028 매일 복제) = 같은 배정. `cap_div` 전부 `CORE`, `dept_cd` `ALL`, `cap_cd` ACE1~5, `cap_point` numeric. 강좌(`year,smt,grad_div,curi_num,course_cls`)마다 합 100(25,462강좌), 0 인 강좌 280. 8열 키 중복 0, 키 NULL 0 | 로컬 집계 |
| 〔rev2〕 사본 보충 | 251,399행 · 18MB. `cap_point` NULL 0 · 음수 0 · 100 초과 0 · 소수 0. **(강좌 5열 + `cap_cd`) 중복 0**(= `dept_cd` 를 빼도 유일). PK·UNIQUE 없음(176 — 원천 행 보존) | 2026-11-30 Astra 로컬 집계 |
| 코드 대응 | ACE1 지역형 리더역량·ACE2 창의적 사고역량·ACE3 실용적 융복합역량·ACE4 의사소통역량·ACE5 글로벌역량 → `LOCAL_LEADER·CREATIVE·CONVERGENCE·COMMUNICATION·GLOBAL` (180 의 VALUES 와 같다) | `academic.dc_v_cap_inf`, 180 |
| 수강 | `academic.dc_v_stu_sugang_inf` 4.33M행. `finish_yn` Y 4,008,443 · N 250,257 · NULL 67,527(대부분 2026-2 수강 중). `finish_yn='Y'` 기준 (학생, 강좌) 중복 0. 인덱스 `(intg_uid)` 만 있음 | 로컬 집계, `pg_indexes` |
| 〔rev2〕 수강 보충 | 힙 399MB · 인덱스 59MB, 학번 103,450개. 0028 **주간** 계획 대상(`LONG_VIEWS`) — 이수 여부 변경은 최대 1주 늦게 반영된다. 같은 (학생, `grad_div`, `curi_num`) 이수 Y 가 2행 이상인 묶음 91,777개(체육·영어·심층상담 등 반복 강좌 위주). 2022~ 배정 연결 이수 행 432,753 중 같은 강좌번호 반복분 10,541(2.4%) | Astra 로컬 집계 |
| 배정 연결률 | 이수(Y) 행 중 배정 있음: 2016~2021 81.7%, 2022~ 97.6%. 배정 없는 강좌는 **0 기여**(사용자 정의 「배정된 것 합산」) | 로컬 집계 |
| 결과 범위 | 재학·휴학생 중 교과 점수 생김: 2021학번 이하 1,135/1,138, **2022학번 이후 9,550/9,993**(현재 0). 축별 중앙값 ≈ 650 | 로컬 집계 |
| 비교과 | `eco.roadmap_application_skill_point` 40,665행/4,222명. 원본 JSON 합 = 사본 합(33,714.00). 점수는 `is_completed=TRUE` 신청에만 있음. 신청서 점수 합 = 프로그램 `mileage`(92%). 학생·축 합 중앙값 0.6, 최대 50.7. 〔rev2〕 인덱스 `ix_eco_skill_point_student (student_id, essential) INCLUDE (point)`(183) 그대로 재사용 | 로컬 집계 |
| 옛 교과 점수 | `DC_V_STU_CAP_INF` CORE 97,715행, 21학번까지만. 이수 배정 누적과 재현 안 됨(10% 이내 최대 21%). **화면에서 더 이상 쓰지 않는다** — 복제(0028)는 그대로 | 로컬 집계 |
| 현재 읽기 | `backend/app/students.py:74-82` `profile()` 이 `dc.student_core_competency_combined`(183) 5행일 때 `coreCompetencyScores` + `coreCompetencySource='ACADEMIC_PROGRAM'`. 앞은 개발 fixture(`DEVELOPMENT_CARE7_TEST`, development 만), 뒤는 065 개발 경로 | 원본 |
| 〔rev2〕 180·183 뷰 소비자 | 앱 코드는 `students.py:76` 한 곳(183). 180 뷰는 183 뷰만 의존(`pg_depend`). 테스트: `tests/contracts/test_core_competency_contract.py`(183 열·권한·값), `tests/test_academic_profile_display.py:155-200`(180 열·권한·값), `tests/test_source_sync_migrations.py:124`(**`run_migrate` 가 185 이후 전부 적용한 뒤 183 뷰를 읽는다**). 그 밖 `_workspace/deploy-nightly-20261130/*.py`(커밋 안 된 0028 배포 점검 스크립트)가 두 뷰를 읽는다 | grep, `pg_depend` |
| 〔rev2〕 배포 순서 | `npm run docker:up` = 이미지 빌드 → 백업 → **migrate(옛 API 컨테이너가 떠 있는 상태)** → `up -d`. 마이그레이션이 옛 API 가 읽는 객체를 지우면 그 사이 모든 `profile()` 이 500 | `scripts/local-stack.mjs:26-36` |
| 호출 빈도 | `profile()` 은 `GET /students/{id}` 와 `GET /bootstrap/profiles` 의 학생마다(상담사 = `dc.student` 전원, 현재 27명) | 0026 rev2 |
| 성능 실측 | 교과 누적 1명: 수강 인덱스 → `dc_v_lect_cap_inf` 전체 Seq Scan + Hash(251,399행, temp spill) = **238.7ms**. 상담사 부팅 27명이면 ≈ 6.4초 → **강좌 키 인덱스 필수** | `EXPLAIN ANALYZE` |
| 〔rev2〕 인덱스 후 실측 | 롤백 트랜잭션(BEGIN → §3-1 인덱스·뷰 생성 → EXPLAIN ANALYZE → ROLLBACK)에서 rev2 교과 뷰: 인덱스 전 182.9ms(Seq Scan + Hash 4 batch temp) → 후 **0.15~0.22ms**(이수 7강좌), **1.24ms**(2022~ 최다 이수 87강좌, 디스크 읽기 74), 최다 수강 학생 warm **0.80ms** / cold 4.79ms. 강좌 쪽은 Index Only Scan·Heap Fetches 0. 비교과 뷰 0.12~0.96ms(Index Only). generic plan(`$1`)도 같은 경로. `dc.student` 27명 전원 일괄 = 교과 4.6ms + 비교과 0.6ms. 인덱스 14MB. 계획 시간 0.7~1.3ms(warm, psycopg 기본 `prepare_threshold=5` 로 같은 연결 6회째부터 생략) | Astra 로컬 측정(값·학번 출력 없음) |
| 동기화와 인덱스 | 0028 학사 동기화는 바뀐 행만 ctid DELETE/INSERT 로 공개한다(표를 다시 만들지 않음). 인덱스는 유지되나 쓰기 비용이 는다. 〔rev2〕 스테이징 표는 `LIKE … INCLUDING DEFAULTS` 라 인덱스를 복사하지 않는다. 공개는 `LOCK TABLE … SHARE ROW EXCLUSIVE`(→ 같은 시각 `CREATE INDEX` 의 SHARE 와 충돌, 마이그레이션 `lock_timeout` 으로 실패·재실행) | `backend/scripts/sync_academic.py` `_delete_rows`·`_insert_rows`·`_sync_dc_views` |
| 〔rev2〕 점검 도구 | `release_parity.py` 는 `pg_indexes`·`pg_views` 를 `schema_hash` 에 넣는다 — 187 적용 환경과 미적용 환경은 parity 불일치(의도된 동작). `audit_schema.py` `duplicate_indexes` 대상 아님. 마이그레이션 체크섬·번호를 고정한 테스트 없음(`test_source_sync_migrations.py` 는 185·186 적용 문자열만 확인). 187 번호 미사용 | 원본, `ls backend/migrations` |
| 프론트 소비자 | `src_v2/data/competency.ts`(`getCompetencyScores`·`isRawCompetencySource`·`getCompetencyAxes`·`getCompetencyOverall`) → `Main.tsx:24,129-170`, `AiLounge.tsx:114-123`, `mypage/Portfolio.tsx:107,322-338`(레이더 없이 목록), `src_admin/data/studentDetail.ts:51` → `StudentDetailView.tsx` `GapTab:585-620` | grep |
| 〔rev2〕 프론트 보충 | `CompetencyRadar.overall`·`overallTarget`·`weakest`(「보강 1순위」)는 **어디에도 렌더되지 않는다**(GapTab 은 `radar.axes` 만 씀). `getCompetencyOverall` 은 `Math.round` 라 비교과 소수(0.6)를 1 로 만든다. AI 라운지 카드 설명 「비교과 프로그램과 수강 강의활동으로 쌓은 역량입니다.」도 합산 문구다. 레이더 면색은 화면별 SVG `<linearGradient>` id(`main-competency-mine`·`competency-mine`)와 화면 CSS(`Main.css:295`·`AiLounge.css:347`)가 정한다 | 원본 |
| 색 토큰 | 학생 `--competency-current`(violet)·`--competency-growth`(sky)·`--competency-target`(coral) (`src_v2/index.css:71-72,142`). admin 은 `--violet`·`--coral`·`--mint`. 〔rev2〕 `--teal` 은 **두 SPA 모두** 정의(학생 `#14b8a6`, admin `#1FA7A5`) | 원본 |
| 테스트 | 계약 변경 대상: `tests/contracts/test_core_competency_contract.py`, `tests/test_academic_profile_display.py:162-200`, `tests/test_source_sync_migrations.py:124`. 개발 fixture 테스트 `test_care7_test_student.py`·`test_competency_examples.py` 는 **바뀌지 않아야** 한다 | grep |
| 검증 학생 | `20262324`·`20243003` 은 로컬 테스트 인원(실학생 값 복사, 다른 uid)이라 수강·비교과 행이 없다 → 두 탭 모두 빈 상태. 점수 확인은 교과·비교과 둘 다 있는 실학생 1명(학번은 스크래치 파일, 출력 금지) | 0026 |

## 3. 설계 (rev2 — Astra 승인본)

### 3-1. migration `187_core_competency_course_program_split.sql`

〔rev2〕 **expand 단계만** 한다. 183 합산 뷰·180 교과 뷰는 이 마이그레이션에서 **지우지 않는다** — `docker:up`·서버 배포 모두 옛 API 가 떠 있는 동안 마이그레이션이 돌기 때문에, 지우면 그 구간의 모든 `profile()` 이 500 이다. 두 뷰는 COMMENT 로 DEPRECATED 표시만 하고, 삭제는 새 API 가 로컬·서버 모두에 배포된 뒤 **별도 마이그레이션**(contract, `DB.md` §9 등록)으로 한다.

〔rev2〕 아래 SQL 그대로(주석 포함). 개별 문장 순서·열 이름·순서를 바꾸지 않는다.

```sql
-- 0029: 핵심역량 교과·비교과 분리(사용자 확정 2026-11-30). 0026(183) 합산 화면을 대체한다.
-- Astra 조건부 승인(.ai/handoff-db/0029-core-competency-course-program-split/ architecture-review, rev2).
-- 교과 = 이수 완료(finish_yn='Y') 수강 × 강의계획서 역량 배정(academic.dc_v_lect_cap_inf CORE) 원값 합.
-- 비교과 = 이뤄드림 지급 합(eco.roadmap_application_skill_point). 환산·정규화·두 원천 합산 없음.
-- expand 단계: 183 합산 뷰·180 교과 뷰는 지우지 않는다(배포 전환 중 옛 API 가 읽는다). DEPRECATED 표시만.
--   삭제는 새 API 가 로컬·서버 모두에 배포된 뒤 별도 마이그레이션(DB.md §9).
-- 롤백(forward-only 관례, 필요 시 수동, 순서 중요. CASCADE 금지):
--   ① API·프론트를 183 합산 뷰 읽기(coreCompetencySource='ACADEMIC_PROGRAM')로 되돌린다.
--   ② DROP VIEW dc.student_core_competency_program; DROP VIEW dc.student_core_competency_course;
--   ③ DROP INDEX academic.ix_dc_v_lect_cap_inf_course;
--   ④ 180·183 뷰 COMMENT 를 각 마이그레이션 원문으로 되돌린다. 학사·업체 사본 표는 건드리지 않았다.
SET LOCAL lock_timeout = '5s';

-- 교과 점조회: 학생 이수 강좌(ix_dc_v_stu_sugang_inf_intg_uid) → 강좌 5열 등치 → 배정 5행 index-only.
-- 0028 동기화는 표를 다시 만들지 않고 ctid DELETE/INSERT 로 바뀐 행만 공개하므로 인덱스가 유지된다.
-- UNIQUE 로 만들지 않는다 — 사본은 원천 행을 보존한다(176). 원천에 중복이 생기면 공개 전체가 실패하게 된다.
CREATE INDEX ix_dc_v_lect_cap_inf_course ON academic.dc_v_lect_cap_inf
  (year, smt, grad_div, curi_num, course_cls) INCLUDE (cap_div, cap_cd, cap_point);

-- 교과 원점수. 대상 = 학사 원본 학생(dc_v_usr_inf) 중 override·fixture 로그인이 아닌 사람(183 과 같은 조건).
-- 배정이 연결된 이수 행이 하나라도 있으면 5개 축 전부(연결 안 된 축 0), 없으면 행 없음.
-- 학생당 수강⋈배정을 한 번만 돌린다(축별 LATERAL 5회 금지). 점조회 전용(WHERE student_uid = $1). CTE 금지.
-- ACE1~5 ↔ 우리 코드는 180 과 같은 고정 대응(이름 매칭 금지). 바뀌면 같은 열로 CREATE OR REPLACE.
CREATE VIEW dc.student_core_competency_course AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(m.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN LATERAL (
  SELECT count(*) AS n,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE1') AS ace1,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE2') AS ace2,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE3') AS ace3,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE4') AS ace4,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE5') AS ace5
  FROM academic.dc_v_stu_sugang_inf s
  JOIN academic.dc_v_lect_cap_inf l
    ON l.year = s.year AND l.smt = s.smt AND l.grad_div = s.grad_div
   AND l.curi_num = s.curi_num AND l.course_cls = s.course_cls
  WHERE s.intg_uid = u.intg_uid AND s.finish_yn = 'Y'
    AND l.cap_div = 'CORE' AND l.cap_cd IN ('ACE1', 'ACE2', 'ACE3', 'ACE4', 'ACE5')
    AND l.cap_point IS NOT NULL) c
CROSS JOIN LATERAL (VALUES ('LOCAL_LEADER', c.ace1), ('CREATIVE', c.ace2), ('CONVERGENCE', c.ace3),
                           ('COMMUNICATION', c.ace4), ('GLOBAL', c.ace5)) m(code, score)
JOIN dc.core_competency k ON k.code = m.code
WHERE u.user_ty_cd = '0001'
  AND NOT EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = u.intg_uid)
  AND NOT EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = u.intg_uid)
  AND c.n > 0;
COMMENT ON VIEW dc.student_core_competency_course IS
 'Course (curricular) core competency raw score = sum of syllabus CORE allocation over completed enrollments. No normalization. Point lookup by student_uid only. API must apply student access scope.';
-- security_invoker 는 켜지 않는다 — 소유자 권한으로 academic 을 읽는다(dc_app 은 academic 권한 없음, 176·180).
REVOKE ALL ON dc.student_core_competency_course FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_course TO dc_app;

-- 비교과 원점수 = 이뤄드림 지급 합(183 의 비교과 부분과 같은 식). 지급 행이 하나라도 있으면 5개 축 전부(없는 축 0).
CREATE VIEW dc.student_core_competency_program AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(p.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN (VALUES (1::smallint, 'LOCAL_LEADER'), (2::smallint, 'CREATIVE'), (3::smallint, 'CONVERGENCE'),
                   (4::smallint, 'COMMUNICATION'), (5::smallint, 'GLOBAL')) m(essential, code)
JOIN dc.core_competency k ON k.code = m.code
LEFT JOIN LATERAL (SELECT sum(q.point) AS score FROM eco.roadmap_application_skill_point q
                   WHERE q.student_id = u.intg_uid AND q.essential = m.essential) p ON true
WHERE u.user_ty_cd = '0001'
  AND NOT EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = u.intg_uid)
  AND NOT EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = u.intg_uid)
  AND EXISTS (SELECT 1 FROM eco.roadmap_application_skill_point q WHERE q.student_id = u.intg_uid);
COMMENT ON VIEW dc.student_core_competency_program IS
 'Program (extracurricular, Iruodream) core competency raw score = sum of vendor points. Point lookup by student_uid only. API must apply student access scope.';
-- 소유자 권한으로 eco 를 읽는다(dc_app 은 eco 권한 없음, 183).
REVOKE ALL ON dc.student_core_competency_program FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_program TO dc_app;

-- 0029 이후 읽지 않는다. 새 API 가 모든 환경에 배포된 뒤 별도 마이그레이션에서 DROP(183 → 180 순).
COMMENT ON VIEW dc.student_core_competency_combined IS
 'DEPRECATED (0029, 2026-11-30): replaced by dc.student_core_competency_course / _program. Do not read. Dropped by a later migration.';
COMMENT ON VIEW dc.academic_student_core_competency IS
 'DEPRECATED (0029, 2026-11-30): DC_V_STU_CAP_INF CORE (cohorts up to 2021) is no longer shown. Do not read. Dropped by a later migration.';
```

- 〔rev2〕 rev1 1번 인덱스 = 채택(정의 그대로). **수강 쪽 인덱스는 추가하지 않는다** — 기존 `(intg_uid)` 로 학생당 행만 읽고 `finish_yn` 필터 제거분은 7~12%. 부분 인덱스(`WHERE finish_yn='Y'`)는 59MB 급 인덱스를 하나 더 들고 주간 공개마다 4.3M행 표에 쓰기 비용을 더하는데 줄이는 행은 학생당 수 행이다.
- 〔rev2〕 rev1 5번 `ANALYZE academic.dc_v_lect_cap_inf;` 는 **넣지 않는다** — 일반 열 인덱스는 새 통계가 없고(표현식 인덱스 아님) 열 통계는 이미 있다. 동기화가 공개 후 ANALYZE 한다.
- 〔rev2〕 rev1 4번(정리) = 위 expand 결정. 학사·업체 사본 표는 건드리지 않는다.
- 〔rev2〕 rev1 2번의 「배정 행이 하나라도 연결된 학생만」은 `cap_point IS NOT NULL` 인 CORE ACE1~5 행 기준이다. 배정이 전부 0 인 강좌만 이수한 학생은 5축 0 으로 나온다(정의된 동작, 빈 상태 아님).

〔rev2〕 **동기화 보고 1줄 추가** (`backend/scripts/sync_academic.py` `REPORT_CHECKS`, 보고만 — 공개를 막지 않는다):

```python
    'lectCapKeyDuplicates': ('DC_V_LECT_CAP_INF', ['year', 'smt', 'grad_div', 'curi_num', 'course_cls', 'cap_div', 'cap_cd']),
```

`dept_cd` 를 일부러 뺀다 — 교과 뷰는 (강좌, `cap_cd`) 당 1행을 전제로 더한다. 원천이 학과별 CORE 행을 내기 시작하면 이 건수가 0 이 아니게 되고, 그때 교과 점수가 이중 집계되므로 설계를 다시 본다(`docs/CORE_COMPETENCY_DB.md` 에 기록). 그 밖의 `sync_academic.py`·`nightly_sync.py` 코드는 바꾸지 않는다.

### 3-2. API — `backend/app/students.py` `profile()`

- 개발 fixture 경로(`DEVELOPMENT_CARE7_TEST`, development 환경만)는 **그대로**. 기존 `coreCompetencyScores`·`coreCompetencySource` 는 이 경로(와 065 개발 경로)에서만 값이 있다.
- 〔rev2〕 **키 집합 불변**: `data['courseCompetencyScores']=None`, `data['programCompetencyScores']=None` 을 개발 fixture 분기(`examples`) **앞에서** 먼저 넣는다 — 그 분기는 일찍 `return` 하므로 뒤에서 넣으면 fixture 학생 응답에 키가 빠진다. 모든 학생(fixture·실학생·점수 없음)의 `set(response)` 가 같아야 한다.
- 실학생: 새 키 두 개.
  - `courseCompetencyScores: {LOCAL_LEADER…GLOBAL: float} | null` — 교과 뷰 5행·5코드일 때만, 아니면 null.
  - `programCompetencyScores: {…: float} | null` — 비교과 뷰, 같은 규칙.
  - 실학생이면 `coreCompetencyScores`·`coreCompetencySource` 는 null. `'ACADEMIC_PROGRAM'` 은 더 내지 않는다.
- 〔rev2〕 쿼리(각 1문장, 학생 점조회만):
  ```python
  course=conn.execute('SELECT competency_code,score FROM dc.student_core_competency_course WHERE student_uid=%s',(row['intg_uid'],)).fetchall()
  program=conn.execute('SELECT competency_code,score FROM dc.student_core_competency_program WHERE student_uid=%s',(row['intg_uid'],)).fetchall()
  ```
  5행·5코드 판정은 183 경로와 같은 방식(`len(rows)==5 and len(dict)==5`), 값은 `float(score)`.
- 〔rev2〕 교과·비교과 중 **하나라도** 값이 있으면 `coreCompetencyScores=None`·`coreCompetencySource=None` 으로 두고 `return` 한다(065 개발 경로를 타지 않는다 — 지금 183 경로의 조기 반환과 같은 구조, 실학생 쿼리 수 증가는 +1). 둘 다 없으면 지금처럼 065 경로로 내려간다.
- 〔rev2〕 183 뷰 읽기(`students.py:76-82`)는 삭제한다. 다른 앱 코드에서 180·183 뷰를 새로 읽지 않는다.
- 두 점조회는 학생당 각 1문장. 〔rev2〕 목표: 최다 수강 학생 기준 warm 실행 합계 **≤ 2ms**(교과+비교과, 계획 시간 제외). cold 첫 조회(디스크 읽기)는 기록만 한다(rev2 측정 4.8ms).
- 개발 fixture 학생에게는 두 새 키가 null.

### 3-3. 프론트

- `src_v2/data/students.ts` `StudentData` 에 두 키 추가(〔rev2〕 `courseCompetencyScores?: Record<string, number> | null`, `programCompetencyScores?: Record<string, number> | null`).
- `src_v2/data/competency.ts`:
  - `CompetencyKind = 'course' | 'program'`.
  - `getCompetencyAxes(student, kind)`: 원점수 모드(본인 최고 축 = 바깥 테두리, 목표선 없음, 점수는 원값). 개발 fixture 는 기존 0~100 + 목표선 모드를 유지하고 kind 와 무관하게 같은 축을 낸다.
  - 〔rev2〕 **판정 순서(한 곳)**: ① kind 별 키(`course`→`courseCompetencyScores`, `program`→`programCompetencyScores`)가 5코드 유한수면 원점수 모드 ② 아니면 `coreCompetencySource === 'DEVELOPMENT_CARE7_TEST'` **일 때만** 기존 0~100 모드 ③ 그 밖은 `[]`(빈 상태). 개발 모드를 「원점수가 아니면」으로 판정하지 않는다 — 배포 전환 중 캐시된 옛 응답(`'ACADEMIC_PROGRAM'`·`'ACADEMIC'`)이 목표선 75·음수 갭으로 조용히 그려진다(0026 C5 와 같은 종류의 함정, 방향만 반대).
  - `isRawCompetencySource`·`'ACADEMIC_PROGRAM'`·`'ACADEMIC'` 분기는 삭제한다(〔rev2〕 저장소 전체에 이 리터럴 비교가 남지 않는다).
  - 〔rev2〕 `getCompetencyOverall` 은 `getCompetencyRadar` 한 곳만 쓰고 그 `overall`·`overallTarget`·`weakest` 는 **렌더되지 않는다**. kind 를 받도록 시그니처만 맞추고(축 계산을 두 번 하지 않게 `getCompetencyRadar(student, kind)` 안에서 같은 `axes` 로 계산해도 된다), 원점수 kind 의 `overall` 을 화면에 새로 표시하지 않는다(`Math.round` 가 비교과 소수를 지운다). 새 UI(「보강 1순위」 등)를 만들지 않는다.
- **공용 탭** `src_v2/components/CompetencyKindTabs.tsx`(새 파일): 「교과」「비교과」 버튼 2개, `role="tablist"`/`aria-selected`, 기본 「교과」. 카드 **하단**에 둔다. admin 도 이 컴포넌트를 import 한다(cross-SPA 토큰 공백 주의 — CSS 는 `var(--x, 폴백)`).
  - 〔rev2〕 탭 상태는 화면(카드)마다 로컬 상태다. 저장·URL·전역 스토어에 두지 않는다.
  - 〔rev2〕 탭·레이더 kind 색 CSS 는 **두 SPA 모두에** 있어야 한다(학생 `index.css`/화면 CSS 는 admin 에 로드되지 않는다). 공용 컴포넌트 옆 CSS 파일을 컴포넌트가 import 하는 방식이면 한 벌로 된다.
- **색**: 교과 = 지금 색(violet→sky 그라데이션). 비교과 = 기존 토큰 중 하나(예: teal/mint 계열)를 `--competency-program` 별칭으로 `src_v2/index.css` 에 둔다. 새 팔레트 생성 금지(`DESIGN.md`). `CompetencyRadarChart` 는 `kind` 를 받아 `data-kind` 로 색을 바꾼다.
  - 〔rev2〕 `--teal` 은 두 SPA 모두 정의돼 있다. admin 쪽 참조는 `var(--competency-program, var(--teal))`. Main·AiLounge 는 레이더 면을 SVG 그라데이션 id 로 칠하므로 비교과용 `<linearGradient>` 정의(또는 `data-kind` 별 단색 fill 규칙)가 필요하다 — 교과 id 를 재사용하면 색이 안 바뀐다.
- **4곳 적용**:
  1. 학생 메인 「나의 5대 핵심역량」: 레이더 + 축 목록이 탭을 따른다.
  2. AI 라운지 「5대 핵심역량」: 레이더가 탭을 따른다. 〔rev2〕 카드 설명 「비교과 프로그램과 수강 강의활동으로 쌓은 역량입니다.」(합산 문구)도 바꾼다(예: 「교과는 학사 수강 이수, 비교과는 이뤄드림 이수 기록입니다.」).
  3. 마이페이지 포트폴리오 「핵심역량」: 목록(dl)이 탭을 따른다. 설명 「학사 교과 이수와 이뤄드림 비교과 이수 기록을 합산합니다.」 → 합산 문구 삭제(예: 「교과는 학사 수강 이수, 비교과는 이뤄드림 이수 기록입니다.」).
  4. 교직원 학생상세 GAP 탭 「5대 핵심역량」: 레이더 + 축 목록이 탭을 따른다. 설명의 「합한 원점수」 문구 수정. 〔rev2〕 rev1 의 「보강 1순위가 탭을 따른다」는 삭제 — 화면에 없는 값이다.
- **빈 상태**(탭별): 교과 「이수한 교과목의 핵심역량 점수가 아직 없습니다」, 비교과 「이뤄드림 비교과 핵심역량 점수가 아직 없습니다」. 한쪽만 있어도 탭은 둘 다 보인다.
- 점수 표시는 `formatCompetencyScore`(소수 둘째 자리, 뒤 0 제거) 그대로 — 비교과 0.6 은 0.6 으로 보인다.

### 3-4. 문서

- `docs/CORE_COMPETENCY_DB.md` 0026 절(「5대 핵심역량은 하나다 … 합」)을 0029 기준으로 고친다. 머리 결정 문단은 팀장이 이미 썼다. 〔rev2〕 교과 뷰 정의·대상 제외·같은 강좌 반복 이수 합산(§1, Q1)·`lectCapKeyDuplicates` 의미·수강 주간 반영 지연을 적는다.
- `DB_SCHEMA.md` 187 항목(〔rev2〕 Astra 가 「적용 전」 항목을 넣었다 — 적용 후 상태로 갱신). `DB.md` §8-4 에 핵심역량 서술이 있으면 같은 내용으로.
- 〔rev2〕 `DB.md` §9 미결 대장에 「180·183 뷰 DROP(contract) — 0029 API 가 로컬·서버 모두 배포된 뒤 새 마이그레이션. 함께 고칠 테스트 3개」와 Q1(반복 이수 합산)을 등록한다.

## 4. 테스트

- 격리 DB 에서 187 적용 후(〔rev2〕 새 DB 001~187 적용 + 재실행 no-op):
  - 교과 뷰: `finish_yn` N·NULL 제외, 배정 없는 강좌 0 기여, 5코드 0 채움, 대상 제외(override·fixture·local·비학생), 강좌 합 100 × 이수 강좌 수 = 5축 합. 〔rev2〕 추가: 같은 강좌번호 2회 이수(Y) → 두 번 더함(Q1 기본값), `cap_div<>'CORE'`·`cap_cd` ACE 밖·`cap_point` NULL 행 무시, 배정 전부 0 강좌만 이수 → 5행 0, 학사 원본에 없는 학번의 수강 행 → 영향 없음.
  - 비교과 뷰: 원본 point 합 일치, 0 채움, 지급 행 없는 학생 행 없음. 〔rev2〕 0.1+0.2 = 0.3 정확(numeric), local·override·fixture 제외.
  - 인덱스 존재와 교과 점조회가 Seq Scan 을 쓰지 않음. 〔rev2〕 custom·generic plan 모두 `ix_dc_v_lect_cap_inf_course` Index Only Scan, `ix_dc_v_stu_sugang_inf_intg_uid`, `ix_dc_v_usr_inf_intg_uid`; 비교과는 `ix_eco_skill_point_student` Index Only Scan.
  - 〔rev2〕 권한: `SET ROLE dc_app` 으로 두 새 뷰 SELECT 성공, `academic.dc_v_lect_cap_inf`·`eco.roadmap_application_skill_point` 직접 SELECT 는 거부. 두 뷰 열 = `['student_uid','competency_code','score']`(순서 고정).
  - 〔rev2〕 180·183 뷰는 그대로 존재하고 결과 불변(187 은 COMMENT 만 바꾼다).
- API 계약: 실학생 `courseCompetencyScores`/`programCompetencyScores` 키·float·null 규칙, `coreCompetencySource` 가 실학생에서 null, bootstrap 목록과 단건이 같은 값. 개발 fixture 테스트 2개 그대로 통과. 〔rev2〕 상세 항목은 `architecture-review.md` §6.
- 위 §2 의 계약 변경 테스트 3개를 의도된 변경으로 고친다. 〔rev2〕 범위:
  - `test_core_competency_contract.py`: 183 뷰 열·권한·값 테스트는 유지(뷰가 남는다). API 단언(`SOURCES`, `'ACADEMIC_PROGRAM'`, `coreCompetencyScores` 값)만 새 키 계약으로 바꾼다. 같은 픽스처의 local·override·fixture·ghost 사례를 새 두 키에 대해 다시 단언한다.
  - `test_academic_profile_display.py`: 180 뷰 열·권한·값 테스트는 유지. `test_academic_core_competency_is_raw_and_keys_are_unchanged`·`test_partial_duplicate_or_null_scores_are_not_drawn` 의 API 단언을 새 계약으로 바꾼다(학사 CORE 만 있는 학생 = 세 키 모두 null). 케이스를 지우지 않는다.
  - `test_source_sync_migrations.py`: 187 이 183 뷰를 지우지 않으므로 **바꿀 필요 없다**(rev1 대비 변경 대상에서 제외). 통과만 확인한다.
- `npx.cmd tsc -b` 0, 전체 회귀 10 failed 기준선 유지.

## 5. 검증 (팀장)

- 로컬 Docker: `npm run docker:migrate` → 187, `npm run docker:up`.
- ego-browser:
  - 교과·비교과 둘 다 있는 실학생 1명으로 4화면 탭 전환, 색 차이, 점수 원값.
  - `20243003` 으로 빈 상태.
  - 상담사로 학생상세 GAP 탭.
  - 콘솔 오류 0, 실패 요청 0, `/bootstrap/profiles`·`/students/{id}` 응답 시간을 적용 전과 비교.
- 〔rev2〕 `release_parity.py` 로컬 실행 결과에 `ix_dc_v_lect_cap_inf_course`·두 새 뷰가 보이는지 확인(서버와는 187 배포 전까지 불일치가 정상).
- CentOS 서버 반영은 하지 않는다(0028 서버 반영과 함께 사용자 지시 대기).

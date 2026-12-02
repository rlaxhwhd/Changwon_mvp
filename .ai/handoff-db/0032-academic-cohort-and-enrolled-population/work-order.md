# 0032 작업지시서 — 학사 복제본 2014학번 이후로 축소 + admin 모집단 재학생 기준 (rev2, Astra 교정 2026-12-02 · rev1 팀장 2026-12-02)

상태: **ASTRA_APPROVED (조건부)** — 조건은 `architecture-review.md` §3. 승인 revision = **rev2**(이 문서).
Sol 은 rev2 §3 을 그대로 구현한다. 193·194 는 격리 테스트 DB 에서 먼저 검증한 뒤 로컬에 적용한다. 승인 전·격리 검증 전에는 로컬을 포함해 어떤 DB 에도 적용하지 않는다.

> rev2 표기: 〔rev2〕 = Astra 가 추가·교정한 곳. 교정 이유는 `architecture-review.md` §2.

## 1. 사용자 지시 (원문, 2026-12-02)

> 이제 학사 뷰 그거 중요한게 있는데 지금은 거의 창립이후의 모든 학생들 다 가져오는거 같거든 우리 시스템에선 2014년에 입학한 2014학번 학생들부터 지금까지의 학생들 데이터만 필요할 거 같아 그렇게 우리 DB에 세팅해줘
> 그리고 이거 완료되면 admin쪽에서 모집단이나 학생이나 등등 전체 학생을 나타내는 부분에 자꾸 41명 이렇게 나오는데 재학생 기준으로 수정해줘 우선 눈에 바로 보이는건 stats/overall 페이지야 개인통계나 KPI통계는 적절한 모집단 기준이야

질문에 대한 답(AskUserQuestion): 2014년 이전 입학생이라도 **지금 재학·휴학 중이면 남긴다**(재학 9명·휴학 1명, 그 가운데 2명은 이미 `dc.student` 행이 있다).

## 2. 확인한 사실 (로컬, 집계만)

| 항목 | 사실 | 근거 |
|---|---|---|
| 학생 수 | `academic.dc_v_usr_inf` 학생(`user_ty_cd='0001'`) 106,101명. 교원·직원·조교 11,278행은 대상 아님 | 집계 |
| 학번 = 입학 연도 | 학번은 `intg_uid`(학생 `emp_no` 는 전부 NULL). 2000년 이후 학번(`^20\d{6}$`) 4자리 ≥ 2014 인 학생 = `enter_dt` 연도 ≥ 2014 인 학생 = **36,682명, 완전 일치**. 1999년 이전 학번은 `974xxxxx` 같은 옛 형식(앞 2자리 = 연도)이라 학번 문자열 비교는 틀린다 → **`enter_dt`(YYYYMMDD 문자열)로 판정**. `enter_dt` NULL 0 | 집계 |
| 빠질 학생 | `enter_dt < '20140101'` 69,419명. 그 중 재학 9·휴학 1 → 남김. **빠지는 학생 69,409명** | 집계 |
| 〔rev2〕 빠질 학생의 학적 | 졸업 56,202 · 제적 11,140 · 수료 2,024 · **NULL 43**. 학생 `enter_dt` 는 전부 8자리(형식 위반 0, 최소 1978·최대 2026) | Astra 집계 |
| 학생 단위 표 (빠질 행 / 전체) | 〔rev2 재측정〕 `dc_v_stu_sugang_inf` **3,117,769** / 4,326,227 (72%) · `dc_v_stu_cap_inf` **16,245** / 97,715 · `dc_v_usr_major_inf` **12,108** / 23,133 · `dc_v_add_job_part` 0 / 17(교직원). 빠질 intg_uid 가 교직원 행도 갖는 경우 0 · `local_usr_inf` 와 겹침 0 | 집계 |
| 우리 업무표 | 빠질 69,409명을 가리키는 `dc.student`·`dc.person`·상담·비교과·채용 행 0 (`dc.student` 2행은 남길 재학생). `dc.student` 41행 모두 학사 행 있음(고아 0) | 집계 |
| 표 크기 | `dc_v_stu_sugang_inf` 457MB, `dc_v_usr_inf` 77MB(heap 63MB·8,096쪽, 남길 행은 2,040쪽에 흩어져 있음) | `pg_stat_user_tables`·ctid 집계 |
| 강좌 단위 표 | `dc_v_lect_open_inf`·`dc_v_lect_cap_inf`·`dc_v_subj_inf`·`dc_v_curri_inf` 는 학생이 아니라 강좌·교육과정 — **이번 범위 밖**(지시는 학생 데이터) | |
| 〔rev2〕 옛 미러 `academic.v_usr_inf` | 114,176행·38MB, **읽는 앱 코드·뷰 없음**(053~158 마이그레이션과 로컬 시드 스크립트만 참조). 이번 범위 밖 — `architecture-review.md` §9 후속 권고 | grep·`pg_depend` |
| 학생 뷰 | `academic.usr_inf` = `dc_v_usr_inf` ∪ `local_usr_inf`(로컬 테스트 7명, 복제 아님). `dc.student_login_source`·`dc.academic_student_details`·`dc.academic_people`·`dc.department_academic_student_scope`·`dc.department_staff_candidates` 가 그 위에, `dc.student_core_competency_*`·`dc.academic_student_core_competency`·`dc.academic_student_majors` 가 학생 단위 표 위에 있다. 모두 **일반 뷰**(머티리얼라이즈드 없음) — 행 삭제로 깨지는 의존 객체 없음. `local_usr_inf` 는 건드리지 않는다 | `pg_depend` |
| 동기화 | `backend/scripts/sync_academic.py` `_sync_dc_views`: 원천 전체 SELECT → 스테이징(temp) COPY → 값 검증 → **행 수 20% 넘게 줄면 `ROW_DROP` 중단** → 해시 diff 로 바뀐 행만 공개. `DC_VIEWS` 순서는 json 순서(INTRANET 먼저 → `DC_V_USR_INF` 가 REQUEST 학생표보다 먼저 스테이징). 매일 계획은 `DC_V_STU_SUGANG_INF` 만 뺀다. 〔rev2〕 `unchanged` 지름길 = (직전 보고 `rows`·`sha256` = 이번 원천 스트림) ∧ (사본 행 수 = 원천 행 수). 대상 연결은 `postgres`(dc.* 읽기 가능). 실패 코드는 `dc.source_sync_run.failure_code` CHECK 12종으로 고정, `nightly_sync.clean_summary` 는 뷰별 `rows/inserted/updated/deleted/status` 만 남긴다 | 원본 |
| 〔rev2〕 마이그레이션 실행기 | `app.migrate` 는 **미적용 파일 전부를 한 트랜잭션**(`pg_advisory_xact_lock(480091)`)으로 실행, 소유자 연결이라 `statement_timeout` 없음. `npm run docker:up` = build → `pg_dump` 백업 → migrate → `up -d` — **migrate 동안 옛 API 가 떠 있다**(dc_app `statement_timeout=15s`) | `backend/app/migrate.py`, `scripts/local-stack.mjs` |
| 〔rev2〕 마이그레이션 번호 | **191·192 는 0031(자소서 상담, 다른 세션·미커밋)이 쓴다**(`192_resume_consult_deep_apply.sql`). 0032 는 **193·194** | `backend/migrations/` |
| 이뤄드림 | `eco.*` 는 업체 1년치만 받는 중 — 범위 밖 | |
| 전체통계 모집단 | `backend/app/stats.py` `population()` 이 범위와 무관하게 `dc.student`(로그인한 적 있는 학생, 현재 41명)를 모집단으로 쓴다. 화면 「접근 가능한 전체 학생 기준 · 모집단 41명」 | 원본, ego-browser |
| KPI 모집단 | `stats_kpi.py` `population(ENROLLED='0001', …)` = `dc.student_login_source` 의 `hofc_sta_cd='0001'`, 학년 = `stu_schgr`. 화면 「재학생 8,328명」 — 사용자가 「적절」 확인. 〔rev2〕 재학 8,328명은 `intg_uid` 중복 0·학년 형식 위반 0·`dc.department` 에 없는 (단대, 학과) 0 | 원본, ego-browser, 집계 |
| 〔rev2〕 KPI 졸업자 분모 | `stats_kpi` `graduated`(`hofc_sta_cd='0005'`) 74,465 → 축소 후 **18,263**. 「(졸특) 진단 참여율」 분모가 바뀐다 — 사용자 지시의 직접 결과(§8 고지) | 집계 |
| 진단현황 | `/admin/diagnosis/status` 상단 검사별 카드 「27% 11 / 41명」, 목록도 `dc.diagnosis_status`(= `dc.student_list` × 대상 검사) 41명 기준 | ego-browser, `diagnosis.py:123` |
| 〔rev2〕 진단 쓰기 FK | `dc.diagnosis_nudge.student_uid`·`dc.diagnosis_comment.student_uid`·`dc.diagnosis_attempt.student_uid` → `dc.student` FK. **미로그인 학생에게는 권유를 쓸 수 없다**(서비스 계정 대량 생성 금지 — `academic_students.py` 주석). 재학생 8,337행(검사 포함) 중 `dc.person.alias` 없는 행 8,291 | 원본, 집계 |
| 학생관리 전체 | `/admin/students/all` 은 이미 학사 전체(`dc.student_login_source`) — 41 은 목록 순번이었다. 학사 축소로 목록이 줄고 빨라진다(현재 `academic-students` 1.3s) | ego-browser |
| 측정(전) | 전체통계 `/stats/overview` 49ms·3.1KB, 개인통계 149~352ms·1.6KB, KPI `/stats/kpi` 219ms·6.4KB, 콘솔 오류 0 | ego-browser round-01 |
| 〔rev2〕 측정(Astra, 로컬 SQL) | 193 정리 전체 ≈ **6.3s**(수강 DELETE 5.2s), **WAL 482MB**. 전체통계 파이프라인(재학 모집단) 108~148ms, 영역 집계 각 ≈1ms, 진단현황 후보 count 40~47ms·페이지 74~84ms·요약 61~67ms·교수 범위 count 38~45ms | `architecture-review.md` §4 |

## 3. 설계 (rev2 — Astra 승인본)

### A. 학사 복제본 = 2014학번 이후 + 현재 재학·휴학

규칙(한 곳에서만 정의): **학생(`user_ty_cd='0001'`)이면서 `enter_dt` 가 8자리 숫자이고 `< '20140101'` 이며 `hofc_sta_cd` 가 재학·휴학(`'0001','0002'`)이 아니면(NULL 포함) 복제하지 않는다.** 교직원·`enter_dt` NULL·형식이 다른 `enter_dt` 는 남긴다.
〔rev2〕 **보호 조건: 위 규칙에 걸려도 `dc.student` 행이 이미 있는 학생(우리 서비스 이력 보유)은 남긴다.** 지금 0명. 학사 행을 지우면 로그인·학생 상세·교직원 화면의 학사 프로필이 그 학생의 상담·진단 이력에서 떨어져 나간다.

#### A-1. migration `193_academic_student_cohort.sql` 〔rev2: 번호 192 → 193〕

```sql
-- 0032 (2026-12-02 사용자 지시): 학사 사본은 2014학번(입학일 2014-01-01) 이후 + 현재 재학·휴학 학생만 둔다.
-- 재실행해도 결과가 같다(격리 테스트가 본문을 다시 실행한다).
DO $$ BEGIN
  IF NOT pg_try_advisory_xact_lock(480093) THEN   -- sync_academic dc-views 와 같은 키
    RAISE EXCEPTION '193: academic dc-views sync is running; rerun migrate after it finishes';
  END IF;
END $$;

CREATE OR REPLACE FUNCTION academic.outside_student_cohort(p_user_ty_cd text, p_enter_dt text, p_hofc_sta_cd text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE
RETURN COALESCE(p_user_ty_cd = '0001'
  AND p_enter_dt ~ '^[0-9]{8}$'
  AND p_enter_dt COLLATE "C" < '20140101'
  AND COALESCE(p_hofc_sta_cd, '') NOT IN ('0001', '0002'), false);
COMMENT ON FUNCTION academic.outside_student_cohort(text, text, text) IS
  '0032 (사용자 지시 2026-12-02): true = 학사 사본에 두지 않는 학생 행. 2014-01-01 이전 입학 + 재학(0001)·휴학(0002) 아님(NULL 포함). '
  '교직원·enter_dt NULL·형식 위반은 false(남긴다). dc.student 행이 있는 학생은 호출부(193·sync_academic)가 따로 남긴다.';

-- 학생 단위 표 먼저, 사람 표는 마지막(같은 트랜잭션이라 순서는 가독성용).
DELETE FROM academic.dc_v_stu_sugang_inf t USING academic.dc_v_usr_inf u
 WHERE t.intg_uid = u.intg_uid AND academic.outside_student_cohort(u.user_ty_cd, u.enter_dt, u.hofc_sta_cd)
   AND NOT EXISTS (SELECT 1 FROM dc.student s WHERE s.intg_uid = u.intg_uid);
-- dc_v_stu_cap_inf · dc_v_usr_major_inf 도 같은 형식
DELETE FROM academic.dc_v_usr_inf u
 WHERE academic.outside_student_cohort(u.user_ty_cd, u.enter_dt, u.hofc_sta_cd)
   AND NOT EXISTS (SELECT 1 FROM dc.student s WHERE s.intg_uid = u.intg_uid);
```

- 〔rev2〕 rev1 의 `hofc_sta_cd NOT IN (…)` 는 NULL 43명을 **남긴다**(NULL → 판정 NULL → 삭제 안 함). `COALESCE(…,'')` 로 rev1 표의 69,409명과 일치시킨다. 함수 전체를 `COALESCE(…, false)` 로 감싸 NULL 을 돌려주지 않는다.
- 〔rev2〕 IMMUTABLE SQL 함수는 계획에 인라인된다(실측 Filter 에 식이 펼쳐짐). Python 상수로 규칙을 두지 않는다 — 동기화가 같은 함수를 호출하므로 규칙은 DB 한 곳이다. 미적용 DB 에서 새 동기화 코드는 함수가 없어 `TARGET_ERROR` 로 멈춘다(안전 쪽 실패).
- 〔rev2〕 `dc_v_add_job_part` 는 지우지 않는다(교직원 17행, 겹침 0).
- 〔rev2〕 마이그레이션 안에서 `ANALYZE`·`VACUUM` 하지 않는다(VACUUM 은 트랜잭션 안 불가). 적용 직후 운영 단계 A-3 를 실행한다.
- 〔rev2〕 `lock_timeout`·`statement_timeout` 을 `SET LOCAL` 하지 않는다 — 같은 migrate 트랜잭션의 다른 파일에 번진다. 잠금은 `ROW EXCLUSIVE`(읽기 비차단)뿐이고 경쟁 상대인 동기화는 advisory 잠금으로 막는다.

#### A-2. `sync_academic.py` dc-views 〔rev2 교정〕

상수: `COHORT_SOURCE = ('INTRANET','DC_V_USR_INF')`, `COHORT_VIEWS = {('REQUEST','DC_V_STU_SUGANG_INF'), ('REQUEST','DC_V_STU_CAP_INF'), ('REQUEST','DC_V_USR_MAJOR_INF')}`. 모듈 로드 때 `DC_VIEWS` 에서 `COHORT_SOURCE` 가 세 뷰보다 앞에 있음을 assert 한다.

1. 스테이징 값 검증(`STAGE_HASH`, 걸러내기 **전** 원천 전체) 통과 직후, `ROW_DROP` 판정 **전**에 거른다.
   - `COHORT_SOURCE`: 세션 temp `cohort_excluded(intg_uid)` 를 다시 만든다 = 스테이징에서 `academic.outside_student_cohort(...)` ∧ `NOT EXISTS dc.student`. 그다음 스테이징에서 **그 규칙에 맞는 학생 행만** 지운다(같은 `intg_uid` 의 교직원 행은 남김).
   - `COHORT_VIEWS`: `DELETE FROM stage s USING cohort_excluded e WHERE s.intg_uid = e.intg_uid`. 이번 실행에서 `COHORT_SOURCE` 가 스테이징되지 않았으면 `SyncAbort('SCHEMA_DRIFT', 'COHORT_SOURCE_MISSING', …)` — **새 실패 코드를 만들지 않는다**(`source_sync_run.failure_code` CHECK 위반).
2. `count`(= 보고 `rows`, `ROW_DROP`, `_verify_copy` 의 기대 행 수)는 **거른 뒤** 행 수. 보고에 `sourceRows`(원천 행 수)·`cohortExcluded`(지운 스테이징 행 수)를 더한다. `sha256` 은 지금처럼 원천 스트림 값.
3. **`COHORT_SOURCE`·`COHORT_VIEWS` 는 `unchanged` 지름길을 쓰지 않는다(항상 diff).** 원천이 그대로여도 학적이 바뀌면(2013년 입학 재학생 졸업 → 제외, 졸업생 재입학 → 포함) 공개할 집합이 바뀐다. diff 가 0건이면 지금 코드대로 상태는 `unchanged` 로 기록된다(기존 테스트 기대값 유지). 비용: 축소 후 수강 약 1.2M행 diff(주 1회).
4. 매일 계획: 수강은 계획 밖이라 학적 변경에 따른 수강 행 반영은 다음 주간 실행에서 된다(지금 신규 수강의 지연과 같음). 그 사이 남는 수강 행은 `dc_v_usr_inf` 행이 없어 학생 뷰에 조인되지 않는다.
5. `BLOCKING_CHECKS`·`REPORT_CHECKS` 는 **거른 뒤** 스테이징에 돈다(공개될 행에 대한 검사). 보고 전용 `cohortEnterDtMalformed`(학생인데 `enter_dt` 가 8자리 숫자가 아닌 행 수, 남겨지는 행) 추가.
6. `--dry-run` 도 같은 거르기·보고를 한다(쓰기 없음).
7. `_drop_temp` 가 `cohort_excluded` 도 지운다.
8. `nightly_sync.VIEW_COUNTS` 에 `cohortExcluded`·`sourceRows` 를 더한다(정수만, 값 노출 없음).
9. 원천 SELECT 에 WHERE 를 넣지 않는다(원격 조인 계획 검증 불가, 허용 SQL 고정). 전송량은 그대로, 저장량만 준다.

#### A-3. 적용 직후 운영 단계 〔rev2 추가〕 — Sol 이 로컬 `docker:migrate` 직후 1회, 결과를 `implementation.md` 에

```
docker exec dreamcatch-dev-db psql -U postgres -d dreamcatch -v ON_ERROR_STOP=1 \
  -c "SET lock_timeout = '5s'" -c "SELECT pg_advisory_lock(480093)" \
  -c "VACUUM (FULL, ANALYZE) academic.dc_v_usr_inf" \
  -c "VACUUM (FULL, ANALYZE) academic.dc_v_stu_sugang_inf" \
  -c "VACUUM (ANALYZE) academic.dc_v_stu_cap_inf" -c "VACUUM (ANALYZE) academic.dc_v_usr_major_inf" \
  -c "SELECT pg_advisory_unlock(480093)"
```

- `VACUUM FULL` 은 `ACCESS EXCLUSIVE`(로그인 조회·학생 뷰가 잠깐 멈춤) — 화면 검증 전, 사용자가 쓰지 않는 때. 기록: 전후 `pg_total_relation_size`·소요 시간.
- 하지 않아도 정합성은 같다(자동 VACUUM 이 1분 안에 돈다). 다만 파일이 457MB·77MB 그대로라 B 의 재학 모집단 스캔(8,096쪽)이 줄지 않는다.

#### A-4. 문서
`haksa.md`(복제 범위·보호 조건·주간 반영 지연), `DB.md` 해당 절, `DB_SCHEMA.md` §4 에 193·194 행과 §5 변경 체크리스트 항목.

### B. 전체통계(`/stats/overall`, `scope=all`) 모집단 = 재학생

- 〔rev2〕 **상수 이동(순환 import 방지):** `stats_kpi.py` 가 `from .stats import KST_DAY, pct` 를 하므로 `stats.py` 가 `stats_kpi` 에서 `ENROLLED` 를 가져오면 순환이다. `ENROLLED, GRADUATED = '0001', '0005'` 를 `student_contact.py`(이미 `ACADEMIC_STATUS`·`ACADEMIC_GRADE` 소유)로 옮기고 `stats_kpi`·`stats`·`diagnosis` 가 거기서 import 한다. `stats_kpi.ENROLLED` 이름은 re-export 로 유지.
- `stats.py` `population()` 〔rev2 구체화〕: 학생 원천만 범위로 갈라 끼우고 나머지(유형·학과 이름·필터)는 공통.
  - `all`: `SELECT a.intg_uid::text AS intg_uid, ACADEMIC_GRADE AS grade, a.college_code, a.dept_code FROM dc.student_login_source a WHERE a.hofc_sta_cd=%s`(파라미터 `ENROLLED` 가 맨 앞).
  - `mine`: 지금 식 그대로(`dc.student s` + 범위 EXISTS).
  - 공통: `… x LEFT JOIN dc.current_student_type t ON t.student_uid=x.intg_uid LEFT JOIN dc.department d ON (college_code, dept_code)` → pop 열 `student_uid, grade, college_code, dept_code, dept_name, college_name, student_type` 는 **이름·타입 불변**(`grade` int). 학과 이름은 두 범위 모두 `dc.department` 에서(재학 8,328명 전원 매칭 확인).
  - `intg_uid::text` 캐스트 필수 — `dc.*` 의 `student_uid text` 인덱스를 탄다(실측).
- `scope='mine'`(개인통계)은 바꾸지 않는다 — 사용자 「적절」. 〔rev2〕 따라서 「mine ⊆ all」은 더 이상 불변식이 아니다(휴학·졸업 상태의 로그인 학생은 mine 에만 있을 수 있다).
- 응답 키·타입 불변(`population` int). 화면 `StatsDashboard.tsx` 설명: `all` → 「재학생 기준 · 재학생 N명」(KPI 문구와 맞춤), `mine` 문구 그대로.
- 〔rev2〕 인덱스: **추가 없음.** 파이프라인 EXISTS 5개는 기존 `student_uid` 선두 인덱스(`diagnosis_attempt_student_uid_test_id_attempt_no_key`·`counsel_request_student`·`roadmap_pkey`·`program_apply_student`·`job_application_by_student`)를 탄다. 영역 집계는 계획기가 작은 `dc.*` 쪽에서 `ix_dc_v_usr_inf_intg_uid` 로 들어가 ≈1ms. 비용은 파이프라인의 모집단 전체 스캔 1회(≈60ms, A-3 후 감소). `(hofc_sta_cd) WHERE user_ty_cd='0001'` 부분 인덱스(736kB)는 실측 이득이 없어 기각.

### C. 진단현황(`/admin/diagnosis/status`·`/diagnosis/summary`) 대상 = 재학생 〔rev2 구체화 — 같은 지시서의 독립 단계, 194 로 분리〕

#### C-1. migration `194_diagnosis_status_academic_population.sql`

`CREATE OR REPLACE VIEW dc.diagnosis_status` — 기존 15열의 **이름·순서·타입 그대로** + 끝에 2열 추가.

| 열 | 새 식 |
|---|---|
| `intg_uid` | `a.intg_uid::text` |
| `alias` | `p.alias` (`LEFT JOIN dc.person p ON p.intg_uid=a.intg_uid AND p.kind='STUDENT'`) — 미로그인 NULL |
| `name`·`student_no` | `a.name`·`a.student_no` |
| `major_label` | `COALESCE(NULLIF(a.dept_name,''),'소속 미등록')`(학생관리 전체와 같음) |
| `grade` | `CASE WHEN a.stu_schgr ~ '^[0-9]{1,2}$' THEN a.stu_schgr::int END`(`ACADEMIC_GRADE` 와 같은 식) |
| `enrollment_status` | `student_contact.ACADEMIC_STATUS` 와 같은 CASE(재학·휴학·수료·제적·졸업·미상) |
| `test_id`·`test_name`·`attempt_*`·`status_code`·`started_at`·`completed_at`·`result_summary` | 지금 식 그대로. 유형은 `LEFT JOIN dc.current_student_type ty ON ty.student_uid=a.intg_uid` → `student_type_rule` |
| **추가** `hofc_sta_cd` | `a.hofc_sta_cd::text` |
| **추가** `has_account` | `p.intg_uid IS NOT NULL` |

- FROM 은 `dc.student_login_source a`(학사 학생 전체, 필터 없음). 재학 한정은 API 가 상수로 건다(SQL 리터럴을 두 곳에 두지 않음).
- `dc.student_list` 를 더 이상 거치지 않는다 — 행마다 돌던 `student_gpa`·`roadmap_progress`·건수 서브쿼리가 빠진다.
- 소유자·`dc_app` SELECT 권한은 `CREATE OR REPLACE` 가 유지한다. Sol 은 적용 후 `\d+ dc.diagnosis_status` 로 앞 15열 타입이 같은지 확인.

#### C-2. API `diagnosis.py`

- `conditions()`: 맨 앞에 `v.hofc_sta_cd=%s`(`student_contact.ENROLLED`). 교수·조교 범위(`staff_student_scope` EXISTS)·`departments` 는 그대로. → `/diagnosis/status`·`/diagnosis/summary` 둘 다 재학생.
- `/diagnosis/status` 행 DTO: `studentId = alias or intg_uid`(학생관리 전체의 `id = intg_uid` 관례, `student_access` 가 둘 다 받음), `key = attempt_id or studentId+'::'+test_id`(지금 코드는 `alias` 가 None 이면 TypeError). **새 키 `hasAccount: boolean`.** 나머지 키·타입 불변.
- 권유(`POST …/nudges/{test_id}`): **코드 변경 없음.** `student_access`(= `dc.student` 필요)가 미로그인 학생을 지금처럼 404 로 거른다 — 범위 검사 전에 다른 상태 코드를 주면 교수·조교에게 범위 밖 학생의 존재가 드러나므로 422 를 새로 만들지 않는다. 화면이 버튼을 감춘다(C-3). 권유 대상 확인 질의는 재학 한정을 걸지 않는다(휴학 로그인 학생 권유는 지금처럼 가능).
- 코멘트: 완료 응시에만 달리므로(응시 = `dc.student` FK) 변경 없음.

#### C-3. 프론트 `src_admin`

- `diagnosisAttempts.ts` `DiagnosisStatusRow` 에 `hasAccount: boolean`.
- `DiagnosisStatus.tsx`: 「미응시」 행에서 `hasAccount=false` 면 버튼 대신 `<small className="admin-field-hint">첫 로그인 전</small>`(비활성 + 안내 — 규칙 13). 카드 분모 문구는 응답 숫자 그대로.
- 학생 상세 링크는 이 표에 없다(추가하지 않는다).

## 4. 검증 〔rev2 교정〕

- 격리 DB(테스트 픽스처가 만드는 DB)에서:
  - **193 규칙 경계**(함수 직접): 2013-12-31 졸업 → 제외 · 2014-01-01 졸업 → 유지 · 2013 재학/휴학 → 유지 · 2013 학적 NULL → 제외 · 교직원(2000년, NULL 학적) → 유지 · `enter_dt` NULL·`''`·`'2013'` → 유지 · NULL 반환 없음.
  - **193 정리**: 마이그레이션 후 학사 행(제외 대상·유지 대상·같은 uid 교직원 행·`dc.student` 있는 제외 대상) + 수강·역량·전공 행을 넣고 193 본문을 **다시 실행** → 제외 대상과 그 학생 단위 행만 사라지고 나머지·교직원 행·`dc.student` 보호 학생은 남는다. 두 번째 재실행은 0행 삭제.
  - **동기화**(`tests/test_academic_sync.py`): (a) 제외 학생 + 유지 학생 + 각자의 수강·역량·전공 → 사본에 유지 학생만, 보고 `rows`=거른 뒤·`sourceRows`·`cohortExcluded`, `STAGE_HASH` 통과 · (b) 같은 원천으로 재실행 → 쓰기 0, 상태 `unchanged` · (c) **수강 원천 그대로**, 2013 재학생이 졸업으로 바뀜 → 주간 실행에서 그 학생 수강 행 삭제(지름길 미사용 증명) · (d) 반대(졸업 → 재입학) → 수강 행 삽입 · (e) `dc.student` 있는 제외 대상 → 유지 · (f) `COHORT_SOURCE` 미스테이징 + 학생 뷰 스테이징 → `SCHEMA_DRIFT/COHORT_SOURCE_MISSING`, 공개 0 · (g) 기존 픽스처(학생 `enter_dt` NULL) 테스트는 그대로 통과 · (h) `nightly_sync` 요약에 `cohortExcluded`·`sourceRows` 정수만.
  - **통계**(`tests/test_stats_overview.py`): `scope=all` 모집단 = 학사 재학생 수(dc.student 없는 재학생 포함, 휴학·졸업 dc.student 제외), 응답 키 집합 불변, `mine` 값 불변. `test_mine_is_a_subset_of_all` 은 불변식이 아니므로 「all = 학사 재학생 수」 검사로 바꾼다. `test_stats_kpi.py` 는 import 경로만 바뀌고 값 불변.
  - **진단**(`tests/test_diagnosis.py`·`test_diagnosis_applicant_scope.py`): 요약 분모 = 재학생 × 대상 검사, 목록에 미로그인 재학생 행(`hasAccount=false`, `studentId`=학번 uid), 미로그인 권유 404(쓰기 0), 로그인 학생 권유·코멘트 그대로, 교수 범위 그대로, 페이지 크기와 질의 수 무관(기존 테스트 유지), 행 키 집합 = 기존 + `hasAccount`.
- 회귀: 기준선 10 failed 와 같은 집합(기존 실패 4건 제외 규칙 유지). `npx.cmd tsc -b` 0.
- 로컬 `npm run docker:migrate` → **A-3 운영 단계** → `docker:up`. ego-browser 로 전체통계(all·mine)·KPI·진단현황·학생관리 전체 재측정(호출 수·시간·크기·콘솔 0), 검증 학생 `20243003`·`20262324` 로그인 확인. 값·학번은 출력하지 않는다.
- 서버 반영 없음(지시 대기). 〔rev2〕 서버 반영 때는 **동기화 이미지와 193 을 같은 배포에** 올린다(§ `architecture-review.md` §5).

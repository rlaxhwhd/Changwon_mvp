# 0032 implementation — 학사 사본 2014학번 이후 + admin 모집단 재학생

상태: **IMPLEMENTED_FOR_LEAD_REVIEW** (2026-12-02 · 구현 Sol 역할 · 기준 = `work-order.md` rev2 / `architecture-review.md` ASTRA_APPROVED 조건부)

사용자 답(팀장 전달): Q1 재학생 = `0001` 만(KPI 와 같음, 기본값) · Q2 2014년 이전 입학이라도 `dc.student` 행이 있으면 남김(기본값). 둘 다 rev2 그대로 구현.

학생 행 값(이름·학번·점수)은 테스트·로그·이 문서 어디에도 출력하지 않았다. 아래 수치는 전부 건수·시간·크기다. Oracle·업체 MySQL 접속 없음, 실제 동기화 실행 없음(가짜 원천 + 격리 DB 로만 검증), 서버 배포 없음, 커밋·푸시 없음.

## 1. 착수 확인

- 마이그레이션 번호: `backend/migrations/` 재조회 — 191·192(0031)는 이미 커밋(`79dc0a5`)·로컬 적용 상태. **193·194 그대로 사용**(§3-1 조건 충족, 번호 이동 없음).
- 0031 파일(`resume_consults.py`, `src_v2/pages/jobs/*`, `src_admin/pages/ResumeConsults*`, `main.py`, `App.tsx`, `navConfig.ts` 등)은 건드리지 않았다.
- graft: `ENROLLED`·`GRADUATED`·`stats_kpi`·`population` 사용처 확인(`stats_kpi.kpi` 만 사용 → import 이동만으로 충분), `student_access`(미로그인 404 경로) 확인. `/diagnosis/status`·`/stats/overview` 프론트 소비처는 `diagnosisAttempts.ts`·`statsOverview.ts`·`StatsDashboard.tsx`·`DiagnosisStatus.tsx` 뿐.

## 2. 변경 파일

| 파일 | 내용 |
|---|---|
| `backend/migrations/193_academic_student_cohort.sql` (신규) | rev2 A-1 그대로: advisory try-lock 480093, `academic.outside_student_cohort(text,text,text)` IMMUTABLE PARALLEL SAFE(`COALESCE` 두 겹·8자리 검사·`COLLATE "C"`) + COMMENT, 수강·역량·전공 → 사람 표 순서의 `DELETE … USING` (`NOT EXISTS dc.student` 보호). `SET LOCAL`·VACUUM·ANALYZE 없음 |
| `backend/migrations/194_diagnosis_status_academic_population.sql` (신규) | rev2 C-1 그대로: `dc.diagnosis_status` 를 `dc.student_login_source` 위로 `CREATE OR REPLACE`. 앞 15열 이름·순서·타입 불변 + `hofc_sta_cd`·`has_account` |
| `backend/scripts/sync_academic.py` | `COHORT_SOURCE`·`COHORT_VIEWS`·순서 assert·`COHORT_RULE`(같은 DB 함수 + `dc.student` 보호), `_cohort_filter()`(STAGE_HASH 통과 후·ROW_DROP 전), `cohort_excluded` temp, 보고 `sourceRows`·`cohortExcluded`, 거르는 4뷰는 `unchanged` 지름길 미사용, `COHORT_SOURCE_MISSING` = `SyncAbort('SCHEMA_DRIFT', …)`, 보고 전용 `cohortEnterDtMalformed`, `_drop_temp` 가 `cohort_excluded` 도 삭제. dry-run 도 같은 경로 |
| `backend/scripts/nightly_sync.py` | `VIEW_COUNTS` 에 `sourceRows`·`cohortExcluded`(정수만 통과) |
| `backend/app/student_contact.py` | `ENROLLED, GRADUATED = '0001', '0005'` 이동(순환 import 방지) |
| `backend/app/stats_kpi.py` | 상수 정의 삭제 → `from .student_contact import ENROLLED, GRADUATED` (`stats_kpi.ENROLLED` 이름 유지) |
| `backend/app/stats.py` | `population()`: `all` = `dc.student_login_source` 재학(`intg_uid::text`, `ACADEMIC_GRADE`, 파라미터 `ENROLLED` 맨 앞), `mine` = 기존 `dc.student` + 범위 EXISTS 그대로. 유형·학과(`dc.department`)·필터는 공통. pop 열 이름·타입 불변 |
| `backend/app/diagnosis.py` | `conditions()` 맨 앞 `v.hofc_sta_cd=%s`(ENROLLED), 교수·조교 범위·`departments` 그대로. 행 DTO `studentId = alias or intg_uid`, `key = attempt_id or studentId::test_id`, 새 키 `hasAccount`. 권유·코멘트 API 변경 없음 |
| `src_admin/data/diagnosisAttempts.ts` | `DiagnosisStatusRow.hasAccount: boolean` |
| `src_admin/pages/DiagnosisStatus.tsx` | 미응시 + `hasAccount=false` → 버튼 대신 `<small className="admin-field-hint">첫 로그인 전</small>` |
| `src_admin/pages/StatsDashboard.tsx` | `all` 설명 「재학생 기준 · 재학생 N명」, `mine` 문구 그대로 |
| `backend/tests/test_academic_sync.py` | 코호트 시험 6개 추가(아래 §3) |
| `backend/tests/test_nightly_sync.py` | 요약 허용 목록 시험 1개 |
| `backend/tests/test_stats_overview.py` | `test_mine_is_a_subset_of_all` → `test_all_is_the_academic_enrolled_population` |
| `backend/tests/test_diagnosis.py` | 재학 학사 행 준비 헬퍼, 기존 3개 시험 보강·분리, 신규 2개 |
| `backend/tests/test_diagnosis_applicant_scope.py` | 학사 재학 행 추가, uid 를 40자 이내로 |
| `haksa.md` §1 · `DB.md` §3-3 · `DB_SCHEMA.md` §4(2026-12-02 추가분 표)·§5 | 복제 범위·보호 조건·주간 반영 지연·같은 배포 조건·모집단 변경 |

## 3. 테스트

격리 DB = `scripts/run_regression.py` 가 매번 새로 만드는 `dc_regression_*_test`(001~194 migrate + seed). `test_academic_sync.py` 는 그 안에서 다시 자체 빈 DB 를 만들어 전체 migrate 후 가짜 원천으로 돈다.

| 실행 | 결과 |
|---|---|
| `run_regression.py -k "test_academic_sync or test_nightly_sync"` | **44 passed** (신규 7 포함) |
| `run_regression.py -k "test_diagnosis or test_stats_overview or test_stats_kpi or test_student_contact"` | 42 passed, 1 failed = `test_diagnosis.py::test_result_access_and_precomputed_not_exposed` (기준선 실패 — C5 메타데이터, 이번 변경과 무관) |
| 전체 회귀 `run_regression.py` (`dc_regression_20261202052314_7e72ad_test`) | **10 failed, 1053 passed, 2 skipped** — FAILED 집합이 기준선(`dc_regression_20261201064413_6b0b08_test`, 10 failed/1005 passed)과 **diff 0** (passed 증가는 신규 시험 + 0031 시험) |
| `npx.cmd tsc -b` | exit 0, 출력 0줄 |

신규·변경 시험 대응(work-order §4):
- 193 경계(함수 직접): 2013-12-31 졸업 제외 · 2014-01-01 졸업 유지 · 2013 재학/휴학 유지 · 2013 학적 NULL 제외 · 교직원 유지 · `enter_dt` NULL/''/'2013'/형식 위반 유지 · NULL 반환 없음 — `test_cohort_rule_boundaries`
- 193 정리: 마이그레이션 후 행 삽입 → 본문 재실행 → 제외 대상과 그 수강·역량·전공만 삭제, 교직원 행·`dc.student` 보호 학생·2013 휴학 유지, **두 번째 재실행 0행** (롤백) — `test_cohort_migration_body_…`; 동기화 잠금 보유 중 193 즉시 실패 — `test_cohort_migration_refuses_while_sync_lock_is_held`
- 동기화 (a)(b)(e) + dry-run: 사본에 코호트만, `sourceRows/cohortExcluded/rows` = 사람 7/1/6·수강 10/2/8·역량·전공 2/1/1, 같은 uid 교원 행 유지, `dc.student` 보호, dry-run 쓰기 0, 재실행 물리 행(ctid·xmin) 불변·상태 `unchanged` — `test_cohort_a_b_e_…`
- (c)(d): 수강 원천 그대로 2013 재학생 졸업 → 수강 1행 삭제, 재입학 → 1행 삽입(지름길 미사용 증명) — `test_cohort_c_d_…`
- (f): 사람 표 미스테이징 + 학생 뷰 스테이징 → `SCHEMA_DRIFT/COHORT_SOURCE_MISSING`, 사본·`sync_run` 불변 — `test_cohort_f_…`
- (g): 기존 시험(가짜 학생 `enter_dt` NULL) 전부 그대로 통과. (h): `clean_summary` 가 `sourceRows`·`cohortExcluded` 정수만 남김
- 통계: `scope=all` 모집단 = 학사 재학생 수(미로그인 재학생 포함, 휴학 로그인 학생 제외), 학년 필터 일치, 응답 키 집합 불변, `mine` 값 불변. `test_stats_kpi.py` 값·형식 그대로 통과
- 진단: 미로그인 재학생 행(`hasAccount=false`, `studentId`=uid, `key`=uid::ccore), 행 키 = 기존 + `hasAccount`, 요약 분모 = 재학 × 대상 검사(뷰 행 수와 일치, +1 확인), 미로그인 권유 404·쓰기 0, 범위 밖 교수(`cse-1`) 0건, 로그인 재학생 권유 201, 휴학 전환 시 목록 제외 + 권유는 그대로 201, 페이지 크기와 질의 수 무관(120명 추가 상태로 기존 시험 유지)

## 4. 로컬 적용

| 단계 | 결과 |
|---|---|
| `npm run docker:migrate` | exit 0, 30s(api 이미지 빌드·백업 포함). `Applied 193_academic_student_cohort.sql`, `Applied 194_diagnosis_status_academic_population.sql`. **백업 `_workspace/db-backups/local-before-migrate-20261202052747861.dump`** |
| 적용 직후 확인 | 삭제 = 사람 69,409 · 수강 3,117,769 · 역량 16,245 · 전공 12,108 (rev2 표와 **정확히 일치**). 남은 행 47,970 / 1,208,458 / 81,470 / 11,025. 규칙 대상 잔여 0. `dc.student` 중 `academic.usr_inf` 행 없는 학생 0. 재학 8,328(불변), 졸업 18,263(rev2 예측과 일치). `\d dc.diagnosis_status` 앞 15열 타입 동일 + `hofc_sta_cd text`·`has_account boolean`, `dc_app` SELECT 유지 |
| A-3 VACUUM (advisory 480093 보유, `lock_timeout 5s`) | `VACUUM (FULL, ANALYZE)` usr_inf **3.77s** · sugang **3.40s**, `VACUUM (ANALYZE)` cap 0.15s · major 0.03s, 전체 7.7s |
| 크기 (`pg_total_relation_size`) 전 → 후 | usr_inf 80.2MB → **16.3MB** · sugang 479.7MB → **125.8MB** · cap 9.49MB → 9.19MB · major 2.55MB → 2.51MB |
| `npm run docker:up` | exit 0, 90s. 마이그레이션 추가 없음(두 번째 백업 `local-before-migrate-20261202052932261.dump`). api·web·rag healthy |
| 검증 학생 | `20243003`·`20262324` 학생 로그인 API 200 (둘 다 2014학번 이후라 사본에 남음) |

## 5. 측정

API 직접 호출(로컬 Docker, `career_kim`, 3회, warm) — 전(적용 전) / 후(적용·VACUUM 후):

| 엔드포인트 | 전 | 후 | 값 변화(집계) |
|---|---|---|---|
| `/stats/overview area=counsel scope=all` | 27~44ms · 2,882B | 72~75ms · 2,885B | 모집단 41 → **8,328** |
| `/stats/overview area=diagnosis scope=all` | 21~53ms · 1,550B | 54ms · 1,471B | 41 → 8,328 |
| `/stats/overview area=counsel scope=mine` | 165~183ms · 2,918B | 113~143ms · 2,918B | 7 → 7 (불변) |
| `/stats/kpi` | 245~302ms · 6,262B | **96~106ms** · 6,262B | 재학 8,328 불변(졸업 분모 축소) |
| `/diagnosis/status pageSize=20` | 16~20ms · 7,365B | 76~110ms · 7,696B | totalCount 52 → **8,337** |
| `/diagnosis/summary` | 11~14ms · 721B | 31~39ms · 724B | ccore 대상 41 → 8,328 |
| `/academic-students pageSize=20` | 1,468~1,625ms · 7,813B | **411~435ms** · 7,815B | 전체 106,108 → 36,699 |

모집단이 41 → 8,328 로 200배 커진 B·C 는 수십 ms 늘었고(Astra 예측 범위 안: 파이프라인 108~148ms·진단 페이지 74~84ms 이하), 학사 사본 스캔이 줄어 KPI 는 약 2.5배, 학생관리 전체는 약 3.6배 빨라졌다.

ego-browser(`/admin/*`, 로컬 8080, `career_kim`, 화면당 API 9회 — 기존 부팅 호출 구성 그대로, 실패 요청 0):
- 전체통계 `/admin/stats/overall`: 설명 「재학생 기준 · 재학생 8,328명」, `/stats/overview` 67ms·2,885B, 콘솔 오류 0
- 개인통계 `/admin/stats/personal`: 「… 기준 · 모집단 7명」(불변), 576ms(첫 로드)·2,918B, 콘솔 오류 0
- KPI `/admin/stats/kpi`: 「재학생 8,328명」, 282ms·6,262B, 콘솔 오류 0
- 진단현황 `/admin/diagnosis/status`: summary 74~300ms·724B, status 239~426ms·4,647B(첫 로드 포함), 첫 페이지에 「첫 로그인 전」 안내 9행. 콘솔 오류: 1회차 1건 기록 → 같은 화면 재방문(2회차) 0건, 재현 안 됨
- 학생관리 전체 `/admin/students/all`: `/academic-students` 617~642ms·39,020B(화면 기본 페이지 크기), 콘솔 오류 0

## 6. rev2 와 다른 점·판단

1. **설계 이탈 없음.** 193·194·API·화면은 rev2 문안 그대로.
2. `cohortEnterDtMalformed` 는 학생 중 `enter_dt` 가 NULL 이거나 8자리 숫자가 아닌 행을 센다(NULL 도 「8자리 숫자가 아님」으로 해석). 보고 전용, 차단 없음.
3. `cohort_excluded` 는 `SELECT DISTINCT intg_uid` 로 만들고 `ANALYZE` 한다(수강 DELETE USING 계획 안정용, 세션 temp).
4. 시험 구조: 회귀 DB 에는 학사 사본이 없어 진단 시험은 롤백 트랜잭션 안에서 재학 학사 행을 만든다. 같은 트랜잭션 안의 코멘트 두 건은 `now()` 가 같고 `id` 가 랜덤 uuid 라 순서가 정해지지 않으므로, **코멘트 순서·최신 코멘트 시험은 커밋된 학사 행(`enrolled_committed`, 끝나면 원상복구)으로 분리**했다 — 앱 코드 변경 아님. `test_diagnosis_applicant_scope` 의 가짜 uid 는 학사 `intg_uid varchar(40)` 에 맞게 줄였다.
5. 193 단독 실행 시간은 따로 재지 않았다(`docker:migrate` 전체 30s 에 빌드·백업 포함). Astra 측정은 ≈6.3s.

## 7. 남은 제한·후속

- **서버 반영 시 동기화 이미지와 193 을 같은 배포에**(architecture-review §3-5). 서버 `dc.student` 중 2014년 이전·비재학 학생이 있으면 보호 조건으로 남는다(로컬 0명).
- 수강의 학적 변화 반영은 주간 실행에서만(일간 계획에 수강 없음) — 그 사이 남는 수강 행은 사람 행이 없어 학생 뷰에 붙지 않는다.
- KPI 「(졸특) 진단 참여율」 분모 74,465 → 18,263 (사용자 지시의 직접 결과, 고지 대상).
- 진단현황에서 비재학 로그인 학생의 응시는 목록에서 빠지고 학생 상세에는 남는다. 미로그인 재학생에게는 권유 불가(화면 안내).
- 범위 밖(별도 지시서 권고): 옛 미러 `academic.v_usr_inf` DROP, 전담교수 배정·교수 상담 관리의 「41」.
- 커밋은 팀장 몫: A(193 + 동기화 + nightly + 시험 + haksa/DB 문서), B(상수 이동 + stats + StatsDashboard + 시험), C(194 + diagnosis + 화면 + 시험) 세 덩어리 권장.
- Atlas 공유 기억 도구 없음 — 미수행.
- **동시 작업 주의:** 착수 시 작업 트리는 깨끗했으나 작업 중 다른 세션(0031)이 `backend/app/deep.py`·`resume_consults.py`·`src_admin/pages/ResumeConsults*`·`src_admin/data/resumeConsults.ts`·`src_v2/pages/jobs/*`·`backend/tests/test_resume_consults.py` 를 고치고 `195_resume_consult_rejected.sql`(14:34, 미적용)을 추가했다. 나는 이 파일들을 건드리거나 스테이징하지 않았다. 다만 `docker:up`(14:29:32~14:31:02 KST, 빌드 → 백업 → migrate → up)의 api·web 이미지 빌드가 그 시점 작업 트리를 담으므로 **로컬 Docker 이미지에 0031 진행 중 코드 일부가 들어갔을 수 있다**(mtime: ResumeConsults.tsx 14:30:45, deep.py 14:31:37, resume_consults.py 14:32:13). 로컬 DB 원장은 194 까지(195 미적용). 팀장 커밋 시 0032 파일만 고르고, 0031 마무리 후 `docker:up` 을 한 번 더 돌리면 정리된다. 전체 회귀 실행 중에도 0031 파일이 바뀌었을 수 있으나 FAILED 집합은 기준선과 같다.

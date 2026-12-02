# 0032 architecture-review — 학사 복제본 2014학번 이후 축소 + admin 모집단 재학생 기준

- 리뷰어: Astra(DB 설계 리뷰) · 2026-12-02
- 대상: `work-order.md` rev1(팀장) → **rev2 로 직접 교정**
- **판정: ASTRA_APPROVED — 조건부(APPROVED WITH CONDITIONS)**. 승인 revision = **rev2**. 조건은 §3.
- 범위: A(193 정리 + 동기화 거르기)·B(전체통계 모집단)·C(진단현황 모집단, 194) 셋 다 이 지시서에서 진행한다. C 는 측정상 위험이 크지 않아 분리하지 않았지만 **별도 마이그레이션·별도 커밋**으로 두어 A·B 와 독립적으로 되돌릴 수 있게 했다.
- DB 에 적용한 것 없음. 로컬 `dreamcatch-dev-db` 에서 읽기 집계와, `BEGIN → (함수·임시 인덱스·임시 뷰 생성, 193 DELETE) → EXPLAIN ANALYZE → ROLLBACK` 측정 트랜잭션만 실행했다(마이그레이션 원장·데이터 변경 없음, `ANALYZE` 미실행). 출력은 건수·시간·크기뿐 — 학번·이름·개별 값 없음. Oracle·업체 MySQL 접속 없음. 다른 세션의 미커밋 파일(0031·191·192·`src_v2/jobs` 등)은 건드리지 않았다.
- 확인한 원본: `backend/scripts/sync_academic.py`·`nightly_sync.py`, `backend/app/migrate.py`·`settings.py`·`stats.py`·`stats_kpi.py`·`diagnosis.py`·`academic_students.py`·`student_contact.py`·`auth.py`(`student_access`), `scripts/local-stack.mjs`, 마이그레이션 185, `backend/tests/test_academic_sync.py`·`academic_test_support.py`·`test_stats_overview.py`·`test_diagnosis.py` 목록, `src_admin/pages/StatsDashboard.tsx`·`DiagnosisStatus.tsx`·`data/diagnosisAttempts.ts`, 뷰 정의(`dc.student_login_source`·`academic.usr_inf`·`dc.diagnosis_status`·`dc.student_list`·`dc.current_student_type`·`dc.staff_student_scope`), `pg_depend`·FK·인덱스.
- 도구: graft 는 이 파일들(Python 스크립트)에 대한 정의를 색인하지 않아 grep·`pg_depend` 로 보완했다. Atlas 공유 기억 도구는 이 세션에 없어 조회·저장하지 않았다. ECC `database-reviewer` 는 별도 호출하지 않았다(같은 렌즈로 직접 검토).

## 1. 사실 검증 결과(rev1 §2)

| rev1 사실 | 판정 | 보충 |
|---|---|---|
| 학번 = `enter_dt` 판정, 빠질 학생 69,409 | 맞음 | 단 rev1 규칙식 `hofc_sta_cd NOT IN(…)` 으로는 **학적 NULL 43명이 남는다**(NULL 판정). 69,409 는 NULL 을 뺀 값 — 식을 고쳐 맞춘다(§2-1) |
| 학생 단위 빠질 행 3,118,473 / 16,260 / 12,113 | 근사 | 재측정 3,117,769 / 16,245 / 12,108(NULL 처리 포함 69,409명 기준) |
| 우리 업무표 0행 | 맞음 | `dc.student` 41행 모두 학사 행 있음. 빠질 uid 가 교직원 행·`local_usr_inf` 와 겹침 0 |
| 학생 뷰 의존 | 보강 | 일반 뷰 11개가 의존(머티리얼라이즈드 0) — 행 삭제로 깨지는 객체 없음 |
| 동기화 순서·ROW_DROP·unchanged | 맞음 | **누락:** `unchanged` 지름길이 원천 해시만 보므로 거르기 결과(학적 변화)를 놓친다(§2-3). 실패 코드는 CHECK 로 고정이라 새 코드 불가(§2-4) |
| 192 번호 | **틀림** | 191·192 는 0031(다른 세션)이 쓴다 → **193·194** |
| KPI 「적절」 | 맞음 | 그러나 축소가 KPI 졸업자 분모(74,465 → 18,263)를 바꾼다 — §8 고지 |
| 전체통계 49ms | 맞음 | 재학 모집단 전환 후 파이프라인 108~148ms 예상(§4) |
| 진단현황 41명 | 맞음 | **누락:** 권유·코멘트·응시가 `dc.student` FK — 미로그인 8,291명에게는 권유를 쓸 수 없다. 현재 DTO 는 `alias` None 에서 TypeError |

## 2. 교정한 설계와 근거

1. **규칙식 NULL 처리.** `COALESCE(hofc_sta_cd,'') NOT IN ('0001','0002')` 와 전체 `COALESCE(…, false)`. `enter_dt` 는 8자리 숫자일 때만 비교(형식 위반은 남김 — 보수적), `COLLATE "C"` 로 비교 규칙을 고정해 IMMUTABLE 표기가 정직하게 했다. 함수는 인라인됨을 실측(Filter 에 식이 펼쳐짐).
2. **SQL 함수 vs Python 상수 → SQL 함수.** 동기화의 거르기도 대상 PG 의 스테이징 표 위에서 SQL 로 돈다. 같은 함수를 부르면 규칙은 DB 한 곳이고, 미적용 DB 에서 새 동기화는 함수 부재로 멈춘다(안전 쪽). Python 상수는 규칙이 두 군데가 된다.
3. **동기화 `unchanged` 지름길 제외.** 수강 원천이 그대로여도 2013년 입학 재학생이 졸업하면 그 학생의 수강 행은 지워져야 하고, 졸업생이 재입학하면 다시 들어와야 한다. 지름길은 이를 못 본다. 대안(제외 집합 해시를 보고에 저장)보다 「거르는 4개 뷰는 항상 diff」가 단순하고, diff 가 0건이면 기존 코드가 상태를 `unchanged` 로 기록해 기존 테스트 기대값이 그대로다. 축소 후 수강 diff 는 약 1.2M행 주 1회.
4. **실패 코드.** `dc.source_sync_run.failure_code` CHECK 12종에 새 값을 넣으면 실패 기록 INSERT 가 실패한다. `SCHEMA_DRIFT` + detail `COHORT_SOURCE_MISSING`.
5. **보호 조건 `NOT EXISTS dc.student`.** 규칙 대상이어도 우리 서비스 이력이 있는 학생의 학사 행은 남긴다. 지우면 로그인·학생 상세·교직원 화면의 학사 프로필이 상담·진단 이력과 끊긴다. 지금 0명(로컬), 서버는 다를 수 있다. 함수는 행 술어로 두고 보호 조건은 호출 두 곳(193·동기화)에 둔다 — 테스트가 두 곳의 결과 일치를 확인한다.
6. **마이그레이션 형태.** 임시 표 대신 `DELETE … USING dc_v_usr_inf` 조인 + 사람 표 마지막 삭제로 **재실행 가능(idempotent)** 하게 했다 — 격리 테스트가 시드 후 본문을 다시 실행해 정리를 검증할 수 있다. `pg_try_advisory_xact_lock(480093)` 으로 동기화와 겹치면 즉시 실패. `SET LOCAL` 타임아웃은 넣지 않는다(`app.migrate` 가 미적용 파일 전부를 한 트랜잭션으로 돌려 다른 파일에 번진다).
7. **VACUUM 은 운영 단계로.** 트랜잭션 안 불가. 자동 VACUUM 이 곧 돌아 정합성·통계는 문제없지만 파일이 줄지 않아 `dc_v_usr_inf`(8,096쪽) 전체 스캔이 그대로다. 그래서 `VACUUM (FULL, ANALYZE)` 를 usr_inf·수강에, 나머지는 `VACUUM (ANALYZE)` — 동기화 advisory 잠금을 잡고(사본 diff 가 ctid 에 기대므로) 실행한다.
8. **상수 이동.** `stats_kpi` → `stats` import 가 이미 있어 반대 방향 import 는 순환. `ENROLLED`·`GRADUATED` 를 `student_contact.py` 로.
9. **B 인덱스 기각.** 부분 인덱스 `(hofc_sta_cd) WHERE user_ty_cd='0001'`(736kB)를 롤백 트랜잭션에서 만들어 비교 — 파이프라인 108~112ms → 121~197ms(오히려 느림·변동). 영역 집계는 이미 ≈1ms(작은 `dc.*` 쪽에서 `intg_uid` 인덱스로 진입). 비용은 모집단 스캔 1회뿐이고 A-3 의 `VACUUM FULL` 이 줄인다.
10. **B 학과 이름은 `dc.department` 로 통일.** 두 범위가 같은 이름 원천을 쓰게 해 `byDept` 라벨이 범위마다 달라지지 않게 했다(재학 8,328명 전원 (단대, 학과) 매칭).
11. **C 를 뷰 재정의로.** `dc.diagnosis_status` 를 세 엔드포인트(목록·요약·권유 확인)가 쓰므로 뷰에서 모집단을 바꾸는 것이 한 곳 수정이다. 재학 한정은 뷰에 리터럴로 굽지 않고 API(`conditions()`)가 상수로 건다 — 권유 확인은 지금처럼 상태 무관. `dc.student_list` 경유를 끊어 행마다 돌던 GPA·로드맵 진척 계산이 빠진다.
12. **C 식별자·권유.** `studentId = alias or intg_uid`(학생관리 전체 관례), 새 키 `hasAccount`. 권유 API 는 바꾸지 않는다 — 미로그인은 `student_access` 가 404. 422 를 새로 만들면 범위 검사 전에 존재가 드러난다. 화면이 「첫 로그인 전」 안내로 버튼을 대신한다.

## 3. 필수 조건 (Sol·팀장 — 하나라도 빠지면 승인 무효)

1. 마이그레이션 번호 **193(A)·194(C)**. 착수 직전에 `backend/migrations/` 를 다시 보고 0031 이 193 이상을 잡았으면 다음 빈 번호로 옮기고 이 표에 적는다.
2. 193 은 `COALESCE` 두 겹·8자리 형식 검사·`COLLATE "C"`·보호 조건·advisory try-lock 을 rev2 그대로. 재실행 시 0행 삭제.
3. 동기화: 거르기는 `STAGE_HASH` 통과 **후**, `ROW_DROP`·검사·diff **전**. 거르는 4개 뷰는 `unchanged` 지름길 금지. 새 실패 코드 금지.
4. 로컬 적용 순서: 격리 DB 테스트 통과 → `docker:migrate`(백업 포함) → **A-3 운영 단계** → `docker:up`. A-3 결과(전후 크기·시간)를 `implementation.md` 에.
5. 서버(지시가 있을 때): **동기화 이미지와 193 을 같은 배포에.** 193 만 가면 옛 동기화가 다음 실행에서 지운 행을 다시 넣는다(매일 계획 = 사람·역량·전공, 주간 = 수강). 새 동기화만 가면 함수 부재로 실패한다.
6. B·C 응답 키·타입: B 불변, C 는 `hasAccount` 1개 추가만. 계약 테스트 갱신.
7. 학생 값 비출력 — 테스트·로그·보고서·`implementation.md` 모두 건수만.

## 4. 예상 주요 query 와 인덱스 대응표

측정: 로컬 PG 17.11, shared_buffers 128MB, warm(동일 질의 2~3회), 축소 **전** 데이터(= 상한). 모집단 재학 8,328명.

| query | 경로·인덱스 | 실측 |
|---|---|---|
| 193 수강 DELETE(3.12M행) | `dc_v_usr_inf` seq + Hash Join, 수강 seq | 5.19s |
| 193 역량·전공·겸직·사람 DELETE | 동일 형식 | 0.19s · 0.07s · 0.02s · 0.62s |
| 193 전체 WAL | FPI 위주 | **482MB**(max_wal_size 1GB — 체크포인트 1회 가능) |
| B 파이프라인(EXISTS 5) | 모집단 `dc_v_usr_inf` seq(8,096쪽, 대량 읽기 링 버퍼라 매번 OS 캐시) + `student_uid` 인덱스 / 작은 표 seq | 108~148ms (그 중 스캔 ≈55~60ms) |
| B 영역 집계(진단 유형별·상담 학과별 등) | `dc.*` 쪽 → `ix_dc_v_usr_inf_intg_uid` Nested Loop | 1.1~1.4ms |
| B 부분 인덱스 시험 | Bitmap Heap 795쪽 | 121~197ms — **기각** |
| C count(재학 × 대상 검사 = 8,337행) | 같은 모집단 스캔 + `current_diagnosis_attempt` | 40~47ms |
| C 페이지(정렬 + LIMIT 20) | 전체 정렬(8.3k행, 메모리) | 74~84ms |
| C 요약(GROUP BY 검사) | 같음 | 61~67ms |
| C 교수 범위 count | `staff_student_scope` EXISTS | 38~45ms |

A-3 이후 `dc_v_usr_inf` 는 약 48k행으로 줄어 링 버퍼 기준(32MB) 아래가 되므로 B·C·KPI·학생관리 전체의 모집단 스캔이 함께 준다 — Sol 이 재측정해 기록한다.

## 5. 위험·migration·rollback 검토

| 위험 | 판단 |
|---|---|
| 배포 중 옛 API | migrate 동안 옛 API 가 읽는다. DELETE 는 `ROW EXCLUSIVE` 라 읽기를 막지 않고 커밋 전 옛 스냅샷을 본다. 옛 코드는 줄어든 데이터에서도 그대로 동작(삭제뿐, 스키마 불변) |
| 동기화와 경쟁 | 193 은 480093 try-lock 으로 즉시 실패, 동기화는 세션 잠금 대기. 동기화 공개의 `lock_timeout 10s` 도 안전망 |
| 긴 트랜잭션 | 약 6~7s. migrate 는 소유자 연결(타임아웃 없음). 같은 실행의 다른 미적용 파일(0031 192 등)과 한 트랜잭션 — 193 실패 시 함께 롤백되므로 193 은 실패 원인이 advisory 잠금뿐이게 만들었다 |
| 디스크 | WAL ≈0.5GB + 사전 `pg_dump`(수강 포함) — 로컬·서버 여유 공간 1GB 이상 확인 |
| `VACUUM FULL` | `ACCESS EXCLUSIVE` 수 초(로그인 조회 일시 대기). 화면 검증 전에. 생략해도 정합성 동일 |
| 첫 동기화(축소 후) | 사본 ≈ 거른 원천 → `ROW_DROP` 없음, diff 0건. 역순(새 동기화 + 미정리 DB)은 함수 부재로 실패 |
| 학적 변화 반영 지연 | 수강은 주간만 — 그 사이 남는 수강 행은 사람 행이 없어 학생 뷰에 안 붙는다 |
| KPI 값 변화 | 「(졸특) 진단 참여율」 분모 4배 축소 → 비율 상승. §8 고지 |
| 로그인 | 제외 학생은 더 이상 로그인 불가(의도). 검증 학생 두 명(2024·2026학번)은 무관 |

**Rollback**
- 코드: 동기화·API·화면 커밋 되돌리기. `academic.outside_student_cohort` 는 남겨도 무해(호출자가 없어짐).
- A 데이터: (1) 옛 동기화 코드로 주간 실행(원천 접근 필요 — 증가는 `ROW_DROP` 대상 아님) 또는 (2) `_workspace/db-backups/local-before-migrate-*.dump` 에서 한 트랜잭션으로 4개 표 `TRUNCATE` 후 `pg_restore --data-only -t …`. 원장 193 행은 그대로 둔다(되돌리기 마이그레이션 없음 — 데이터 정리라 역연산이 없다).
- C: 새 마이그레이션으로 `dc.diagnosis_status` 를 115 정의로 `CREATE OR REPLACE`(추가 2열은 뷰 재정의 시 남겨야 하므로 `DROP VIEW` 후 재생성 — 의존 객체 0 확인됨, 재생성 뒤 `GRANT SELECT … TO dc_app` 다시). 194 와 A 는 독립.

## 6. JSON 호환성 테스트 항목

- `/stats/overview`: 키 집합·`population` int·`pipeline.stages[*].count` int 불변, `scope=all` 값 = 학사 재학생 수, `scope=mine` 값 불변.
- `/stats/kpi`: 값·키 불변(import 경로만 변경).
- `/diagnosis/status`: `items[*]` 키 = 기존 + `hasAccount`(bool). `studentId` 는 항상 문자열(로그인 = alias, 미로그인 = intg_uid). `key` 유일. `totalCount`·`page`·`pageSize` 불변.
- `/diagnosis/summary`: 키 불변(`testId, testName, target, done, inProgress, notStarted, rate`), `target` = 재학생 기준.
- 동기화 보고(`academic.sync_run.report`)·`dc.source_sync_run.summary`: 뷰 항목에 정수 `sourceRows`·`cohortExcluded` 추가, 그 밖 불변.

## 7. Sol 실행 순서

1. graft 로 `population`·`conditions`·`diagnosis_status`·`ENROLLED` 호출자를 다시 확인, 마이그레이션 번호 재확인(§3-1).
2. `student_contact.py` 상수 이동 + `stats_kpi` import 정리 → KPI 테스트 그대로 통과.
3. 193 작성 → 격리 DB 경계·정리·재실행 테스트.
4. `sync_academic.py` 거르기 + `nightly_sync.VIEW_COUNTS` → `test_academic_sync.py`·`test_nightly_sync.py` (a)~(h).
5. `stats.py` `population()` + `StatsDashboard.tsx` 문구 → `test_stats_overview.py`.
6. 194 + `diagnosis.py` DTO + `diagnosisAttempts.ts`·`DiagnosisStatus.tsx` → 진단 테스트.
7. 전체 회귀(기준선 10 failed 동일) + `npx.cmd tsc -b`.
8. 문서(`haksa.md`·`DB.md`·`DB_SCHEMA.md`).
9. 팀장 확인 후 로컬: `docker:migrate` → A-3 → `docker:up` → ego-browser 재측정. 커밋은 A(193+동기화), B, C(194+화면) 세 덩어리.

## 8. 사용자 결정·확인이 필요한 업무 의미 (모두 비차단 — 기본값으로 진행)

- **Q1 「재학생」의 범위.** KPI·이번 B·C 는 재학(`0001`)만(8,328명). `SPEC.md` §7-2 `STUDENT_ENROLLED` 는 재학+휴학(11,138명)이다. 사용자가 KPI 를 「적절」이라 했으므로 기본값 = 재학만. 휴학 포함을 원하면 상수 하나와 테스트만 바뀐다.
- **Q2 보호 조건.** 2014년 이전 입학·비재학이라도 이미 우리 서비스에 로그인한 학생은 학사 행을 남긴다(지금 0명). 원치 않으면 `NOT EXISTS dc.student` 두 줄을 뺀다.
- **고지(결정 아님):** KPI 「(졸특) 진단 참여율」 분모가 74,465 → 18,263 으로 줄어 비율이 오른다 — 축소 지시의 직접 결과.
- **고지:** 진단현황 목록은 재학생만 보인다. 지금 목록에 있던 비재학 로그인 학생의 응시 3건은 이 목록에서 빠지고 학생 상세에는 남는다. 미로그인 재학생에게는 「검사 권유」를 보낼 수 없다(첫 로그인 전 안내).

## 9. 비차단 권고

- 옛 미러 `academic.v_usr_inf`(114,176행·38MB)는 읽는 곳이 없다. 같은 「2014학번 이후만」 취지라면 후속 작업으로 DROP(로컬 시드 SQL 3개 정리 포함)을 검토.
- 「41」이 남는 화면: 전담교수 배정(`advisor_assignments.py`)·교수 상담 관리(`professor_counsel_manage.py`)는 `dc.student_list` 기반이고 배정·기록 표가 `dc.student` FK 라 모집단 교체만으로는 안 된다(서비스 계정이 필요). 별도 지시서 대상.
- 매일 계획에도 수강의 학적 반영이 필요해지면, 수강 원천을 다시 받지 않고 `cohort_excluded` 로 사본 수강 행만 지우는 경로를 추가할 수 있다(이번에는 범위 밖).

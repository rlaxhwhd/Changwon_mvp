# 0029 architecture-review — 핵심역량 교과·비교과 분리 (교과 = 강의계획서 배정 누적)

- 리뷰어: Astra(DB 설계 리뷰) · 2026-11-30
- 대상: `work-order.md` rev1(팀장) → **rev2 로 직접 교정**
- **판정: ASTRA_APPROVED — 조건부(APPROVED WITH CONDITIONS)**. 승인 revision = **rev2**.
- 범위: 설계 리뷰. 마이그레이션은 **어떤 DB 에도 적용하지 않았다**. 로컬 개발 DB(`dreamcatch-dev-db`)에서 읽기 집계와, `BEGIN → 인덱스·뷰 생성 → EXPLAIN ANALYZE → ROLLBACK` 측정 트랜잭션 2회만 실행했다(마이그레이션 원장·데이터 변경 없음, 출력은 리터럴을 가려 학번·개별 점수 없음). Oracle·업체 MySQL 접속 없음.
- 사용자 결정(rev1 §1)은 다시 열지 않았다. 다만 그 결정이 문자 그대로 정하지 않은 집계 세부 1건을 §8 Q1 로 분리했다(기본값으로 구현 진행 가능, 차단 아님).
- 확인한 원본: 마이그레이션 176·180·183·186, `backend/app/students.py`·`db.py`, `backend/scripts/sync_academic.py`·`nightly_sync.py`·`release_parity.py`·`audit_schema.py`, `scripts/local-stack.mjs`, `backend/tests/contracts/test_core_competency_contract.py`·`test_academic_profile_display.py`·`test_source_sync_migrations.py`·`test_nightly_sync.py`, `src_v2/data/competency.ts`·`components/CompetencyRadarChart.tsx`·`pages/Main.tsx`·`AiLounge.tsx`·`mypage/Portfolio.tsx`·`index.css`, `src_admin/data/studentDetail.ts`·`components/StudentDetailView.tsx`·`index.css`, 0026 handoff.
- 도구 한계: 이 세션에 graft MCP·Atlas 공유 기억 도구가 노출되지 않았다. 호출자는 grep 과 `pg_depend` 로 확인했고 Atlas 조회·저장은 하지 않았다. Sol 은 실행 순서 1번에서 graft 로 다시 확인한다.

## 1. 사실 검증 결과(rev1 §2)

| rev1 사실 | 판정 | 보충 |
|---|---|---|
| 사본 = 강좌당 합 100, 8열 키 중복 0 | 맞음 | (강좌 5열 + `cap_cd`) 중복도 0, NULL·음수·100 초과·소수 0 |
| 수강 `finish_yn='Y'` (학생, 강좌) 중복 0 | 맞음 | 단 같은 (학생, `curi_num`) 이수 Y 2회 이상 91,777묶음 — 다른 학기 반복 이수(체육·영어·심층상담 등). 2022~ 연결 행의 2.4%. `chk_recuri` 는 이수 행 전부 NULL → §8 Q1 |
| 인덱스 없이 238.7ms | 맞음 | 재측정 182.9ms(Seq Scan + Hash 4 batch temp spill) |
| 동기화가 인덱스를 유지 | 맞음 | 스테이징 `LIKE … INCLUDING DEFAULTS` 는 인덱스를 복사하지 않음, 공개 `SHARE ROW EXCLUSIVE` ↔ 마이그레이션 `CREATE INDEX` SHARE 충돌 가능(→ `lock_timeout`) |
| 180·183 은 읽는 곳이 없어진다 | 앱 코드는 맞음 | 테스트 3파일·커밋 안 된 0028 배포 점검 스크립트가 읽는다. **배포 중 옛 API 가 183 을 읽는다**(`docker:up` 은 옛 API 가 떠 있는 채 migrate) |
| 프론트 소비자 | 맞음 | 누락: AI 라운지 설명 문구도 합산 문구. `overall`·`weakest`(「보강 1순위」)는 렌더되지 않음 |
| 테스트 변경 대상 3개 | 2개로 축소 | 187 이 183 을 지우지 않으므로 `test_source_sync_migrations.py` 는 그대로 통과해야 한다 |

## 2. 교정한 설계와 근거

1. **180·183 DROP → 남기고 DEPRECATED COMMENT (expand/contract).** `scripts/local-stack.mjs` 는 빌드 → 백업 → **migrate** → `up -d` 순서라 migrate 시점에 옛 API 컨테이너가 살아 있다. 187 이 183 을 지우면 컨테이너 교체까지 모든 `profile()`(학생 부팅·상담사 `/bootstrap/profiles`·`/students/{id}`)이 500 이다. 서버도 같은 구조다. 같은 배포에 DROP 마이그레이션을 하나 더 붙이는 것도 해결이 아니다(둘 다 같은 migrate 에서 적용된다). 그래서 DROP 은 새 API 가 로컬·서버 모두에 배포된 뒤 별도 마이그레이션으로 미루고, 그 사이 재사용을 막으려고 COMMENT 로 DEPRECATED 를 박는다. 부수 효과로 이번 테스트 변경 범위가 줄어든다(뷰 단위 테스트 유지).
2. **교과 뷰 구조: 학생당 수강⋈배정 1회 + FILTER 집계.** 183 처럼 축마다 LATERAL 합계를 두면 4.3M행 수강 ⋈ 배정을 축 5회 + 존재 확인 1회 돈다. 집계 하나(`count(*)` + `sum … FILTER`)를 LATERAL 로 학생당 한 번 계산하고 VALUES 로 5행에 펼친다. 집계 없는 `SELECT agg` 는 항상 1행이라 0 채움과 「연결 행 없음 → 행 없음(`n > 0`)」을 한 곳에서 판정한다. CTE 를 쓰지 않아 `student_uid` 술어가 `ix_dc_v_usr_inf_intg_uid` 로 내려간다(generic plan 에서도 확인).
3. **배정 행 방어 조건.** `cap_div='CORE'`, `cap_cd IN (ACE1~5)`, `cap_point IS NOT NULL` 을 조인 안에 둔다. 지금은 전부 참이지만 원천이 학과별·다른 분류 행을 내기 시작해도 점수에 섞이지 않는다. 단 (강좌, `cap_cd`) 중복은 SQL 로 막을 수 없어(UNIQUE 는 공개 전체를 멈춘다) `REPORT_CHECKS` 에 `lectCapKeyDuplicates` 보고를 더했다.
4. **인덱스 확정 + 수강 부분 인덱스 기각.** `(year, smt, grad_div, curi_num, course_cls) INCLUDE (cap_div, cap_cd, cap_point)` 로 배정 쪽이 Index Only Scan(Heap Fetches 0). 14MB. 수강 쪽은 기존 `(intg_uid)` 에서 학생당 행만 읽고 `finish_yn` 필터 제거분이 7~12% 라 부분 인덱스(59MB 급 추가, 주간 공개 쓰기 증가)의 이득이 없다. 비유일 인덱스 — 0028 사본 원칙(원천 행 보존)과 충돌하지 않는다.
5. **`ANALYZE` 제거.** 일반 열 인덱스는 새 통계를 만들지 않는다. 동기화가 공개 후 ANALYZE 한다. 마이그레이션 트랜잭션에서 251k행 샘플링을 할 이유가 없다.
6. **API 키 집합 불변.** rev1 은 「fixture 학생에게 새 키 null」이라 했지만 fixture 분기는 일찍 `return` 한다. 새 키를 그 분기 **앞에서** 넣지 않으면 fixture 응답에 키가 없다(0026 C4 위반).
7. **API 조기 반환.** 교과·비교과 중 하나라도 있으면 065 개발 경로(쿼리 2개)를 타지 않는다 — 지금 183 경로와 같은 구조라 실학생의 쿼리 수는 +1(1 → 2)이다.
8. **프론트 개발 모드 판정을 화이트리스트로.** rev1 은 `isRawCompetencySource` 를 지우라고만 했다. 지운 뒤 「kind 키가 없으면 기존 모드」로 짜면, 배포 전환 중 캐시된 옛 응답(`coreCompetencySource='ACADEMIC_PROGRAM'` + 합산 점수)이 0~100 개발 모드(목표선 75·음수 갭)로 조용히 그려진다. 개발 모드는 `=== 'DEVELOPMENT_CARE7_TEST'` 일 때만.
9. **`getCompetencyOverall`·「보강 1순위」.** 렌더되지 않는 값이다. kind 시그니처만 맞추고 새 UI 를 만들지 않으며, 원점수 kind 의 평균을 새로 보이지 않는다(`Math.round` 가 0.6 을 1 로 바꾼다).
10. **누락 문구·cross-SPA CSS.** AI 라운지 설명도 합산 문구다. 탭·kind 색 CSS 는 학생 CSS 가 admin 에 로드되지 않으므로 두 SPA 모두에 있어야 하고, `--teal` 은 두 SPA 모두 정의돼 있어 `var(--competency-program, var(--teal))` 폴백이 성립한다. 레이더 면은 SVG 그라데이션 id 로 칠하므로 비교과용 정의가 따로 필요하다.

`DB_SCHEMA.md` 에 187 「적용 전」 항목을 넣었다(Sol·팀장이 적용 후 갱신).

## 3. 필수 조건 (Sol·팀장 — 하나라도 빠지면 승인 무효)

1. **C1 SQL**: 187 은 rev2 §3-1 SQL 그대로(인덱스·두 뷰·COMMENT·REVOKE/GRANT·DEPRECATED COMMENT 2개·`lock_timeout`). 180·183 뷰를 DROP·REPLACE 하지 않는다. `security_invoker` 를 켜지 않는다. `academic`·`eco` 어떤 객체에도 `dc_app` 권한을 주지 않는다. UNIQUE 인덱스·부분 인덱스·수강 인덱스를 추가하지 않는다.
2. **C2 대상 학생**: 두 뷰 모두 `academic.dc_v_usr_inf` 원본 학생(`user_ty_cd='0001'`)만, `dc.student_login_override`·`dc.fixture_student_login` 제외. local·override·fixture 계정에 수강+배정·지급 행을 넣은 계약 테스트에서 세 키(`course`·`program`·`core`) 모두 null.
3. **C3 집계 의미**: 교과 = `finish_yn='Y'` 행만, 배정 없는 강좌 0 기여, 같은 강좌번호 반복 이수는 각각 합산(§8 Q1 결정 전 기본값), 비교과 = 지급 point 합(numeric). 환산·반올림·합산 없음. 원천이 하나라도 있으면 5행(없는 축 0), 없으면 0행.
4. **C4 API 계약**: 응답 키 집합은 모든 학생(fixture·실학생·점수 없음·local/override/fixture)에서 같다. 새 두 키는 `{5코드: float} | null`, 5행·5코드가 아니면 null. 실학생 `coreCompetencyScores`·`coreCompetencySource` = null, API 는 `'ACADEMIC_PROGRAM'`·`'ACADEMIC'` 을 내지 않는다. `/bootstrap/profiles` 행 = `/students/{id}` 값. `test_care7_test_student.py`·`test_competency_examples.py` 무수정 통과.
5. **C5 프론트 판정**: rev2 §3-3 판정 순서를 `competency.ts` 한 곳에. `isRawCompetencySource` 삭제, 저장소 전체에 `coreCompetencySource ===`/`!==` 리터럴 비교는 `competency.ts` 의 `'DEVELOPMENT_CARE7_TEST'` 1곳만(grep 결과를 구현 기록에 첨부). 합산 문구 4곳(메인 범례 주석 포함 확인·라운지·포트폴리오·GapTab) 교체.
6. **C6 실측**: 격리 DB 가 아니라 **실데이터가 있는 로컬 DB 적용 후**(격리 DB 는 수강 행이 적어 계획이 다르다) 최다 수강 학생 1명으로 두 점조회의 custom·generic plan 을 EXPLAIN(ANALYZE 는 이 두 읽기 쿼리에만): 교과 `ix_dc_v_lect_cap_inf_course` Index Only Scan + `ix_dc_v_stu_sugang_inf_intg_uid`, 비교과 `ix_eco_skill_point_student` Index Only Scan, Seq Scan·Hash 없음. warm 실행 합계 ≤ 2ms(rev2 측정 0.80ms + 0.12ms). 넘으면 멈추고 계획을 첨부해 재리뷰. 학번·값은 기록하지 않는다(리터럴 가림).
7. **C7 동기화**: `REPORT_CHECKS` 에 `lectCapKeyDuplicates` 1줄만 추가. 다른 동기화 코드·`nightly_sync.py` 무수정. `test_nightly_sync.py`·`test_source_sync_migrations.py` 무수정 통과.
8. **C8 배포 순서**: 187 은 「격리 DB 001~187 적용·재실행 no-op·테스트 통과 → 로컬 `docker:up`」. 로컬 nightly/수동 학사 동기화가 공개 중이면 `lock_timeout` 으로 187 이 실패할 수 있다 — 실패 시 동기화가 끝난 뒤 재실행(데이터 영향 없음). 서버 반영은 사용자 지시 전까지 하지 않는다.
9. **C9 contract 단계 등록**: `DB.md` §9 에 「180·183 뷰 DROP — 0029 API 가 로컬·서버 모두에 배포된 뒤 새 마이그레이션, 함께 바꿀 테스트: `test_core_competency_contract.py` 뷰 테스트, `test_academic_profile_display.py` 180 테스트, `test_source_sync_migrations.py` T1(185·186 만 적용하도록 범위 지정)」을 등록. 커밋 안 된 `_workspace/deploy-nightly-20261130/*.py` 는 DROP 이후 재사용 불가임을 같은 항목에 적는다.
10. **C10 개인정보**: 검증 학생 학번·이름·점수 개별값을 문서·로그·커밋·스크린샷 파일명에 남기지 않는다. EXPLAIN 출력은 리터럴을 가린다.
11. **C11 문서**: `docs/CORE_COMPETENCY_DB.md`(교과 정의·대상 제외·Q1 기본값·`lectCapKeyDuplicates`·수강 주간 반영 지연), `DB_SCHEMA.md` 187 항목을 적용 결과로 갱신, 구현 기록에 rev2 와 다르게 간 곳을 명시.

## 4. 예상 주요 query 와 인덱스 대응표

| query | 호출처·빈도 | 경로(측정) | 비용 |
|---|---|---|---|
| `dc.student_core_competency_course WHERE student_uid=$1` | `profile()` — 학생 부팅 1회, `GET /students/{id}` 1회, 상담사 `/bootstrap/profiles` 학생마다 | `ix_dc_v_usr_inf_intg_uid`(1행) → `ix_dc_v_stu_sugang_inf_intg_uid`(학생 수강 행, `finish_yn` 필터) → 강좌마다 `ix_dc_v_lect_cap_inf_course` Index Only(5행) → Aggregate → VALUES 5행 → override·fixture 반조인 | 이수 7강좌 0.15~0.22ms · 87강좌 1.24ms(cold 읽기 74) · 최다 수강 warm 0.80ms / cold 4.79ms. 인덱스 전 182.9ms |
| `dc.student_core_competency_program WHERE student_uid=$1` | 같은 호출처 | `ix_dc_v_usr_inf_intg_uid` → 반조인 2 → `ix_eco_skill_point_student` Index Only(EXISTS) → 축별 Index Only 합 5회 | 0.12ms warm(generic) · 0.96ms cold |
| 상담사 부팅 27명 일괄(프록시: `dc.student` × LATERAL 뷰) | `/bootstrap/profiles` | 위 경로 × 27 | 교과 4.6ms + 비교과 0.6ms(cold 포함) |
| 계획 시간 | 매 호출 | 뷰 전개 | 0.7~1.3ms warm. psycopg 풀 기본 `prepare_threshold=5` → 같은 연결 6회째부터 서버 준비문(generic plan 경로 동일 확인) |
| 동기화 공개 `DELETE … ctid` / `INSERT` (`dc_v_lect_cap_inf`) | 매일(바뀐 행만) | 인덱스 1개 유지 | 학기 계획 일괄 반영 시 수만 행 — 무시 가능 |
| `CREATE INDEX` (187) | 1회 | 251k행 정렬 | 1초 미만 예상, SHARE 잠금(읽기 허용, 동기화 공개와 충돌 시 5s 후 실패) |
| 전체 SELECT(두 뷰) | 없음(금지) | 학사 학생 전원 × LATERAL | 점조회 전용 — COMMENT 명시 |

## 5. 위험·migration·rollback 검토

| 항목 | 판단 |
|---|---|
| additive 여부 | 인덱스 1개·뷰 2개 추가, 기존 뷰 2개 COMMENT 만 변경. 기존 객체 정의·권한 불변 |
| 배포 중 옛 API | 183 을 남기므로 migrate ~ 컨테이너 교체 구간에도 옛 API 정상. 새 API 는 187 없이 뜨면 뷰 부재로 500 — `docker:up` 은 migrate 후 기동하므로 순서가 보장된다 |
| 재실행 | 원장이 중복 적용을 막는다. 같은 DB 수동 재적용은 `CREATE INDEX`/`CREATE VIEW` 에서 실패하는 것이 정상 |
| 잠금 | `CREATE INDEX` SHARE ↔ 동기화 공개 SHARE ROW EXCLUSIVE. `lock_timeout 5s` 로 실패·재실행. 화면 읽기(ACCESS SHARE)는 막지 않는다 |
| seed/backfill | 없음. 데이터는 학사·업체 사본 그대로 |
| rollback | 머리말 ①→④. API·프론트를 먼저 되돌린다(183 이 살아 있어 즉시 가능). CASCADE 금지 |
| 신선도 | 수강은 주간(`LONG_VIEWS`) — 학기말 이수 확정이 최대 1주 늦게 보인다. 배정은 매일. 비교과는 eco 수집 시점 |
| 이중 집계(미래) | 원천이 (강좌, 역량) 당 여러 행(예: 학과별)을 내면 교과 합이 부풀어 보인다 → `lectCapKeyDuplicates` 보고로 감지. 0 이 아니면 설계 재검토 |
| 개인정보 | 새 저장 없음. 점수는 범위 검사된 프로필 API 로만, `dc_app` 은 사본 직접 읽기 불가 |
| 대상 변화 | override 계정(`20180001` 등)은 0026 과 같이 계속 점수 없음. 검증 학생 2명(local)은 두 탭 빈 상태 |
| 남는 부채 | 180·183 뷰(DEPRECATED) — C9 로 contract 단계 등록 |

## 6. JSON 호환성 테스트 항목

1. 교과만(수강 Y + 배정) → `courseCompetencyScores` 5키 float = 배정 합, `programCompetencyScores` null, `coreCompetency*` null.
2. 비교과만 → `program` 5키(지급 없는 축 0.0), 0.1+0.2 = 0.3 정확, `course` null.
3. 둘 다 → 두 키 각각 자기 원천 값(서로 더하지 않음).
4. 둘 다 없음(학사 CORE `dc_v_stu_cap_inf` 만 있는 학생 포함) → 세 점수 키 모두 null.
5. `finish_yn` N·NULL 만 있는 학생 → `course` null. 배정 없는 강좌만 이수 → `course` null. 배정 0 강좌만 이수 → 5키 0.0.
6. 같은 강좌번호 2학기 이수(Y) → 두 번 합산(Q1 기본값).
7. local·override·fixture 계정(수강+배정·지급 행 모두 넣음) → 세 점수 키 null. 학사 원본에 없는 학번 → 영향 없음.
8. 키 집합: 1·4·7·개발 fixture 학생의 `set(response)` 동일. 개발 fixture 학생: `coreCompetencySource='DEVELOPMENT_CARE7_TEST'`, 새 두 키 null.
9. `/bootstrap/profiles`(상담사) 행의 세 점수 키 = `/students/{id}` 값. 허용 source 집합 `(None, 'DEVELOPMENT_CARE7_TEST')`.
10. 개발 fixture 2종 기존 테스트 무수정 통과.
11. 권한: `SET ROLE dc_app` 으로 두 새 뷰 SELECT 성공, `academic.dc_v_lect_cap_inf`·`eco.roadmap_application_skill_point` 직접 SELECT 는 거부.
12. 두 새 뷰 열 = `['student_uid','competency_code','score']`(순서 고정, 이후 변경은 끝에만 추가). 180·183 뷰 열·결과 불변.

## 7. Sol 실행 순서

1. graft 로 `profile`·`getCompetencyAxes`·`getCompetencyOverall`·`getCompetencyRadar`·`coreCompetencySource` 호출자 재확인(rev2 §2 와 다르면 멈추고 보고).
2. `187_core_competency_course_program_split.sql` 작성(rev2 §3-1 그대로) + `sync_academic.py` `REPORT_CHECKS` 1줄.
3. 격리 테스트 DB 001~187 적용·재실행 no-op → 뷰 단위 테스트(rev2 §4) 작성·통과.
4. `students.py` 교체(rev2 §3-2), 계약 테스트(§6) 작성, 기존 테스트 2파일의 API 단언 갱신(케이스 유지). `test_source_sync_migrations.py`·`test_nightly_sync.py` 무수정 통과 확인.
5. 프론트: `students.ts` 타입, `competency.ts` 판정 순서(C5), `CompetencyKindTabs`, 레이더 `kind`/`data-kind`, 4화면, 두 SPA CSS, 문구 4곳. `npx.cmd tsc -b` 0.
6. 회귀 기준선(10 failed, 알려진 실패 제외 규칙 유지) 대비 신규 실패 0.
7. 팀장 확인 후 로컬 `docker:up`(백업 → 187). C6 실측(리터럴 가림) 기록.
8. ego-browser 검증(rev2 §5), 문서(C9·C11), 구현 기록, 커밋·dev 푸시. 서버 배포 없음.

## 8. 사용자 결정·확인이 필요한 업무 의미

- **Q1 같은 강좌를 다시 이수한 경우**: 수강 사본에 같은 학생·같은 강좌번호의 이수 완료(Y) 행이 여러 학기에 걸쳐 있는 경우가 있다(전체 91,777묶음, 2022년 이후 배정 연결 행의 약 2.4%). 대부분 체육·영어·심층상담처럼 학기마다 다시 듣는 과목이고, 재수강 표시 열은 비어 있어 재수강인지 구분할 수 없다. **기본값 = 이수할 때마다 각각 더한다**(「들은 강의별로 합쳐서 누적」 문자 그대로). 재수강이면 마지막 이수만 넣어야 하는 학교 규정이 있다면 사용자가 정해야 한다 — 그 경우 뷰만 `CREATE OR REPLACE` 로 바꾸면 되고 API·화면은 그대로다. 차단 아님.
- 그 밖에 0026 D1(override 테스트 계정은 점수 없음)은 그대로 유지된다.

## 9. 비차단 권고

- **A1** `/bootstrap/profiles` 의 학생별 `profile()` N+1 은 기존 문제(0026 A1)다. 이번에 실학생 쿼리가 1개 늘었다(27명 기준 수 ms). 상담사 학생 수가 수백 명이 되면 핵심역량·유형·GPA·이행률을 `student_uid = ANY(%s)` 일괄 조회로 바꾸는 별도 작업을 권한다.
- **A2** 065 개발 경로 쿼리 2개는 production 에서도 실행되지만 결과는 항상 null 이다. `settings.environment == 'development'` 일 때만 돌게 하면 점수 없는 학생의 쿼리가 2개 준다(동작 불변). 이번 범위에 넣어도 되고 A1 과 함께 해도 된다.
- **A3** 교직원 상세에서 `dc.student` 행이 없는 학사 학생(로그인 전)은 프로필이 없어 핵심역량이 보이지 않는다(0026 A4 와 같음). 필요하면 학사 요약 경로에 두 뷰를 붙이는 별도 작업.

## Amendment 188 — 같은 과목 반복 이수는 마지막 이수만 (Astra 2026-11-30)

- 대상: `amendment-188.md` rev1(팀장, READY_FOR_ASTRA) → **rev2 로 직접 교정**. **판정: ASTRA_APPROVED**(조건 없음). 승인 revision = **rev2**.
- 사용자 결정(「마지막 이수만 인정」)은 다시 열지 않았다. §8 Q1 기본값과 §6 JSON 호환 6번(「두 번 합산」)은 188 로 대체된다.
- 범위: 로컬 개발 DB 에서 읽기 집계와 `BEGIN → CREATE OR REPLACE VIEW / TEMP VIEW → EXPLAIN ANALYZE·비교 → ROLLBACK` 만. 원장(`dc.schema_migration`) 최신 = 187 그대로, 실제 뷰 정의도 187 그대로 확인. 출력은 리터럴을 가려 학번·개별 점수 없음. Oracle·업체 MySQL 접속 없음.

### 교정 (한 줄씩)

1. 과목 동일성 `(intg_uid, grad_div, curi_num)` 채택 — 배정 표에서 같은 `curi_num` 이 두 과정에 걸친 경우 17개라 `grad_div` 를 뺄 수 없다.
2. 학기 순서 `1 → 3 → 2 → 4` 채택, `DESC NULLS LAST` 추가 — 기본 `DESC` 는 NULL 을 맨 앞에 둬서 학기 NULL·모르는 코드 행이 같은 해의 「마지막」으로 뽑힌다.
3. 후보를 학기 `IN ('1'..'4')` 로 거르지 않는다 — 거르면 더 늦은 해의 학기 NULL 이수를 건너뛰고 앞선 이수를 센다(「마지막만」 위반). 현재 데이터 영향은 두 방식 모두 0(더 늦은 NULL 500묶음의 앞선 이수에 CORE 배정 0). 덤으로 fixture 의 가짜 학기 `'10'`·`'20'` 도 깨지지 않는다.
4. 동률 결정자 `course_cls DESC` 추가 — 같은 학기 중복은 현재 0 이고 `sugangKeyDuplicates` 가 보고하지만, 생기면 실행마다 다른 행이 뽑히는 비결정성을 막는다.
5. SQL 모양 = `DISTINCT ON`(LATERAL 안 파생 표). 세 모양 결과 동일, 가장 싸다(아래 표).
6. 수강 표 인덱스 변경 없음 — 정렬은 학생 행 ≤ ~100 의 메모리 quicksort(29kB, 0.03ms). CASE 표현식 인덱스는 4.3M행 주간 공개 쓰기 비용만 늘린다.
7. COMMENT 를 새 의미로 교체, REVOKE/GRANT 는 멱등 재선언 — `CREATE OR REPLACE` 가 GRANT·COMMENT 를 보존하는 것은 롤백 트랜잭션에서 확인.
8. 기존 테스트 `crep` 단언 40×5 → 20×5 교체, 새 순서 케이스는 실제 학기 코드 `'1'`~`'4'` 로(amendment §4).
9. 「이수 뒤 더 늦은 미이수(N·NULL) 시도」는 이수가 아니므로 앞선 이수가 마지막으로 남는다(3,239묶음, 진행 중 학기 포함) — 문구 해석이며 업무 질문 아님.

### 측정 (로컬, warm, 리터럴 가림)

대상 학생 3명: 2022~ 최다 이수(이수 87행 → 과목 85), 2020~ 최다 반복(75 → 53), 중앙값급(66 → 66). 재학생 이수 Y 행 수 p50 49 · p99 78 · 최대 102.

| 모양 | 최다 이수 | 최다 반복 | 중앙값급 | 계획 시간 | 비고 |
|---|---|---|---|---|---|
| 187(현행, 전부 합산) | 0.97~1.24ms | 0.74~0.82 | 0.71~0.80 | 0.68~0.83ms | 배정 탐색 = 이수 행 수 |
| **`DISTINCT ON` (채택)** | 1.0~1.5ms | 0.79~0.95 | 0.82~1.0 | 0.43~0.62ms | Unique + Sort 0.15ms, 배정 탐색 = 과목 수 |
| `row_number()` | 1.21 | 0.82 | 0.96 | 0.82~0.86ms | WindowAgg |
| `NOT EXISTS(더 늦은 이수)` | 3.16 | 0.80 | 0.96 | 1.03~3.17ms | 수강 행 2회 + Hash Anti Join |

- 같은 트랜잭션 안 동적 SQL 300회 평균(계획 포함): 187 1.45~1.70ms · 채택 1.21~1.56ms — 차이는 잡음 범위.
- generic plan(`$1`, psycopg 6회째 이후): 1.05ms, 계획 0.008ms, 경로 동일.
- 상담사 부팅 프록시(2025~ 최다 이수 27명 LATERAL): 187 15.8ms · 채택 16.5ms.
- 읽는 페이지는 187 과 같다(학생 수강 heap 4~5 페이지 + 배정 index-only, 탐색 횟수는 같거나 적음) → cold 비용 증가 없음.
- 정합: 2,000명 표본(9,990행)에서 세 모양 결과 행 단위 동일. 반복 없는 학생 1,425명은 187 과 차이 0. 바뀐 학생 509명, 점수가 187 보다 커진 칸 0, 점수 행 전부를 잃은 학생 0(가능은 함 — 마지막 이수가 모두 배정 없는 분반이면 `courseCompetencyScores` null, 정의된 동작).
- 최종 SQL(amendment §3-1 블록 원문)을 롤백 트랜잭션에서 실행: 1,500명 표본 7,495행이 측정한 모양과 차이 0, `DISTINCT ON`·`dc_app SELECT`·COMMENT 확인. 합성 값으로 순서 확인: 같은 해 1·3→3, 3·2→2, 2·4→4, 2023-4·2024-1→2024-1, 같은 해 NULL·1→1, 더 늦은 해 NULL→NULL 행(0 기여), 같은 학기 분반 01·02→02.

### 쿼리·인덱스 대응

| 쿼리 | 호출처 | 경로 | 실측 |
|---|---|---|---|
| `dc.student_core_competency_course WHERE student_uid=$1`(188) | `profile()` — 학생 부팅·`GET /students/{id}`·`/bootstrap/profiles` 학생마다 | `ix_dc_v_usr_inf_intg_uid` → `ix_dc_v_stu_sugang_inf_intg_uid`(이수 Y 필터) → Sort + Unique(과목별 1행) → 과목마다 `ix_dc_v_lect_cap_inf_course` Index Only → Aggregate → VALUES 5행 → 반조인 2 | ≤ 1.5ms warm, generic 1.05ms |

### 위험·migration·rollback

| 항목 | 판단 |
|---|---|
| 호환 | 열 이름·순서·타입 동일 → `CREATE OR REPLACE` 가능(열이 다르면 실패하므로 안전장치이기도 하다). API·프론트 변경 없음 |
| 배포 중 | migrate 가 옛 API 가동 중 실행돼도 같은 열이라 500 없음. 값만 즉시 바뀐다 |
| 잠금 | 뷰 교체 = 뷰에 ACCESS EXCLUSIVE 순간. 읽기 중이면 `lock_timeout 5s` 로 실패·재실행. academic 표에는 잠금 없음 |
| 재실행 | 원장이 막는다. 수동 재실행해도 `CREATE OR REPLACE` 라 같은 결과(멱등) |
| rollback | 187 의 `CREATE VIEW` 본문을 `CREATE OR REPLACE VIEW` 로 다시 실행 + 187 COMMENT. 객체 삭제·CASCADE 없음 |
| 값 변화 | 표본 25% 학생의 교과 점수가 같거나 작아진다(커지지 않음). 화면 문구 변경 불필요 |
| 신선도 | 수강은 주간 공개 — 재이수 학기 이수가 공개되기 전까지는 앞선 이수가 마지막으로 보인다(최대 1주, 187 과 같은 성질) |
| 미래 위험 | 학기 코드가 `1`~`4` 밖으로 늘면 같은 해 안에서 가장 이른 것으로 취급된다. 동기화 보고에 코드 집합 점검은 없다 — 원천이 코드를 늘리면 이 뷰의 CASE 를 같은 열로 교체 |

### JSON 호환 테스트 변경

- §6 6번을 「같은 과목 2학기 이수(Y) → 마지막 이수만」으로 교체. 나머지 1~5·7~12번은 무수정 통과해야 한다. 상세 케이스는 `amendment-188.md` §4.

### 사용자 질문

- 없음. 학기 NULL 과거 행·이수 뒤 미이수 시도·동률은 「마지막 이수만」 문자 그대로 해석했고 현재 데이터 영향을 측정해 기록했다.

## Amendment 189 — 교과 점수 = 학점 × 평점 × 반영비율 (Astra 2026-12-01)

- 대상: `amendment-189.md` rev1(팀장 DRAFT) → **rev2 로 직접 교정**. **판정: ASTRA_APPROVED**(조건 없음). 승인 revision = **rev2**.
- 사용자 지시(학교 산출식, 비교과 불변, 188 규칙 유지)는 다시 열지 않았다. 업무 의미를 바꾸는 교정 없음 → 사용자 질문 없음.
- 범위: 로컬 `dreamcatch-dev-db`/`dreamcatch` 에서 읽기 집계와 `BEGIN → CREATE OR REPLACE VIEW / TEMP VIEW / TEMP TABLE → EXPLAIN ANALYZE·비교 → ROLLBACK` 만. 매 실험 뒤 원장 최신 = 188, 뷰 COMMENT = 188 그대로 확인. 189 파일 미생성. 출력은 리터럴을 가렸고 학번·이름·개별 점수 없음(아래 최대값은 집계값). Oracle·이뤄드림 MySQL 접속 없음.

### 사실 검증 (rev1 §2)

- 전 기간 수강 행 등급 × 이수 집계로 확인: 이수 Y 의 등급은 `1`~`8`(gpa 4.5 … 1.0 고정, NULL 0)과 `S`(322,529행, gpa 전부 NULL)뿐. `9`(F, gpa 0)·`U`(gpa NULL)는 전부 이수 N. 이수 NULL 67,527행은 등급·학점 NULL. 등급 길이 전부 1. 이수 Y 의 `get_cdt` NULL 0. → rev1 §2 의 A·B·S/U/F 서술과 일치.
- `cap_point` 은 scale 0 정수(0~100). 이 뷰에 의존하는 뷰·함수 없음(`pg_depend`·`prosrc` 확인) — 소비처는 `students.py` `profile()` 한 곳. 183 합산 뷰 `student_core_competency_combined` 는 학사 CORE 원천이라 영향 없음.

### 교정 (한 줄씩)

1. 반영비율 `cap_point / 100` → **`cap_point * 0.01`**. numeric 나눗셈 결과 자릿수가 최소 16자리로 늘어 rev1 실측 `scale(score)` = 20. 곱은 자릿수가 정확히 더해져 최대 5. 전 재학생 53,420행에서 rev1·rev2 값 차이 0. API(`float`)·화면은 무관하지만 psql·테스트 Decimal 단언·디버깅이 깨끗해진다.
2. 파생 표에서 `get_cdt × 평점` 을 한 열 `w` 로 고른다 — 다섯 축 식의 반복 곱 제거, 결과 동일.
3. 반올림은 뷰에서 하지 않는다(산출식 원값 보존). 실데이터에서 소수 둘째 자리를 넘는 축 0/53,420, 「반올림 총점 ≠ 반올림 막대 합」 학생 0/10,684.
4. 학점·평점 NULL 이수 = 0 기여 유지(현재 0행). 동기화 보고 추가는 범위 밖 → 비차단 B1.
5. 테스트: 헬퍼 기본값을 **3학점 B0(계수 0.09)** 로 고정(NULL 기본값이면 기존 케이스가 전부 0 으로 무의미해짐). API 기대값은 `float(Decimal)` 로 만든다 — `Decimal('0.9') == 0.9` 는 False(188 까지는 정수라 드러나지 않았다). rev1 의 「기존 계약 테스트 무수정 통과」는 값 단언에 대해 틀려 교정. 케이스 추가: 재수강 역방향(A+ → C0 = C0), NULL 이수 + 정상 과목 동시, 합성 U+Y, 반올림 없음(0.2625), `'S '` 패딩.
6. 주석 「교과는 수천 점」 → 「수백 점」(실측 총점 최대 754.5).

### 측정 (로컬, warm, 리터럴 가림)

**CREATE OR REPLACE**: rev1·rev2 본문 모두 롤백 트랜잭션에서 성공. `\d` = `student_uid varchar(40)`·`competency_code text`·`score numeric`(188 과 동일), `dc_app SELECT` 있음·PUBLIC 없음, viewdef 에 `DISTINCT ON`·`get_cdt`·`gpa`, COMMENT 에 `credit`·`LAST completion`. ROLLBACK 뒤 정의·원장 188 그대로.

**점조회** — 대상: 재학생 중 최다 이수(이수 87행 → 과목 85), 최다 반복(이수 75행 중 반복 14), 중앙값(이수 19행). 같은 트랜잭션에서 188·189(rev2) 본문을 임시 뷰로 만들어 번갈아 20회씩, Execution Time(ms):

| 학생 | 188 중앙값 (p90) | 189 중앙값 (p90) | 차이 |
|---|---|---|---|
| 최다 이수 | 1.04 (1.11) | 1.16 (1.27) | +0.12 |
| 최다 반복 | 0.52 (0.56) | 0.54 (0.56) | +0.01 |
| 중앙값 | 0.32 (0.36) | 0.35 (0.41) | +0.03 |

- 계획 시간 0.45~0.65ms(188 과 같은 범위). generic plan(`force_generic_plan`) 최다 이수 1.2~1.5ms(한 번 2.5ms 이상치), 계획 0.015ms, 경로 동일.
- 버퍼: 수강 heap 5페이지(188 과 같은 행 — 188 도 `year`·`smt` 등을 heap 에서 읽으므로 `get_cdt`·`gpa`·`grade` 는 추가 페이지 없음), 배정 Index Only `Heap Fetches: 0`. cold 비용 증가 없음.
- 상담사 부팅 프록시(2025~ 이수 최다 27명 LATERAL): 뷰 부분 약 15ms(188 기록 16.5ms 와 같은 범위).
- **2ms 이하 → 인덱스 변경 없음.**

**정합**: 재학생 11,131명 중 점수 행이 있는 10,684명 · 53,420행. 188 대비 (학생, 역량) 행 집합 차이 0(산출식은 `n` 을 바꾸지 않는다). 독립 모양(`row_number()` + `sum(...)/100`)으로 다시 계산해 53,420행 불일치 0.

**새 점수 분포** — 2022년 이후 입학 재학생 9,549명(점수 행 있는 학생), 집계만:

| 역량 | 중앙값 | p90 | 최대 | 188 중앙값 | 188 최대 | 0점 학생 |
|---|---|---|---|---|---|---|
| LOCAL_LEADER | 20.10 | 57.01 | 127.50 | 240 | 1540 | 28 |
| CREATIVE | 34.55 | 91.06 | 211.05 | 370 | 3150 | 12 |
| CONVERGENCE | 35.60 | 104.85 | 266.70 | 400 | 2030 | 12 |
| COMMUNICATION | 26.95 | 70.07 | 160.60 | 320 | 1620 | 14 |
| GLOBAL | 20.15 | 55.90 | 159.45 | 240 | 1440 | 32 |

- 총점(5축 합): 중앙값 **141.00**, p90 376.60, 최대 754.50 (188 중앙값 1,600). 학생별 189/188 총점 비율 중앙값 0.093.
- 재학생 전체(10,684명) 총점 중앙값 161.50, 최대 754.50.
- 5축 전부 0 인 학생 5명(188 에선 0명): 배정 연결된 마지막 이수가 전부 0학점 S 과목(25행 집계 확인). 5행 0 으로 나오고 화면은 `peak > 0` 분기로 0 막대·총점 0 을 그린다 — 정의된 동작.

### 쿼리·인덱스 대응

| 쿼리 | 호출처 | 경로 | 실측 |
|---|---|---|---|
| `dc.student_core_competency_course WHERE student_uid=$1`(189) | `profile()` — 학생 부팅·`GET /students/{id}`·`/bootstrap/profiles` 학생마다 | 188 과 동일: `ix_dc_v_usr_inf_intg_uid` → `ix_dc_v_stu_sugang_inf_intg_uid`(이수 Y 필터, heap 5p) → Sort + Unique → 과목마다 `ix_dc_v_lect_cap_inf_course` Index Only → Aggregate → VALUES 5행 → 반조인 2 | 최다 이수 ≤ 1.3ms warm(p90), generic 1.2~1.5ms |

### 위험·migration·rollback

| 항목 | 판단 |
|---|---|
| 호환 | 열 이름·순서·타입 동일(롤백 트랜잭션에서 실행 확인). API 키·타입 불변, 값만 바뀐다 |
| 값 변화 | 교과 축·총점이 약 1/10 규모로 줄어든다(산출식 변경의 의도된 결과). 비교과 불변. 화면은 탭별 본인 최고 축 기준이라 그래프 모양은 학점·평점 가중만큼 바뀐다 |
| 배포 중 | 같은 열이라 옛 API 가동 중 migrate 해도 500 없음 |
| 잠금 | 뷰 교체 = 뷰 ACCESS EXCLUSIVE 순간, `lock_timeout 5s`. academic 표 잠금 없음 |
| 재실행 | 원장이 막는다. 수동 재실행도 `CREATE OR REPLACE` 라 멱등 |
| rollback | 188 본문을 `CREATE OR REPLACE VIEW` 로 다시 실행 + 188 COMMENT. 객체 삭제·CASCADE 없음 |
| 미래 위험 | 원천이 새 등급 코드를 `gpa` 없이 내면 그 이수는 조용히 0 기여 → B1. 학기 코드 위험은 188 과 같음 |

### JSON 호환 테스트 변경

- 키 집합·타입(float/null)·null 판정·비교과 값 단언은 무수정 통과해야 한다.
- 교과 값 단언(`c1`·`crep`·`cb`·`czero`·`LAST_CASES`·구 계약 `sb`)은 기본 이수 행 계수 0.09 로 다시 계산. API 쪽 기대값은 `float(Decimal)` 로 만든다. 새 케이스 7개는 `amendment-189.md` §4.

### Sol 실행 순서

1. graft 로 `dc.student_core_competency_course` 소비처 재확인(`students.py` `profile()` 한 곳).
2. `amendment-189.md` §3-1 블록을 그대로 `189_core_competency_course_formula.sql` 로 만든다.
3. `add_enrollment` 기본값(3.0 · `'4'` · 3.00)·인자 추가 → 기존 값 단언 × 0.09 교체 → 새 케이스 1~7.
4. 격리 DB 001~189 적용·재실행 no-op → §4 테스트 → 회귀(FAILED 집합 = 기준선).
5. 주석·문서(§5). 로컬 DB 적용은 팀장이 한다.

### 비차단 권고

- **B1** 동기화 보고(`sync_academic.py`)에 「이수 Y 인데 학점 NULL 이거나 (등급 S·U 아님 + `gpa` NULL) 인 수강 행 수」 보고 항목을 추가하면, 원천이 새 등급 코드를 들여왔을 때 0 기여를 알아챌 수 있다. 현재 0행이라 189 를 막지 않는다. 기존 `REPORT_CHECKS` 는 키 중복 모양이라 새 검사 모양이 필요 — 별도 작업.

### 사용자 질문

- 없음.

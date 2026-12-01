# 핵심 5대역량 DB

**2026-11-30 사용자 확정:** 핵심 5대역량은 **교과**(전산원 강의계획서 `REQUEST.LECTURE_PLAN.ACE_ABILITY1~5` → 사본 `academic.dc_v_lect_cap_inf`, 학사 코드 `CORE` `ACE1~5`)와 **비교과**(이뤄드림 `eco.*`) 두 갈래다. **전공역량(학과별, `DC_V_CAP_INF` `MAJOR` 385개)은 이 프로젝트에서 다루지 않는다** — 학생·강좌 점수 원천도 없다. **2026-12-01 학교 산출식(사용자 제공):** 교과 = 교과목 개설 학점 × 취득 평점(A+ 4.5 … F 0, S 4.5·U 0) × 강의계획서 5대 핵심역량 반영비율, 비교과 = 비교과 마일리지 × 반영비율(이뤄드림 지급값이 이미 이 곱이라 그대로 쓴다). 교과는 migration 189 가 이 식으로 계산한다. 기존 학사 점수 `DC_V_STU_CAP_INF` 는 21학번까지만 있고 단순 누적식으로 재현되지 않는다(2026-11-30 집계 대조).

2026-09-14 사용자 지시: 핵심역량은 교과·비교과에 배정된 비율과 인정 실적에서 집계한다. 학사 과목 배점은 향후 학사 DB에서 가져온다. 우선 DB 구조를 구성하며 진단·로드맵·내성장 퀘스트와 연결하지 않는다.

## 구성 — 마이그레이션 065

| 객체 | 역할 |
|---|---|
| `dc.core_competency` | 기존 화면과 같은 5개 축의 코드·이름·순서 |
| `dc.core_competency_allocation` | 과목 또는 비교과별 배점 원천·개정 버전·활성 여부 |
| `dc.core_competency_allocation_axis` | 버전별 5개 축의 비율과 원천 배점 |
| `dc.core_competency_allocation_status` | 비율 구성과 배점 연계 완전성 확인 |
| `dc.student_core_competency_activity` | 실제 이수·수료 내역과 해당 배점을 연결하는 조회 뷰 |
| `dc.student_core_competency_status` | 실적 없음·배점 누락·집계 준비 여부 |
| `dc.student_core_competency_points` | 준비된 학생의 축별 원천 배점 누계. 화면용 100점 환산 점수가 아님 |

새 학생 실적 테이블은 만들지 않는다. 교과는 `dc.student_course.finish_yn='Y'`, 비교과는 `dc.program_apply.outcome_code='COMPLETED'`이며 취소되지 않은 건을 인정 근거로 사용한다. 신청·수강 중·선발·출석만으로 점수를 부여하지 않는다. 이수·수료 취소는 조회에 즉시 반영된다. 향후 학교가 수료 외 인정 조건을 제공하면 별도 마이그레이션으로 반영한다.

## 학사 배점 연계 계약

- 과목은 기존 `dc.subject.curi_num`에 연결하고 적용 연도·학기를 정확히 일치시킨다. 다른 학기나 최신 버전으로 대체하지 않는다. 기존 `student_course`의 학생·연도·학기·과목 키를 재사용한다. 학사 원천이 분반별 배점을 제공한다면 현재 수강 키의 확장이 먼저 필요하다.
- 비교과는 `dc.program.id`에 연결한다. 기존 `competency_areas`는 영역 선택값이므로 배점으로 해석하지 않는다.
- `source_system`, `source_key`, `source_revision`으로 원천을 추적한다. 같은 원천·키·버전의 중복 반입을 거부한다. 최신 학사 정보를 주기적으로 가져오는 수집기는 이번 범위가 아니다.
- 비율은 0~1의 정확한 `numeric` 값으로 저장한다(20% → 0.2). 5개 축을 모두 명시하고 합계가 1이어야 집계 준비로 판정한다. 해당 없는 축도 원천 확인 후 0을 명시하며 누락된 축을 임의로 채우지 않는다.
- `allocated_points`는 인정 실적 1건의 **공식 축별 배점**이며 모르면 NULL이다. 비율만 수신한 경우 배점 총량·환산 기준을 확인한 뒤 채운다. 학점이나 100점을 임의의 총량으로 사용하지 않는다.
- 개정은 새 배점 버전을 만들고, 한 트랜잭션에서 기존 버전을 비활성화한 뒤 새 버전을 활성화한다. 같은 과목·학기 또는 같은 프로그램의 활성 버전은 하나뿐이다. 실적이 사용하는 배점도 활성 버전에 따라 바뀐다. 원천 개정 기록은 이전 행으로 보존한다.
- 런타임 `dc_app`에는 SELECT만 부여했다. 반입은 DB 소유자 권한으로 수행하며 공개 작성 API는 없다. 원본 Oracle에는 작업하지 않는다.
- 066은 신규 테이블의 조회 계획 통계를 초기화한다. 배점 대량 반입 후에도 세 테이블에 `ANALYZE`를 실행한다.

## 빈 값과 집계 범위

| 상태 | 의미 | 점수 뷰 |
|---|---|---|
| `NO_ACTIVITY` | 현재 서비스 DB에 인정 실적이 없음 | 행 없음 |
| `ALLOCATION_MISSING` | 실적에 연결할 활성 배점이 없음 | 행 없음 |
| `ALLOCATION_INCOMPLETE` | 축 누락 또는 비율 합계 불완전 | 행 없음 |
| `POINTS_MISSING` | 비율은 있으나 공식 배점이 없음 | 행 없음 |
| `READY` | 모든 실적의 5개 축 배점이 연결됨 | 축별 원천 배점 누계 5행 |

학년이나 편입 여부로 점수를 만들지 않는다. 실적 없는 1학년·3학년 모두 점수 행이 없다. 반면 실제 배점이 0인 실적은 0점 행으로 구분한다. 일부 실적만 연결된 학생에게 부분 합계를 전체 점수로 제공하지 않는다.

`NO_ACTIVITY`는 현재 DB에 근거가 없다는 뜻이며, 원천 동기화가 완료됐다는 보장은 아니다. 화면 연결 시 학사 연계 상태도 별도로 확인해야 한다.

누계는 이수 건별 원천 배점을 단순 합산한 기술적 조회다. 재수강 중복 인정, 편입 인정학점, 기간 제한, 교과·비교과 간 환산, 100점 정규화, 목표선·등급·순위 정책은 구현하지 않았다. 이런 규칙이 확정되기 전 누계를 최종 역량 점수나 학생 판정에 사용하지 않는다.

## 적용 및 검증

- 격리된 `dreamcatch_dashboard_20260914_test`에서 065·066 적용과 재실행을 확인했다.
- `tests/test_core_competency.py` 18개 통과: 무실적 학년, 미이수, 학기 불일치, 불완전 배점, 누계·취소, 실제 0점, 비교과 수료, 버전 전환, 활성 중복 방지, 부정 값·NaN 거부, API 역할 쓰기 거부.
- 로컬 `dreamcatch`에 적용했다. 적용 전 백업은 Git 제외 경로 `_workspace/backups/dreamcatch-before-core-065.dump`다.
- 5개 역량 정의만 등록했다. 과목·비교과 배점이나 학생 점수는 시드로 만들지 않았다.
- 이번 작업은 DB 구성까지다. 학생 메인·관리자 상세의 `src_v2/data/competency.ts` 임시 점수는 아직 교체하지 않았고, 학생 범위 권한을 적용할 조회 API 및 화면 연결이 후속 작업이다.


## 사용자 요청 테스트 계정과 그래프 연결 (2026-09-14)

학번 `20261231`, 김태정, 경영학과(C05/C05-03), 2학년을 로컬 서비스 DB에 등록했다. 임시 학생 로그인 비밀번호는 기존 공통 규칙 `!`이다. 학사 복제본에는 같은 학번이 다른 이름으로 존재하므로 `dc.student_login_override`로 서비스 로그인 정보만 재정의했다. Oracle 및 `academic.*`는 변경하지 않았다.

`python -m app.seed_care7_test_student`는 개발 환경에서 DB 소유자로만 실행하는 명시적 테스트 시드다. 재실행은 기존 이력을 초기화하지 않는다. 김진로(career_kim)에게 해당 계정의 테스트 담당 범위를 연결했다. 진단·유형·상담·로드맵 이력은 생성하지 않았다.

- 테스트 과목: `DEV-CARE7-20261231`, `[개발 테스트] 경영 기초 역량 이수`, 2026년 1학기 이수. 성적·GPA는 넣지 않았다.
- 배점 출처: `DEVELOPMENT_CARE7_TEST`, source_key=20261231, revision=v1.
- 지역형리더 70(20%), 창의적 사고 84(24%), 실용적 융복합 63(18%), 의사소통 77(22%), 글로벌 56(16%). 이 값은 사용자 요청 예시이며 공식 성적·학사 배점이 아니다.
- 프로필 API가 기존 핵심역량 집계 뷰에서 5개 값을 읽는다. 개발 환경이며 모든 이수 배점이 이 테스트 출처인 경우에만 해당 예시를 그래프 점수로 제공한다. 일반 학사 누계를 임의로 100점 환산하지 않는다.
- 학번 해시로 만들던 임시 그래프 점수는 제거했다. 데이터가 없으면 점수 도형을 그리지 않고 안내 문구를 표시한다. 학년만으로 점수를 부여하지 않는다. 실서비스 배점의 정규화 정책과 범용 그래프 연계는 여전히 별도 확정이 필요하다.

기존 테이블을 사용하므로 추가 스키마 마이그레이션은 없다. 적용 전 백업: `_workspace/backups/dreamcatch-before-care7-test-student.dump`. 테스트 20개, TypeScript 빌드, 실제 로컬 로그인과 새로고침 후 그래프 확인 통과. 실제 테스트 계정의 CARE 7+ 진행 상태는 변경하지 않았다.

## 김채원·김창원 예시 그래프 (2026-09-28)

사용자 요청으로 두 fixture에 같은 5축 예시 점수를 등록했다. 105의 `dc.development_core_competency_score`는 학생·역량 FK, 학생/역량 복합 PK, 0~100 CHECK를 가진 개발 전용 테이블이다. `dc_app`은 SELECT만 가능하다. 공용 교과·비교과 배점이나 인정 실적에는 쓰지 않는다.

마이그레이션 후 개발 환경에서 소유자 권한으로 `python -m app.seed_core_competency_examples`를 실행한다. alias·내부 ID·서비스 학번·이름·fixture 여부를 모두 확인하며 재실행 시 기존 점수를 덮어쓰지 않는다. 학번은 김채원 20990001, 김창원 20990002다. 기존 DB를 다른 PC로 옮길 때는 이 테이블도 포함된 DB 백업을 복원한다. Git pull만으로 로컬 DB 행은 이동하지 않는다.

프로필은 개발 환경의 fixture에 5축이 모두 있을 때만 점수를 반환한다. 출처 `DEVELOPMENT_CARE7_TEST`는 유지하고, 사용자 요청에 따라 메인·라운지의 예시 점수 안내 문구만 제거했다. 운영 환경에서는 이 테이블 값을 그래프에 제공하지 않는다. 복구 시 해당 두 학생의 개발 전용 행만 제거하면 기존 배점 누락 상태로 돌아간다. 자세한 검증은 [학생·라운지 변경 기록](STUDENT_LOUNGE_2026-09-28.md)을 참조한다.

## 교과·비교과 분리 (187, 2026-11-30 · 0029)

**0026 의 「교과 + 비교과 = 한 점수」를 대체한다.** 5대 핵심역량은 **교과**와 **비교과** 두 갈래를 따로 보인다 — 합산 점수·합산 그래프는 없다. 환산·백분위·100점 정규화·목표선도 없다(원점수 그대로, 그래프는 본인 최고 축이 바깥 테두리). 상세 설계·조건은 `.ai/handoff-db/0029-core-competency-course-program-split/`.

- **교과 뷰 `dc.student_core_competency_course(student_uid, competency_code, score)`:** 이수 완료(`finish_yn='Y'`) 수강(`academic.dc_v_stu_sugang_inf`)마다 **학점(`get_cdt`) × 평점(`gpa`, 등급 `S` = 4.5 · `U` = 0) × 반영비율(`cap_point` × 0.01)** 합(189, 학교 산출식 — 187·188 의 「배정 원값 합」을 대체). 반영비율 원천 = 강의계획서 역량 배정(`academic.dc_v_lect_cap_inf`, `cap_div='CORE'`·`cap_cd` ACE1~5·`cap_point` NOT NULL, 강좌마다 5개 합 100). 강좌 키 = `(year, smt, grad_div, curi_num, course_cls)`. ACE1~5 → `LOCAL_LEADER·CREATIVE·CONVERGENCE·COMMUNICATION·GLOBAL`(180 과 같은 고정 대응). 강좌 1개의 5축 합 = 학점 × 평점(3학점 A+ = 13.5) — 재학생 총점은 수백 점 규모다(2026-12-01 로컬 집계 중앙값 161.5, 최대 754.5). 반올림·환산 없음(축 값은 소수 넷째 자리까지 나올 수 있고 화면이 둘째 자리로 반올림). 학점 또는 평점이 NULL 인 이수(현재 0행)는 0 기여. 0학점 과목(대개 S)은 0 기여. 배정이 없는 강좌는 0 기여, 수강 `N`·NULL(대개 수강 중) 행은 넣지 않는다. 배정 연결 이수 행이 하나라도 있으면 5축 전부(연결 안 된 축 0), 없으면 행 없음. 배정이 전부 0 인 강좌나 0학점 과목만 이수한 학생은 5축 0 으로 나온다(빈 상태 아님).
- **같은 과목 반복 이수 = 마지막 이수만(188, 사용자 확정 2026-11-30):** 과목 = (학생, `grad_div`, `curi_num`, 분반 무관). 이수(Y) 중 `year` 가 가장 늦고 같은 해면 학기 1 → 3(하계) → 2 → 4(동계) 순으로 가장 늦은 1건의 배정만 더한다(학기 NULL·모르는 코드는 같은 해 가장 이른 것). 그 강좌에 배정이 없으면 그 과목은 0 기여 — 앞선 이수로 대체하지 않는다.
- **비교과 뷰 `dc.student_core_competency_program(student_uid, competency_code, score)`:** 이뤄드림 지급 합(지급값 = 마일리지 × 반영비율, 학교 산출식 그대로라 189 에서 바꾸지 않았다)(`eco.roadmap_application_skill_point`, essential 1~5 → 같은 5코드). numeric 합이라 0.1 + 0.2 = 0.3 정확. 지급 행이 하나라도 있으면 5축 전부, 없으면 행 없음.
- **대상·제외(두 뷰 공통, 183 과 같은 조건):** 학사 원본 학생(`academic.dc_v_usr_inf`, `user_ty_cd='0001'`)만. `origin='local'` 계정·`dc.student_login_override` 계정·`dc.fixture_student_login` 계정은 실학생 값을 받지 않는다. 학사 원본에 없는 학번의 수강·지급 행은 아무 영향이 없다.
- **인덱스:** `academic.ix_dc_v_lect_cap_inf_course (year, smt, grad_div, curi_num, course_cls) INCLUDE (cap_div, cap_cd, cap_point)` — 비유일(사본은 원천 행 보존). 교과 점조회는 학생 수강 행(`ix_dc_v_stu_sugang_inf_intg_uid`) → 강좌마다 배정 Index Only Scan 이다. 인덱스 전 1명 183~239ms(Seq Scan + Hash) → 후 1ms 안팎. 0028 동기화는 바뀐 행만 ctid DELETE/INSERT 하므로 인덱스가 유지된다. 두 뷰 모두 **점조회 전용**(`WHERE student_uid = $1`), 전체 SELECT 금지.
- **프로필 API:** `courseCompetencyScores`·`programCompetencyScores` = `{5코드: float} | null`(5행·5코드일 때만). 모든 학생의 응답 키 집합은 같다. 실학생은 `coreCompetencyScores`·`coreCompetencySource` 가 null 이고, 이 둘은 개발 fixture(`'DEVELOPMENT_CARE7_TEST'`, development 환경만) 전용이다. `'ACADEMIC_PROGRAM'`·`'ACADEMIC'` 은 더 내지 않는다.
- **화면:** 학생 메인 「나의 5대 핵심역량」·AI 라운지 「5대 핵심역량」·마이페이지 포트폴리오 「핵심역량」·교직원 학생상세 GAP 탭 「5대 핵심역량」 카드 하단에 공용 탭 `src_v2/components/CompetencyKindTabs`(「교과」「비교과」, 기본 교과, 카드 로컬 상태). 두 레이더 모두 같은 모양, 색만 다르다 — 교과 = `--competency-current`(→ sky 그라데이션), 비교과 = `--competency-program`(= `--teal`, admin 은 `var(--competency-program, var(--teal))` 폴백). 판정 순서는 `src_v2/data/competency.ts` `getCompetencyAxes(student, kind)` 한 곳 — ① 종류별 원점수 ② 출처가 정확히 `'DEVELOPMENT_CARE7_TEST'` 일 때만 0~100 개발 모드 ③ 빈 상태.
- **신선도:** 수강 사본은 0028 **주간** 계획(`LONG_VIEWS`)이라 학기말 이수 확정이 최대 1주 늦게 보인다. 배정 사본은 매일, 비교과는 이뤄드림 수집 시점 기준.
- **이중 집계 감시:** 교과 뷰는 (강좌, `cap_cd`) 당 1행을 전제로 더한다. 학사 동기화 보고 `lectCapKeyDuplicates`(`DC_V_LECT_CAP_INF` 의 `(year, smt, grad_div, curi_num, course_cls, cap_div, cap_cd)` 중복 묶음 수, 보고만·공개를 막지 않음)가 0 이 아니면 원천이 학과별 CORE 행 등을 내기 시작한 것이고, 교과 점수가 부풀어 보이므로 설계를 다시 본다. `dept_cd` 를 일부러 키에서 뺐다.
- **옛 뷰:** 180 `dc.academic_student_core_competency`(옛 학사 점수 `DC_V_STU_CAP_INF`, 21학번까지만)·183 `dc.student_core_competency_combined`(합산)는 187 에서 DEPRECATED COMMENT 만 달고 남겼다 — 배포 전환 중 옛 API 가 읽기 때문이다(expand/contract). 앱은 더 읽지 않는다. DROP 은 새 API 가 로컬·서버 모두에 배포된 뒤 별도 마이그레이션(`DB.md` §9). `DC_V_STU_CAP_INF` 복제(0028)는 그대로다.
- **롤백(수동, 순서 중요, CASCADE 금지):** migration 187 머리말 ①→④ — API·프론트를 183 합산 뷰 읽기로 먼저 되돌리고(183 이 살아 있어 즉시 가능), 두 새 뷰, 인덱스 순으로 제거한 뒤 180·183 COMMENT 를 원문으로 되돌린다.

## 이뤄드림 비교과 합산 (183, 2026-11-27 · 0026) — 0029 로 대체

> **0029(위 절)로 화면 점수는 교과·비교과 분리가 됐다.** 아래의 원천 사본·수집·운영 순서는 비교과 원천으로 그대로 유효하고, 「합산」·`'ACADEMIC_PROGRAM'`·`isRawCompetencySource`·부분 합 금지 서술은 이력이다.

(0026 당시) 5대 핵심역량은 하나였다. 교과 이수분은 전산원 `DC_V_STU_CAP_INF` CORE(180 뷰 `dc.academic_student_core_competency`), 비교과 이수분은 이뤄드림(업체) `VW_ECO_ROADMAP_APPLICATION.skill_scores` 지급 점수였고, 화면 점수는 축마다 교과 + 비교과 원점수 합이었다. 상세 설계·조건은 `.ai/handoff-db/0026-core-competency-merge/`.

- **원천 사본(스키마 `eco`, `dc_app` 권한 없음):** 186(0028) 부터 업체가 준 뷰 2개를 **모든 컬럼·모든 행** 그대로 둔다 — `eco.vw_eco_roadmap_program_topic`(54컬럼, PK `(program_id, topic_id)`) · `eco.vw_eco_roadmap_application`(11컬럼, PK `application_id`, UNIQUE `(application_id, student_id)`). 컬럼명·순서·타입은 업체 `information_schema` 실측(`backend/eco/vendor_view_columns.json`)에서 생성했고 JSON·HTML(`essential_skills`·`target_course_data`·`skill_scores`·`program_detail`)과 `TRUE/FALSE` 열은 `text` 원문, 그 밖 NOT NULL·CHECK 없음(WRITING·미지급·학번 이상 행 보존). 파생 `eco.roadmap_application_skill_point`(`skill_scores` 원소 1개 = 1행, essential 1~5·child 0·point ≥0 유한 CHECK, `(student_id, essential) INCLUDE (point)` 인덱스)의 FK 는 신청서 전체 사본을 가리킨다(`skill_point_application_fk`, `DEFERRABLE INITIALLY DEFERRED`, 186 시점 `NOT VALID` — 서버 첫 성공 공개 뒤 별도 마이그레이션으로 VALIDATE). 옛 부분 사본 `eco.roadmap_application`(지급 행이 있는 신청서 9컬럼)은 186 에서 퇴역했다. `eco.sync_run`(집계만, append-only)은 그대로다. 화면 합계는 지급 행 표만 읽는다(읽기 시점 JSON 파싱 없음).
- **읽기 뷰:** `dc.student_core_competency_combined(student_uid, competency_code, academic_score, program_score, score)` — 점조회 전용(`WHERE student_uid = $1`), 소유자 권한, `dc_app` SELECT. essential 1~5 → `LOCAL_LEADER·CREATIVE·CONVERGENCE·COMMUNICATION·GLOBAL`(번호 대응, 이름 매칭 아님). 프로필 API 는 `coreCompetencySource='ACADEMIC_PROGRAM'` 으로 낸다(옛 `'ACADEMIC'` 은 더 내지 않는다). 프론트 원점수 판정은 `src_v2/data/competency.ts` 의 `isRawCompetencySource()` 한 곳이다.
- **대상·제외 규칙:** 학사 원본 학생(`academic.dc_v_usr_inf`, `user_ty_cd='0001'`)만. `origin='local'` 계정·`dc.student_login_override` 계정·`dc.fixture_student_login` 계정은 실학생 값을 받지 않는다(가명 계정에 실학생 점수가 붙지 않게 — 182 사진과 같은 원칙). 교과 행이 있는데 5행·5코드가 아니면(부분·중복·NULL) 그 학생은 비교과가 있어도 점수를 내지 않는다(부분 합 금지). 두 원천 모두 없으면 점수 없음, 한쪽이라도 있으면 5축 전부(없는 축 0).
- **인정 조건:** 업체 명세 「지급 = 인정」 — 신청 상태·완료 여부로 다시 판정하지 않는다(확인 대기 `DB.md` §9 #48).
- **수집:** `backend/scripts/sync_eco_competency.py`(의존성 `PyMySQL==1.1.1`). 매일 새벽은 `nightly_sync.py` 가 부른다(`docs/ACADEMIC_SYNC.md` 「매일 새벽 자동 복제」). 단독 실행은 기본 dry-run(업체 읽기·스테이징·검증·바뀐 행 계획 보고, 사본 쓰기 0), `--publish` 를 명시해야 공개한다. 업체 접속 값은 `--vendor-env-file`(기본 `.env.local`)의 `pro_ip`·`pro_id`·`pro_pw` 세 키만 읽고 출력·로그·실행 기록 어디에도 남기지 않는다. 업체 쪽은 고정 문 6개만 순서대로 실행한다 — `max_execution_time` · `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY`(두 뷰 같은 시점) · `information_schema.COLUMNS`(현재 DB 의 두 뷰 이름만) · 프로그램 뷰 54컬럼 SELECT · 신청서 뷰 11컬럼 SELECT · `COMMIT`. 행은 스트리밍 커서로 받아 세션 임시 테이블에 COPY 한다. 메타가 `vendor_view_columns.json` 과 다르면(뷰 누락, 컬럼 추가·삭제·이름·순서, DATA_TYPE·정밀도·부호) 전체 중단, 문자 길이·enum 값만 바뀌면 건수만 보고한다. 키 NULL·중복, 0행·20% 초과 감소, 일시 칸의 `0000-00-00` 같은 비정상 값, `skill_scores` 형식 위반(0026 규칙) 중 하나라도 있으면 두 사본·지급 행 모두 미공개다(학번 형식 위반 행은 지급 행에서만 제외·건수 보고). JSON 문자열 칸의 파싱 불가 건수는 보고만 한다. 공개는 세션 advisory lock(바쁘면 건너뜀) → 한 트랜잭션에서 사본·지급 행마다 키 기준 DELETE / `UPDATE … WHERE ROW(…) IS DISTINCT FROM ROW(…)` / `INSERT … NOT EXISTS`(바뀐 행만, `ON CONFLICT` 없음) → 고아 지급 행 0 확인 → 건수 재확인 → `eco.sync_run` PUBLISHED → 바뀐 표 ANALYZE 순서이고, 중단은 `eco.sync_run` 에 `ABORTED`(분류 코드·건수만)로 남는다. `EXPECTED_TITLES` 를 고정하기 전까지 `--publish` 는 업체 접속 전에 거부된다(2026-11-27 고정됨). 업체 `status`·`status_code` 는 조회 시점 계산이라 날짜만 지나도 일부 행이 매일 UPDATE 되는 것이 정상이다.
- **운영 순서:** `nightly_sync.py` 가 학사 뒤에 이뤄드림을 돌리므로 학사 사본에 새로 들어온 학생이 바로 매칭된다(보고의 `academicUnmatchedStudents`). 화면 비교과 점수는 마지막 성공 공개 시점 기준이고, 실패·정체는 시스템 관리자 팝업으로 보인다. 서버 DB 의 `eco` 는 서버 배포·첫 수집 전까지 비어 있고 그때 화면은 교과만 보인다(정상).
- **롤백(수동, 순서 중요, CASCADE 금지):** 186 만 되돌릴 때는 migration 186 머리말(새 마이그레이션으로 183 의 옛 표 재생성 → 지급 행 FK 를 옛 표로 → 옛 수집기 `--publish` 1회 → 두 전체 사본 DROP). 합산 전체를 되돌릴 때는 그 뒤 migration 183 머리말 ①→②→③ — API·프론트를 180 읽기·`'ACADEMIC'` 으로 먼저 되돌리고, 합산 뷰, `eco` 표와 스키마 순으로 제거한다. 업체 사본은 재수집으로 복구된다. 180 뷰·학사 사본은 건드리지 않는다.

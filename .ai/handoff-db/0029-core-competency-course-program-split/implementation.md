# 0029 implementation — 핵심역량 교과·비교과 분리

- 구현: Sol · 2026-11-30 · 기준 = `work-order.md` **rev2** · `architecture-review.md` ASTRA_APPROVED(조건 C1~C11)
- **상태: IMPLEMENTED_FOR_LEAD_REVIEW** (최종 PASS 는 팀장)
- 커밋하지 않았다(지시). `CLAUDE.md`·`RAG_VECTOR.md`·`haksa.md`·`.impeccable/`·스크래치 파일은 건드리지 않았다. `docs/CORE_COMPETENCY_DB.md` 머리 결정 문단(팀장 작성)은 그대로 두었다.

## 1. 변경 파일

| 구분 | 파일 | 내용 |
|---|---|---|
| migration | `backend/migrations/187_core_competency_course_program_split.sql` (신규) | rev2 §3-1 SQL 을 **글자 그대로** 추출(주석 포함, 문장 순서·열 불변). 인덱스 1·뷰 2·COMMENT·REVOKE/GRANT·180/183 DEPRECATED COMMENT·`lock_timeout`. DROP·REPLACE·`security_invoker`·추가 인덱스 없음(C1) |
| 동기화 | `backend/scripts/sync_academic.py` | `REPORT_CHECKS` 에 `lectCapKeyDuplicates` 1줄만(C7). 그 밖·`nightly_sync.py` 무수정 |
| API | `backend/app/students.py` `profile()` | 새 두 키를 개발 fixture 분기 **앞에서** None 으로 넣고(키 집합 불변), 183 읽기를 교과·비교과 두 점조회로 교체. 5행·5코드일 때만 `{code: float}`. 하나라도 있으면 `coreCompetency*`=None 후 조기 return(065 경로 안 탐). 둘 다 없으면 기존 065 경로 |
| 테스트 지원 | `backend/tests/academic_test_support.py` | `add_lecture_allocation`·`add_enrollment` 헬퍼 2개 추가(사본 대역 INSERT) |
| 테스트(신규) | `backend/tests/contracts/test_core_competency_split_contract.py` | 187 뷰 단위·인덱스 경로·권한·API 계약 6개(§2) |
| 테스트(갱신) | `backend/tests/contracts/test_core_competency_contract.py` | 183 뷰 열·권한 테스트 유지 + 183 값 단언 추가. API 단언만 새 계약으로(`SOURCES`=(None,'DEVELOPMENT_CARE7_TEST')). 픽스처에 이수 강좌 1개를 더해 sb(교과+비교과)·local·override·fixture·ghost 를 새 두 키·두 뷰로 다시 단언. 케이스 삭제 없음 |
| 테스트(갱신) | `backend/tests/test_academic_profile_display.py` | 180 뷰 테스트 유지(값 단언을 뷰 직접 조회로 추가). `test_academic_core_competency_is_raw_and_keys_are_unchanged`·`test_partial_duplicate_or_null_scores_are_not_drawn` 의 API 단언을 새 계약으로(학사 CORE 만 있는 학생 = 세 키 null). 케이스 삭제 없음 |
| 프론트 타입 | `src_v2/data/students.ts` | `courseCompetencyScores?`·`programCompetencyScores?: Record<string, number> \| null` |
| 프론트 판정 | `src_v2/data/competency.ts` | `CompetencyKind`, `COMPETENCY_EMPTY_TEXT`, `getCompetencyAxes(student, kind)` 판정 순서 ①종류별 원점수 ②`coreCompetencySource !== 'DEVELOPMENT_CARE7_TEST'` 이면 `[]` ③개발 0~100 모드. `isRawCompetencySource`·`getCompetencyScores`(유일 호출자가 이 함수) 삭제 → 내부 `readScores`. `getCompetencyOverall(student, kind)` 시그니처만 |
| 공용 탭(신규) | `src_v2/components/CompetencyKindTabs.tsx` + `.css` | 「교과」「비교과」, `role=tablist/tab`, `aria-selected`, `aria-controls`, 기본은 호출 화면의 로컬 상태 `'course'`. CSS 는 컴포넌트가 import(두 SPA 한 벌), 색은 전부 `var(--x, 폴백)` — 교과 `var(--competency-current, var(--violet, var(--purple)))`, 비교과 `var(--competency-program, var(--teal))`. 탭 앞 점이 그래프 색(범례 역할) |
| 레이더 | `src_v2/components/CompetencyRadarChart.tsx` | `kind` prop → `<svg data-kind>`, 빈 상태 문구가 종류별(`COMPETENCY_EMPTY_TEXT`) |
| 학생 메인 | `src_v2/pages/Main.tsx`·`Main.css` | 탭 상태·패널 `data-kind`·카드 하단 탭. 범례 주석의 「학사 원점수」→「교과·비교과 원점수」. 비교과: 레이더 면·선 단색 `--competency-program`, 막대 동일, 점수 글자 `--teal-ink` |
| AI 라운지 | `src_v2/pages/AiLounge.tsx`·`AiLounge.css` | 탭·하단 배치, 설명 문구 「교과는 학사 수강 이수, 비교과는 이뤄드림 이수 기록입니다.」, 비교과 레이더 단색 |
| 포트폴리오 | `src_v2/pages/mypage/Portfolio.tsx` | 목록(dl)이 탭을 따름, 빈 상태 종류별, 설명 합산 문구 교체(레이더 없음 — rev2 그대로) |
| 토큰 | `src_v2/index.css` | `--competency-program: var(--teal)`(새 색 아님, 기존 teal 별칭) |
| 교직원 | `src_admin/data/studentDetail.ts`·`src_admin/components/StudentDetailView.tsx`·`.css` | `getCompetencyRadar(student, kind)`. GapTab 이 탭 상태를 갖고 레이더를 직접 계산(부모의 `radar` 계산·prop 제거 — 다른 사용처 없음 graft 확인). 설명 「합한 원점수」 문구 교체. 비교과: `.sdv .radar[data-kind=program] .mine`·막대 `var(--competency-program, var(--teal))` |
| 문서 | `docs/CORE_COMPETENCY_DB.md` | 새 절 「교과·비교과 분리 (187 · 0029)」(교과 정의·대상 제외·반복 이수 합산 Q1·`lectCapKeyDuplicates`·주간 반영 지연·인덱스·옛 뷰·롤백). 0026 절은 제목에 「0029 로 대체」 + 이력 안내, 원천 사본·수집 서술은 유지 |
| 문서 | `DB_SCHEMA.md` | 187 항목 상태를 「구현 완료·격리 적용·로컬 적용·서버 미배포·팀장 검증 대기」로 |
| 문서 | `DB.md` §9 | #54 180·183 DROP(contract, 함께 고칠 테스트 3개, `_workspace/deploy-nightly-20261130/*.py` 재사용 불가) · #55 반복 이수 합산(Q1) |

graft(CLI `tools/graft/graft.ps1 callers`)로 `getCompetencyAxes`·`getCompetencyOverall`·`getCompetencyRadar`·`isRawCompetencySource`·`getCompetencyScores` 호출자를 재확인했다 — rev2 §2 표와 같다(Main·AiLounge·Portfolio·studentDetail, `CompetencyRadarChart` 는 grep 으로 Main·AiLounge·StudentDetailView).

## 2. 실행한 명령과 결과

| 단계 | 명령 | 결과 |
|---|---|---|
| 격리 DB 생성·001~187 적용 | 스크래치 `iso.py dc_sol0029_test --create` (= `run_regression.py` 와 같은 env, `app.migrate` → 재실행 → `app.seed`) | 187 적용, **재실행 Applied 0건(no-op)**, `schema_migration` 최신 = 187 |
| 기존 관련 테스트(API 변경 전, 187 적용 DB) | contract 2파일·profile_display·source_sync_migrations·nightly_sync·care7·competency_examples·academic_sync | 65 passed — 187 이 additive 임을 확인 |
| 신규·갱신 테스트 | `tests/contracts tests/test_academic_profile_display.py tests/test_care7_test_student.py tests/test_competency_examples.py tests/test_source_sync_migrations.py tests/test_nightly_sync.py tests/test_academic_sync.py tests/test_core_competency.py tests/test_eco_competency_sync.py tests/test_empty_student_profile.py` | **145 passed**. `test_source_sync_migrations.py`·`test_nightly_sync.py`·`test_care7_test_student.py`·`test_competency_examples.py` **무수정** 통과 |
| 신규 계약 파일 | `test_core_competency_split_contract.py` | 6 passed — 열 순서·권한(`dc_app` 두 뷰 OK, `academic.dc_v_lect_cap_inf`·`dc_v_stu_sugang_inf`·`eco.roadmap_application_skill_point` 거부)·180/183 DEPRECATED·인덱스 정의 / 교과 값(N·NULL 제외, 무배정 0 기여, MAJOR·ACE 밖·NULL 배정 무시, 합 = 100×강좌수, 같은 강좌번호 2학기 2배, 0 배정만 → 5행 0, local·override·fixture·비학생(0002)·ghost 0행) / 비교과(0.1+0.2=0.3 Decimal, 0 채움, 무지급 0행) / custom·generic plan 인덱스 경로 / API(교과만·비교과만·둘 다·없음, float, 키 집합 = 실학생·없음·local·개발 fixture 동일, bootstrap = 단건, source ∈ {None, DEV}) |
| 타입 게이트 | `npx.cmd tsc -b` | **EXIT 0** |
| 전체 회귀 | `backend/.venv/Scripts/python.exe scripts/run_regression.py` | **10 failed, 997 passed, 2 skipped** — 실패 목록이 `baseline_failed.txt` 와 **동일**(diff 없음, 신규 실패 0). 로그 `backend/var/dc_regression_20261130073743_f3fe10_test.log` |
| 로컬 적용 | `npm run docker:migrate` | 백업 `_workspace/db-backups/local-before-migrate-20261130074050019.dump` → `Applied 187_core_competency_course_program_split.sql`. API·웹 컨테이너는 재기동하지 않았다(`docker:up` 은 팀장 §5) — 지금 떠 있는 옛 API 는 남아 있는 183 을 읽으므로 정상 |

C5 grep(`coreCompetencySource\s*(===|!==)|isRawCompetencySource|'ACADEMIC_PROGRAM'|getCompetencyScores` over `src_v2 src_admin shared backend/app`):

```
src_v2/data/competency.ts:70:  if (student.coreCompetencySource !== 'DEVELOPMENT_CARE7_TEST') return []
```

합산 문구 검색(4화면 `합산|합한` + 역량/교과): 남은 것은 「합산 없음」 주석 3줄뿐.

## 3. C6 실측 — 로컬 DB(187 적용 후), 리터럴·값 가림

스크래치 `c6.sh`/`c6b.sh`: 학번은 셸 변수에만 두고 출력에서 `<uid>` 로 치환, 값은 출력하지 않음(행 수만). `EXPLAIN (ANALYZE, BUFFERS)` 는 두 읽기 점조회에만.

| 대상 학생 | 쿼리 | 경로 | warm custom | warm generic | 첫 실행 |
|---|---|---|---|---|---|
| A: 이수(Y) 행 최다(102행, 배정 연결 0 → 교과 0행·비교과 0행) | 교과 | `ix_dc_v_usr_inf_intg_uid` → `ix_dc_v_stu_sugang_inf_intg_uid`(102) → `ix_dc_v_lect_cap_inf_course` **Index Only** ×102, Heap Fetches 0 | 1.386ms | 1.390ms | 1.522ms |
| A | 비교과 | `ix_eco_skill_point_student` **Index Only**(EXISTS, 0행) | 0.202ms | 0.216ms | 0.195ms |
| B: 배정 연결 이수 최다 + 비교과 지급 있음(이수 87행 → 교과 5행·비교과 5행) | 교과 | 같은 경로, 배정 Index Only 5행×87, Heap Fetches 0 | 1.039ms | 1.049ms | 1.170ms |
| B | 비교과 | EXISTS Index Only 1행 + 축별 Index Only 합 ×5, Heap Fetches 0 | 0.162ms | 0.123ms | 0.125ms |

- **warm 합계: A 1.59ms · B 1.20ms(custom) / 1.17ms(generic) — 기준 ≤ 2ms 충족.** 계획 시간 0.3~3.0ms(제외 대상).
- 큰 표(`dc_v_lect_cap_inf`·`dc_v_stu_sugang_inf`·`dc_v_usr_inf`·`roadmap_application_skill_point`)에는 Seq Scan·Hash 가 **없다**. 인덱스 14MB.
- **팀장 확인 요청(해석):** 작은 dc 표 3개(`student_login_override` 2행·`fixture_student_login` 7행·`core_competency` 5행)는 Seq Scan 이고, 비교과 뷰에는 VALUES 5행 ⋈ `core_competency` 의 Hash Join(5행)이 있다. rev2 SQL 그대로의 계획이며 183 과 같은 모양이다. C6 의 「Seq Scan·Hash 없음」을 큰 표 기준으로 읽었다 — 문자 그대로라면 SQL 변경이 필요하므로 멈추지 않고 여기 기록한다.
- Astra 측정(최다 수강 warm 0.80ms)보다 A 의 교과가 느린 것은 이 학생이 배정 없는 옛 강좌 102개라 강좌당 인덱스 탐색이 102회이기 때문으로 보인다(결과 0행). 같은 기준 내.

격리 테스트 DB 의 인덱스 경로 테스트는 표가 작아 비용상 Seq Scan 을 고를 수 있으므로 `enable_seqscan=off`·`enable_bitmapscan=off` 에서 「인덱스로 갈 수 있는 모양」만 확인한다(실계획은 위 C6).

## 4. mock→API 매핑

| 화면 | 읽는 것(이전) | 읽는 것(0029) |
|---|---|---|
| 메인·라운지·포트폴리오·GAP | `coreCompetencyScores` + `coreCompetencySource ∈ {'ACADEMIC_PROGRAM','ACADEMIC'}` 원점수 / DEV 0~100 | 탭 `course` → `courseCompetencyScores`, `program` → `programCompetencyScores`(원점수). 둘 다 없고 `coreCompetencySource==='DEVELOPMENT_CARE7_TEST'` 이면 두 탭 모두 같은 0~100 축. 그 밖 빈 상태(탭별 문구) |

응답 키 집합은 모든 학생에서 같다(신규 두 키는 항상 존재, `{5코드: float} | null`). 실학생 `coreCompetencyScores`·`coreCompetencySource` = null.

## 5. rev2 와 다르게 간 곳 · 판단

1. **`getCompetencyScores` 삭제**: rev2 는 `isRawCompetencySource` 삭제만 명시했다. 유일한 호출자가 `getCompetencyAxes` 이고 종류별 키를 읽어야 해서 내부 `readScores(stored)` 로 바꿨다(export 제거). 외부 사용처 없음(graft·grep).
2. **GapTab 구조**: 탭 상태가 카드 로컬이어야 하므로 레이더 계산을 부모(`StudentDetailContent`)에서 GapTab 안으로 옮기고 `radar` prop 을 없앴다. 부모의 다른 사용처 없음.
3. **레이더 빈 상태 문구**: `CompetencyRadarChart` 가 `kind` 를 받을 때 종류별 문구(rev2 §3-3 빈 상태)를 `LockedContent` 에 쓴다. kind 없는 호출은 기존 문구.
4. **비교과 색 적용 범위**: 레이더 면·선 외에 같은 카드의 축 막대(메인·GAP)와 메인 점수 글자색도 비교과 색으로 바꿨다(한 카드 안에서 레이더와 막대 색이 갈리지 않게). 새 색 없음 — 학생 `--teal`/`--teal-ink`, admin `--teal` 폴백.
5. **테스트 헬퍼 위치**: 수강·배정 INSERT 헬퍼를 공용 `academic_test_support.py` 에 두었다(두 계약 파일이 같이 씀).
6. **GAP 탭 빈 상태 설명 문구**: 축이 비면 `raw=false` 라 설명이 기존 개발 모드 문구(「목표 도달선을 비교」)로 나온다 — 0029 이전에도 같은 동작이라 건드리지 않았다. 팀장 판단 필요 시 별도 수정.
7. `DB.md` §9 기존 #49(「교과·비교과 합산」 라벨 안내)·#50(이중 집계)은 0029 로 전제가 바뀌었지만 팀장 소유 항목이라 수정하지 않았다 — 정리 필요.

## 6. 남은 제한 · 팀장 단계

- 로컬 `npm run docker:up`(API·웹 교체)과 ego-browser 4화면 검증(rev2 §5: 실학생 탭 전환·색·원값, `20243003` 빈 상태, 상담사 GAP, 콘솔·실패 요청 0, `/bootstrap/profiles`·`/students/{id}` 전후 응답 시간)은 **하지 않았다**. 화면은 `tsc -b` 까지만 검증됐다.
- `release_parity.py` 로컬 확인 미실행.
- 서버 반영 없음. Oracle·업체 MySQL 접속 없음.
- Q1(반복 이수 합산)은 기본값으로 구현, 사용자 결정 대기(`DB.md` §9 #55).
- 180·183 DROP 은 contract 단계(`DB.md` §9 #54).
- Atlas 공유 기억 도구는 이 세션에 없어 조회·저장하지 않았다. graft 는 MCP 대신 CLI 로 썼다.

## 7. Amendment 188 — 같은 과목 반복 이수는 마지막 이수만 (Sol · 2026-11-30)

- 기준 = `amendment-188.md` **rev2** · `architecture-review.md` 「Amendment 188」 ASTRA_APPROVED. **상태: IMPLEMENTED_FOR_LEAD_REVIEW.** 커밋하지 않았다(지시).
- 읽는 곳 재확인(§6-1): 앱은 `backend/app/students.py` `profile()` 한 곳, 테스트는 `test_core_competency_contract.py`·`test_core_competency_split_contract.py` 두 파일 — amendment 와 같다(grep, 이번 세션은 graft MCP 없음).

| 구분 | 파일 | 내용 |
|---|---|---|
| migration | `backend/migrations/188_core_competency_course_last_completion.sql` (신규) | amendment §3-1 SQL 블록을 **글자 그대로** 추출(주석 포함). 187·비교과 뷰·180/183·인덱스 무수정 |
| 테스트 | `backend/tests/contracts/test_core_competency_split_contract.py` | `crep` 단언 40×5 → `scores([20]*5)`(주석 「Q1 기본값」 교체). 새 테스트 2개: ① `LAST_CASES` 11명 — 실제 학기 코드 `'1'`~`'4'` 로 같은 해 1·3→3, 3·2→2, 2·4→4, 3회 이수→2024-1, 분반만 다른 반복의 마지막 분반 무배정→행 없음, 같은 경우 + 다른 과목→그 과목만, 이수 뒤 더 늦은 N·NULL→앞선 Y, 같은 해 학기 NULL + 1→1, 같은 해 모르는 코드 `'10'` + 1→1, 더 늦은 해 학기 NULL→행 없음, 같은 `curi_num` 다른 `grad_div`→각각 합, 같은 학기 분반 01·02→02 ② 뷰 정의 — `pg_get_viewdef` 에 `DISTINCT ON`, COMMENT 에 `LAST completion`, `dc_app` SELECT, 열 목록. 다른 기존 단언·API 테스트 무수정 |
| 문서 | `DB.md` §9 #55 | 취소선 제목 + 「해소(2026-11-30, 0029 188)」 |
| 문서 | `docs/CORE_COMPETENCY_DB.md` 0029 절 | 「각각 더한다」 줄을 「마지막 이수만(188)」 한 줄로 교체 |
| 문서 | `DB_SCHEMA.md` | 188 항목(187 위) |

| 단계 | 명령 | 결과 |
|---|---|---|
| 격리 DB | 스크래치 `iso.py dc_sol0188_test --create` (001~188 적용 → 재실행 → seed) | 188 적용, **재실행 Applied 0건**, `schema_migration` 최신 = 188 |
| 분리 계약 | `tests/contracts/test_core_competency_split_contract.py` | **8 passed**(기존 6 + 신규 2) |
| 관련 묶음 | 187 때와 같은 목록(`tests/contracts` … `test_empty_student_profile.py`) | **147 passed**(187 때 145 + 신규 2). `test_core_competency_contract.py` 등 API 계약 무수정 통과 |
| 전체 회귀 | `backend/.venv/Scripts/python.exe scripts/run_regression.py`(backend 에서) | **10 failed, 999 passed, 2 skipped** — 실패 집합이 `baseline_failed.txt` 와 동일. 로그 `backend/var/dc_regression_20261130082256_aacae6_test.log` |
| 로컬 적용 | `npm run docker:migrate` | 백업 `_workspace/db-backups/local-before-migrate-20261130082610085.dump` → `Applied 188_core_competency_course_last_completion.sql`, 원장 최신 = 188. API·웹 재기동 없음(열 불변이라 불필요) |

**재측정(로컬, 188 적용 후, 학번 셸 변수·출력 치환, 값 미출력)** — 교과 뷰 점조회 `EXPLAIN (ANALYZE, BUFFERS)`:

| 학생 | 경로 | first | warm custom | warm generic |
|---|---|---|---|---|
| 이수(Y) 최다(102행 → 과목 95, 배정 연결 0 → 0행) | `ix_dc_v_usr_inf_intg_uid` → `ix_dc_v_stu_sugang_inf_intg_uid`(102) → Sort(quicksort 29kB) + Unique(95) → `ix_dc_v_lect_cap_inf_course` Index Only ×95, Heap Fetches 0 | 0.635ms | 0.584ms | 0.623ms |
| 배정 연결 이수 최다(87행 → 과목 85, 5행) | 같은 경로, Index Only 5행 ×85 | 1.380ms | 1.186ms | 1.301ms |

- **기준 ≤ 2ms 충족.** 187 때(같은 두 학생 1.39ms·1.04ms)와 같은 범위 — 최다 이수 학생은 배정 탐색이 102 → 95회로 줄어 더 빨라졌다. 큰 표 Seq Scan 없음.
- 지시는 1회 재측정이었으나, 최다 이수 학생이 배정 연결 0(결과 0행)이라 합산 경로가 실제로 도는 학생 1명을 더 쟀다(읽기 전용).

**다르게 간 곳:** 없음(SQL 원문 그대로). 테스트에 amendment §4 최소 묶음 외 2건(같은 해 모르는 학기 코드 `'10'`, 같은 학기 분반 동률)을 더했다 — §3 설계에 명시된 동작(`DESC NULLS LAST`·`course_cls DESC`)을 고정한다.

**남은 것(팀장):** `npm run docker:up` 후 교과 탭 한 화면 재검증(amendment §6-6), 커밋·dev 푸시. 서버 배포 없음. Oracle·업체 MySQL·CentOS 접속 없음.

## 8. Amendment 189 — 교과 점수 = 학점 × 평점 × 반영비율 (Sol · 2026-12-01)

- 기준 = `amendment-189.md` **rev2** · `architecture-review.md` 「Amendment 189」 ASTRA_APPROVED. **상태: IMPLEMENTED_FOR_LEAD_REVIEW.** 커밋하지 않았다(지시). 로컬 `dreamcatch` DB 에는 적용하지 않았다(팀장이 `docker:migrate`).
- 읽는 곳 재확인(§6-2): graft CLI(`tools/graft/graft.ps1 ask` · `callers profile`) + grep(SQL 문자열은 graft 가 잇지 않음) — 앱은 `backend/app/students.py` `profile()` 한 곳(호출자 `profiles`·`student`), 테스트는 두 계약 파일. amendment 와 같다.

| 구분 | 파일 | 내용 |
|---|---|---|
| migration | `backend/migrations/189_core_competency_course_formula.sql` (신규) | amendment §3-1 rev2 블록을 **글자 그대로** 추출(주석 포함, `diff` 동일 확인). 187·188·비교과 뷰·180/183·인덱스 무수정 |
| 테스트 헬퍼 | `backend/tests/academic_test_support.py` | `add_enrollment(..., get_cdt=Decimal('3.0'), grade='4', gpa=Decimal('3.00'))` — 기본 3학점 B0(계수 0.09). `grade.strip()=='S'` 이면 `gpa=None`(실데이터 불변식) |
| 테스트 | `backend/tests/contracts/test_core_competency_split_contract.py` | docstring 갱신. 기존 값 단언 × 0.09: `c1` → `C1`=[5.4,1.8,2.7,1.35,6.75], 합 = 100 × 2 × 0.09, `crep` → [1.8]×5, `cb` → `CB`=[0.9,1.8,2.7,1.35,2.25], `LAST_CASES` 기대 배정 × `FACTOR`, `czero` 0 그대로. API 기대값은 `floats()`(= `float(Decimal)`). 뷰 정의 테스트에 `get_cdt`·`gpa`(viewdef)·`credit`(COMMENT) 추가. **새 테스트 1개** `test_course_view_applies_credit_grade_point_and_ratio` — `FORMULA_CASES` 10명: ① 3학점 A+ × 30 + 2학점 B0 × 50 = 7.05(+ 다른 축 9.45·3.0) ② S = 4.5, 0학점 S 만 → 5행 0 ③ 재수강 C0 → A+ = A+, A+ → C0 = C0 ④ 학점 NULL·(S 아님 + gpa NULL) 이수 0 기여 + 같은 축 정상 과목 값 유지 ⑤ 합성 U + 이수 Y(gpa 3.00 이 있어도) → 5행 0, 미이수 F·U 만 → 행 없음 ⑥ 0.5학점 B+ × 15 = `Decimal('0.2625')`(API float 0.2625) ⑦ `'S '` 패딩 저장 확인 후 S 로 계산. 추가로 이 학생들의 `max(scale(score)) <= 5`(× 0.01 교정 고정), API `f1`·`fhalf`·`fs0`·`fnu` 값·float 타입 |
| 테스트 | `backend/tests/contracts/test_core_competency_contract.py` | docstring 갱신, `sb` 교과 기대값 [0.9,1.8,2.7,1.35,2.25](float). 키 집합·타입·null 판정·비교과 값 단언 무수정 |
| 문서 | `docs/CORE_COMPETENCY_DB.md` | 상단 결정 문단(학교 산출식 2026-12-01, 비교과 = 마일리지 × 비율 그대로), 0029 절 교과 뷰 설명(학점 × 평점 × `cap_point` × 0.01, NULL·0학점 0 기여, 반올림 없음, 총점 수백 점 규모), 비교과 뷰 한 마디 |
| 문서 | `haksa.md` | 요약표 `DC_V_LECT_CAP_INF` 비고, §6-1(해소 표시), 컬럼표 `CAP_POINT` 비고 — `CAP_POINT` = 반영비율(%), 학생 점수 = 학점 × 평점 × 비율 |
| 문서 | `DB_SCHEMA.md` | 189 항목(188 위) |
| 주석 | `backend/app/students.py`(79행 주석), `src_v2/data/competency.ts`(상단 설명, `formatCompetencyTotal` 「수천 점」→「수백 점」), `src_v2/data/students.ts`(`courseCompetencyScores` 설명) | 주석만. 코드 변경 없음 |

| 단계 | 명령 | 결과 |
|---|---|---|
| 회귀 기준선(변경 전) | 189 파일을 잠시 치운 HEAD 상태로 `scripts/run_regression.py` | **10 failed, 999 passed, 2 skipped** — 실패 집합이 188 때와 동일. 로그 `backend/var/dc_regression_20261201014159_bbf586_test.log` |
| 격리 DB | 스크래치 `iso.py dc_sol0189_test --create` (001~189 적용 → 재실행 → seed) | 189 적용, **재실행 Applied 0건**, `schema_migration` 최신 = 189, 열 `student_uid character varying`·`competency_code text`·`score numeric`, `dc_app` SELECT 있음·PUBLIC 없음 |
| 대상 테스트 | `tests/contracts/test_core_competency_split_contract.py tests/contracts/test_core_competency_contract.py` | **13 passed**(분리 9 = 기존 8 + 신규 1, 구 계약 4). 인덱스 경로 테스트 무수정 통과 |
| 전체 회귀(변경 후) | `scripts/run_regression.py` | **10 failed, 1000 passed, 2 skipped** — 실패 집합이 변경 전과 **동일**(diff 0). 로그 `backend/var/dc_regression_20261201014808_9b5c71_test.log` |
| 빌드 게이트 | `npx.cmd tsc -b` | exit 0 |

**다르게 간 곳:**
- `DB.md` §9 에 교과 산출식·`CAP_POINT` 의미를 다루는 미결 항목이 없어(#34 는 강의 데이터 부재, #54 는 뷰 DROP, #55 는 188 에서 이미 해소) 해소 표시를 하지 않았다. 산출식 미확정 서술은 `haksa.md` §6-1 에 있어 그곳에 해소 표시했다.
- 합성 U 케이스는 `gpa` 를 기본값 3.00 그대로 두었다 — `gpa` NULL 이면 NULL 경로로도 0 이 되어 CASE 의 `U` 분기를 따로 검증하지 못하므로.
- 회귀 「변경 전」 기준선은 189 파일을 스크래치로 잠시 옮긴 HEAD 상태에서 새로 돌렸다(이후 원위치, 승인 블록과 `diff` 동일 확인).

**남은 것(팀장):** 로컬 `npm run docker:migrate`(백업) → 189, `docker:up`, ego-browser 로 교과 탭(총점 = 막대 합, 콘솔 오류 0), 커밋·dev 푸시. 서버 배포 없음. Oracle·업체 MySQL·CentOS 접속 없음, 학번·이름·개별 점수 출력 없음.

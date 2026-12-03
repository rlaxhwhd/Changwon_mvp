# 0034 architecture-review — 로드맵 3영역을 실제 DB 항목에 연결 (0035 데이터 계약 포함)

- 리뷰어: Astra(DB 설계 리뷰) · 2026-12-03
- 대상: `work-order.md` rev1(팀장) → **rev2 로 직접 교정**
- **판정: ASTRA_APPROVED — 조건부(APPROVED WITH CONDITIONS)**. 승인 revision = **rev2**. 조건은 §3. 사용자 질문(§8)은 모두 비차단 — 기본값으로 진행한다.
- 마이그레이션 **196 하나**(0034·0035 공통). 0035 는 DDL 없이 코드만.
- DB 에 적용·쓰기한 것 없음. 로컬 `dreamcatch-dev-db` 에서 `\d`·집계·`BEGIN → SET LOCAL jit=off → EXPLAIN ANALYZE → ROLLBACK` 만 했다. 학번·이름·성적 등 개별 값은 출력·기록하지 않았다(검증 학생 20262324 의 학과 코드로 후보 수를 센 것뿐). 분포 집계 하나가 오래 걸려 내 세션의 쿼리를 `pg_cancel_backend` 로 취소했다(데이터 변경 없음).
- 확인한 원본: `roadmap.py`(전체: 읽기·사건·생성·재생성·undo·편집·전이·완료·복원·요청·편입), `roadmap_generator.py`, `programs.py`(목록 맞춤 필터·신청·취소·선발·업로드·삭제·`sync_roadmap`·`update_program`·`delete_program`), `chatbot_web.py`, `rag.retrieve_sync`, `student_contact.py`(학년·학적 상수), `scripts/nightly_sync.py`·`sync_academic.py`·`sync_eco_competency.py`, `deploy/Dockerfile.sync`, 마이그레이션 002·024·114·186, `src_v2/data/schema/roadmap.ts`, 운영 nginx·`bootstrap.db.sql` 시간 제한, `tests/conftest.py`.
- 도구: graft MCP 가 이 세션에서 연결 실패(CONNECTION_CLOSED)라 grep·원본 통독으로 호출부를 확인했다 — Sol 은 Phase 0 시작 전에 graft 로 `write_plan_body`·`sync_roadmap`·`enroll_program`·`linked_cells`·`cell_dto`·`RoadmapCell` 호출자를 다시 확인한다. Atlas 기억 도구 없음(조회·저장 안 함). ECC `database-reviewer` 는 별도 호출하지 않았다(같은 렌즈로 직접 검토).

## 1. rev1 사실 검증

| rev1 사실 | 판정 | 보충 |
|---|---|---|
| 개설강좌 인덱스 `(year,smt,…)` 있음 | **틀림** | `academic.dc_v_lect_open_inf` 에 인덱스 없음. 16만 행 67MB, 후보 조회 병렬 seq scan 35~70ms → 196 ⑦ |
| `open_stat` 01 예정·02 확정 | 맞음 — **쓰면 안 됨** | 학기 중인 2026-2 가 전부 01. 03(폐강)만 제외하고 확정/예정은 「자료 유무」로 가른다 |
| 학생 학년을 학사에서 | 보강 | `dc_v_usr_inf.grade` 는 **평점**이다. 학년 = `stu_schgr`(`student_contact.ACADEMIC_GRADE`) |
| 소속 학과 개설(`open_dept_cd`) 전공 | **부족** | 재학 학부생 25% 가 0건. `target_dept_cd` 목록 포함까지 쓰면 100% |
| 「유효 신청(`cancelled_at IS NULL`) 없음」 | **틀림** | `program_apply` PK 때문에 취소한 학생은 재신청할 수 없다 → 신청 행이 있으면(취소 포함) 후보에서 뺀다 |
| 수료로 닫히려면 칸이 살아 있어야 | **틀림** | `sync_roadmap` 은 alive 와 무관하게 닫고 DONE 은 alive → 만료 칸도 수료 시 다시 보인다. 보류의 목적은 참여 중 표시·이행률 분모 |
| 이뤄드림 토픽/프로그램 단위 | 결정 | 다중 토픽 33개 중 18개가 토픽마다 기간이 다르고 4개는 상태가 다르다, 신청·이수 행도 토픽 단위 → **토픽** |
| 이뤄드림 조건(상태·학년·공개·삭제·미신청) | 부족 | `target_status`(학적), `target_role`(교직원 전용 토픽 존재)이 빠졌다 |
| 성적 9=F 제외 | 맞음 | `finish_yn='Y'` 에 F·U 0건 — 이수 = `finish_yn='Y'`, 성적 조건은 방어로 유지 |
| 동기화 훅 = 공개 트랜잭션 안 | 위치 교정 | 학사 동기화가 **`LIFECYCLE_LOCK` 과 같은 키 480093** 을 세션 내내 쥔다. 공개 트랜잭션 안에서 로드맵을 쓰면 로드맵 쓰기 실패가 학사 공개 전체를 롤백한다. 동기화 이미지에 `backend/app` 도 없다 |
| 5칸 고정 위치 | 맞음 + 누락 2 | `undo_generation` 의 명시 열 목록(새 열 누락·196 이전 undo 의 `link_kind` 부재), 15칸을 단정하는 테스트 3곳 |
| AUTO 편입 | 누락 | `enroll_program` 이 「AUTO 칸 없음」만 봐서 생성 칸과 같은 program 에 AUTO 가 겹친다. `update_program` 의 `linked_cells` 잠금이 생성 칸 때문에 마감 연장을 막게 된다 |
| 이벤트 행위자 | 누락 | `roadmap_item_event_shape` 가 actor 를 요구 — 동기화 사건을 넣을 수 없다 |

## 2. 교정한 설계와 근거 (§8 질문 7개)

1. **연결 = 단일 테이블 열.** 칸:연결 = 1:1, 생명주기가 같다(생성·재생성 DELETE·undo·스냅샷·DTO). 별도 표면 재생성·undo·스냅샷·`cell_dto` 가 모두 이중 쓰기·조인이 되고, 종류별 키 정합성을 행 하나의 CHECK 로 못 건다. `program_id` 가 있으면 반드시 `link_kind='PROGRAM'`(AUTO 포함) — 기존 행은 196 이 채운다(뜻 변화 없음 → 사건 없음).
   - 중복: 학생당 계획 1벌이므로 학생 단위 부분 UNIQUE 3종. `roadmap_item_program_once` 가 AUTO↔생성 칸 충돌까지 막는다. 생성 후보에서 AUTO 를 뺄 필요는 없다(재생성이 AUTO 까지 지운다). 0035 는 `exclude_plan`, `enroll_program` 은 「어떤 origin 이든 칸 없음」으로 바꾼다 — 안 바꾸면 프로그램 수정이 UNIQUE 위반 500 이 된다.
   - 성장활동 출처는 `source_refs`(구조) — why 텍스트에 URL 을 섞으면 화면이 링크를 만들 수 없고 검증도 못 한다.
2. **shape 경계.** DB 는 확정 계획의 축별 BASE 칸 수 범위만(화면 모양의 최종 보증, 옛 5칸 계획 통과). 예정 ≤2 는 시간에 따라 바뀌어 불변식이 될 수 없고, 수강 중·이뤄드림 한도와 「새 칸 연결 필수」는 생성·선택 정책이라 앱 한 곳(`AXIS_LIMITS`·`check_axis_rules`)에 둔다. GROWTH 최소 1 은 Q8(1~5)을 편집에도 적용한 것.
3. **만료 해제 = 1안, BASE PROGRAM 만.** AUTO 는 Q15(지금처럼)이고 `roadmap_item_recommend_expiry` 가 AUTO RECOMMEND 의 NULL 을 금지한다 — 바꿀 이유가 없다(수료 시 DONE 으로 다시 보인다). 2안(alive 에 신청 조인)은 IMMUTABLE·목록 뷰·`roadmap_progress` 를 모두 깨므로 기각.
   - 활성 신청 = 취소·탈락이 아닌 신청. 갱신은 신청 상태가 바뀌는 4곳(`insert_application`·`change_selection`·`cancel_own`·`remove_applications`) + 마감 변경(`update_program`·`sync_rounds`)에서 한 함수로.
   - 경쟁: 생성(재생성)은 lifecycle 공유 → 학생 잠금 → 계획 행 → **칸을 만지기 전 고른 program 행 `FOR KEY SHARE`** → 칸. 신청·선발·수료는 program 행 `FOR UPDATE` → 칸. 두 경로 모두 「program → 칸」 순서라 교착이 없고, program 행에서 직렬화되므로 보류 판정이 항상 최신 신청 상태를 본다. 사전 잠금 없이 칸을 먼저 지우면 「재생성이 칸 잠금 + program FK 대기 ↔ 수료 처리가 program 잠금 + 칸 대기」 교착이 생긴다(지금은 BASE 칸에 program 이 없어 드러나지 않았을 뿐) — 조건 4.
   - `apply()` 등에 lifecycle 잠금을 새로 걸 필요는 없다 — 동기화 정합 함수는 PROGRAM 칸을 만지지 않는다.
   - `update_program` 잠금은 AUTO 칸만 센다. 생성 칸까지 세면 생성에 뽑힌 모든 비교과의 마감 연장이 막힌다(운영 장애). 생성 칸 만료는 마감을 따라간다.
4. **자동 완료 = DB 함수, 공개 직후 별도 트랜잭션.** 공개 트랜잭션 안에 두면 로드맵 행 잠금 대기(`lock_timeout 10s`)나 규칙 오류가 학사·이뤄드림 공개 전체를 롤백한다 — 원천 사본과 로드맵 판정을 묶을 이유가 없다. 정합은 집합 SQL·멱등이라 실패해도 다음 밤에 따라잡는다. 동기화 이미지에 `backend/app` 이 없으므로 규칙을 SQL 함수 한 벌에 두고 스크립트는 한 줄로 부른다(소유자만 실행).
   - 직렬화: 학사는 이미 쥔 세션 잠금 480093 아래에서(= 모든 로드맵 쓰기와 직렬), 이뤄드림은 함수가 xact 잠금 480093 을 잡는다.
   - 행위자: actor NULL + `cause_kind` SYNC + `cause_id` 실행 id 필수. 시스템 계정 금지(DB.md §3-4)와 append-only 감사를 둘 다 지킨다.
   - REOPEN 있음: `sync_roadmap` 의 수료 철회 → TODO 와 대칭(성적 정정·이수 취소). 원천 이상으로 대량 삭제되면 이행률이 무너지므로 한도(20건 또는 10%)를 넘으면 실행 전체를 롤백.
   - 실패는 종료 코드 1(cron 경보)로 드러내고 `dc.source_sync_run` 의 원천 성공은 그대로 둔다. 수강 뷰는 weekly 만 갱신되므로 강의 완료는 최대 1주 늦다(§5 위험 4).
5. **강의 후보 폭 — 키워드 1차 호출 없음.** 실측: 학부 교양은 학기당 ≈170과목(두 학기 ≈256, 「수백」 중 하단), 전공은 학생당 수십(검증 학생 9). 교양 과목명은 짧다(≈8~12자) → **이름만** 120건이면 ≈3,000자로 전부 보낼 수 있다. 1차 호출은 웹 20s + LLM 2회가 되어 nginx 210s 를 넘길 위험이 크고, 「게임기획 → 마케팅·경영·의사소통」 같은 연관은 LLM 이 과목명만 보고도 고른다(사용자 예시). 어휘 일치로 자르는 안은 「의사소통 ↔ 커뮤니케이션」을 놓쳐 기각.
   - 발급 키(`C01`…) + 요청별 JSON 스키마 `enum` → 가이드 디코딩이 존재하지 않는 키를 막는다(서버 검증은 방어). 하위 한도는 배열 분리(`upcoming ≤2`·`enrolled ≤2`·`eco ≤3`)로 스키마가 대부분 강제하고, 합계만 서버가 본다.
   - 위반 시 조용히 자르지 않는다(Q9 = 전체 실패). 실패율은 검증 단계 5회 연속 생성으로 측정한다.
   - 입력 총 20,000자(qwen3-32b 기본 32k 문맥에서 출력 3k 포함 여유), 단계별 덜어 내기 순서로 상한 초과 422 를 없앤다. 실제 `prompt_tokens`·소요를 `ai_run._source` 에 기록해 상한을 측정으로 조정한다.
   - 쿼리 비용: 개설 조회 35~70ms(검증 학생, warm), 수강 이력 `ix_dc_v_stu_sugang_inf_intg_uid` 점조회, 과목표 해시(34k 행) — 생성 1회 ≈100ms. 0035 선택 창은 같은 조회를 반복하므로 인덱스 `(year,smt,grad_div)` 를 추가한다(두세 학기 ≈5k 행만 읽음).
6. **LLM 자료 범위.** 과목별 성적·평점 원값은 과목 선택에 쓰이지 않으므로 보내지 않는다(최소 수집) — 이수/수강중 여부만. 학사 누적 평점 1개와 진단 요인 점수(기존)는 「개인·학사 모든 정보로」(사용자 지시 3)에 해당해 보낸다. 생성 LLM 은 회사 GPU(사내)이고 입력 스냅샷은 지금도 `ai_run` 에 남는다. **외부로 나가는 것은 웹 검색어뿐** — 템플릿 + 직무·기업·학과명·학년 숫자만, `safe_search_query` 통과.
7. **병렬 구현 = 가능, 조건부.** 공통 기반(196·후보 함수·`roadmap.py` 공통 함수·DTO·TS 타입)을 Phase 0 으로 먼저 커밋하면, 나머지는 `roadmap.py` 안에서도 함수 단위로 갈린다(A: 생성 경로·체크 / B: ops·요청). 겹치는 화면은 편집 패널 하나 → B 소유, 1단계의 「연결 칸 제목 잠금」은 Phase 0 에 넣었다. 테스트 DB 는 worktree 마다 다른 `*_test` 이름(conftest 가 `_test` 접미사만 강제하므로 같은 DB 를 쓰면 서로 지운다). 합치는 순서 A → B(rebase).

## 3. 필수 조건 (Sol·팀장 — 하나라도 빠지면 승인 무효)

1. 196 은 rev2 §3-1 순서 그대로(잠금 시도 → 코드 → **shape 함수 교체 → 열 추가 → backfill → 제약** → UNIQUE → 사건 제약 → 요청 열 → 인덱스 → 정합 함수). 적용된 마이그레이션(024·114 등)은 수정하지 않는다. 로컬 DB 적용은 팀장 확인 후.
2. 연결 칸의 제목은 원천 값. LLM·클라이언트가 보낸 `programId`·`link`·제목을 그대로 저장하는 경로를 만들지 않는다 — 연결 값은 오직 `link_values`(후보 행 → 열)로 만든다.
3. 학적·학년 판정은 `student_contact` 상수와 `stu_schgr` 로만(규칙 8). `dc_v_usr_inf.grade` 를 학년으로 쓰지 않는다.
4. 생성·재생성·0035 add/replace 는 칸을 지우거나 넣기 **전에** 고른 program 행을 id 순 `FOR KEY SHARE` 로 잠근다. 신청 경로는 program 행 잠금 뒤에만 칸을 만진다. 이 순서를 바꾸는 코드는 교착 시험(동시 재생성 + 수료/신청)을 함께 낸다.
5. 동기화 정합은 공개 트랜잭션 밖 별도 트랜잭션. 원천 공개 성공을 뒤집지 않는다. dry-run 에서 부르지 않는다.
6. 서버 검증 위반은 502 + 기존 계획 불변(Q9). 조용한 잘라 내기·자동 보정 금지.
7. `cell_dto`·스냅샷 셀의 기존 키·타입 불변, 추가는 `link`·`sources` 둘. 셀 DTO 에 학생 성적 값을 넣지 않는다.
8. `undo_generation` 이 196 이전 형식 undo 를 복원한다(시험 필수).
9. 웹 검색어·로그·`implementation.md`·테스트 출력에 학번·이름·성적 없음. `ai_run._source` 의 측정값은 건수·토큰·ms 만.
10. Phase 0 공통 함수 시그니처를 Phase 1 에서 바꾸지 않는다(바꿔야 하면 `BLOCKED_BY_WORK_ORDER`).

## 4. 예상 주요 query 와 인덱스 대응표

측정: 로컬 PG, warm, `jit=off`. 개설 16만·수강 121만·과목 3.4만·교과과정 5.4만·이뤄드림 토픽 348·신청 2만 행.

| query | 경로·인덱스 | 실측/추정 |
|---|---|---|
| 강의 후보 — 개설 3학기(이번·다음·작년 같은 학기) + 소속 매칭 | 지금 병렬 seq scan(인덱스 없음) → 196 ⑦ `ix_dc_v_lect_open_inf_term(year,smt,grad_div)` | 지금 35~70ms(1~3회 스캔), 인덱스 후 Sol 재측정 |
| 이수 제외·수강 중 | `ix_dc_v_stu_sugang_inf_intg_uid` 점조회(학생당 중앙 30행) | <1ms |
| 과목명·학점 | `dc_v_subj_inf` 해시(34k) 또는 후보 `curi_num` 집합 조인 | ≈5ms |
| 부·복수전공 | `ix_dc_v_usr_major_inf_intg_uid` | <1ms |
| IAP 후보 | `dc.program` 수십~수백 행 + 학생 `program_apply_student` | <5ms |
| 이뤄드림 후보 | 토픽 348행 seq + 신청 `(student_id)` 필터(2만 행) | <5ms (인덱스 불필요 — 원천 사본이 작다) |
| 생성 저장 — 중복 방지 | `roadmap_item_program_once`·`course_once`·`eco_once`(부분 UNIQUE) | 점검사 |
| 보류 갱신(신청 경로) | 기존 `roadmap_item_program(program_id,student_uid)` | 점갱신 |
| 마감 변경 → 그 프로그램 BASE 칸 | 같은 인덱스(program_id 선두) | 칸 수만큼 |
| 학사 정합 — TODO 강의 칸 × 수강 | `course_once` 부분 인덱스 전체(강의 칸 = 계획 수 × ≤8) + 학생별 수강 점조회 | 계획 수천 기준 수백 ms 이내 추정, 밤 1회 |
| 이뤄드림 정합 | `eco_once` + 신청 해시(2만) | 수십 ms 추정 |
| 확정 shape 트리거 | `roadmap_axis` PK + 학생별 칸 조회(지금과 같은 형태) | 지금과 동일 |

## 5. 위험 · migration · rollback

| 위험 | 판단 |
|---|---|
| 1. 시간 예산 | 웹 20s + LLM 170s + DB ≈2s < nginx 210s. 개발 GPU 는 임베딩·LLM 교대 적재(RAG_VECTOR §4)로 몇 초 더 든다. 20,000자 입력의 prefill 이 지금(≤16,000자)보다 길어진다 — 검증에서 단계별 소요를 재고, 넘으면 교양 상한부터 줄인다 |
| 2. LLM 규칙 위반 502 | 스키마(enum·배열 상한)가 대부분 막고 합계만 서버 검증. 5회 연속 생성으로 실패율을 잰다. 높으면 프롬프트·배열 구조를 고친다(자동 보정으로 해결하지 않는다) |
| 3. 웹 검색 의존 | Q8·Q9 에 따라 모든 질의 실패 = 생성 실패. SearXNG 장애가 곧 로드맵 생성 장애다 — 사용자에게 고지(§8 질문 3) |
| 4. 완료 지연 | 수강 뷰는 weekly 만 갱신 → 강의 완료는 최대 1주, 이뤄드림은 하루 늦다. 학사 동기화가 세션 내내 480093 을 쥐어 그동안 모든 로드맵 쓰기(학생 체크 포함)가 대기한다 — **기존 구조**(키 충돌이 우연인지 의도인지 불명). 0034 차단 사유 아님, §9 권고 |
| 5. 생성 칸이 프로그램 삭제를 막음 | `delete_program` 은 연결 칸이 있으면 409(FK). 생성에 뽑힌 비교과는 지울 수 없고 「종료」 상태로 바꿔야 한다 — 기존 AUTO 와 같은 규칙 |
| 6. 탈락 시 칸 소멸 | 기본값은 「탈락·취소 = 만료 복원」(§8 질문 1). 마감 뒤 선발이 보통이라 탈락 순간 칸이 사라지고 이행률 분모가 준다 |
| 7. 대상 역할(`target_role`) 의미 | 업체 값 의미가 명세로 확인되지 않았다(빈 값=학부생 추정). Sol 이 `docs/program_view.xlsx` 로 확인하고 상수 주석에 근거를 남긴다. 틀리면 후보 누락·과다만 생기고 데이터 손상은 없다 |
| 8. 부·복수전공 `major_stat` NULL 다수 | 활성(01·02)만 쓴다. NULL 이 「신청 중」이면 후보가 빠진다 — 학사 담당 확인 대상, 비차단 |
| 9. 196 적용 경쟁 | 480093 try-lock 으로 동기화·로드맵 쓰기와 겹치면 즉시 실패(재실행). `roadmap_item`·`roadmap_request` 는 생성 열 추가로 재작성되지만 행 수가 작다(로컬 78·N) |
| 10. 서버 데이터 | IAP 외 축의 program 칸·학생·program 중복이 있으면 196 이 실패한다 — 배포 전 점검 쿼리(work-order §3-1) |

**5-3. Rollback**
- 코드: 커밋 되돌리기. 단 **새 형식 로드맵이 하나라도 생긴 뒤**에는 옛 앱의 확정 검사(축마다 BASE 5칸)·`write_plan_body` 가 새 계획의 확정·재생성을 422 로 막고, 옛 `undo_generation` 은 새 열을 복원하지 못한다. 그래서 롤백은 「앱 되돌리기 + 새 계획 재생성(옛 앱으로)」까지가 한 묶음이다 — 새 칸 데이터는 스냅샷에 남는다.
- DB(새 마이그레이션, 필요할 때만): 정합 함수 DROP → 요청 열·제약 DROP → 사건 제약을 024 형태로 되돌리기(**그 전에 actor NULL 사건이 있으면 되돌릴 수 없다 — 사건은 지우지 않으므로 제약은 남긴다**) → UNIQUE·인덱스 DROP → 칸 제약·열 DROP(연결 칸이 있는 계획은 먼저 재생성) → shape 함수를 024 본문으로. 코드표 행은 남긴다(FK 대상이었던 이력).
- 데이터 손실 없음: 196 의 데이터 변경은 기존 program 칸의 `link_kind` 채움뿐.

## 6. JSON 호환성 테스트 항목

- `GET /students/{id}/roadmap`·생성·재생성·편집·전이·완료 응답의 `axes[*].cells[*]`: 지금 키 집합(`id,title,priority,importance,why,editorNote,reasonOrigin,aiSuggestionId,status,origin,axis,position,programId,entry,expiresAt,completedAt,completionSource,version,alive`) **불변** + `link`(object|null) + `sources`(array). `programId` 는 PROGRAM 연결 칸에서 지금처럼 문자열.
- `link` 형태: kind 별 필수 키(PROGRAM `programId` / COURSE `curiNum,term,courseState` / ECO `ecoProgramId,ecoTopicId`), `url` string|null, `snapshot` object. `ecoProgramId`·`ecoTopicId` number.
- `progress`·`byAxis` 키 불변(값만 가변 칸 수 반영).
- 스냅샷 `payload.cells[*]` 도 같은 셀 형태(옛 스냅샷은 `link` 없음 — 화면은 없으면 글 칸으로 그린다).
- `POST …/items/{itemId}/check` 응답: `{cell: <cell_dto>, progress, byAxis}`.
- 학생 쪽 TS `RoadmapCell` 은 선택 필드만 추가 — 기존 화면 컴파일 불변(`npx.cmd tsc -b` 0).
- 0035: `GET …/roadmap/candidates` `{items,totalCount,page,pageSize}`, 요청 `request_dto` 에 `op`·`link` 추가(기존 키 불변).

## 7. Sol 이 그대로 실행할 순서

work-order rev2 §9 가 정본이다. 요약:
1. graft 로 호출자 재확인(`write_plan_body`·`sync_roadmap`·`enroll_program`·`linked_cells`·`cell_dto`·`run_operations`·`apply_requests`·`RoadmapCell`·`RoadmapAxisBoard`). 196 번호가 비어 있는지 확인.
2. **Phase 0**(Sol 1명): 196 + 스키마 시험 → `roadmap_candidates.py` + 시험 → `roadmap.py` 공통 함수·DTO·전이·완료 거부·편입·undo·`linked_cells` 분리 → TS 타입·제목 잠금 → 회귀·`tsc -b` → 커밋.
3. **Phase 1**: worktree 2개(각자 `*_test` DB). Sol-A = 생성기·웹조사·저장·보류 호출·정합 호출·학생 체크·보드·학생 화면. Sol-B = 후보 API·ops·요청·편집 패널·요청 모달.
4. A 회귀 → 팀장 확인 → 로컬 196 적용(`npm run docker:up`, 백업 포함) → ego-browser·생성 측정(§7 work-order) → `implementation.md`·`verification.md`.
5. B 를 A 위로 rebase → 회귀 → 팀장 확인 → 로컬 반영.

## 8. 사용자 질문 (업무 의미 — 모두 비차단, 기본값으로 진행)

1. **비교과를 신청했다가 탈락(또는 취소)하면 그 IAP 칸은?** 기본값 = 「미신청과 같다」: 마감이 지났으면 그 자리에서 사라지고(이행률 분모에서 빠짐), 마감 전이면 마감까지 남는다. 대안 = 탈락해도 칸을 남긴다(미완료로 이행률을 낮춤).
2. **관리자 편집(0035)에도 칸 수 한도(IAP ≤5·예정 ≤2·핵심역량 ≤8·수강 중 ≤2·이뤄드림 ≤3·성장활동 1~5)를 똑같이 적용하나?** 기본값 = 적용(rev1 팀장 설계). 대안 = 생성에만 적용하고 편집은 자유.
3. **웹 검색(SearXNG)이 전부 실패하면 로드맵 생성 전체가 실패한다(Q8 매번 웹검색 + Q9 일부 실패 = 전체 실패).** 그대로 둘지 확인. 대안 = 웹 실패 시 출처 없이 성장활동을 만들고 그 사실을 표시.
4. (고지) 강의 칸 자동 완료는 학사 수강 자료가 **주 1회** 갱신되므로 성적 확정 후 최대 1주 늦게 반영된다. 이뤄드림은 하루.

## 9. 비차단 권고

- `LIFECYCLE_LOCK`(480093)과 학사 동기화 세션 잠금이 같은 키다. 동기화 내내(수강 뷰 weekly 는 최대 30분 추출) 모든 로드맵 쓰기가 대기한다. 의도가 아니라면 별도 지시서로 키를 나누고, 정합 함수는 그때 lifecycle 키를 명시적으로 잡게 한다(지금 설계는 두 경우 모두 동작한다).
- 학생 목록 「맞춤」 필터(`programs.py:274`)는 학년을 `dc.student.grade`(첫 로그인 시점 값)로 본다. 후보 함수는 학사 `stu_schgr` 를 쓰므로 두 화면의 학년 판정이 어긋날 수 있다 — 공통 SQL 상수로 뽑을 때 학년 원천도 학사로 맞추는 정리를 권한다(0034 범위 밖이면 별도).
- `apply()` 는 프로그램의 `target_grades`·`target_statuses` 를 검사하지 않는다(후보·맞춤 목록만 거른다). 조건 밖 학생도 직접 신청할 수 있다 — 업무 의도 확인 권고.
- `DB_SCHEMA.md` 는 지금 고치지 않았다 — 이 문서의 항목은 「구현·적용 상태」를 함께 적는 형식이라, 196 구현·로컬 적용 후 팀장이 추가한다(work-order §7 문서).

## 10. 후속 리뷰 (196 구현 편차) — 2026-12-03

대상: 커밋 `1647a8e`·`c61e7ad`, `implementation.md` §4-1·§7. 196 파일은 고치지 않았다(아래 지시를 팀장이 반영).

**판정: 편차 ① 승인 · 편차 ② 승인 + 교정 1건(필수, 성능) — 새 마이그레이션 197 로.**

### 10-0. 확인한 사실

- **로컬 `dreamcatch` 에는 196 이 이미 적용돼 있다**(`dc.schema_migration` 196 행, 2026-12-03 02:40 UTC, checksum = 지금 파일의 SHA-256 `abe80c79…`). 지시문의 「미적용」은 낡은 정보다. 그래서 **196 본문을 지금 고치면 로컬 `migrate.py` 가 `Applied migration changed` 로 멈춘다** — 교정은 새 번호(197)로 한다. 서버는 아직 196 미적용.
- `migrate.py` 는 **밀린 마이그레이션 전부를 한 트랜잭션**으로 실행한다(파일마다 커밋하지 않음). 서버는 193~196(+197) 이 한 트랜잭션이다.
- 세 제약 모두 `DEFERRABLE INITIALLY DEFERRED`(shape 제약 트리거 = `AFTER INSERT OR DELETE OR UPDATE … FOR EACH ROW`, 열 목록 없음 / slot UNIQUE / entry_event FK). 이름은 `dc` 스키마에서 `roadmap_item` 에만 있다. 185~195 중 `roadmap_item` 행을 바꾸는 파일은 없다.
- 로컬 실측(dc_app 직접 접속, 읽기만, 학생 값은 출력하지 않고 `<uid>` 로 가림, 수강 행이 가장 많은 재학생 1명): 학생 문맥 0.6ms · 다음 학기 존재 확인 0.2ms(⑦ 인덱스) · **강의 후보 2.6~3.4초** · 이뤄드림 후보 18~27ms. 원천 규모: 수강 120만 · 개설 16만 · 교과목 3.4만 · 교육과정 5.4만 · 이뤄드림 토픽 348 · 신청 2만.

### 10-1. 편차 ① backfill 주변 `SET CONSTRAINTS … IMMEDIATE/DEFERRED` — 승인

근거:
1. **원인 진단이 맞다.** shape 제약 트리거는 열 목록이 없어 모든 UPDATE 에 지연 이벤트를 쌓는다. slot UNIQUE 는 ③ 의 생성 열 추가로 표가 재작성된 직후라 UPDATE 가 HOT 이 아니게 되면 재검사 이벤트를 쌓는다. 이 대기 이벤트가 이후 `ALTER TABLE`(그리고 ④ `CREATE INDEX`)의 `CheckTableNotInUse` 에 걸린다. FK 는 키가 안 바뀌어 실제로는 이벤트가 쌓이지 않지만 목록에 있어도 해가 없다.
2. **트랜잭션의 다른 지연 제약에 영향 없음.** 이름으로 지정한 세 개만 바뀐다(`dc.roadmap_shape`·`roadmap_axis_shape`·`roadmap_request_applied_fk`·집단상담·채용 제약은 그대로 지연). 세 개 모두 원래 `INITIALLY DEFERRED` 라 `SET … DEFERRED` 복원은 기본값과 같다 — 한 트랜잭션으로 이어지는 뒤 마이그레이션(197 이후)에도 동작 차이가 없다.
3. **검사 내용·비용이 같다.** 지연이든 즉시든 shape 함수는 행마다 같은 일을 한다(학생당 인덱스 조회 3회). 즉시 모드도 AFTER ROW 라 **문장 끝**에 실행되어 중간 상태를 보지 않는다. ② 에서 새 범위 함수로 먼저 바꿨고 옛 확정 계획은 5/5/5 라 범위 안이다. 서버 규모: 대상은 `program_id` 가 있는 칸(지금 = AUTO 편입 칸)뿐이라 수천 행이어도 1초 미만. ③ 의 표 재작성이 더 크다.
4. **이 앞에 쌓인 이벤트는 없다.** 같은 트랜잭션에서 그 전에 `roadmap_item` 이벤트가 있었다면 ③ `ALTER TABLE` 이 먼저 실패했을 것이다.
5. **더 나은 순서는 없다.** UPDATE 를 DDL 뒤로 미루면 `roadmap_item_link_keys` 가 기존 칸을 거부하고, `NOT VALID` + `VALIDATE` 도 `ALTER TABLE` 이라 같은 오류가 난다. `ALTER COLUMN … TYPE … USING` 으로 트리거 없이 채우는 방법도 있지만 읽기 어렵고 얻는 것이 없다. 지금 방식(가장 좁은 범위로 즉시 → 복원)이 가장 명시적이다. 로컬 적용(program 칸 3행)과 회귀 DB 사본에서 실제로 통과했다.

비차단: 196 에 `SET LOCAL lock_timeout`(187 선례)이 없다. 480093 try-lock 은 쓰기만 막고 읽기(GET 로드맵)는 막지 않아, 서버에서 긴 읽기가 있으면 `ACCESS EXCLUSIVE` 대기 뒤로 로드맵 읽기가 줄을 선다. 196 본문은 고치지 말고(로컬 checksum) **서버 적용을 한가한 시간에** 하거나, 197 첫 줄의 `SET LOCAL lock_timeout='5s'` 이 같은 트랜잭션의 196 에는 앞서지 못한다는 점을 알고 배포 시각으로 관리한다.

### 10-2. 편차 ② `dc_app` 읽기 뷰 8개 + `GRANT SELECT` — 승인 (+ 10-3 교정)

근거:
1. **선례와 같은 구조다.** 176·179·183·187 처럼 소유자 뷰, `security_invoker` 없음, `dc_app` 에 SELECT 만, 스키마 USAGE 미부여(186 경계 유지). 로컬 ACL = `{postgres=…, dc_app=r}` 이고 `PUBLIC` 권한·기본 권한(`\ddp`)이 없다 — 183·187 의 `REVOKE ALL … FROM PUBLIC` 이 없어도 노출은 같다(넣어도 무방, 필수 아님).
2. **행 범위는 기존 학생 뷰와 같은 수준이다.** 뷰에 행 필터가 없고 앱이 `resolve_student` 로 학생 범위를 거르는 것은 `dc.student_login_source`·`dc.academic_student_details`(평점·휴대전화·이메일까지 `dc_app` 에 노출)와 같은 구조다. 새 뷰들은 그보다 덜 민감하다.
3. **열 최소화 적절.** 수강 뷰는 성적·평점 원값 없이 `passed` 만 준다(F·U 여부가 간접적으로 드러나지만 이수 판정에 필요한 최소치). 이뤄드림 신청 뷰에 역량 점수·신청서 본문 없음. 정합 함수는 소유자 실행이라 원천을 직접 읽는 것이 맞다.
4. **뷰 경유가 인덱스를 그대로 탄다(실측).** 뷰는 단순 투영이라 평탄화된다: `roadmap_lecture_open` → `ix_dc_v_lect_open_inf_term` Bitmap(두 학기 BitmapOr), `roadmap_student_course` → `ix_dc_v_stu_sugang_inf_intg_uid`, `roadmap_comdiv_code` → `ix_dc_v_code_inf_code`, 계획 제외 조건 → `roadmap_item_course_once`·`eco_once` Index Only. `passed` 식은 학생 점조회 뒤 필터로만 쓰인다.
5. 비차단: `dc.roadmap_student_academic`(intg_uid·hakbu_cd·major_cd)은 이미 `dc_app` 에 열린 `dc.academic_people` 과 겹친다(같은 점조회 0.05ms, 학과·부서 LEFT JOIN 은 제거됨). 규칙 12 상 재사용이 낫지만 196 이 로컬에 적용됐고 다른 작업이 그 위에 있으므로 **그대로 둔다**. 다음에 이 뷰를 고칠 일이 생기면 `academic_people` 로 합친다.

### 10-3. 교정 (필수) — 강의 후보 2.6~3.4초: 교과목·교육과정 점조회 인덱스 없음

원인은 뷰가 아니라 원천 표 인덱스 부재다. 강의 후보 SQL 의 `ranked` 단계가 후보 과목마다(실측 277회)
`dc.roadmap_subject` → `academic.dc_v_subj_inf` **Seq Scan**(3.4만 행, 회당 2.8ms)과
`dc.roadmap_curriculum` → `academic.dc_v_curri_inf` **Seq Scan**(5.4만 행, 회당 5.9ms)을 한다.
이 함수는 생성(Phase 1-A)과 0035 선택 창(Phase 1-B, 페이지마다)에서 불리므로 그대로 두면 선택 창 한 번에 3초다.
§4 대응표의 「후보 조회」 줄이 개설 표만 다루고 이 두 점조회를 빠뜨린 내 누락이다.

**지시 — 새 마이그레이션 `197_roadmap_candidate_lookup_indexes.sql`**(번호가 이미 쓰였으면 다음 빈 번호. 196 본문은 건드리지 않는다):

```sql
-- 0034 후보 조회: 과목마다 교과목명·교육과정 점조회(architecture-review §10-3). 추가 전용.
-- 0028 동기화는 표를 다시 만들지 않고 바뀐 행만 공개하므로 인덱스가 유지된다(187·196 ⑦ 과 같은 전제).
-- 롤백: DROP INDEX academic.ix_dc_v_subj_inf_curi_num; DROP INDEX academic.ix_dc_v_curri_inf_course;
SET LOCAL lock_timeout = '5s';
CREATE INDEX ix_dc_v_subj_inf_curi_num ON academic.dc_v_subj_inf (curi_num);
CREATE INDEX ix_dc_v_curri_inf_course ON academic.dc_v_curri_inf (curri_year, curi_num, dept_cd);
```

검증 근거(로컬 `dreamcatch`, 롤백한 트랜잭션에서 같은 두 인덱스를 만들어 `SET LOCAL ROLE dc_app` 으로 뷰 경유 측정, 커밋 없음·남은 인덱스 0 확인): 과목 300개 점조회 **2,546ms → 7.9ms**.

같이 할 것:
- `test_roadmap_links_schema.py` 에 두 인덱스 존재 단정 1개. 197 은 `academic` 표 DDL 이라 동기화 사본 재구성 경로가 있다면 인덱스가 따라가는지 `test_source_sync_migrations.py` 기준으로 확인한다(187 의 `ix_dc_v_lect_cap_inf_course`·196 ⑦ 과 같은 처리면 충분).
- 적용 후 같은 학생으로 `course_candidates` 를 다시 재서 `implementation.md` 에 전후값을 남긴다(기대: 수십 ms 이하; `scoped` CTE 가 두 번 참조되어 물리화되고 수강 중 과목마다 CTE 를 훑는 부분 5×37ms 가 남으면 그다음 개선 대상이다 — 지금은 비차단).
- 비차단: 이뤄드림 신청 사본에는 `student_id` 선두 인덱스가 없어 `(application_id, student_id)` UNIQUE 를 전체 훑는다(회당 1.6ms, 후보 전체 18~27ms). 정합 함수의 (학생·프로그램·토픽) 조회도 같다. 규모가 커지면 같은 197 에 `CREATE INDEX ix_vw_eco_roadmap_application_student ON eco.vw_eco_roadmap_application (student_id, program_id, topic_id);` 를 더한다(업체 사본 재적재 방식이 인덱스를 보존하는지 186 기준으로 먼저 확인).

### 10-4. 남은 조건

§3 필수 조건은 그대로 유효하다. 이 절로 바뀌는 것은 **Phase 1 착수 전에 197 을 넣는다**는 한 가지다. 197 이 들어가면 Phase 0 은 `ASTRA_APPROVED(조건부)` 유지.

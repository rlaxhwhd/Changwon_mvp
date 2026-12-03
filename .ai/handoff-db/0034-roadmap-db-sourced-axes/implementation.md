# 0034 implementation

## Phase 0 — 공통 기반

상태: **IMPLEMENTED_FOR_LEAD_REVIEW (Phase 0)** · 구현: Claude(Sol 대행, 팀장 지시) · 2026-12-03
기준: work-order rev2 §3·§4·§3-4·§3-5·§5-1·§5-2·§9 Phase 0, architecture-review 조건 1~10.
작업지시서 상태 표기는 `ASTRA_APPROVED(조건부) — rev2` 이고 `READY_FOR_SOL` 이 아니다 — 팀장이 직접 착수를 지시해 진행했다.
graft MCP 는 이 세션에서 연결 실패(CONNECTION_CLOSED)였다. 호출자는 grep·원본 통독으로 확인했다
(`write_plan_body`·`sync_roadmap`·`enroll_program`·`linked_cells`·`cell_dto`·`run_operations`·`apply_requests`·`RoadmapCell`).
Atlas 기억 도구 없음(조회·저장 안 함).

### 1. 바뀐 파일

| 파일 | 내용 |
|---|---|
| `backend/migrations/196_roadmap_linked_cells.sql` | rev2 §3-1 DDL ①~⑧ 그대로(순서 유지) + ⑧ `dc.reconcile_roadmap_links` 본문(§5-1) + **⑨ dc_app 읽기 뷰 8개(§7, 팀장 결정)**. 편차 1건(§4-1) |
| `backend/app/roadmap_candidates.py` (새 파일) | §4 `student_context`·`program_candidates`·`course_candidates`·`eco_candidates`, 이수구분 상수, 공용 SQL 조각 `PROGRAM_OPEN_SQL`·`PROGRAM_WINDOWS_SQL` |
| `backend/app/roadmap.py` | `AXIS_LIMITS`, `check_axis_rules`, `renumber_axis`, `link_values`, `lock_link_parents`, `sync_program_hold`, `program_link_expiry`, `active_application`, `auto_linked_cells`; `cell_dto` 에 `link`·`sources`; editItem 연결 칸 제목 409; 확정 검사 범위화(roadmap_axis LEFT JOIN); `set_completion` GROWTH·연결 칸 409; `enroll_program`(대상=어떤 origin 이든 그 program 칸 없음·`link_kind='PROGRAM'`·위치 `COALESCE(max,0)+1`); `undo_generation` 열 목록 + 196 이전 undo 의 `link_kind` 유도 |
| `backend/app/programs.py` | 「맞춤」 마감 판정을 `PROGRAM_OPEN_SQL` 로 교체(같은 SQL), `update_program` 잠금 = `auto_linked_cells`(AUTO 만), `delete_program` 은 그대로 `linked_cells`(전체) |
| `backend/app/student_contact.py` | 학적 상수 `LEAVE, COMPLETED = '0002','0003'` 1줄(후보의 학적 매핑이 리터럴을 쓰지 않게, 규칙 8) |
| `backend/app/seed.py` | 시드가 다시 실행하는 적용된 026 의 AUTO 칸 INSERT 에 `link_kind='PROGRAM'` 을 넣어 실행(046 과 같은 텍스트 치환 선례). 없으면 196 CHECK 로 시드가 실패 |
| `src_v2/data/schema/roadmap.ts` | `RoadmapCell.link?`·`sources?` + `RoadmapCellLink` 타입(선택 필드만) |
| `src_admin/components/RoadmapEditorPanel.tsx` | 연결 칸 제목 입력 `disabled={!!editingCell.link}` 1줄 |
| `backend/tests/test_roadmap_links_schema.py` (새) | 196 코드·CHECK·UNIQUE·shape 범위·사건 행위자·요청 shape·인덱스, 정합 함수 ACADEMIC/ECO 완료·되돌림·보류·멱등·대량 되돌림 방지·입력 거부·dc_app 실행 불가, 새 DB 에서 196 적용(기존 AUTO 칸 백필)·재실행 no-op |
| `backend/tests/test_roadmap_candidates.py` (새) | dc_app 역할 실행(§7)·원천 스키마 직접 참조 금지, 학생 문맥(stu_schgr·평점 미사용·활성 부전공), fixture 대체, 비교과(학년·학적·공개 전·마감·차수·취소 행 포함 미신청·예정·유형 순서·exclude_plan), 강의(소속 target_dept_cd 매칭·이수 제외·F 재수강·수강 중·다음 학기 없음→PLANNED·과목 단위 묶기·계절·폐강·대학원 개설·교직 제외·순위), 이뤄드림(상태·공개·삭제·마감·학년·학적·대상역할·미신청·URL 스킴·토픽명·대학원생) |
| `backend/tests/test_roadmap_links_common.py` (새) | `cell_dto` 키 집합 불변 + `link`·`sources`, editItem 제목 잠금, 상담사 완료 거부, 확정 범위(0칸 축 포함), `check_axis_rules`, `renumber_axis`, `enroll_program` 중복 방지·위치, AUTO/전체 연결 수, `program_link_expiry`, `sync_program_hold`, `lock_link_parents`, `link_values`, `undo_generation`(196 이후·이전 undo) |
| `backend/tests/test_roadmap.py` | `test_confirmation_requires_three_axes_of_five_base_cells` — 새 계약에 맞게 고침(§5) |

마이그레이션 번호: **196**. DB 적용: 격리 `*_test` DB 에만(회귀 러너·내 `dreamcatch_p0_test`·196 시험용 새 DB). **로컬 `dreamcatch` 에는 적용하지 않았다** — 팀장 확인 후.

### 2. Phase 1 이 쓰는 공개 시그니처 (조건 10 — 바꾸지 않는다)

`backend/app/roadmap_candidates.py`
- `student_context(conn, uid) -> dict` — `{uid, academic, grade, hofc, programStatus, ecoStatus, gradDiv, graduate, ownCodes, curriYear, secondCodes, studentType}`
- `program_candidates(conn, ctx, now, exclude_plan=False) -> list[dict]` — meta `{category, careMatch, upcoming, applyStart, applyEnd}`
- `course_candidates(conn, ctx, now, exclude_plan=False)` — meta `{curiNum, term, courseState, scope('MAJOR'|'SECOND'|'LIBERAL'|None), comdivCode, comdivLabel, credits, openDeptCode, required, goal}`
- `eco_candidates(conn, ctx, now, exclude_plan=False)` — meta `{programId, topicId, programName, topicName, category1, category2, signinStart, signinEnd, url, essentialSkills(≤120자)}`
- 후보 공통 `{kind, ref, title, meta, rank(1부터)}`. ref = PROGRAM `program.id` · COURSE 과목번호 · ECO `'{program_id}:{topic_id}'`
- `terms(now) -> ((y,s),(y,s))`, `eco_title(program_name, topic_name)`, `http_url(value)`
- 상수: `PROGRAM_OPEN_SQL`(`{p}`·`{now}`), `PROGRAM_WINDOWS_SQL`(별칭 `w`: `open_now, active_start, active_start_date, last_end_date`), `MAJOR_COMDIV`·`SECOND_COMDIV`·`LIBERAL_LETTER_COMDIV`·`REQUIRED_COMDIV`·`EXCLUDED_COMDIV`·`ACTIVE_MAJOR_STAT`·`ECO_OPEN_STATUSES`·`ECO_ROLE_*`·`PROGRAM_STATUS`·`ECO_STATUS`

`backend/app/roadmap.py`
- `AXIS_LIMITS = {'IAP': {min 0, max 5, upcoming 2}, 'CORE': {min 0, max 8, enrolled 2, eco 3}, 'GROWTH': {min 1, max 5}}`
- `check_axis_rules(conn, uid, moment, created_ids=())` — 위반 422 `INVALID_AXIS_COUNT`(범위) · `AXIS_LIMIT_EXCEEDED`(detail `rule` = `upcoming`|`enrolled`|`eco`) · `LINK_REQUIRED`(새 IAP·CORE 칸 미연결 / 새 GROWTH 칸 연결)
- `renumber_axis(conn, uid, axis)` — BASE 1..n → AUTO
- `lock_link_parents(conn, program_ids) -> list[str]` — id 순 `FOR KEY SHARE`, 존재하는 id 반환
- `program_link_expiry(conn, program_id) -> datetime | None`
- `active_application(conn, uid, program_id) -> bool`
- `sync_program_hold(conn, user, uid, program_id) -> int` — `uid=None` 이면 그 프로그램의 BASE 칸 전부. 바뀐 칸 수 반환, 사건 `PROGRAM_SYNC` cause `('PROGRAM_APPLY', program_id)`
- `link_values(conn, uid, candidate, now) -> dict` — 키는 `roadmap_item` 열 이름(`title, link_kind, program_id, course_curi_num, course_term, course_state, eco_program_id, eco_topic_id, link_url, link_snapshot(dict, JSON 직렬화 완료), entry, expires_at`). 실물이 없으면 409 `LINK_TARGET_GONE`. 호출자가 `Jsonb()` 로 감싸 INSERT/UPDATE 한다
- `link_dto(row)`, `cell_dto(row)`(+`link`·`sources`)
- `linked_cells(conn, program_id)`(전체, 삭제 차단) · `auto_linked_cells(conn, program_id)`(AUTO, 편입 조건 잠금)

정합 함수(DB): `dc.reconcile_roadmap_links(p_source text, p_run_id text) RETURNS jsonb` — `p_source` = `'ACADEMIC'|'ECO'`, 반환 `{completed, reopened, held, released}`. held = 만료를 NULL 로(보류), released = 만료 날짜로 되돌림. 소유자만 실행(PUBLIC 회수).

### 3. Phase 1 로 넘긴 것(Phase 0 에서 만들지 않음)
- `sync_program_hold` **호출 배선**(`insert_application`·`change_selection`·`cancel_own`·`remove_applications`·`update_program`·`sync_rounds` 뒤) — Phase 1-A(`programs.py` 소유). 지금은 BASE PROGRAM 칸을 만드는 경로가 없어 동작 차이 없음.
- `nightly_sync.run_source` 의 정합 함수 호출 — Phase 1-A.
- `write_plan_body`·생성·웹조사·학생 체크 — Phase 1-A. 후보 API·ops·요청 — Phase 1-B.
- 15칸 단정 테스트 3곳(`test_roadmap.py:104·124·192`, `test_roadmap_generator.py:119`)은 **고치지 않았다** — Phase 0 은 생성 계약을 바꾸지 않아(여전히 축마다 5칸) 통과한다. 생성 계약을 바꾸는 Phase 1-A 가 고친다.

### 4. rev2 와 다르게 간 곳

1. **196 backfill 앞뒤 `SET CONSTRAINTS … IMMEDIATE/DEFERRED`** (기술 결함 수정). rev2 순서 그대로는 program 칸이 1행이라도 있는 DB 에서 `UPDATE … SET link_kind='PROGRAM'` 이 지연 제약 3개(`roadmap_item_shape` 트리거·`roadmap_item_slot` 유니크·`roadmap_item_entry_event_fk`)의 대기 이벤트를 남겨, 다음 `ALTER TABLE` 이 `cannot ALTER TABLE "roadmap_item" because it has pending trigger events` 로 실패한다(기존 회귀 DB 사본에서 재현). backfill 동안만 세 제약을 즉시 검사로 돌리고 되돌렸다. 순서·DDL 내용은 그대로다. 로컬(program 칸 78행)·서버 모두 이 경로를 탄다 — **팀장/Astra 확인 필요**.
2. `student_context` 의 학사 행은 `academic.dc_v_usr_inf` 대신 `academic.usr_inf`(= 원천 사본 ∪ 로컬 테스트 학생, `dc.student_login_source` 가 이미 쓰는 뷰) 위의 dc 뷰에서 읽는다 — 로그인 원천과 같은 행을 보려고. 원천 행은 동일하다.
8. 이수 판정(`finish_yn='Y'` 이고 성적 9·U 아님)은 앱이 성적 코드를 읽지 않도록 뷰 `dc.roadmap_student_course.passed` 로 옮겼다. `FAILED_GRADES` 상수는 없앴다(정합 함수는 같은 판정을 원천 표에서 한다).
3. IAP 후보 meta `applyStart` = **지금 창 또는 다음 창의 시작일**, `applyEnd` = 마지막 창의 마감일. rev2 「applyStart·applyEnd(마지막 창)」은 둘 다 마지막 창으로도 읽히는데, 그러면 1차가 열려 있고 2차가 남은 프로그램이 화면 규칙(`snapshot.applyStart > 오늘` = 예정)에서 「예정」으로 잘못 보인다. `upcoming` 판정과 일치시키려 이렇게 했다.
4. 이뤄드림 `ecoStatus`: 0005(졸업)는 rev2 매핑에 없어 `None` — 그 학생은 `target_status='*'` 토픽만 맞는다. `target_role` 의 `'*'` 은 「전체」로 받았다(업체 명세 개요 「* 는 전체 대상」).
5. 수강 중(ENROLLED) 후보에서도 교직 Q1·자유선택 L1 은 뺐다(§4 「후보에서 뺀다」를 모든 후보에 적용).
6. `link_values` 가 실물 재확인 실패 시 409 `LINK_TARGET_GONE` 을 던진다. 생성 경로(Phase 1-A)가 이 오류를 어떤 HTTP 상태로 낼지는 Phase 1-A 결정.
7. 정합 함수의 사건 `before_value/after_value` 는 행 전체 jsonb(`programs.sync_roadmap` 과 같은 형식). 성적 값은 칸 행에 없으므로 들어가지 않는다.

### 5. 의도적으로 고친 기존 테스트
- `test_roadmap.py::test_confirmation_requires_three_axes_of_five_base_cells` — CORE 6칸이 이제 범위 안(0~8)이라 422 를 기대할 수 없다. CORE 를 9칸(5+4)으로 만들어 거부를 보고, 지운 뒤 확정되는지 본다(같은 의도, 새 계약).

### 6. 실행한 명령과 결과
- 기준선(변경 전 트리): `backend/.venv/Scripts/python.exe scripts/run_regression.py` → **10 failed, 1064 passed, 2 skipped** (DB `dc_regression_20261203015542_1d837c_test`). 실패 집합(이전 세션 기록과 동일):
  `test_api::test_server_pagination_and_aggregates`, `test_boot_contract::test_student_portal_boots_while_the_plan_is_a_draft`, `test_boot_contract::test_student_type_is_one_answer_for_screen_and_server`, `test_counsel_history_menu::test_counsel_history_menu_keeps_existing_contract`, `test_development_roadmap::test_staff_requires_both_menu_and_student_scope`, `test_development_roadmap::test_out_of_scope_student_denied`, `test_diagnosis::test_result_access_and_precomputed_not_exposed`, `test_growth::test_portfolio_projection_has_no_shared_sample_data`, `test_retire_jiwoo::test_exact_fixture_retirement_preserves_other_students_and_masters`, `test_roadmap_generator::test_live_provider_creates_without_fixture_and_records_actual_inputs`
- 변경 후 1차(커밋 1647a8e, DB `dc_regression_20261203022829_8aaf08_test`): **10 failed, 1101 passed, 2 skipped** — 실패 집합 기준선과 동일.
- 변경 후 2차(⑨ 뷰 반영, DB `dc_regression_20261203023626_3846ea_test`, 196 포함 전 마이그레이션 + 시드): **10 failed, 1103 passed, 2 skipped** — 실패 집합 기준선과 **동일**, 통과 +39(새 시험 schema 12 · candidates 9 · common 18). 새 시험 3파일만(격리 `dreamcatch_p0_test` 재구축 후): 39 passed.
  - 중간 실행(`…022453_700087`)에서 2건 더 실패했고 고쳤다: ① `test_confirmation_requires_three_axes_of_five_base_cells` — 수집 뒤에 고쳐 반영 전 판이 돌았다(§5). ② `test_program_candidates_filters_and_order` — 다른 시험이 만든 **시작일 없는 비교과**에서 `active_start` 가 `-infinity` 가 되어 psycopg 가 변환하지 못했다 → `PROGRAM_WINDOWS_SQL` 에서 `NULLIF(…,'-infinity')`, 시험에 「시작일 없음」 사례 추가.
- 196 시험 적용(기존 회귀 DB 사본, `BEGIN … ROLLBACK`): 백필 3행 → 적용 성공, 정합 함수 ACADEMIC/ECO 0건.
- `npx.cmd tsc -b` → exit 0.
- `npm run docker:up`·`docker:migrate`·컨테이너 재빌드는 하지 않았다. 화면 검증(ego-browser)은 Phase 0 범위 밖(제목 입력 비활성은 연결 칸이 생기는 Phase 1 이후에만 보인다).

### 7. API 역할 읽기 경로 — 196 ⑨ (팀장 결정 2026-12-03, Astra 확인 대기)

**문제(해소됨)**: API 는 `DC_DB_USER=dc_app`(compose*.yaml)이고 `dc_app` 에는 `academic`·`eco` 스키마 USAGE 가 없다(186 경계). 첫 커밋(1647a8e)의 후보·`link_values` 는 원천 표를 직접 읽어 `SET ROLE dc_app` 에서 `permission denied for schema academic/eco` 였다(회귀는 `postgres` 로 돌아 못 잡음).

**조치**: 196 에 ⑨ 를 더했다 — 소유자(마이그레이션 실행 계정) 뷰 8개, 필요한 열만, SECURITY 옵션 없음, `GRANT SELECT … TO dc_app`(176·179·183·187 선례). 스키마 USAGE 는 주지 않았다. `roadmap_candidates.py`·`roadmap.link_values` 는 이제 `dc.*` 만 읽는다. 정합 함수(소유자 실행)는 원천 표를 그대로 읽는다.

재사용한 기존 뷰(이미 dc_app SELECT): `dc.student_login_source`(학년 `stu_schgr`·학적·`univ_cd`), `dc.academic_student_majors`(`student_uid, major_code, status_code`), `dc.academic_student_details`(`curri_year`).

| 새 뷰 | 원천 | 열 |
|---|---|---|
| `dc.roadmap_student_academic` | `academic.usr_inf`(학생 `user_ty_cd='0001'` 만) | `intg_uid, hakbu_cd, major_cd` |
| `dc.roadmap_lecture_open` | `academic.dc_v_lect_open_inf` | `year, smt, grad_div, curi_num, comdiv_cd, open_dept_cd, target_dept_cd, target_grade, open_stat, lect_goal` |
| `dc.roadmap_subject` | `academic.dc_v_subj_inf` | `curi_num, curi_nm, cdt_num, use_yn` |
| `dc.roadmap_curriculum` | `academic.dc_v_curri_inf` | `curri_year, dept_cd, grad_div, curi_num, rec_grade, req_yn` |
| `dc.roadmap_comdiv_code` | `academic.dc_v_code_inf`(`code_grp='COMDIV_CD'` 만) | `code, code_nm, use_yn, sort_no` |
| `dc.roadmap_student_course` | `academic.dc_v_stu_sugang_inf` | `intg_uid, year, smt, curi_num, comdiv_cd, finish_yn, passed`(= `finish_yn='Y'` 이고 성적 9·U 아님). **성적·평점 원값 없음** |
| `dc.roadmap_eco_topic` | `eco.vw_eco_roadmap_program_topic` | `program_id, topic_id, program_name, topic_name, category1, category2, signin_start_date, signin_end_date, application_url, essential_skills, status, is_public, is_deleted, target_grade, target_status, target_role` |
| `dc.roadmap_eco_application` | `eco.vw_eco_roadmap_application` | `student_id, program_id, topic_id, application_status, is_completed, completion_date` |

- 뷰는 단순 투영이라 조건이 원천으로 내려간다(인덱스 ⑦·`ix_dc_v_stu_sugang_inf_intg_uid` 그대로). 롤백: 8개 DROP VIEW(다른 객체가 참조하지 않음).
- 학생 범위 통제는 기존 뷰들과 같이 앱(`resolve_student`)이 한다 — 뷰 자체는 행 필터가 없다(176 뷰들과 같은 수준).
- 회귀 방지 시험: `test_roadmap_candidates.py::test_candidates_and_link_values_run_as_the_api_role` — 트랜잭션 안 `SET LOCAL ROLE dc_app` 으로 `student_context`·후보 3종(`exclude_plan=True`)·`link_values` 3종을 실행하고 `RESET ROLE`. `test_feature_code_reads_academic_and_eco_only_through_dc_views` — 모듈·`link_values` 소스에 `FROM/JOIN academic.`·`eco.` 가 없음을 확인.

### 8. 남은 제한
- 196 의 ④ backfill `SET CONSTRAINTS`(§4-1)와 ⑨ 뷰는 팀장 승인, **Astra 확인 대기**.
- `target_role` 의미(빈 값=학부·GRADUATE_ENROLLEE=대학원)는 업체 명세에 값 목록이 없어 분포로 추정했다(architecture-review 위험 7). 근거는 `roadmap_candidates.py` 상수 주석.
- 강의 후보 개설 조회 시간은 인덱스 ⑦ 적용 후 재측정이 필요하다(로컬 `dreamcatch` 미적용이라 측정 안 함).
- `enroll_program` 의 AUTO 위치가 `max+1` 이라 BASE 칸이 나중에 늘면(0035 add) 번호가 섞일 수 있다 — 0035 경로는 `renumber_axis` 를 부른다(§3-4).

## Phase 1-A — 생성·자동 완료·학생 체크 (Sol-A)

상태: **IMPLEMENTED_FOR_LEAD_REVIEW (Phase 1-A)** · 구현: Claude(Sol-A 대행, 팀장 지시 — 이전 구현자 중단분 이어받음) · 2026-12-03
작업 위치: worktree `agent-a84ee0b8d423f6d9a`(브랜치 `worktree-agent-a84ee0b8d423f6d9a`, 기준 `0f8d2a0`). 메인 체크아웃·로컬 `dreamcatch` DB 는 건드리지 않았다.
기준: work-order rev2 §5·§5-1·§5-2·§7·§9 Sol-A 열. 시작 조건: work-order rev2 팀장 승인(READY_FOR_SOL)·architecture-review ASTRA_APPROVED(조건부)·§10 후속 승인(팀장 전달), `.ai/db/GOLDEN_PATH.md` = READY 확인.
Phase 0 공통 함수 시그니처(§2)는 바꾸지 않았다. Sol-B 소유 함수·파일(`Operation`·`Patch`·`run_operations`·`edit_roadmap`·요청·`restore_edit`·편집 패널·`roadmapOverrides.ts`·요청 화면·`main.py`)은 만지지 않았다.
graft MCP·Atlas 는 이 세션에서 쓰지 않았다(호출자는 grep·원본으로 확인). 이 worktree 에는 dev 의 197(교과목·교육과정 인덱스, §10-3)이 없다 — 합칠 때 dev 기준으로 rebase 하면 들어온다(코드 의존 없음).

### 1. 바뀐 파일

| 파일 | 내용 |
|---|---|
| `backend/app/roadmap_generator.py` | 생성 파이프라인 전면 교체(§5): 입력 수집(학사 수강 이력 = 과목명·학기·이수구분·이수/수강중만, 누적 평점 1개) + 후보 A·B·C 전체 → `before_network`(commit) → 웹조사 → 발급 키(P/E/C/W) 투영·20,000자 상한·단계별 덜어 내기(RAG→교양 꼬리→전공 학습목표→공식 페이지, 422 없음) → 요청별 strict JSON 스키마(`enum`=발급 키, 빈 후보 `maxItems 0`) → LLM 1회(170s, `max_tokens 3000`, `temperature 0.2`) → 서버 검증(위반 = 502, 자르지 않음) → 산출물(연결 칸 = 후보, 성장활동 = 글 + 출처 URL). `development-template`·`fixture` = 결정적 선택(§5-7). `_source` 에 promptVersion `roadmap-v3-db-linked`·후보 수·발급 수·웹 건수·토큰·단계별 ms(학생 값·검색어·URL 없음), `_input` 에 키 대응표·웹 출처 |
| `backend/app/roadmap_web.py` (새) | 웹조사 동기 래퍼 `research_sync`(`asyncio.run`, 전체 벽시계 20s), 검색어 템플릿 ①②③, 질의별 ≤4건·중복 URL 제거·스니펫 250자, 공식 도메인(q-net·go.kr·ac.kr) 1페이지 1,500자, 모든 질의 실패 = `WebResearchFailed` |
| `backend/app/roadmap.py` (Sol-A 함수만) | `write_plan_body(conn, source, uid, suggestions, now)` — 연결 칸은 `link_values`(원천 제목·연결 열·스냅샷·만료/보류), 글 칸은 성장활동만, `source_refs`, 마지막에 `check_axis_rules`. `generate`·`regenerate` — `lock_link_parents`(고른 program 행 id 순 `FOR KEY SHARE`)를 칸을 지우거나 넣기 **전에**, `_asOf` = 후보 판정 시각. `BASE_CELLS` 삭제. 새 `check_item` 엔드포인트(§5-1) |
| `backend/app/programs.py` | `sync_program_hold` 배선: `insert_application`(신청·업로드)·`change_selection`(선발·탈락·선착순 자동 선발)·`cancel_own`·`remove_applications`, `update_program` 끝(공고·`sync_rounds` 뒤, `uid=None`) |
| `backend/scripts/nightly_sync.py` | 원천 공개 뒤 별도 문장(autocommit)으로 `dc.reconcile_roadmap_links(source, run_id)` — ACADEMIC 은 `ACADEMIC_UNLOCK` 전, dry-run 제외. 출력 줄에 건수만, 실패 시 `ROADMAP_RECONCILE FAILED <sqlstate>` + 종료 코드 1, `dc.source_sync_run` 은 그대로 |
| `shared/roadmapStore.ts` | `checkGrowthItem(studentId, itemId, done, expectedItemVersion)` — POST 후 계획 다시 읽기 |
| `src_v2/components/RoadmapAxisBoard.tsx`·`.css` | 연결 칸 한 줄: 종류 배지(비교과·강의·이뤄드림), 비교과 `예정`(snapshot.applyStart > 오늘)·신청기간·상세 링크(`programLink` prop), 강의 상태(수강 중·개설·개설 예정)·학기·이수구분, 이뤄드림 신청기간·신청 링크(새 창 `noopener noreferrer`), 성장활동 출처 링크, IAP 0칸 「지금 신청할 수 있는 비교과가 없습니다」. 칸이 버튼일 때(편집 화면)는 링크를 넣지 않는다(버튼 안 링크 금지). 새 prop 은 모두 선택(`programLink`·`onCheck`·`checkBusy`) — 기존 호출부 불변. 공유 CSS 는 `var(--x, 폴백)` |
| `src_v2/pages/growth/RoadmapStatus.tsx`·`.css` | 성장활동 글 칸 체크박스(`useAsyncAction` await + 실패 문구 `role="alert"`), 자동 완료 안내 문구, 비교과 상세 링크 `/program/:id` |
| `backend/tests/test_roadmap_generation_links.py` (새) | 함수 단위: 발급 키·줄 형식·학생 근거, 덜어 내기 순서·422 없음, 스키마 enum·maxItems·빈 후보, 검증 위반 14종(키 위조·예정 3·수강 중 3·이뤄드림 4·강의 9·CORE 합계 9·중복·묶음 교차·직무 변경·성장 0/6·출처 위조·제목 초과·추가 필드), 저장(원천 제목·연결 열·스냅샷·만료·보류·강의 만료 없음·이뤄드림 만료·출처), 저장 거부(글 IAP·성장 0·IAP 6·실물 없음), 웹 검색어(직무·기업·학과만, 숫자열 차단), 부분 실패·전체 실패·시간 초과, 수강 이력에 성적 없음, `generate_outcome` 한 벌(LLM 1회·`_source` 에 학생 값 없음), 웹 실패 = 502, **잠금 순서**(진행 중 신청이 program 행을 쥐면 생성이 기다렸다가 보류 반영, 두 연결·스레드) |
| `backend/tests/test_roadmap_student_check.py` (새) | 체크·해제·멱등(같은 키·이미 목표 상태)·버전 409·사건 COMPLETE/REOPEN(행위자=학생)·lock_version 불변, 교직원 403·다른 학생 404, 연결·AUTO·옛 글 칸 409, MANUAL 해제 409, DRAFT 409 |
| `backend/tests/test_roadmap_completion_sync.py` (새) | `sync_roadmap` 이 생성 칸 닫기/되돌림, 신청→보류·탈락→복원·대기→보류·삭제→복원(사건 4·version 5), 학생 취소→복원, 공고 마감 변경·2차 추가 → 만료 따라감, AUTO 칸은 마감 변경 409 유지, 정합 호출 순서(ACADEMIC 잠금 보유 중)·dry-run 미호출·실패 시 종료 코드 1 + 원천 기록 SUCCESS 유지 |
| `backend/tests/test_roadmap_generator.py` | API 경로로 다시 씀: local-rag(검토 지식 전송·없으면 502), live provider(연결 칸 제목=원천·출처·키 대응표·토큰·ms·멱등 재전송), 위반 9종 → 502/504 + 기존 계획 불변, 웹 전체 실패 → 502·모델 미호출, 검색어에 학번·이름 없음, LLM 대기 중 열린 트랜잭션 없음. `outcome()` 은 저장 형식(IAP·CORE 0칸 + 성장 3칸)으로 — `test_roadmap_generation_undo` 가 함께 씀 |
| `backend/tests/test_roadmap.py`·`test_development_roadmap.py` | 15칸 단정 → 새 계약(§3-4 범위·연결/글 구분) |

마이그레이션: **없음**(196 그대로, 197 은 dev 에 있음).

### 2. mock→API 매핑
- 칸 DTO 는 Phase 0 의 `link`·`sources` 그대로(기존 키 불변). 새 응답은 체크 1개: `POST /students/{id}/roadmap/items/{itemId}/check` → `{cell: cell_dto, progress, byAxis}`(work-order §5-1). TS 는 응답을 쓰지 않고 계획을 다시 읽는다(스토어 규약).

### 3. 실행한 명령과 결과
- 격리 DB `dreamcatch_pa_test` 를 매번 다시 만들어(`DROP … WITH (FORCE)` → `CREATE … OWNER dc_owner` → `app.migrate` → `app.seed`) 로드맵 시험 10파일: **133건 중 2 failed** — 둘 다 기준선 실패(`test_development_roadmap::test_staff_requires_both_menu_and_student_scope`·`test_out_of_scope_student_denied`).
- 전체 회귀 `scripts/run_regression.py`(DB `dc_regression_20261203055342_469fad_test`): **10 failed, 1145 passed, 2 skipped** — 실패 집합이 기준선(§6 Phase 0) 10건과 **동일**, 통과 +42(1103 → 1145).
  - `test_roadmap_generator::test_live_provider_creates_without_fixture_and_records_actual_inputs` 는 새 계약으로 고쳤지만(work-order §2 「15칸 단정」) 여전히 기준선 원인으로 실패한다 — 전체 회귀에서 앞선 시험이 changwon 의 재진단 주기를 열어 두어 생성이 409 `RETEST_COUNSEL_REQUIRED`. 단독·로드맵 묶음 실행에서는 통과한다. 시험 순서 의존이라 이 범위에서 고치지 않았다.
  - 중간 실행(`…054934_32c739`)에서 내 새 시험 2건이 순서 의존으로 실패해 고쳤다: local-rag 시험이 같은 changwon 상태에 걸림 → chaewon 으로, `generate_outcome` 시험의 비교과가 앞선 시험이 만든 공개 비교과 뒤로 밀려 상위 20개 발급 밖 → 유형 일치·이른 시작일로 1순위.
- `npx.cmd tsc -b` → exit 0.
- `npm run docker:up`·컨테이너 재빌드·메인 DB 마이그레이션은 하지 않았다(지시). 화면 검증(ego-browser)·로컬 생성 시간 측정은 하지 않았다 — 팀장 로컬 반영 후 §7 로컬 항목.

### 4. rev2 와 다르게 간 곳
1. **웹 검색어에 학년을 넣지 않는다.** rev2 는 「학년(숫자)」까지 허용했지만 검색 결과에 학년이 주는 이득이 없고 외부로 나가는 값을 줄인다. 학년 수준 판단은 LLM 입력의 학생 근거가 한다. 목표 직무가 비면 학과명으로 대신한다.
2. **5자리 이상 숫자열이 든 질의는 보내지 않는다**(`roadmap_web.DIGITS`). `safe_search_query` 는 9자리 이상만 막아 8자리 학번(예: 상담사가 기업 칸에 잘못 입력)이 통과한다. 걸린 질의만 버리고, 남는 질의가 없으면 전체 실패.
3. 생성 저장 중 고른 실물이 사라지면(LLM 대기 중 비교과 삭제 등) `link_values` 의 409 `LINK_TARGET_GONE` 을 그대로 낸다(트랜잭션 롤백 = 기존 계획 불변). 502 로 바꾸지 않았다 — 원인이 모델이 아니라 원천 변경이라.
4. `openai-compatible` 의 HTTP 시간 제한은 기존 설정 `roadmap_timeout_seconds`(기본 45, 상한 60)를 그대로 쓴다. 170s 는 local-rag 호출에만 걸었다(로컬·서버 기본 provider). 설정 상한을 올리는 것은 이 범위 밖이라 두었다.
5. 신청 경로(apply·cancel·selection)의 `sync_program_hold` 는 `LIFECYCLE_LOCK` 공유 잠금을 새로 잡지 않는다. 학사 동기화가 세션 잠금을 몇 분 쥐면 신청이 그동안 막히기 때문이다. 정합 함수는 COURSE·ECO 칸만, 개설 편입은 AUTO 칸만 만지고 보류는 BASE PROGRAM 칸만 만져 행이 겹치지 않는다. 순서는 program 행 잠금 → 칸(조건 4).
6. `build_input` 의 `trimmed` 는 실제로 덜어 낸 묶음만 순서대로 남긴다(원래 RAG 가 없으면 넣지 않는다).

### 5. BLOCKED_BY_WORK_ORDER
없음.

### 5-1. Sol-B 연결점 요청 반영(팀장 전달, 2026-12-03) — **반영함**
- `RoadmapAxisBoard` 칸 클릭 조건 `!cell.programId` → `cell.origin !== 'AUTO_PROGRAM'`. 개설 자동 편입(AUTO) 칸만 잠그고, 생성·선택으로 들어간 BASE 비교과 칸은 편집기에서 누를 수 있다. 고르기 모드는 지금처럼 모든 칸.
- 연결 배지는 저장 전 초안 칸(편집 패널이 후보를 고르자마자 `link` 만 넣은 칸)에서도 깨지지 않는다: 알 수 없는 `kind` 는 그리지 않고, `snapshot`·`courseState`·`term` 이 없으면 그 조각만 뺀다. 편집 화면에서는 칸이 버튼이라 링크(상세·신청·출처)는 넣지 않는다.

### 6. 팀장 로컬 확인 항목(§7 로컬)
- `npm run docker:up` 후 검증 학생 `20262324` 로 상담사 생성(local-rag): 3축 칸 수(IAP ≤5·CORE ≤8·GROWTH 1~5)·연결·출처, `dc.ai_run.source_ref.ms`(collect·web·llm)·`promptTokens`. **예상 생성 시간**: DB 수집 1~4초(197 미적용이면 강의 후보 2.6~3.4초가 더해진다) + 웹 ≤20초(보통 3~8초) + LLM — 입력 ≤20,000자(≈7~10k 토큰)·출력 ≤3,000 토큰이라 개발 GPU 기준 **약 40~120초**, 상한 190초(웹 20 + LLM 170, nginx 210 안). 5회 연속 생성의 502 비율을 기록.
- `20243003` 은 생성 게이트가 막히는지만.
- 학생 `/v2/roadmap/status`: 성장활동 체크·해제, 연결 칸 표시(배지·예정·학기·신청 링크), IAP 0칸 문구, 콘솔 오류 0·실패 요청 0. AI 라운지·내 성장·경력 기록이 5칸이 아닌 축에서 깨지지 않는지(코드상 5칸 가정 없음).
- 새벽 동기화 이미지 재빌드가 필요하다(`nightly_sync.py` 변경). 동기화 PG 계정이 정합 함수 소유자(postgres)여야 한다(PUBLIC 실행 권한 회수).

### 7. 남은 제한
- 보드의 칸 클릭 잠금은 AUTO 칸만으로 바꿨다(§5-1). 편집 패널(Sol-B 소유) 쪽 잠금 판정은 Sol-B 가 맞춘다.
- `src_admin/data/roadmap.ts` 의 주석 「15칸」은 Sol-B 범위 파일 근처라 고치지 않았다.
- 웹조사·LLM 의 실제 품질(검색 결과·추천 적합도)은 가짜로만 시험했다 — 로컬 실측 필요.

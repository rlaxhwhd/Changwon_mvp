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

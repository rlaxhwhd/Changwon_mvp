# 0035 implementation — 로드맵 선택형 편집·변경 요청 (Phase 1-B)

상태: **IMPLEMENTED_FOR_LEAD_REVIEW (Phase 1-B)** · 구현: Claude(Sol 대행, 팀장 지시 — 이전 구현자 중단분 이어받음) · 2026-12-03
기준: `.ai/handoff-db/0034-roadmap-db-sourced-axes/work-order.md` rev2 §6·§3-4·§3-5·§9 Sol-B 열, `architecture-review.md` ASTRA_APPROVED(조건부) rev2.
시작 조건: work-order rev2 §6 = READY_FOR_SOL(팀장 승인), 승인 revision rev2 = 현재 rev2, `.ai/db/GOLDEN_PATH.md` = READY. **DDL 없음**(196 ⑥ 의 요청 열 사용, 마이그레이션 번호 없음).
작업 위치: worktree `agent-a2c8d4c8df90cd124`(기준 0f8d2a0). graft MCP·Atlas 는 이 세션에 없음 — 호출자는 grep·원본으로 확인(`run_operations`·`apply_requests`·`create_request`·`request_dto`·`restore_edit`·`saveRoadmapOverride`·`addRoadmapRequest`·`RoadmapAxisBoard` 클릭 조건).

## 1. 바뀐 파일

| 파일 | 내용 |
|---|---|
| `backend/app/roadmap_selection.py` (새) | `GET /students/{id}/roadmap/candidates?kind=PROGRAM\|COURSE\|ECO_PROGRAM&q=&page=&pageSize=(≤50)` → `{items,totalCount,page,pageSize}`. 후보 = Phase 0 후보 함수 `exclude_plan=True` 그대로, `q`(제목 부분 일치)·페이지는 서버. 권한: 교직원 `require_plan_staff` + `resolve_student`(학생 범위), 학생 = 본인 + 확정 계획(409) + `program_gate` eligible(403). item = `{kind,ref,title,meta,rank}` + PROGRAM `upcoming` / COURSE `courseState`·`term` |
| `backend/app/main.py` | 라우터 등록 1줄(+import 1줄) |
| `backend/app/roadmap.py` (Sol-B 소유 함수만) | `LinkRef`; `Operation` 에 `addItem`·`removeItem`·`replaceItem` + `why`·`link` + 서버 전용 `_request_id`(PrivateAttr — 클라이언트가 못 보냄); `run_operations` 확장(아래 §2); `editItem` 이 `why` 도 고친다(편집 패널의 이유 입력이 저장되게); `NewRequest` 에 `op`(기본 TEXT)·`link`; `create_request` 선택형 검증·저장(`change_op`·`change_link`·`target_item_id`); `request_dto` + `op`·`link`; `request_operations`(승인 → op); `apply_requests` 에 선택형 미실행 거부 1블록; `restore_edit` 구조 변경 거부 1블록 |
| `backend/tests/test_roadmap_selection.py` (새) | 17건 — §4 |
| `shared/roadmapStore.ts` | `EditOperation` op 3종·`why`·`link`, `RoadmapLinkRef`·`RoadmapCandidateKind`, `RoadmapChangeRequest.op`·`link`, `ROADMAP_REQUEST_OP_LABEL`, `NewRoadmapRequest`, `applyRoadmapRequests`(계획 다시 읽고 `PATCH` 의 `requests` 로 승인), `queryRoadmapCandidates` |
| `shared/RoadmapCandidatePicker.tsx`·`.css` (새) | 공용 선택 창 — 종류 탭·검색·페이지(10건)·「학생 조건에 맞고 로드맵에 없는 항목만」 안내·빈 목록 문구·실패 표시. 두 SPA 공용이라 CSS 는 `var(--color-x, var(--admin-x, 고정값))` 폴백만, 새 색 없음. 560px 이하 1열 |
| `src_admin/data/roadmapOverrides.ts` | `DraftCell = RoadmapCell & {pick?}`; `saveRoadmapOverride` 가 삭제→수정·교체→순서→추가 순으로 `removeItem`·`replaceItem`·`editItem(why 포함, 연결 칸은 title 안 보냄)`·`reorderItems`·`addItem` 을 보낸다. AUTO 칸은 비교 대상에서 뺀다 |
| `src_admin/components/RoadmapEditorPanel.tsx` | IAP·핵심역량 「후보에서 추가」 → 선택 창, 칸 편집 모달에 「다른 항목으로 교체」(완료 칸 제외)·「칸 삭제」, 성장활동은 글 칸 추가·수정·삭제. 축별 최대 칸(5·8·5)이면 추가 버튼 비활성(최종 판정은 서버 422). **저장되지 않던 UI 제거**: 칸 「수행 여부」 선택(완료는 자동·학생 체크 — Q12), 축 「근거(rationale)」 입력(`setAxis` 가 저장하지 않음), 「계획이 없는 축 추가」(서버가 축 생성을 받지 않음). 편입(AUTO) 칸 판정을 `programId` → `origin==='AUTO_PROGRAM'` 으로 |
| `src_admin/data/roadmapRequests.ts` | `addRoadmapRequest` 입력 = `NewRoadmapRequest`, `applyRoadmapRequest` 추가, `ROADMAP_REQUEST_OP_LABEL` 재노출 |
| `src_admin/pages/RoadmapRequests.tsx` | 신청사항에 요청 종류 태그. 대기 건: 선택형 = 「승인(반영)」(서버가 그대로 실행), 글 요청 = 「편집기 반영」 링크 + 「반영 완료 표시」 아이콘. `useAsyncAction` 으로 await + 실패(409 STALE_REQUEST_TARGET 등) 표시, 실패 시 목록 다시 읽음 |
| `src_admin/index.css` | 요청함 표 처리 열 190→230px(min-width 1222→1262) 1규칙 |
| `src_v2/pages/roadmap/RoadmapRequest.tsx`·`.css` | 요청 종류 탭(바꾸기·추가·빼기·글로 요청). 바꾸기·빼기 = 보드에서 칸 1개(편입 칸·성장활동·완료 칸 교체는 안내 후 거부) → 바꾸기는 선택 창, 추가 = 영역(IAP·핵심역량) → 선택 창, 성장활동은 글 요청만(Q13). 사유 필수, 선택형 제목은 서버가 원천 제목으로 짓는다. 제출은 `useAsyncAction`(await + 실패 표시, 전송 중 비활성). 미정의였던 `.rr-error` 스타일 추가. 560px 이하 탭 2열 |

## 2. 서버 동작 요약

- **편집 ops**(`PATCH /students/{id}/roadmap`): 구조 op 가 하나라도 있으면 기존 잠금(`lifecycle → lock_plan`) 뒤 `lock_operation_parents` 가 **새 후보 program + 교체·삭제 대상 칸의 program** 을 Phase 0 `lock_link_parents`(id 순 `FOR KEY SHARE`)로 한 번에 잠근 다음 칸을 만진다.
  - `addItem`: GROWTH = 글 칸(`entry NONE`, 연결 열 NULL). IAP·CORE = `LINK_AXIS` 축 검사(422) → 후보(`exclude_plan=True`)에 있는 ref 만(아니면 409 `CANDIDATE_UNAVAILABLE`) → `link_values` 로 제목·연결 열·스냅샷·만료(§3-5 보류 포함) → INSERT(BASE·TODO) + 사건 `CREATE`. 같은 묶음 안 중복은 후보 풀에서 빼서 막는다.
  - `replaceItem`: 같은 행 갱신(id 유지·`version+1`), why·AI 제안 비움(우선순위·중요도·메모 유지), 사건 `REPLACE`. AUTO 409, 버전 불일치 409, GROWTH 422, 완료 칸 409.
  - `removeItem`: DELETE + 사건 `REMOVE`. AUTO 409, 버전 409.
  - 묶음 끝: 구조 op 가 있었으면 `check_axis_rules(created_ids=새 칸)` → 422, 그다음 건드린 축마다 `renumber_axis`. **글만 고친 편집에는 축 규칙을 걸지 않는다**(옛 5칸 로드맵 편집을 새 정책으로 막지 않음, Q10).
- **요청**(`POST …/roadmap-requests`): `op` 없으면 TEXT(기존과 같음). ADD/REPLACE/REMOVE 는 대상 칸(AUTO 409)·축 일치(422)·GROWTH 거부(422 `TEXT_ONLY_AXIS`)·완료 칸 교체 거부(409)·후보 자격(409 `CANDIDATE_UNAVAILABLE`)을 생성 시점에 검증. 제목이 없으면 「추가: …」「교체: A → B」「빼기: …」(원천 제목). `change_link = {kind, ref, title}`.
- **승인**: `PATCH …/roadmap` 의 `requests` 로 들어온 선택형 요청을 `request_operations` 가 op 로 바꿔 **같은 `run_operations`** 로 실행(칸 사건 cause = `ROADMAP_REQUEST`, 요청 id), 같은 트랜잭션에서 `apply_requests` 가 APPLIED. 승인 시점 재검증 실패(대상 칸 없음·AUTO, 후보 자격 상실, 지난 세대) = 409 `STALE_REQUEST_TARGET`(+`requestId`) — 반려 가능. TEXT 는 기존처럼 반영 표시만.
- **`apply_requests` 방어**: 선택형 요청이 이 트랜잭션에서 실행되지 않았으면(예: 재생성 경로) 409 `SELECTION_REQUEST_NOT_EXECUTED` — 실행 없이 「반영」이 되지 않게.
- **`restore_edit`**: 되돌릴 사건의 트랜잭션에 `CREATE`·`REMOVE`·`REPLACE` 칸 사건이 있으면 409 `RESTORE_UNSUPPORTED`(work-order §6 한계).
- **`request_dto`**: 기존 16키 불변 + `op`(옛 요청 NULL → `'TEXT'`)·`link`.

## 3. 실행한 명령과 결과

- 시험 DB: `dreamcatch_pb_test`(이미 있음) — `DC_DB_NAME=dreamcatch_pb_test DC_DB_USER=postgres DC_DB_PASSWORD_FILE=<main>\deploy\secrets\postgres_password_local`, worktree `backend` 에서 메인 체크아웃의 `.venv\Scripts\python.exe -m app.migrate`(196 까지 적용 상태 확인) 후 `-m pytest tests/test_roadmap_selection.py -q` → **17 passed**.
- 전체 회귀: worktree 에 `deploy/secrets`·`.venv` 가 없어 `scripts/run_regression.py` 와 같은 절차(새 `*_test` DB 생성 → migrate → seed → `pytest tests -q -ra`)를 비밀 경로만 메인 체크아웃으로 바꾼 사본으로 실행 → §3-1.
- `npx.cmd tsc -b` → **exit 0**(tsconfig.app·tsconfig.node 모두 빌드).
- 메인 `dreamcatch` DB 마이그레이션·`npm run docker:up`·이미지 재빌드는 하지 않았다(지시대로). **ego-browser 화면 검증은 하지 않았다** — work-order §9 대로 A 합류·로컬 반영(팀장 확인) 뒤에 한다.

### 3-1. 회귀 결과

- 최종(DB `dc_regression_20261203054612_7e2f13_test`): **10 failed, 1120 passed, 2 skipped** — 실패 집합이 기준선(0034 Phase 0 implementation §6)과 **동일**, 통과 1103 → 1120(+17 = 이 파일).
  `test_api::test_server_pagination_and_aggregates`, `test_boot_contract::test_student_portal_boots_while_the_plan_is_a_draft`, `test_boot_contract::test_student_type_is_one_answer_for_screen_and_server`, `test_counsel_history_menu::test_counsel_history_menu_keeps_existing_contract`, `test_development_roadmap::test_staff_requires_both_menu_and_student_scope`, `test_development_roadmap::test_out_of_scope_student_denied`, `test_diagnosis::test_result_access_and_precomputed_not_exposed`, `test_growth::test_portfolio_projection_has_no_shared_sample_data`, `test_retire_jiwoo::test_exact_fixture_retirement_preserves_other_students_and_masters`, `test_roadmap_generator::test_live_provider_creates_without_fixture_and_records_actual_inputs`
- 1차 실행(`…054145_4eddfa`)은 15 failed·32 errors·26 skipped 였다. ① 32 errors·추가 실패 4건·skip 24건은 **시험들이 `<저장소>/deploy/secrets/…` 를 하드코딩**하는데 worktree 에 그 (gitignore) 폴더가 없어서였다 — worktree `deploy/secrets` 에 메인 체크아웃 폴더로 가는 디렉터리 정션을 만들어 재실행했고 회귀 뒤 지웠다(값 복사·출력 없음, 커밋 대상 아님). ② `test_candidates_api_filters_pages_and_excludes_the_plan` 은 시드 DB 에 조건 맞는 비교과가 50건을 넘어 이 시험의 비교과가 1쪽에 없었다 — 시험 비교과 제목에 시험 태그를 넣고 `q=태그` 로 찾도록 시험을 고쳤다(제품 코드 변경 없음).

## 4. 시험(`backend/tests/test_roadmap_selection.py`, 17건)

후보 API 필터·페이지·검색·`exclude_plan`·JSON 키 / 후보 API 권한(학생 미확정 409·게이트 403·타 학생 404·메뉴 없는 교직원 403) / 종류별 add·replace·remove(제목=원천, 연결 열·스냅샷·만료, 번호 재부여, 사건 수) / 마감·중복·축 불일치 거부와 형식 오류(연결 칸 제목 위조·성장활동 후보·`_request_id` 위조 불가) / 축 규칙 422 6종(예정 3·IAP 6·수강 중 3·이뤄드림 4·CORE 9·GROWTH 0) / AUTO 보호와 AUTO 뒤 번호 / 연결 칸 제목 잠금·why 편집·성장활동 교체 거부 / 잠금 순서(칸을 만지기 전에 새 후보 + 교체 대상의 program 을 한 번에 id 순 `FOR KEY SHARE`) / 요청 생성·검증·승인 반영(같은 트랜잭션 APPLIED, 사건 cause)·확정 계획 모양 지연 검사 통과 / stale 409 두 종(마감·칸 소멸) 후 반려 / 실행 없는 반영 거부 / `restore_edit` 거부와 글 수정 되돌리기 유지.

## 5. 편차·판단(팀장 확인)

1. **`editItem` 이 `why` 도 저장한다**(`Operation.why` 추가). 편집 패널의 「이 칸이 필요한 이유」가 지금까지 버려졌다(§2 표 「편집」). §6 「버려지는 why UI 를 실제 ops 로 연결」의 구현이다 — 새 op 가 아니라 기존 `editItem` 의 열 1개.
2. **`apply_requests` 에 선택형 미실행 거부(409 `SELECTION_REQUEST_NOT_EXECUTED`)** — 재생성 등 `apply_requests` 만 부르는 경로가 선택형 요청을 실행 없이 APPLIED 로 바꾸지 않게. `regenerate` 의 호출부(Sol-A 소유)는 손대지 않았다 — 재생성과 함께 선택형 요청을 넘기면 이제 409 가 난다. 재생성 화면이 요청을 넘기는지 Sol-A 합류 때 확인 필요(지금 프론트는 재생성에 요청을 넘기지 않는다 — grep).
3. **교체 시 why 를 비운다**(op 의 `why` 가 있으면 그 값). 바뀐 항목의 이유가 아니라서. 우선순위·중요도·상담 메모는 유지.
4. **완료 칸 교체 거부**(편집·요청 모두 409) — 이행률 기록을 다른 항목으로 덮지 않게. 삭제는 허용(상담사 판단).
5. 요청 `change_link` 에 `title` 도 저장(요청함 표시용 스냅샷, CLAUDE.md 2조). 승인 때는 `kind`·`ref` 만 쓴다.
6. 편집 패널에서 **저장되지 않던 UI 3개를 걷어냈다**(수행 여부·근거·축 추가). 상담사 수동 완료(`set_completion`)는 프론트 호출자 0 그대로다 — 옛 IAP/CORE 글 칸 수동 완료 UI 가 필요하면 별건.
7. 학생 요청 화면 기본 탭은 「바꾸기」. 글 요청에서 칸을 여럿 고르면 지금처럼 사유 끝에 칸 제목을 붙이고, 하나면 `targetItemId` 로 보낸다.

## 6. Sol-A(보드 소유)에게 넘기는 연결점 — BLOCKED 아님

- **`RoadmapAxisBoard` 클릭 조건**(`src_v2/components/RoadmapAxisBoard.tsx:80`): 지금 `!cell.programId` 일 때만 `onCellClick` 을 붙인다. 0034 이후 선택·생성 BASE 비교과 칸도 `programId` 를 가져 편집기에서 누를 수 없게 된다. **`cell.origin !== 'AUTO_PROGRAM'` 으로 바꿔 주기를 요청**한다. 그동안 편집 패널은 보드에 넘기는 **표시용 사본에서만** BASE 칸의 `programId` 를 지워 우회했다(초안·저장 값은 그대로, 보드는 `programId` 를 클릭 판정에만 쓴다). 보드가 바뀌면 이 한 줄(`RoadmapEditorPanel.tsx` boardAxes 의 첫 `.map`)을 지운다.
- 편집 패널은 선택 직후 초안 칸에 `link`(후보 meta 를 snapshot 으로) 를 넣어 보드에 넘긴다 — 보드가 `link` 배지·학기·신청기간을 그리면 저장 전에도 같은 모양으로 보인다. 저장 뒤에는 서버 `cell_dto.link` 로 바뀐다.
- 학생 요청 화면은 보드 고르기 모드(`selectedIds`)를 그대로 쓴다 — 추가 prop 불필요.

## 7. 남은 제한

- 화면은 tsc 만 통과 — 렌더·네트워크(후보 API 호출 수·응답 시간·콘솔 오류) 측정은 로컬 반영 뒤 ego-browser 로(work-order §7, Phase 1 공통 마무리).
- 후보 API 는 호출마다 전체 후보를 계산한 뒤 자르고 검색한다(강의 후보 수백 건). 선택 창은 종류 전환·검색·페이지마다 1회 호출. 인덱스 ⑦ 적용 DB 에서 응답 시간 재측정 필요.
- `restore_edit` 은 구조 변경 수정을 되돌리지 못한다(409) — 설계상 한계(§6).
- 승인은 요청 1건씩(요청함 버튼). 여러 건을 한 번에 승인하는 UI 는 만들지 않았다(서버는 한 학생의 여러 요청을 한 번에 받는다).

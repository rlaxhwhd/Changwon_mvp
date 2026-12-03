# 0034 작업지시서 — 로드맵 3영역을 실제 DB 항목에 연결 (rev2 Astra 2026-12-03 · rev1 팀장 2026-12-03)

상태: **ASTRA_APPROVED(조건부) — rev2**. 판정·근거·남은 위험은 같은 폴더 `architecture-review.md`.
이 문서는 **1단계(0034: 생성·연결·자동 완료)** 구현 대상이고, §6 은 **2단계(0035: 선택형 편집·요청)** 의 데이터 계약이다.
〔rev2〕 §3 데이터 모델과 §4 후보 규칙은 **두 단계 모두를 전제로 확정**했다 — 0035 에 필요한 DDL(요청 열)도 196 에 넣어 **0035 는 마이그레이션 없이 코드만** 구현한다.
사용자는 "이 프로젝트에서 제일제일 중요한 것"이라고 했다.

〔rev2〕 표기 규칙: 바뀐 곳에 〔rev2〕를 붙였다. 표기 없는 문장은 rev1 그대로다. §1 사용자 확정은 바꾸지 않았다.

## 1. 사용자 지시 (원문 요지, 2026-12-03) · 그릴링 확정 Q1~Q15

> 로드맵의 3영역 1. IAP실행 — 실제 DB에 등록된 비교과 프로그램. '예정'이어도 되는데 2개를 넘어선 안돼. 학생 조건에 맞아 신청할 수 있는 것. 이뤄드림 비교과 제외.
> 2. 핵심역량 수행 — 본인 학과·부전공·로드맵 직무에 적절한 강의 추천. 3월 이후 시작하니 이미 듣고 있는 강의도 일부(최대 2칸). 교양도 된다(컴공→게임기획이면 의사소통·마케팅·경영). 이뤄드림 비교과도 적절하면(4학년=취업캠프·자격증·스펙, 저학년=멘토·멘티).
> 3. 내 성장활동 — 핵심. 개인·학사 등 모든 정보로 직무 취업에 필요한 역량 추천(고학년=토익·자격증·NCS, 클라우드=AWS 자격증, 세무사=전문직 시험만이면 1~3칸). 직무지식그래프는 나중에, 지금은 LLM 웹서칭과 LLM만.

| Q | 확정 |
|---|---|
| 1 | IAP: 「예정」(신청 시작 전)은 **최대 2칸**, IAP 전체 **최대 5칸** |
| 2 | 조건 맞는 비교과가 적으면 **있는 만큼만**, 0이면 안내 문구(LLM 텍스트로 채우지 않음) |
| 3 | IAP 후보 = 대상 학년·학적 + 신청중/예정(마감 전) + 미신청. 진단유형(`care_types`)은 **순서에만** 반영. LLM 은 후보 안에서만 고르고 서버가 ID 검증 |
| 4 | **IAP 칸 = 실제 프로그램 연결** → 수료 자동 완료, 미신청 마감 시 사라짐. **수정·요청도 DB 에서 고르는 방식**(코드관리처럼) — 그래야 이행률이 잡힌다 (2단계) |
| 5 | 강의 = **이번 학기 + 다음 학기** 개설강좌. 다음 학기 자료가 없으면 **작년 같은 학기 개설 과목 = 「개설 예정」** |
| 6 | 핵심역량 **최대 8칸**, 수강 중 강의 **≤2**, 이뤄드림 **≤3**, 교양 최소·최대 없음(적절하면), 이수한 과목 제외, 모자라면 8칸 미만 허용 |
| 7 | 이뤄드림 = 「접수중」·「신청/운영중」 + 미신청. **신청 링크가 있으면 붙인다** |
| 8 | 성장활동 = LLM 이 **1~5칸** 결정, **매번 웹검색**(직무 필수 자격·시험·일정), 출처 링크를 칸 설명에. 검색어에 개인정보 금지 |
| 9 | 생성 일부 실패 = **전체 실패**, 기존 로드맵 유지 |
| 10 | 기존 로드맵은 그대로, **새 생성·재생성부터** 적용 |
| 11 | (2단계) 관리자 = IAP·핵심역량은 선택 창에서 추가·교체·삭제, 후보는 **학생 조건 맞는 것만**. 성장활동은 글로 추가·수정·삭제 |
| 12 | 자동 완료: 비교과=수료, 강의=이수(F 제외), 이뤄드림=이수완료. **성장활동 완료는 학생 본인이 체크**(상담사는 보기만). 연결 칸은 손 완료 금지 |
| 13 | (2단계) 학생 요청 = 같은 선택 창(바꿔/추가/빼) + 사유, 승인 시 그대로 반영. 성장활동 요청은 **우선 글**(자격증·어학 목록 선택은 나중) |
| 14 | 듣지 않은 강의 칸은 **학기가 지나도 남김** |
| 15 | 비교과 개설 자동 편입(`AUTO_PROGRAM`)은 **칸 수 제한과 무관**, 지금처럼 |

## 2. 확인한 사실

| 항목 | 사실 | 근거 |
|---|---|---|
| 생성 계약 | `Outcome` = 3축 × **정확히 5칸** 텍스트(title·priority·importance·why). `write_plan_body` 는 `programId`·DONE 을 **거부**한다. provider 4종: `local-rag`(로컬 Docker 기본, `compose.ai.yaml` `DC_ROADMAP_PROVIDER`), `openai-compatible`, `development-template`, `fixture` | `roadmap_generator.py:17-56,157-260`, `roadmap.py:455-476` |
| 5칸 고정 위치 | `BASE_CELLS=5`(`roadmap.py:43`) · 생성 검증(:461) · 확정 검사(:905) · AUTO 칸 위치 `max(position) or 5 +1`(:1303) · **DB 지연 트리거 `dc.roadmap_shape_valid`** — CONFIRMED 계획은 축 3개·축마다 `origin_code='BASE'` **정확히 5칸**(`024_roadmap_operations.sql:308-330`). 프론트는 5칸을 가정하지 않는다(`BASE_CELLS_PER_AXIS` 미사용). 〔rev2〕 테스트 3곳이 15칸을 단정한다(`test_roadmap.py:124,192`, `test_roadmap_generator.py:119`) — 새 계약으로 고친다(기존 실패 4건과 별개) | Explore 조사, grep |
| 생존·만료 | `dc.roadmap_item_alive(status,entry,expires_at,as_of)` = DONE or entry<>'RECOMMEND' or expires null or now<expires (IMMUTABLE). AUTO 칸 RECOMMEND 는 **신청했어도** 마감 다음 날 사라진다(현행). 〔rev2〕 단, `sync_roadmap` 은 alive 와 무관하게 program_id 일치 칸을 닫고, DONE 은 alive 이므로 **만료된 칸도 수료 시 DONE 으로 다시 보인다** — 만료 해제는 「수료로 닫기」가 아니라 **참여 중 표시·이행률 분모** 문제다 | `024:275`, `programs.py:1081` |
| 재생성 | 구세대 칸 전부 DELETE(AUTO 포함), 스냅샷에만 남김 | `roadmap.py` regenerate |
| 〔rev2〕 생성 되돌리기 | `undo_generation` 은 `generation_undo.items`(행 전체 jsonb)를 **명시한 열 목록**으로 `jsonb_populate_record` 복원한다(`roadmap.py:734`). 새 열을 목록에 넣지 않으면 연결이 사라지고, **196 이전에 저장된 undo** 의 program 칸은 `link_kind` 가 없어 새 CHECK 에 걸린다 | `roadmap.py:691-749` |
| 비교과 완료 | `programs.sync_roadmap(conn,user,uid,program_id,completed)` — `program_id` 일치 칸 전부를 DONE(`PROGRAM_OUTCOME`)/TODO 로. origin 무관 → 생성 칸도 program_id 만 있으면 그대로 닫힌다 | `programs.py:1081` |
| 〔rev2〕 신청 행 | `dc.program_apply` PK = `(program_id, student_uid)`. `apply()` 는 **취소된 행이 있어도** 「이미 신청」 409 → **취소한 학생은 재신청 불가**. 신청 상태 변경 경로 = `insert_application`(apply·엑셀 업로드) · `change_selection`(선발·선착순·업로드) · `cancel_own` · `remove_applications` | `programs.py:945-1060,1305-1336` |
| 〔rev2〕 프로그램 편입 조건 잠금 | `update_program` 은 `linked_cells`(program_id 가 있는 **모든** 칸) 이 있으면 `roadmap_entry`·`care_types`·`apply_end` 변경을 409 로 막는다. 생성 칸이 program_id 를 갖게 되면 **생성에 뽑힌 모든 비교과의 마감 연장이 막힌다**. `delete_program` 도 같은 수로 막는다. 차수(`dc.program_round`, 2차~)는 각자 신청기간을 갖고 `sync_rounds` 로 바뀌는데 잠금 대상이 아니다 | `programs.py:717-808`, `\d dc.program_round` |
| 〔rev2〕 자동 편입 중복 | `enroll_program` 의 대상 조건은 「AUTO 칸 없음」뿐 — 생성 칸이 같은 program 을 가진 학생에게 프로그램 수정 시 AUTO 칸이 하나 더 붙는다 | `roadmap.py:1286-1293` |
| 손 완료 | `POST …/items/{id}/completion` 상담사 전용, program 칸 거부. **프론트 호출자 0**(완료 UI 없음) | `roadmap.py:931`, Explore |
| 편집 | ops = `setAxis`·`editItem`(제목·중요도·메모)·`reorderItems` 뿐. 편집 패널의 칸 추가·삭제·why·상태 변경은 **보내지지 않고 버려진다**. 〔rev2〕 `reorderItems` 는 BASE 칸에 1..n 을 다시 매기므로 AUTO 칸(뒤 번호)과 자리 충돌이 날 수 있다 — 칸 추가·삭제가 생기면 축 번호를 BASE→AUTO 순으로 다시 매기는 공통 함수가 필요하다 | `roadmap.py:758-833`, `RoadmapEditorPanel.tsx:189,198,377` |
| 요청 | `NewRequest{title,reason,axis,targetItemId}` 글. 프론트는 `targetItemId` 를 안 보낸다. 승인 반영(`Patch.requests`→`apply_requests`)은 **프론트 호출 없음**, 반려만 있다 | `roadmap.py:1109`, Explore |
| 코드표 | `ROADMAP_ITEM_ORIGIN` = BASE·AUTO_PROGRAM / `ROADMAP_COMPLETION_SOURCE` = LEGACY·MANUAL·PROGRAM_OUTCOME / `ROADMAP_ENTRY` = NONE·RECOMMEND·REQUIRED. 〔rev2〕 code_group sort_order 85~87 비어 있음 | `dc.code_item` |
| 〔rev2〕 이벤트 행위자 | `roadmap_item_event_shape`: schema_version≠1 이면 `actor_uid NOT NULL`. `roadmap_event_actor`: IMPORT 외 actor 필수. 동기화에는 사람이 없다 | `\d dc.roadmap_item_event`, `024:132` |
| 드림캐치 비교과 | `dc.program` 로컬 8건(모두 RECRUITING, 7건 마감 지남). 조건 열 `target_grades text[]`('1'~'4', 빈 배열=전체), `target_statuses text[]`(`PROGRAM_TARGET_STATUS` = ENROLLED 재학·LEAVE 휴학·GRADUATED_COMPLETED 졸업및수료), `care_types`, 기간 `apply_start/apply_end`(+time), 〔rev2〕 공개 시각 `notice_at`(학생에게 그 전엔 404), 차수 `dc.program_round`. 학과 조건 없음. 신청 `dc.program_apply(program_id,student_uid,cancelled_at,selection_code,outcome_code…)`. 〔rev2〕 학생 목록의 「맞춤」 필터(`programs.py:268-281`)가 유형·학년·모집중·차수 포함 마감을 이미 판정한다(학년은 `dc.student.grade`) | `\d dc.program` |
| 개설강좌 | `academic.dc_v_lect_open_inf(year,smt,grad_div,curi_num,course_cls,open_dept_cd,comdiv_cd,prof_id,target_dept_cd(목록 문자열),target_grade,open_stat,lect_goal)` — 160,072행 67MB. 학부 2026-1 1,766·2026-2 1,754행(분반), 계절 smt 3·4(코드표 SMT: 1·2학기, 3 하계, 4 동계). **2027-1 없음**. `open_stat` 01 예정·02 확정·03 폐강 — 〔rev2〕 **2026-2 는 학기 중인데도 전부 01** → `open_stat` 으로 확정/예정을 가르지 않는다(03 만 제외). 〔rev2〕 **인덱스 없음**(rev1 「`(year,smt,…)` 있음」은 틀림) — 후보 조회는 병렬 seq scan 35~70ms | 집계·`\di academic.*`·EXPLAIN |
| 〔rev2〕 대상 학년·학과 | `target_grade` = 4자리 비트 `'0010'`(왼쪽=1학년; 교과과정 `rec_grade` 와 대조해 확인) 또는 `'1,1,1,1'` 두 형식. `target_dept_cd` = 쉼표 목록(학과·전공 코드). **학생 소속 매칭**: `open_dept_cd ∈ {hakbu_cd, major_cd}` 만 쓰면 재학 학부생 25% 가 전공 강의 0건, `target_dept_cd` 목록 포함까지 쓰면 **100%** 매칭 | 집계 |
| 교과과정 | `academic.dc_v_curri_inf(curri_year,dept_cd,grad_div,curi_num,comdiv_cd,rec_grade,rec_smt,req_yn)` · 과목 `dc_v_subj_inf(curi_num,curi_nm,cdt_num,own_dept_cd,comdiv_cd,use_yn)` — 〔rev2〕 `curi_num` 전역 유일(34,193), 개설과목은 모두 과목표에 있음 | `\d`·집계 |
| 이수구분 | `dc_v_code_inf code_grp='COMDIV_CD'` 104개 — 2026 학부 실사용: 전공 I1(609)·J1(1,592)·c1·a1·e1·f1·Q1 교직·L1 자유선택, 교양 숫자코드 10·14·16·17·19·62·63·64·66·71·72(학기당 학부 교양 ≈170과목, 두 학기 합 ≈256) | 코드표·집계 |
| 부·복수전공 | `dc_v_usr_major_inf(intg_uid,major_type,major_cd,major_stat,curri_year)` — MAJOR_TYPE 1 복수·2 부·3/5 융합·4 연계·6 MD·7 USG·8 나노·9 학생설계. 〔rev2〕 MAJOR_STAT 01 승인·02 이수중·03 이수완료·04 취소·05 포기·06 실패, **NULL 다수(복수 681·부 772)**. 활성(01·02) `major_cd` 중 `open_dept_cd` 매칭 45/125, `target_dept_cd` 매칭 67/125 | 코드표·집계 |
| 〔rev2〕 학생 학년·학적 | 학년 = `stu_schgr`('1'~'5', `student_contact.ACADEMIC_GRADE`). **`dc_v_usr_inf.grade` 는 평점(GPA)이다** — 학년으로 쓰지 않는다. 학적 `hofc_sta_cd` 0001 재학·0002 휴학·0003 수료·0005 졸업(`STUDENT_ENROLLED` 상수) | `student_contact.py:6-10`, 집계 |
| 수강 | `academic.dc_v_stu_sugang_inf(intg_uid,year,smt,grad_div,curi_num,course_cls,comdiv_cd,grade,gpa,get_cdt,finish_yn,chk_recuri)` 1,208,458행, 인덱스 `(intg_uid)`. 2026-2 는 `finish_yn` **NULL**(=수강 중). 성적 코드 1~8 A+~D0, **9=F**, S/U. 〔rev2〕 `finish_yn='Y'` 행에 F·U 는 0건(F 는 'N') — 이수 판정 = `finish_yn='Y'`(성적 9·U 제외는 방어 조건으로 유지). **daily 동기화는 수강 뷰를 빼고 weekly 만 갱신한다.** **생성기는 지금 `dc.student_course`(fixture 전용, FK dc.student) 를 읽는다** — 학사 학생은 비어 있다 | 집계·`roadmap_generator.py:134`·`nightly_sync.py` |
| 이뤄드림 | `eco.vw_eco_roadmap_program_topic`(PK program_id,topic_id) 348행·200프로그램 — status 10종(신청/운영중 16·접수중 9·마감완료 133…, 현재 열린 토픽 23), `target_grade`('*' 314, 그 밖 `'1,2'` 등), 〔rev2〕 `target_status`('*'·`ENROLLEE`·`ABSENCE`·`COMPLETE`·`GRADUATE_DELAY` 목록), `target_role`(빈 값 231·`GRADUATE_ENROLLEE` 48·`PROFESSOR,EMPLOYEE` 등 — 교직원 전용 토픽이 있다), `signin_start/end_date`(timestamp, KST), `application_url`(**339/348 빈 값**), `is_public`·`is_deleted`('TRUE'/'FALSE'), category1/2, essential_skills. 〔rev2〕 **다중 토픽 프로그램 33개 중 18개는 토픽마다 신청기간이 다르고 4개는 상태가 다르다** → 연결은 토픽 단위. `eco.vw_eco_roadmap_application(application_id, student_id=학번=intg_uid, program_id, topic_id NOT NULL, application_status 참여승인·승인보류·승인대기, is_completed 'TRUE'/'FALSE', completion_date)` 20,405행. eco program_id ↔ dc.program 매핑 없음(별개) | `186`, `sync_eco_competency.py`, 집계 |
| 새벽 동기화 | `nightly_sync.run_source` ACADEMIC → ECO. 각 publish 트랜잭션 안 `on_publish` 훅(`sync_academic.py:512`, `sync_eco_competency.py:554`). 〔rev2〕 학사 동기화는 **세션 advisory lock 480093 을 시작부터 끝까지** 쥔다(`sync_academic.py:272`, `nightly_sync.py:33`) — **`roadmap.LIFECYCLE_LOCK` 과 같은 키**라 그동안 로드맵 쓰기(공유 잠금)가 모두 기다린다. 동기화 이미지(`deploy/Dockerfile.sync`)에는 스크립트 3개만 있고 `backend/app` 이 없다 | Explore, 원본 |
| 웹검색 | `chatbot_web.search_web(query)`(async, ≤4건 {url,title,snippet}, SearXNG, `safe_search_query` 가 이메일·전화·학번 패턴 거부, 자격 일정이면 q-net 우선, 〔rev2〕 결과 0건이면 `WebToolError`) · `fetch_public_page(url)`(async, SSRF 차단, ≤3400자). sync 래퍼 없음(`rag.retrieve_sync` 선례) | `chatbot_web.py:121,182` |
| 〔rev2〕 시간 예산 | 운영 nginx `proxy_read_timeout 210s`(로드맵 생성용, `deploy/frontend/company.conf.template:61`). `dc_app` `statement_timeout 15s`·`idle_in_transaction 30s`(`deploy/bootstrap.db.sql`). local-rag 호출 180s·`max_tokens 3000`·입력 16,000자 초과 시 422 | 원본 |
| 마이그레이션 번호 | 마지막 195. 이번 = **196** | `backend/migrations/` |

## 3. 데이터 모델 (마이그레이션 196) 〔rev2 확정〕

〔rev2〕 **단일 테이블 열**로 둔다(별도 link 테이블 기각). 칸과 연결은 1:1 이고 생명주기(생성·재생성 DELETE·undo 복원·스냅샷)가 같다. 별도 테이블이면 재생성·undo·스냅샷·`cell_dto` 가 모두 조인·이중 쓰기가 되고, 종류별 키 정합성(CHECK)을 행 하나에서 걸 수 없다.

### 3-1. 196 DDL 초안 (Sol 이 이 내용 그대로 파일로 만든다 — 순서 중요)

```sql
-- 196_roadmap_linked_cells.sql — 0034(생성·연결·자동 완료)·0035(선택형 편집·요청) 공통 데이터 모델.
-- 승인: .ai/handoff-db/0034-roadmap-db-sourced-axes/ work-order rev2 §3, architecture-review ASTRA_APPROVED(조건부).
-- 추가 전용. 기존 행은 program_id 가 있는 칸에 link_kind='PROGRAM' 만 채운다(뜻 변화 없음 → 이벤트 없음).
-- 롤백은 architecture-review §5-3(새 마이그레이션, 앱 먼저).
DO $$ BEGIN
  -- 학사 동기화(세션 잠금)·로드맵 쓰기(LIFECYCLE_LOCK 공유 잠금)와 같은 키. 겹치면 즉시 실패(193 과 같은 규약).
  IF NOT pg_try_advisory_xact_lock(480093) THEN
    RAISE EXCEPTION '196: lock 480093 is busy (academic sync or a roadmap write); rerun when idle';
  END IF;
END $$;

-- ① 코드(CLAUDE.md 4조 — 코드+라벨)
INSERT INTO dc.code_group(group_code,label,managed_by,fixed_codes,sort_order) VALUES
 ('ROADMAP_LINK_KIND','로드맵 칸 연결 종류','STRUCTURAL',true,85),
 ('ROADMAP_COURSE_STATE','로드맵 강의 칸 개설 상태','STRUCTURAL',true,86),
 ('ROADMAP_REQUEST_OP','로드맵 변경요청 종류','STRUCTURAL',true,87);
INSERT INTO dc.code_item(group_code,code,label,sort_order) VALUES
 ('ROADMAP_LINK_KIND','PROGRAM','비교과',0),
 ('ROADMAP_LINK_KIND','COURSE','강의',1),
 ('ROADMAP_LINK_KIND','ECO_PROGRAM','이뤄드림',2),
 ('ROADMAP_COURSE_STATE','ENROLLED','수강 중',0),
 ('ROADMAP_COURSE_STATE','OPEN','개설',1),
 ('ROADMAP_COURSE_STATE','PLANNED','개설 예정',2),
 ('ROADMAP_COMPLETION_SOURCE','COURSE_PASSED','학사 이수',3),
 ('ROADMAP_COMPLETION_SOURCE','ECO_COMPLETED','이뤄드림 이수',4),
 ('ROADMAP_COMPLETION_SOURCE','STUDENT_CHECK','학생 본인 체크',5),
 ('ROADMAP_REQUEST_OP','ADD','추가',0),
 ('ROADMAP_REQUEST_OP','REPLACE','교체',1),
 ('ROADMAP_REQUEST_OP','REMOVE','삭제',2),
 ('ROADMAP_REQUEST_OP','TEXT','글 요청',3);

-- ② 확정 계획 모양: 축별 BASE 칸 수 범위(IAP 0~5 · CORE 0~8 · GROWTH 1~5). 옛 5칸 계획은 범위 안.
--    아래 backfill UPDATE 가 트리거를 부르므로 함수를 먼저 바꾼다.
CREATE OR REPLACE FUNCTION dc.roadmap_shape_valid() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE uid text;
BEGIN
  IF TG_OP='DELETE' THEN uid := OLD.student_uid; ELSE uid := NEW.student_uid; END IF;
  IF NOT EXISTS(SELECT 1 FROM dc.roadmap WHERE student_uid=uid AND status_code='CONFIRMED') THEN
    RETURN NULL;
  END IF;
  IF (SELECT count(*) FROM dc.roadmap_axis WHERE student_uid=uid)<>3 THEN
    RAISE EXCEPTION '확정된 로드맵은 3축이어야 합니다.' USING ERRCODE='23514';
  END IF;
  IF EXISTS(SELECT 1 FROM dc.roadmap_axis a
      CROSS JOIN LATERAL (SELECT count(*) AS n FROM dc.roadmap_item i
        WHERE i.student_uid=uid AND i.axis=a.axis AND i.origin_code='BASE') c
      WHERE a.student_uid=uid
        AND c.n NOT BETWEEN (CASE a.axis WHEN 'GROWTH' THEN 1 ELSE 0 END)
                        AND (CASE a.axis WHEN 'CORE' THEN 8 ELSE 5 END)) THEN
    RAISE EXCEPTION '확정된 로드맵의 축별 기본 칸 수는 IAP 0~5, 핵심역량 0~8, 성장활동 1~5칸입니다.'
      USING ERRCODE='23514';
  END IF;
  RETURN NULL;
END $$;

-- ③ 칸 연결 열. 제목은 생성 시점 스냅샷(CLAUDE.md 2조), 정본은 원천.
ALTER TABLE dc.roadmap_item
 ADD COLUMN link_kind text,
 ADD COLUMN link_group text GENERATED ALWAYS AS ('ROADMAP_LINK_KIND') STORED,
 ADD COLUMN course_curi_num text,
 ADD COLUMN course_term text,                       -- 'YYYY-1' | 'YYYY-2' (정규 학기만)
 ADD COLUMN course_state text,
 ADD COLUMN course_state_group text GENERATED ALWAYS AS ('ROADMAP_COURSE_STATE') STORED,
 ADD COLUMN eco_program_id bigint,
 ADD COLUMN eco_topic_id bigint,
 ADD COLUMN link_url text,                          -- 이뤄드림 application_url(http/https)만
 ADD COLUMN link_snapshot jsonb,                    -- 표시용 스냅샷. 판정에 쓰지 않는다
 ADD COLUMN source_refs jsonb;                      -- 성장활동 웹 출처 [{url,title}] 1~3

UPDATE dc.roadmap_item SET link_kind='PROGRAM' WHERE program_id IS NOT NULL;

ALTER TABLE dc.roadmap_item
 ADD CONSTRAINT roadmap_item_link_kind_fk FOREIGN KEY(link_group,link_kind) REFERENCES dc.code_item(group_code,code),
 ADD CONSTRAINT roadmap_item_course_state_fk FOREIGN KEY(course_state_group,course_state)
   REFERENCES dc.code_item(group_code,code),
 -- 종류별 키 필수 · 다른 종류 키 NULL. program_id 가 있으면 반드시 PROGRAM 이다(AUTO 칸 포함).
 ADD CONSTRAINT roadmap_item_link_keys CHECK (CASE link_kind
   WHEN 'PROGRAM' THEN program_id IS NOT NULL AND course_curi_num IS NULL AND course_term IS NULL
     AND course_state IS NULL AND eco_program_id IS NULL AND eco_topic_id IS NULL AND link_url IS NULL
   WHEN 'COURSE' THEN course_curi_num IS NOT NULL AND course_term IS NOT NULL
     AND course_term ~ '^[0-9]{4}-[12]$' AND course_state IS NOT NULL
     AND program_id IS NULL AND eco_program_id IS NULL AND eco_topic_id IS NULL AND link_url IS NULL
   WHEN 'ECO_PROGRAM' THEN eco_program_id IS NOT NULL AND eco_topic_id IS NOT NULL AND program_id IS NULL
     AND course_curi_num IS NULL AND course_term IS NULL AND course_state IS NULL
     AND (link_url IS NULL OR (link_url ~ '^https?://' AND length(link_url) <= 2048))
   ELSE program_id IS NULL AND course_curi_num IS NULL AND course_term IS NULL AND course_state IS NULL
     AND eco_program_id IS NULL AND eco_topic_id IS NULL AND link_url IS NULL AND link_snapshot IS NULL
 END),
 ADD CONSTRAINT roadmap_item_link_axis CHECK (link_kind IS NULL
   OR (link_kind='PROGRAM' AND axis='IAP') OR (link_kind IN ('COURSE','ECO_PROGRAM') AND axis='CORE')),
 -- 강의 칸은 만료가 없다(Q14).
 ADD CONSTRAINT roadmap_item_course_entry CHECK (link_kind IS DISTINCT FROM 'COURSE'
   OR (entry='NONE' AND expires_at IS NULL)),
 ADD CONSTRAINT roadmap_item_link_snapshot CHECK (link_snapshot IS NULL OR jsonb_typeof(link_snapshot)='object'),
 ADD CONSTRAINT roadmap_item_source_refs CHECK (source_refs IS NULL OR (axis='GROWTH' AND link_kind IS NULL
   AND jsonb_typeof(source_refs)='array' AND jsonb_array_length(source_refs) BETWEEN 1 AND 3));

-- ④ 같은 학생(=같은 계획, 학생당 계획 1벌)·같은 실물 중복 금지. AUTO 와 생성 칸 사이도 막는다.
--    기존 roadmap_item_auto_program 은 이것에 포함되지만 지우지 않는다(외과적 변경).
CREATE UNIQUE INDEX roadmap_item_program_once ON dc.roadmap_item(student_uid,program_id)
 WHERE program_id IS NOT NULL;
CREATE UNIQUE INDEX roadmap_item_course_once ON dc.roadmap_item(student_uid,course_curi_num)
 WHERE link_kind='COURSE';
CREATE UNIQUE INDEX roadmap_item_eco_once ON dc.roadmap_item(student_uid,eco_program_id,eco_topic_id)
 WHERE link_kind='ECO_PROGRAM';

-- ⑤ 동기화 자동 완료·보류 사건은 사람이 없다 — 시스템 계정을 만들지 않고(DB.md §3-4) 원인(동기화 실행 id)을 필수로 남긴다.
ALTER TABLE dc.roadmap_item_event DROP CONSTRAINT roadmap_item_event_shape;
ALTER TABLE dc.roadmap_item_event ADD CONSTRAINT roadmap_item_event_shape CHECK(schema_version=1
   OR (roadmap_version IS NOT NULL AND action_code IS NOT NULL AND transaction_id IS NOT NULL
       AND (actor_uid IS NOT NULL OR (cause_kind IN ('ACADEMIC_SYNC','ECO_SYNC') AND cause_id IS NOT NULL))));

-- ⑥ 0035 요청: 선택형 변경(추가·교체·삭제)과 글 요청. 옛 요청은 change_op NULL(글).
ALTER TABLE dc.roadmap_request
 ADD COLUMN change_op text,
 ADD COLUMN change_op_group text GENERATED ALWAYS AS ('ROADMAP_REQUEST_OP') STORED,
 ADD COLUMN change_link jsonb,
 ADD CONSTRAINT roadmap_request_op_fk FOREIGN KEY(change_op_group,change_op) REFERENCES dc.code_item(group_code,code),
 ADD CONSTRAINT roadmap_request_change_shape CHECK (change_op IS NULL
   OR (change_op='ADD' AND change_link IS NOT NULL AND target_item_id IS NULL AND axis IS NOT NULL)
   OR (change_op='REPLACE' AND change_link IS NOT NULL AND target_item_id IS NOT NULL)
   OR (change_op='REMOVE' AND change_link IS NULL AND target_item_id IS NOT NULL)
   OR (change_op='TEXT' AND change_link IS NULL)),
 ADD CONSTRAINT roadmap_request_change_link CHECK (change_link IS NULL OR (jsonb_typeof(change_link)='object'
   AND change_link->>'kind' IN ('PROGRAM','COURSE','ECO_PROGRAM')));

-- ⑦ 후보 조회(생성·0035 선택 창): 학기 두세 개만 읽는다. 지금은 16만 행 병렬 seq scan 35~70ms.
CREATE INDEX ix_dc_v_lect_open_inf_term ON academic.dc_v_lect_open_inf(year,smt,grad_div);

-- ⑧ 자동 완료·보류 정합(§5-1). 동기화 이미지에는 backend/app 이 없으므로 규칙을 DB 함수 한 벌에 둔다.
--    소유자(postgres)만 실행한다 — dc_app 에 주지 않는다.
CREATE FUNCTION dc.reconcile_roadmap_links(p_source text, p_run_id text) RETURNS jsonb
 LANGUAGE plpgsql AS $$ /* §5-1 명세대로 Sol 작성 */ $$;
REVOKE ALL ON FUNCTION dc.reconcile_roadmap_links(text,text) FROM PUBLIC;
```

- 권한: `dc_app` 은 002 의 테이블 단위 `INSERT,UPDATE`(roadmap_item·roadmap_request)·`DELETE`(roadmap_item) 를 그대로 쓴다. 새 GRANT 없음.
- 적용 전 점검(서버 배포 시 팀장): `SELECT count(*) FROM dc.roadmap_item WHERE program_id IS NOT NULL AND axis<>'IAP'` = 0, 학생·program 중복 0 — 아니면 196 이 CHECK·UNIQUE 에서 실패한다(로컬은 둘 다 0 확인).

### 3-2. 열 의미

| 열 | 뜻 |
|---|---|
| `link_kind` | `PROGRAM`(dc.program) · `COURSE`(학사 과목) · `ECO_PROGRAM`(이뤄드림 토픽). NULL = 글 칸(성장활동·옛 로드맵) |
| `program_id` (기존) | PROGRAM 일 때. AUTO 칸도 `link_kind='PROGRAM'` 〔rev2〕 |
| `course_curi_num` · `course_term` | COURSE 일 때 과목번호 + 추천 학기(`2027-1`). 완료 판정은 **과목번호 기준**(분반·학기 무관) |
| `course_state` | 생성 시점 `ENROLLED`(수강 중) · `OPEN`(그 학기 개설 자료 있음) · `PLANNED`(다음 학기 자료가 없어 작년 같은 학기 개설 기준) — 표시용 스냅샷. 〔rev2〕 `open_stat` 01/02 로 가르지 않는다(§2) |
| `eco_program_id` · `eco_topic_id` | ECO_PROGRAM 일 때. 〔rev2〕 **토픽 단위로 확정** — 신청기간·상태·신청 행·이수가 토픽 단위이고 다중 토픽 프로그램의 절반이 토픽마다 기간이 다르다 |
| `link_url` | 이뤄드림 `application_url`(http/https 만, 아니면 NULL) |
| `link_snapshot` | 생성 시점 표시 정보. PROGRAM `{title,category,applyStart,applyEnd}` · COURSE `{name,credits,comdivCode,comdivLabel,openDeptCode}` · ECO `{programName,topicName,category1,category2,signinStart,signinEnd}`. 학생 값(성적 등)은 넣지 않는다 |
| `source_refs` 〔rev2〕 | 성장활동 칸의 웹 출처 `[{url,title}]`(1~3, 웹조사 결과 안의 URL 만). rev1 의 「출처를 칸 설명에」를 텍스트가 아닌 구조로 둔다 |

### 3-3. 완료 출처 코드

`ROADMAP_COMPLETION_SOURCE` += `COURSE_PASSED`(학사 이수) · `ECO_COMPLETED`(이뤄드림 이수) · `STUDENT_CHECK`(학생 본인 체크). `completion_ref` 에 근거 키 — COURSE `{curiNum, year, smt}`, ECO `{applicationId, programId, topicId, completionDate}`, STUDENT_CHECK `{}`. 성적·점수 값은 넣지 않는다.

### 3-4. 칸 수 규칙 〔rev2 — DB/앱 경계 확정〕

| 축 | BASE 칸 수 (DB 지연 트리거, CONFIRMED 만) | 앱 검증(생성·편집·요청 승인 시점) |
|---|---|---|
| IAP | 0~5 | 모두 PROGRAM 연결(새 칸), 예정(신청 시작 전) ≤2 — 판정 시각 기준 |
| CORE | 0~8 | 모두 COURSE/ECO 연결(새 칸), `course_state='ENROLLED'` ≤2, ECO_PROGRAM ≤3 |
| GROWTH | 1~5 | 글 칸만 |

- **DB 는 축별 칸 수 범위만** 강제한다(화면 모양의 최종 보증). 예정 ≤2 는 날짜에 따라 변하므로 DB 불변식이 될 수 없고, 수강 중 ≤2·이뤄드림 ≤3·「새 칸은 연결 필수」는 **생성·선택 정책**이라 앱(`roadmap.py` 한 곳의 `AXIS_LIMITS`·`check_axis_rules`)에 둔다 — 정책 숫자가 바뀌어도 마이그레이션이 필요 없다.
- AUTO_PROGRAM 은 BASE 가 아니므로 범위·하위 한도 밖(Q15).
- 옛 로드맵(5칸 고정, 연결 없는 IAP·CORE 글 칸)은 범위 안이라 그대로 확정·편집된다. 앱의 「새 칸은 연결 필수」는 **새로 만드는 칸**에만 걸고 기존 글 칸을 거부하지 않는다(Q10).
- `roadmap.py` 확정 검사(:905)는 `roadmap_axis` 기준 LEFT JOIN 으로 센다 — 지금 `GROUP BY axis` 는 0칸 축을 빠뜨린다. AUTO 위치는 `COALESCE(max(position),0)+1`.
- 〔rev2〕 칸 번호: 축 안에서 **BASE 1..n, 그다음 AUTO** 로 둔다. 칸을 넣고 빼는 모든 경로(생성·0035 add/remove/replace·reorder)는 공통 함수 `renumber_axis(conn, uid, axis)` 로 다시 매긴다(`roadmap_item_slot` 은 DEFERRABLE).

### 3-5. 생존(만료) 〔rev2 확정〕

| 칸 | entry | expires_at |
|---|---|---|
| 생성·선택 PROGRAM(BASE) | `RECOMMEND` | 학생에게 **활성 신청**이 있으면 `NULL`(보류), 없으면 `program_link_expiry` = (공고·차수 중 **마지막** `apply_end`) 다음 날 00:00 KST |
| AUTO_PROGRAM | 지금처럼 | 지금처럼(Q15) — 보류 미적용. `roadmap_item_recommend_expiry` CHECK 가 AUTO RECOMMEND 의 NULL 을 금지하고, 수료 시 DONE 으로 다시 보이므로 손대지 않는다 |
| ECO_PROGRAM | `RECOMMEND` | 그 학생의 해당 (program,topic) 신청 행이 있으면 `NULL`, 없으면 `signin_end_date` 의 날짜 다음 날 00:00 KST |
| COURSE | `NONE` | `NULL`(Q14) |

- **활성 신청** = `program_apply` 행이 있고 `cancelled_at IS NULL AND selection_code NOT IN ('REJECTED','CANCELLED')`. 탈락·취소되면 만료를 다시 계산한다(마감이 지났으면 그 자리에서 사라짐) — 「사용자 질문 1」(비차단 기본값).
- 보류 갱신 함수 `roadmap.sync_program_hold(conn, user, uid, program_id)` 하나: BASE·PROGRAM·TODO 칸의 `expires_at` 이 목표값과 다를 때만 `version+1` + `roadmap_item_event(action='PROGRAM_SYNC', cause=('PROGRAM_APPLY', program_id))`. 부르는 곳: `insert_application`·`change_selection`·`cancel_own`·`remove_applications`(신청 상태가 바뀌는 4곳 = apply·엑셀 업로드·선발·선착순 자동 선발 전부 포함), 그리고 `update_program`·`sync_rounds` 뒤 「그 프로그램의 BASE 칸 전부」(마감 변경 반영).
- `update_program` 의 편입 조건 잠금(`linked_cells`)은 **AUTO 칸만** 센다 — 생성 칸 때문에 마감 연장이 막히지 않게 하고, 생성 칸의 만료는 위 함수로 따라간다. `delete_program` 은 지금처럼 모든 연결 칸을 센다(FK).
- `enroll_program` 대상 조건은 「그 program 을 가리키는 칸이 **어떤 origin 이든** 없음」, 새 AUTO 칸은 `link_kind='PROGRAM'`.

## 4. 후보 규칙 (서버 SQL — 생성과 2단계 선택 창이 **같은 함수**를 쓴다) 〔rev2 확정〕

모듈 `backend/app/roadmap_candidates.py`:

- `student_context(conn, uid) -> dict` — 학사(`dc.student_login_source` + `academic.dc_v_usr_inf`)에서 `grade`(`stu_schgr` 정수, 5 이상은 그대로), `hofc`(0001…), `programStatus`(0001→ENROLLED·0002→LEAVE·0003/0005→GRADUATED_COMPLETED), `ecoStatus`(0001→ENROLLEE·0002→ABSENCE·0003→COMPLETE), `gradDiv`(`univ_cd`, NULL→'00'), `ownCodes`({`hakbu_cd`,`major_cd`} 중 NULL 아님), `curriYear`, `secondCodes`(`dc_v_usr_major_inf` 의 `major_stat IN ('01','02')` `major_cd`), `studentType`(`dc.current_student_type`). 학사 행이 없는 fixture 학생은 `dc.student.grade`·학적 '재학'으로 대신하고 강의 후보는 0건.
- `program_candidates(conn, ctx, now, exclude_plan=False)` · `course_candidates(conn, ctx, now, exclude_plan=False)` · `eco_candidates(conn, ctx, now, exclude_plan=False)` — 각 후보 `{kind, ref, title, meta, rank}`, **전체 목록을 순위대로** 돌려준다(LLM 용 자르기는 생성기가 한다, §5). `exclude_plan=True` 면 현재 계획에 이미 연결된 실물을 뺀다(0035 선택 창·요청). 생성·재생성은 계획을 통째로 갈아끼우므로 False.
- 학적·학년 상수는 `student_contact` 의 것을 쓴다(SQL 리터럴 금지, CLAUDE.md 8조). 이수구분 집합은 이 모듈의 상수 한 곳:
  `MAJOR_COMDIV = I1 J1 c1 K1 P1 X1 C1 E1` · `SECOND_COMDIV = MAJOR_COMDIV ∪ M1 N1 V1 a1 e1 f1 O1 W1 g1 n1` · `LIBERAL_COMDIV = 숫자 코드 전부 ∪ A1 B1 D1`. 교직 Q1·자유선택 L1 은 후보에서 뺀다.

**A. IAP (dc.program)**
- 조건: `status_code='RECRUITING'` · `notice_at IS NULL OR notice_at <= now` 〔rev2 공개 전 제외〕 · **공고 또는 차수 중 하나라도** 신청 마감 전(`programs.py` 「맞춤」 필터와 같은 판정 — 같은 SQL 조각을 공통 상수로 뽑아 두 곳이 쓴다) · `cardinality(target_grades)=0 OR grade::text = ANY(target_grades)` · `cardinality(target_statuses)=0 OR programStatus = ANY(target_statuses)` · **그 학생의 `program_apply` 행 없음(취소 포함 — PK 때문에 재신청 불가)** 〔rev2〕 · (exclude_plan) 현재 계획에 같은 program 칸 없음(AUTO 포함).
- 순서: `studentType = ANY(care_types)` 먼저 → 지금 신청 가능 먼저 → 신청 시작 빠른 순 → id.
- 표시: `upcoming` = 열려 있는 창이 없고 다음 창의 시작이 미래(창 = 공고 + 차수), `applyStart`·`applyEnd`(마지막 창), category.

**B. 강의**
- 학기(KST): 3~8월 = 그해 1학기, 9~12월 = 그해 2학기, 1·2월 = 전년도 2학기. 다음 학기: 1→같은 해 2, 2→다음 해 1. 계절학기(smt 3·4) 제외.
- 개설 자료: 이번 학기 = `(year,smt,gradDiv)` 행, `open_stat<>'03'`. 다음 학기 = 같은 조건, **그 학기·gradDiv 행이 0건이면** 작년 같은 학기 행을 `PLANNED`(term 은 다음 학기 값)로 쓴다.
- 범위(행 단위):
  - 소속 전공: `comdiv ∈ MAJOR_COMDIV` 이고 (`open_dept_cd = ANY(ownCodes)` 또는 `string_to_array(target_dept_cd, ',') && ownCodes`) 〔rev2 — `open_dept_cd` 만 쓰면 재학 학부생 25% 가 0건〕
  - 부·복수·융합 등: `comdiv ∈ SECOND_COMDIV` 이고 같은 매칭을 `secondCodes` 로
  - 교양: `comdiv ∈ LIBERAL_COMDIV` (학과 조건 없음 — 분반별 대상학과는 과목 단위로 묶을 때 무시)
- 과목 단위로 묶는다(`curi_num`). 한 과목이 여러 학기에 있으면 한 후보: 우선순위 `ENROLLED` > 다음 학기 `OPEN` > 다음 학기 `PLANNED` > 이번 학기 `OPEN`(미수강). 과목명·학점은 `dc_v_subj_inf`.
- 제외: 어느 학기든 `finish_yn='Y'` 이고 `grade NOT IN ('9','U')` 인 과목(이수). (exclude_plan) 현재 계획에 같은 과목 칸.
- 수강 중: 이번 학기 수강 행(`finish_yn IS NULL OR finish_yn<>'Y'`) → `ENROLLED` 후보(개설 자료가 없어도 수강 행이 근거).
- 순위: ENROLLED → 소속 전공(필수 I1·f1·V1·W1 또는 교과과정 `req_yn='Y'` 먼저, 교과과정 `rec_grade` 와 그 학기 학년의 차이 작은 순, `target_grade` 비트에 학년 포함 먼저) → 부·복수 → 교양(`target_grade` 포함 먼저, 이수구분 코드, 과목명). `target_grade` 비트는 쉼표를 지운 4자리에서 `substr(_, least(grade,4), 1)='1'`; `'0000'`·형식 밖은 「정보 없음」(감점 없음). **학년은 순위에만 쓰고 걸러내지 않는다.**
- 측정: 검증 학생 기준 전공 9건 + 교양 ≈256건, 개설 조회 35~70ms(인덱스 ⑦ 후 재측정).

**C. 이뤄드림 (토픽 단위)**
- 조건: `status IN ('접수중','신청/운영중')` · `is_public='TRUE'` · `is_deleted IS DISTINCT FROM 'TRUE'` · `signin_end_date >= now() AT TIME ZONE 'Asia/Seoul'` · `target_grade='*'` 또는 쉼표 목록에 학년 · 〔rev2〕 `target_status='*'` 또는 목록에 `ecoStatus` · 〔rev2〕 `target_role`: 학부생은 **빈 값/NULL**, 대학원생은 `GRADUATE_ENROLLEE` 포함(교직원 전용 토픽 제외 — 값 의미는 Sol 이 `docs/program_view.xlsx` 업체 명세와 대조해 상수 주석에 근거를 적는다) · 그 학생의 해당 (program,topic) 신청 행 없음 · (exclude_plan) 현재 계획에 같은 토픽 칸.
- 순서: 신청 마감 빠른 순 → program_id, topic_id.
- 표시: 프로그램명(+토픽명이 프로그램명과 다르면 「· 토픽명」), category1/2, 신청기간, `application_url`(http/https 만), essential_skills(생성기 입력에만 120자).

## 5. 생성 파이프라인 (1단계) 〔rev2 확정〕

**호출 1회**(키워드용 1차 LLM 호출은 두지 않는다 — 시간 예산과 이유는 architecture-review §2-5). 순서:

1. **입력 수집(읽기 트랜잭션)**: 기존 `generation_input` 에서 `courses` 를 학사 `dc_v_stu_sugang_inf` 로 바꾼다(과목명·학기·이수구분 라벨·이수/수강중 여부만 — **과목별 성적·평점 원값은 보내지 않는다**, 학사 누적 평점 1개는 `student.gpa` 로 보낸다, §8-6). + `student_context` + 후보 A·B·C(전체). `before_network`(commit) 전에 모두 읽는다.
2. **웹조사**(DB 트랜잭션 밖, `roadmap_web.research_sync(role, company, dept, grade, year)` = `asyncio.run` + `gather`, **전체 벽시계 20s**): 검색어는 템플릿 + 목표 직무·희망 기업·학과명·학년(숫자)만 — ①「{직무} 신입 채용 필수 역량 자격증」 ②「{직무} 관련 자격증 시험 일정 {연도}」 ③(희망 기업이 있으면)「{기업} {직무} 채용 요건」. 모두 `safe_search_query` 통과. 결과는 질의별 ≤4건, 공식 도메인(q-net·go.kr·ac.kr) 1페이지만 `fetch_public_page` → 1,500자. 개별 질의 0건은 허용, **모든 질의가 실패하면 전체 실패(Q9)**.
3. **LLM 입력 투영**(서버가 짧은 참조 키를 발급 — `P01…`·`C01…`·`E01…`, 대응표는 `ai_run.input_snapshot` 에 저장):
   | 묶음 | 상한 | 줄 형식 |
   |---|---|---|
   | 학생 근거(기존 projection) | 4,000자 | 기존 + 학사 수강 이력(과목명·학기·구분) |
   | IAP 후보 | 20건 | `P01 제목 · 분류 · 신청 MM-DD~MM-DD · 예정/신청가능` |
   | 이뤄드림 후보 | 20건 | `E01 이름 · cat1/cat2 · 마감 MM-DD · 필수역량 ≤60자` |
   | 전공·부전공 강의 | 40건 | `C01 과목명 · 구분 · 학기 · 상태 · 학습목표 ≤60자` |
   | 교양 강의 | 120건 | `C41 과목명 · 영역 · 학기 · 상태` (학습목표 없음) |
   | 웹조사 | 3,000자 | `W1 제목 · URL · 요약 ≤250자` + 공식 페이지 1,500자 |
   | RAG 지식(기존) | 1,500자 | 기존 |
   - user content **총 20,000자 상한**. 넘으면 RAG → 교양 꼬리 → 전공 학습목표 → 공식 페이지 순으로 덜어 낸다. 상한 초과로 422 를 내지 않는다(지금 16,000자 422 를 대체).
4. **LLM 호출**: 요청마다 만드는 JSON 스키마(strict, `enum` 으로 발급 키만 허용):
   - `iap: {headline, rationale, open:[{ref∈신청가능P, why, priority, importance}] ≤5, upcoming:[{ref∈예정P,…}] ≤2}`
   - `core: {headline, rationale, enrolled:[{ref∈ENROLLED C,…}] ≤2, courses:[{ref∈그 밖 C,…}] ≤8, eco:[{ref∈E,…}] ≤3}`
   - `growth: {headline, rationale, cells:[{title ≤40자, why ≤120자, priority, importance, sources:[ref∈W] ≤3}] 1~5}`
   - `targetRole`, `targetCompany`. 후보가 0건인 배열은 `maxItems: 0`(빈 enum 금지).
   - why ≤120자, headline ≤60자, rationale ≤150자. `max_tokens` 3,000, `temperature 0.2`, **timeout 170s**(웹 20s + DB ≈2s 와 합쳐 nginx 210s 안). `usage.prompt_tokens/completion_tokens`·단계별 소요(ms)를 `ai_run._source` 에 남긴다(학생 값 없이).
   - 시스템 프롬프트: 후보 키 밖 선택 금지, 학년 수준(고학년=취업·자격·NCS/저학년=탐색·멘토링), 교양도 직무 관련이면 추천, 전문직 시험 직무는 성장활동 1~3칸, IAP 0건이면 빈 배열(글로 채우지 않음, Q2), 성장활동은 웹 근거를 sources 로.
5. **서버 검증**(위반 = 502 전체 실패, 기존 계획 불변 — **조용히 잘라 내지 않는다**): 키 ∈ 발급표, 중복 없음, 합계 IAP ≤5·CORE ≤8·GROWTH 1~5, 예정 ≤2·수강 중 ≤2·이뤄드림 ≤3, 목표 직무 불변. sources 는 W 키 → 실제 URL 로 바꾸고 발급표 밖이면 거부(스키마가 막지만 방어).
6. **저장(쓰기 트랜잭션)** — 기존 순서 `idempotent → resolve → lifecycle 공유 → lock_plan` 다음에 〔rev2 잠금 순서〕 **고른 program 행을 `SELECT … ORDER BY id FOR KEY SHARE` 로 먼저 잠근다**(칸을 지우거나 넣기 전에). 그다음 `write_plan_body(conn, source, uid, suggestions, now)`:
   - 제목은 **DB 원천 값**(program.title / curi_nm / 프로그램명·토픽명). LLM 제목은 GROWTH 만.
   - 연결 열·`link_snapshot`·만료(§3-5, **보류는 이 시점의 신청 상태로** 계산)를 `link_values(conn, uid, candidate, now)` 공통 함수로 만든다(0035 addItem 도 같은 함수).
   - 실물 존재만 다시 확인(program 행·과목·토픽). 후보 자격(마감·학년)은 LLM 대기(≤3분) 동안 바뀌어도 실패시키지 않는다 — 마감이 지난 비교과 칸은 만료 상태로 저장된다.
   - `ai_run._source`: `promptVersion='roadmap-v3-db-linked'`, 후보 수(종류별)·발급 키 대응표·웹 출처·토큰·소요.
7. **provider 별**: `local-rag`·`openai-compatible` = 위 파이프라인(openai-compatible 도 같은 스키마·검증, 웹조사 동일). `development-template`·`fixture` = 후보 순위 상위를 결정적으로 골라(IAP 신청가능 ≤3+예정 ≤2, CORE ENROLLED ≤2·강의 ≤3·이뤄드림 ≤3) 같은 저장 경로. GROWTH 는 템플릿/fixture 의 GROWTH 칸 앞 1~5개, 웹조사 없음(`sources` 없음).

## 5-1. 자동 완료 (1단계) 〔rev2 확정〕

- **PROGRAM**: 기존 `sync_roadmap` 그대로(program_id 일치, origin 무관). 
- **COURSE·ECO**: `dc.reconcile_roadmap_links(p_source, p_run_id)` (196 ⑧) — **공개 트랜잭션 밖, 공개 직후 별도 트랜잭션**. 학사 공개가 롤백되거나 학사 공개가 로드맵 행 잠금 대기(`lock_timeout 10s`)로 실패하는 결합을 피한다. 집합 SQL 이라 멱등이고, 실패해도 다음 밤에 따라잡는다.
  - 부르는 곳: `nightly_sync.run_source` — ACADEMIC 은 성공 후 **`ACADEMIC_UNLOCK` 전**(세션 잠금 480093 보유 중 = 모든 로드맵 쓰기와 직렬), ECO 는 성공 후. dry-run 은 부르지 않는다. 결과(건수만)를 출력 줄에 붙이고, 실패하면 `ROADMAP_RECONCILE FAILED <sqlstate>` 를 출력하고 **종료 코드 1**(cron 경보). `dc.source_sync_run` 의 그 원천 상태는 바꾸지 않는다(원천 공개는 성공했다).
  - 함수 안: `pg_advisory_xact_lock(480093)`(학사 세션 보유자는 재진입, ECO 는 여기서 로드맵 쓰기와 직렬). 사건은 `roadmap_item_event(schema_version=2, actor_uid NULL, cause_kind='ACADEMIC_SYNC'|'ECO_SYNC', cause_id=p_run_id, roadmap_version=dc.roadmap.version, transaction_id=한 실행 1개)`, 칸 `version+1`. 계획 `lock_version` 은 올리지 않는다(`sync_roadmap` 과 같음 — 상담사 편집 세션을 깨지 않는다).
  - ACADEMIC: (a) 완료 — `link_kind='COURSE' AND status='TODO'` 이고 그 학생 수강 행 중 같은 `curi_num`·`finish_yn='Y'`·`grade NOT IN ('9','U')` 가 있으면 DONE `COURSE_PASSED`, `completed_at=now()`, ref = 가장 최근 이수 학기. (b) 되돌림 — `completion_source_code='COURSE_PASSED'` 인데 근거 행이 없어지면 TODO(`action REOPEN`, 완료 열 비움).
  - ECO: (a) 완료 — `link_kind='ECO_PROGRAM' AND status='TODO'` 이고 신청 행 `is_completed='TRUE'` → DONE `ECO_COMPLETED`. (b) 되돌림 — `ECO_COMPLETED` 인데 근거가 사라지면 TODO. (c) 보류 — TODO ECO 칸: 신청 행이 있으면 `expires_at=NULL`, 없으면 현재 토픽 행의 `signin_end_date` 기준(토픽 행이 없으면 `link_snapshot.signinEnd` 기준)으로 되돌린다. `action PROGRAM_SYNC`.
  - **대량 되돌림 방지**: 한 실행의 REOPEN 건수 > `greatest(20, 그 출처 완료 칸 수의 10%)` 이면 `RAISE` (전체 롤백) — 원천 사본 이상(행 대량 삭제)으로 이행률이 무너지는 것을 막는다.
  - 반환 jsonb = 건수만 `{completed, reopened, held, released}`.
- **행위자**: 동기화는 `actor_uid NULL` + 원인 필수(196 ⑤). 시스템 계정을 만들지 않는다. 계획 사건(`roadmap_event`)은 쓰지 않는다.
- **GROWTH — 학생 본인 체크**: `POST /students/{id}/roadmap/items/{itemId}/check` body `{done: bool, expectedItemVersion: int}`, `Idempotency-Key` 필수(기존 규약).
  - 학생 본인만(`user.kind=='STUDENT'` + `resolve_student`), 계획 CONFIRMED, 칸 `axis='GROWTH' AND origin_code='BASE' AND link_kind IS NULL`.
  - 체크: TODO → DONE `STUDENT_CHECK`. 해제: `completion_source_code='STUDENT_CHECK'` 인 칸만 TODO (상담사가 닫은 옛 MANUAL·LEGACY 는 해제 불가 409).
  - 이미 목표 상태면 사건 없이 현재 칸을 돌려준다(멱등). 버전 불일치 409.
  - 잠금: `lifecycle_lock(shared)` → `lock_plan` → 칸 `FOR UPDATE`. 사건 `roadmap_item_event(COMPLETE|REOPEN, actor=학생)`. 계획 `lock_version` 은 올리지 않는다.
  - 응답: 갱신된 `cell_dto` + `progress`·`byAxis`.
- 상담사 `set_completion`: **GROWTH 칸 거부**(Q12 「상담사는 보기만」), **link 칸 전부 거부**(기존 program 칸 거부 확장). 옛 로드맵의 IAP/CORE 글 칸은 지금처럼 상담사 수동.

## 5-2. 화면 (1단계)

- 〔rev2〕 셀 DTO(`cell_dto`)에 **추가 키 2개**(기존 키·타입 불변):
  `link: null | {kind:'PROGRAM'|'COURSE'|'ECO_PROGRAM', programId?:string, curiNum?:string, term?:string, courseState?:'ENROLLED'|'OPEN'|'PLANNED', ecoProgramId?:number, ecoTopicId?:number, url?:string|null, snapshot:object}`,
  `sources: {url:string,title:string}[]`(없으면 `[]`). `programId` 최상위 키는 지금처럼 유지. TS `RoadmapCell` 에 같은 선택 필드.
- `RoadmapAxisBoard`(공용): 연결 칸 표시 — 종류 배지(비교과·강의·이뤄드림), 강의 `수강 중`/`개설 예정`·학기·이수구분, 비교과 `예정`(snapshot.applyStart > 오늘)·신청기간, 이뤄드림 신청 링크(새 창, `rel="noopener noreferrer"`). 비교과 칸은 학생 화면에서 프로그램 상세로 이동. IAP 0칸이면 「지금 신청할 수 있는 비교과가 없습니다」. 성장활동 출처 링크.
- 학생 `/roadmap/status`: 성장활동 칸 체크박스(본인만, `useAsyncAction` 으로 await + 실패 표시). 다른 칸은 자동 완료 안내.
- 상담사 편집 패널: 1단계에서는 **연결 칸의 제목 편집을 막는다**(서버도 `editItem` 이 연결 칸의 `title` 을 409 로 거부 — 〔rev2〕 서버 쪽은 Phase 0). 추가·삭제는 2단계.
- 칸 수가 5가 아니어도 깨지지 않는지(AiLounge 3열·GrowthHome·CareerRecords) 확인. 공용 컴포넌트는 admin 데스크톱 폭에서도.

## 6. 2단계(0035) 데이터 계약 — 이번 리뷰 범위, 구현은 다음 〔rev2 확정〕

- **DDL 없음** — 196 ⑥ 이 요청 열을 이미 만든다.
- **후보 API**: `GET /students/{id}/roadmap/candidates?kind=PROGRAM|COURSE|ECO_PROGRAM&q=&page=&pageSize=` (pageSize ≤50) → `{items:[{kind, ref, title, meta, rank, upcoming?, courseState?, term?}], totalCount, page, pageSize}`. §4 함수를 `exclude_plan=True` 로 그대로 부르고 `q`(제목 부분 일치)·페이지는 서버가 한다. 권한: 교직원 = `require_plan_staff` + 학생 범위, 학생 = 본인 + 확정 계획 + `program_gate` eligible(요청 생성과 같은 조건). 새 라우터 파일 `roadmap_selection.py`.
- **편집 ops 추가**(`Operation.op` 패턴 확장): `addItem{axis, link:{kind, ref} | (GROWTH) title·why}`, `removeItem{itemId, expectedItemVersion}`, `replaceItem{itemId, expectedItemVersion, link}`.
  - 연결 추가·교체는 후보 함수(`exclude_plan=True`)에 있는 ref 만(Q11 a). 값은 `link_values` 로. 교체는 같은 행을 갱신(id 유지, `version+1`, 사건 `REPLACE`), 삭제는 DELETE + 사건 `REMOVE`, 추가는 사건 `CREATE`.
  - AUTO 칸은 remove/replace 불가. 연결 칸은 `editItem` 으로 제목 변경 불가(why·메모·중요도·우선순위만).
  - ops 를 다 적용한 뒤 `check_axis_rules`(§3-4 범위 + 예정 ≤2 + 수강 중 ≤2 + 이뤄드림 ≤3 + 새 IAP/CORE 칸 연결 필수) → 422, 그다음 `renumber_axis`.
  - 잠금 순서: 기존(`lifecycle → lock_plan`) 뒤 **ops 가 가리키는 program 행 전부 `FOR KEY SHARE`(id 순)** → 칸.
- **요청**: `NewRequest` 에 `op`(ADD·REPLACE·REMOVE·TEXT, 없으면 TEXT) + `link{kind, ref}` + `targetItemId`. 저장 열 = `change_op`·`change_link`·`target_item_id`(+ 기존 title·reason·axis·payload). 생성 시 후보 자격을 검증한다(학생 조건 맞는 것만).
  - 승인 = 요청의 op 를 `run_operations` 와 **같은 코드 경로**로 실행하고 같은 트랜잭션에서 `APPLIED` 처리(기존 `apply_requests` 확장). 승인 시점에 후보 자격·대상 칸 존재를 다시 검증 — 마감이 지났거나 칸이 사라졌으면 409 `STALE_REQUEST_TARGET`(상담사는 반려할 수 있다). TEXT 는 지금처럼 상담사가 직접 고친 뒤 반영 표시.
  - 성장활동 요청은 TEXT(Q13).
- 편집 패널에서 지금 버려지는 추가·삭제·why·상태 UI 를 실제 ops 로 연결하거나 걷어낸다.
- 〔rev2〕 알려진 한계: `restore_edit`(수정 되돌리기)는 BASE 칸의 제목·우선순위·중요도·메모만 되돌린다 — 0035 의 추가·삭제·교체는 되돌리지 못한다. 0035 에서 `restore_edit` 은 이벤트에 add/remove/replace 가 포함되면 409 로 거부한다(조용히 일부만 되돌리지 않는다).

## 7. 검증 기준 (1단계)

- 계약 테스트:
  - 196: CHECK(종류별 키·축·강의 만료 없음·출처 축), UNIQUE 3종(AUTO 와 생성 칸 같은 program 포함), shape 범위(옛 5칸 확정 유지, GROWTH 0칸 확정 거부, CORE 9칸 거부), item_event 시스템 행위자(원인 없으면 거부), 요청 shape.
  - 후보: 학년·학적·공개 전·마감(차수 포함)·**취소 행 포함 미신청**·예정 판정, 강의(소속 `target_dept_cd` 매칭·이수 제외·수강 중·다음 학기 없음 → PLANNED·과목 단위 묶기·계절 제외), 이뤄드림(상태·공개·삭제·학년·학적·대상역할·미신청·URL 스킴).
  - 생성: LLM 가짜 응답으로 키 위조·한도 초과(예정 3·수강 중 3·이뤄드림 4·CORE 9)·중복 → 502 + 기존 계획 불변(regenerate·undo 포함), 제목 = 원천 값, 저장 형태(연결 열·스냅샷·만료·보류), 웹 질의 문자열에 학번·이름 패턴 없음, 모든 웹 질의 실패 → 502.
  - 보류: 신청 → NULL, 취소·탈락 → 복원(마감 지났으면 alive=false), 생성 중 동시 신청(잠금 순서) → 보류 반영, `update_program` 마감 변경 → BASE 칸 만료 따라감·AUTO 는 지금처럼 409, `enroll_program` 이 생성 칸 있는 학생에 AUTO 를 붙이지 않음.
  - 자동 완료: `sync_roadmap`(생성 칸), `reconcile_roadmap_links` ACADEMIC·ECO 완료·되돌림·보류·대량 되돌림 방지·멱등(두 번 실행 시 사건 0), 실행 원인 기록.
  - 학생 체크: 본인만(타인 학생·교직원 403), GROWTH 글 칸만(연결 칸·IAP·AUTO 거부), STUDENT_CHECK 만 해제, 멱등, 버전 409, 상담사 `set_completion` GROWTH·연결 칸 거부.
  - `undo_generation`: 새 열 복원 + **196 이전 형식 undo(link_kind 없음, program_id 있음)** 복원.
  - JSON: `cell_dto` 기존 키 집합 불변 + `link`·`sources`, 스냅샷 payload 셀도 같음.
- 회귀: 기준선 10 failed 동일(15칸 단정 테스트 3곳은 새 계약으로 고친다), `npx.cmd tsc -b` 0.
- 로컬: 검증 학생 `20262324` 로 생성(local-rag) → 3축 칸 수·연결·출처 확인, 생성 시간 측정(지금 대비, 웹·LLM·DB 단계별, prompt_tokens). 5회 연속 생성 중 규칙 위반 502 비율 기록. `20243003` 은 생성 게이트가 막히는지만. ego-browser 로 상담사 생성·학생 `/roadmap/status` 체크·AI 라운지 콘솔 오류 0·실패 요청 0.
- 문서: `PROCESS.md` §6(15칸 → 가변·연결), `SPEC.md` 로드맵 절, `DB.md` #38·§8-4, `docs/ROADMAP_GENERATION.md`, `DB_SCHEMA.md`(196 항목 — 구현 후 팀장).

## 8. Astra 에게 묻는 것 → 〔rev2〕 결정 (근거는 architecture-review §2)

1. **연결 열** = 단일 테이블 열(§3-1 ③). 이뤄드림 = **토픽 단위**. 중복 = 학생별 부분 UNIQUE 3종, AUTO·생성 칸 공통(`program_once`). 생성 후보는 매번 계획을 갈아끼우므로 AUTO 를 뺄 필요가 없고, 0035 는 `exclude_plan` 으로, `enroll_program` 은 「어떤 origin 이든 칸 없음」으로 막는다.
2. **shape** = DB 는 축별 BASE 칸 수 범위만(IAP 0~5·CORE 0~8·GROWTH 1~5, CONFIRMED). 예정·수강 중·이뤄드림 하위 한도와 「새 칸 연결 필수」는 앱(§3-4).
3. **만료 해제** = 1안 채택, **생성·선택 BASE PROGRAM 칸만**(AUTO 제외 — Q15·CHECK). 활성 신청 정의·갱신 4곳·마감 변경 추적(§3-5). 경쟁은 「program 행 잠금 → 칸」 순서 통일 + 생성·편집이 칸을 만지기 전에 program 행 `FOR KEY SHARE` 로 직렬화(§5-6).
4. **자동 완료** = DB 함수 `dc.reconcile_roadmap_links`, 공개 직후 별도 트랜잭션, 동기화 잠금 아래, actor NULL + 원인 필수, REOPEN 있음(대량 방지 장치), 실패 = 종료 코드 1(§5-1).
5. **강의 후보 폭** = 키워드 1차 호출 없이 **과목 단위 묶기 + 교양은 이름만**(학습목표 생략) + 상한(전공 40·교양 120) + 발급 키·`enum` 스키마. 인덱스 `academic.dc_v_lect_open_inf(year,smt,grad_div)` 추가(§3-1 ⑦, §5-3).
6. **LLM 자료** = 과목별 성적·평점 원값 **보내지 않음**(이수/수강중 여부만), 학사 누적 평점 1개·진단 요인 점수(기존)는 보냄. 웹 검색어에는 직무·기업·학과명·학년 숫자만.
7. **병렬 구현** = 가능, 단 **Phase 0(공통 기반, Sol 1명) 다음에** 분기. 경계·합치는 순서는 §9.

## 9. 〔rev2〕 Sol 실행 순서와 병렬 경계

**Phase 0 — 공통 기반(Sol 1명, main 작업 브랜치에서, 끝나면 커밋)**
1. `backend/migrations/196_roadmap_linked_cells.sql` 전체(§3-1, ⑧ 함수 본문 포함) + 마이그레이션·제약·함수 테스트(`tests/test_roadmap_links_schema.py`). 격리 테스트 DB 에서 적용·재실행 확인. **로컬 DB 적용은 팀장 확인 후.**
2. `backend/app/roadmap_candidates.py` 전체(§4) + `tests/test_roadmap_candidates.py`. `programs.py` 「맞춤」 필터의 마감 판정 SQL 을 공통 상수로 뽑아 두 곳이 쓴다.
3. `roadmap.py` 공통 함수(이 단계에서만 만든다): `AXIS_LIMITS`, `check_axis_rules`, `renumber_axis`, `link_values`, `lock_link_parents`(program `FOR KEY SHARE`), `sync_program_hold`, `program_link_expiry`; `cell_dto` 의 `link`·`sources`; `run_operations` 의 `editItem` 연결 칸 제목 거부; `transition` 확정 검사(§3-4); `set_completion` GROWTH·연결 칸 거부; `enroll_program`(대상 조건·`link_kind`·위치); `undo_generation` 열 목록 + 옛 undo 의 `link_kind` 유도(`program_id` 있으면 PROGRAM); `linked_cells` 를 AUTO 만 세는 판과 전체를 세는 판으로 분리(`update_program` 은 AUTO, `delete_program` 은 전체).
4. TS `RoadmapCell.link`·`sources` 타입, 편집 패널의 연결 칸 제목 입력 비활성(1줄).
5. 회귀 + `npx.cmd tsc -b`. 커밋 = 두 worktree 의 공통 기준점.

**Phase 1 — 병렬(git worktree 2개, 각자 `DC_DB_NAME` 이 다른 `*_test` 격리 DB)**

| | Sol-A (0034 생성·완료) | Sol-B (0035 선택·요청) |
|---|---|---|
| 소유 파일 | `roadmap_generator.py`, 새 `roadmap_web.py`, `programs.py`, `scripts/nightly_sync.py`, `RoadmapAxisBoard.tsx`, 학생 `/roadmap/status` 화면, 테스트 `test_roadmap_generation_links.py`·`test_roadmap_completion_sync.py`·`test_roadmap_student_check.py` | 새 `roadmap_selection.py`(후보 API 라우터 + `main.py` 등록 1줄), 편집 패널 `RoadmapEditorPanel.tsx`·`roadmapOverrides.ts`, 학생 요청 모달, 테스트 `test_roadmap_selection.py` |
| `roadmap.py` 에서 소유하는 함수 | `write_plan_body`, `generate`, `regenerate`(apply_requests 호출부 제외), 새 `check_item` 엔드포인트 | `Operation`·`Patch`·`run_operations`(Phase 0 의 editItem 줄 제외)·`edit_roadmap`, `NewRequest`·`request_dto`·`create_request`, `apply_requests`, `RequestRef`, `restore_edit`(§6 한계) |
| 만지지 않는 것 | B 의 함수, 편집 패널 | A 의 함수, 생성기, programs.py, 동기화 |

- Phase 0 공통 함수의 **시그니처를 바꾸지 않는다.** 바꿔야 하면 `BLOCKED_BY_WORK_ORDER` 로 팀장에게.
- `main.py` 라우터 등록은 B 만.
- 합치기: **A 먼저**(1단계 검증·로컬 반영의 대상) → B 는 A 가 들어간 기준으로 rebase → 충돌은 `roadmap.py` 의 서로 다른 함수 경계에서만 나야 정상(같은 줄 충돌이 나면 경계 위반 — 팀장 확인). B 의 로컬 반영은 A 검증(PASS) 뒤.
- 병렬이 어렵다고 판단되면(Phase 0 지연 등) 순차로: Phase 0 → A → B.

**Phase 1 공통 마무리(각자)**: 전체 회귀(기준선 10 failed 동일) → `npx.cmd tsc -b` → `implementation.md`(학생 값 없이 건수·시간) → 팀장 확인 후 `npm run docker:up` → ego-browser(§7).

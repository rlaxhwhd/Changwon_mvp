# DB_SCHEMA.md — PostgreSQL 정본 스키마

상태: **ACTIVE**  
대상 schema: `dc`  
실행 가능한 DDL 정본: `backend/migrations/*.sql`

2026-12-22 추가 220(Astra 승인 revision 2): `qualification_goal`은 비활성 기준정보와 미등록 자격 접미사도 식별한다. 미등록 항목은 NULL qid·CERTIFICATE category로 수동 완료를 차단하고, 신규 심사로 기준정보가 등록되면 정확 명칭으로 승인 실적에 연결한다. 새로운 테이블·기존 행 수정은 없다.

2026-12-22 자격·어학 인증(218~219, Astra 설계 승인 `.ai/handoff-db/0218-qualification/` revision 1, 적용·실측 검증은 별도): `qualification_source`는 `docs/자격증.xlsx` 167개 원본 행, `qualification`은 220개 분리 자격과 기존 어학 기준을 담는다. 원본 군 1군/2군은 `(source_row,tier)` 복합 FK로 보존하고 자격 유형과 발급기관을 구분한다. `qualification_request`는 학생별 증빙·성적·심사 상태, `qualification_event`는 append-only 처리 이력이다. 승인/대기 부분 UNIQUE와 행 잠금, catalog version으로 중복·경쟁을 제어한다. 파일은 `file_object(QUALIFICATION,QUALIFICATION_PROOF)`이며 학생 본인/시스템관리자 전용 API에서만 읽는다. `verified_award`는 승인 신청과 기존 학사 verified 자격을 보존하며 로드맵 effective 상태·퀘스트 집계의 근거가 된다. 기존 성장 기록·학사 행은 삭제하지 않는다. 복구는 새 쓰기 차단 및 forward-fix, 새 표·이력·증빙 보존이다.

2026-11-25 학사 원본 전산원 DC_V_* 전환·조직코드 통일(176, Astra 조건부 승인 `.ai/handoff-db/0021-academic-dc-view-cutover/` revision 2 — **로컬 `dreamcatch` 적용 2026-11-25**(Sol), 서버 미적용·팀장 검증 PASS 2026-11-26): `academic.dc_v_*` 16개 원본 사본(PK·NOT NULL 없음, 원본 중복 보존)과 동기화 비대상 `academic.local_usr_inf`(로컬 테스트 인원, PK intg_uid)를 `academic.usr_inf`(UNION ALL + `origin`, 원본 우선)로 합친다. 동기화는 원본·로컬 INTG_UID 충돌 시 공개하지 않는다. `dc.department`는 학사 학과 투영(PK `(college_code, dept_code)` + `dept_code` 단독 유일, `univ_code`·`is_active`·`source`)이고 `dc.refresh_department_from_academic()`(PUBLIC EXECUTE 회수)이 삭제 없이 비활성·단대 이동·`dc.student` 조직 정합을 처리한다. `student`·`org_assignment` → department FK 는 `ON UPDATE CASCADE`. 코드 이관(C-코드→학사, 전공 `M` 접두어 제거, 단대 이동)은 append-only `dc.org_code_remap`에 남기고 역변환은 이 로그로만 한다. 교직원 키는 사번(`EMP_NO`), 학생 신분은 `USER_TY_CD='0001'`. 조직 트리 `dc.academic_organizations`는 `(lvl, dept_cd)` 쌍이 키다(전공·학과 코드 겹침). 롤백은 forward-fix 만. **177**(같은 핸드오프의 기술 수정): `refresh_department_from_academic()` 의 `is_active` 를 `COALESCE(USE_FLAG='1', false)` 로 고쳤다 — 원본 `USE_FLAG` 가 NULL 인 학과에서 첫 실적재 공개가 NOT NULL 위반으로 롤백됐다. **178**(Astra 승인): `GRANT SELECT ON dc.fixture_student_login TO dc_app` — 176 이 `fixture_student_login_source` 뷰를 없애고 로그인이 표를 직접 읽게 했는데 앱 계정 권한이 빠져 로컬 Docker 학생 로그인이 전부 500 이었다(소유자 계정 테스트는 못 잡음 → `test_app_role_can_run_the_student_login_lookup`).

2026-11-23 채용 조회·통계 메뉴·시군구(173–175, Astra 승인 `.ai/handoff-db/0020-stats-jobs-release/` revision 1): `job_posting_view`는 `(posting_id, viewed_on, student_uid)` PK와 공고·학생 FK로 학생별 KST 하루 조회 1회를 기록하며 앱에는 SELECT/INSERT만 허용한다. `stats.2` 메뉴는 `stats` 역할 권한을 이어받고 해당 `auth_role.version`을 올린다. `JOB_REGION_DISTRICT`는 기존 `code_item` 부모 FK로 `JOB_REGION`에 연결하고 `job_posting_option`의 CHECK·생성식에 `DISTRICT`를 추가한다. 기존 REGION 옵션과 비어 있지 않은 legacy는 보존한다. 175의 생성식 변경은 PostgreSQL 17 이상·테이블 rewrite를 전제로 하며 배포 후 ANALYZE한다. 배포 중 메뉴·코드·채용 쓰기를 중지하고, 복구 시 추가 이력·옵션을 보존한다. 구 앱의 공고 저장은 DISTRICT를 지울 수 있어 앱 롤백 중 채용 쓰기를 금지한다. 통계 집계는 원천 조회이며 새 파생 저장 표는 없다.

2026-11-20 채용공고 경력 「경력무관」(170, Astra 승인 `.ai/handoff-db/0018-job-career-any/`): `code_item`에 `('JOB_CAREER_TYPE','ANY','경력무관',sort_order=2)` 1행만 추가한다. 스키마 변경 없음. `job_posting_option`·`job_posting.career_primary_code` 복합 FK가 그대로 받는다. 롤백: 옵션·대표 경력·`code_item_event` 사용이 0이면 DELETE 후 `metadata_revision` 수동 증가, 사용 중이면 `is_active=false`.

2026-11-18 AI 인터뷰 질문 방식(166, Astra 승인 `.ai/handoff-db/0014-job-interview-direct/`): `job_interview_session`에 `mode text NOT NULL DEFAULT 'cover'`(`cover`/`no_cover`/`company`)와 `direct_input jsonb`(학생이 직접 입력해 DeepResume 면접 시작②에 보낸 값 — `interview_content` 또는 `company`·`job_category`, 빈 값 제외)를 추가하고 `resume_id`·`resume_snapshot`의 NOT NULL을 해제한다. CHECK `ck_job_interview_mode_resume`((mode='cover') = (resume_id IS NOT NULL), resume_id NULL ⇔ resume_snapshot NULL)·`ck_job_interview_mode_input`((mode='cover') = (direct_input IS NULL)). 기존 행은 모두 `cover`. 불변 트리거·인덱스·권한은 164 그대로(새 컬럼도 to_jsonb 비교로 불변). 롤백: `mode<>'cover'` 행이 0이면 앱만 되돌리고 166은 둔다, 0이 아니면 forward-fix(컬럼 DROP은 기록을 잃으므로 하지 않는다).

2026-11-16 AI 인터뷰(164~165): `job_interview_session`은 학생·자소서 FK, 자소서/지원정보 JSONB 스냅샷, 근거 동의 버전·응답·시각, 외부 세션/결과 ID와 종료 시각을 보관한다. 영상·질문·평가 결과는 외부 DeepResume에 둔다. 외부 세션 ID UNIQUE, 결과 ID 부분 UNIQUE, 학생·생성시각 인덱스 및 종료 1회 이외 UPDATE 차단 트리거가 있다. `job_interview_consent`는 `(student_uid, consent_version)` 복합 PK와 학생 FK, 동의 응답 JSONB 객체 및 `agreed_at`을 보관한다. 기존 세션에서 학생·버전별 가장 이른 `(agreed_at, id)`의 동의를 백필하며, 기존 세션은 바꾸지 않는다. 앱 권한은 SELECT·INSERT뿐이고 UPDATE는 트리거로도 차단한다. 같은 버전 재동의는 `ON CONFLICT DO NOTHING`으로 원래 응답·시각을 유지하며, 세션 생성은 현재 버전의 동의 값을 복사한다. 동의서 버전이 바뀌면 새 동의를 받는다. 운영 165 적용은 구 API 쓰기를 중지한 상태에서 백필하고 새 API로 교체해야 한다. 복구 시 앱을 먼저 되돌리고 새 동의·세션 기록을 보존한다. 배포 전 검토 정본: `.ai/handoff-db/0013-job-interview-consent/`.

2026-11-06 학생 포트폴리오(159, Astra 승인 revision 3 · 구현 완료·`_test` DB 검증, **로컬 개발 DB 미적용**, 정본은 `.ai/handoff-db/0009-student-portfolio/work-order.md`): `student_portfolio`는 학생별 이력서 문서를 여러 벌 둔다(JSONB 한 건, 낙관적 잠금, 논리삭제). 목록이 문서를 읽지 않도록 완성 여부는 `is_complete`로 물질화하며 POST·PUT만 쓰고 제출 판정은 문서로 다시 계산한다. `job_attempt_portfolio`는 회차별 불변 스냅샷이고 `(attempt_id,student_uid)`→`job_application_attempt(id,portfolio_owner_uid)`, `(student_uid,portfolio_id)`→`student_portfolio(student_uid,id)` 복합 FK로 같은 학생임을 보장한다. 이를 위해 회차에 `UNIQUE(id,portfolio_owner_uid)`를 더한다. `job_attempt_portfolio_file`은 스냅샷이 참조한 파일로, 교직원·제출 학생의 파일 권한을 JSONB 스캔 없이 PK로 판정하고 파일 행 삭제를 막는다. `file_object`에 `owner_kind='STUDENT_PORTFOLIO'`(owner_id=학생, 버전끼리 공유)와 슬롯 `PORTFOLIO_PHOTO`·`PORTFOLIO_DOCUMENT`를 더한다. 복구는 앱을 먼저 되돌리고 추가 표·이력을 보존한다. 2026-11-09 대표 포트폴리오(161, Astra 승인 revision 2, 정본 `.ai/handoff-db/0011-portfolio-representative/`): `student_portfolio.is_representative`(기본 false)와 `CHECK(NOT is_representative OR deleted_at IS NULL)`, 학생당 한 벌 `uq_student_portfolio_representative(student_uid) WHERE is_representative`. 지정·해제는 `student_portfolio_event` 의 `REPRESENT`·`UNREPRESENT` 로 쌓고 판(version)을 올리지 않는다. 대표 한 벌만 학생 상세 권한(`growth.resolve_student`)의 교직원이 `GET /students/{id}/representative-portfolio`(+`/files/{fileId}`)로 읽고, 열람은 `job_access_event` 에 `STUDENT_PORTFOLIO`·`FILE` 로 감사한다. 삭제는 같은 UPDATE 에서 대표를 내린다. 자소서 투영의 문항은 `JOB_RESUME_CATEGORY` 분야 라벨이다.

2026-11-02 비교과 선착순 선발·공통 집계(152): `dc.program.selection_method`는 `REVIEW/FIRST_COME`, `selection_capacity`는 모집 정원 이하의 선발 정원이다(NULL은 기존 모집 정원을 사용). 예전 공고는 선발 방식을 저장하지 않았으므로 REVIEW로 보존하며 임의 선발하지 않는다. 명시적인 심사→선착순 변경은 기존 대기를 신청 순으로 선발 정원까지 처리한다. 선착순 신청은 선발 정원까지 SELECTED, 이후 모집 정원까지 PENDING이며 모집 정원이 차면 거절한다. 공고 행 잠금 획득 뒤 새 SQL로 인원을 읽어 동시 신청을 직렬화한다. `program_application_counts`는 취소 시각이 없고 CANCELLED가 아닌 신청의 집계를 제공하며 홈·목록·상세·통계가 공유한다. 신청자 명단의 학생/담당 범위 권한은 유지한다. 선발 이력·selected_at·사전 설문 알림은 수동 선발과 공통 경로를 사용한다. 복구는 앱을 먼저 되돌리고 추가 열·뷰와 이력을 보존한다.

2026-10-30 재응시 허용 취소(149): `dc.diagnosis_retake`에 `CANCELLED` 상태와 `cancelled_at`·`cancelled_by`(교직원 FK)를 추가한다. 이미 완료된 건은 취소하지 않으며, 승인 시각·승인자·진단 이력은 보존한다. 기존 열린 요청 부분 UNIQUE는 PENDING/APPROVED에만 적용되어 취소 후 새 요청을 허용한다. 학생 단위 트랜잭션 잠금과 승인 ID 조건으로 재허용·취소의 경쟁을 제어한다. 이전 앱으로 복구할 때 취소 기록과 추가 컬럼은 유지하고, CANCELLED 행이 있는 상태에서 구 CHECK 제약을 복원하지 않는다.

2026-10-12 연도별 CARE 7+ 자격(124): `dc.care7_annual_access`는 `(student_uid, year)` 기본키와 학생 FK, 근거 로드맵 버전, 자격 기록 시각을 보관한다. 앱에는 SELECT/INSERT만 허용하며 연중 재진단은 기존 행을 변경하지 않는다. 1월 1일에는 새 연도 행의 유무로 판정하므로 일괄 삭제·스케줄러가 필요 없다. 125는 기존 학생 메뉴 인덱스를 유지하면서 `stu-mypage.4` 기록 메뉴를 추가한다. 복구는 앱을 먼저 되돌리고 추가 테이블의 자격 기록을 보존한다.

이 문서는 ERD, 이름 규칙, DDL 변경 순서를 소유한다. 컬럼의 정확한 type/default/constraint는 migration SQL이 최종 근거다. 스키마를 바꾸는 작업은 migration과 이 문서를 한 커밋에서 함께 갱신한다.

2026-09-30 비교과 공고 연결(110): `program.notice_at`은 예약 공개 시각(`timestamptz`),
`apply_start_time/apply_end_time/run_start_time/run_end_time`은 기존 날짜에 대응하는 한국 시간(`time`)이다.
기존 날짜만 있는 기록의 시간은 NULL로 유지한다. `application_questions`는 공고에 종속된 순서 있는 질문 정의이며,
신청 답변과 당시 질문은 기존 `program_apply.snapshot.applicationAnswers`에 보관한다.
파일은 기존 `file_object`를 재사용하며 `PROGRAM/PROGRAM_ATTACHMENT`,
`PROGRAM_APPLICATION/PROGRAM_APPLICATION_ATTACHMENT` 용도를 추가한다. 바이너리는 DB에 저장하지 않는다.
검증과 복구 절차: [비교과 공고 연결 검증](docs/PROGRAM_CONTENT_2026-09-30.md).

2026-09-30 비교과 복수 담당자(111–112): `program_manager(program_id, staff_uid, position)`로
프로그램과 교직원의 다대다 관계 및 표시 순서를 저장한다. 이름은 알림 수신자 식별키로 사용하지 않는다.
기존 담당자명은 직원 이름이 정확히 한 명과 일치할 때만 이관한다.
신청 알림은 기존 `notification`의 `PROGRAM_APPLICATION` 종류로 담당자별 기록한다.
검증과 복구 절차: [담당자 알림·사전 설문 시각 검증](docs/PROGRAM_MANAGERS_2026-09-30.md).

2026-09-30 로그인 조회 보완(113): 로컬 `academic.v_usr_inf`의 학번 해석식과 `intg_uid`에
비고유 인덱스를 추가한다. 원본 데이터·뷰·권한·중복 계정 거부 규칙은 유지한다.

## 1. 네이밍 규칙

| 대상 | 표준 | 예 |
|---|---|---|
| schema | 짧은 소문자 단수 | `dc` |
| table | **단수형 `snake_case`** | `job_application`, `growth_entry` |
| column | `snake_case` | `student_uid`, `created_at` |
| 일반 PK | `id`; 외부 정체성 PK는 도메인명 유지 | `id`, `intg_uid` |
| FK | 참조 의미 + `_id`; 사람 정체성은 `_uid`; 코드값은 `_code` | `request_id`, `student_uid`, `status_code` |
| boolean | 긍정형 `is_*`, `has_*`, 또는 명확한 상태 동사 | `is_active`, `wished` |
| timestamp | `timestamptz`; 사건 시각은 `*_at` | `created_at`, `occurred_at` |
| 날짜만 | `date`; 이름은 `*_date` 또는 업무상 자연어 | `deadline_date` |
| 변경 추적 | `created_at/by`, `updated_at/by`; soft delete는 `deleted_at/by` | — |
| version | 낙관적 잠금이 필요한 mutable aggregate에 integer `version` | `roadmap.version` |
| event table | `{aggregate}_event`; append-only | `counsel_event` |
| PK constraint | `pk_{table}` | `pk_job_application` |
| FK constraint | `fk_{table}_{column}` | `fk_job_application_student_uid` |
| unique constraint | `uq_{table}_{purpose}` | `uq_job_stage_position` |
| check constraint | `ck_{table}_{purpose}` | `ck_growth_entry_dates` |
| index | `ix_{table}_{purpose}` | `ix_job_posting_listing` |

기존 migration에 이미 존재하는 이름은 호환성을 위해 유지한다. 새 객체부터 위 표준을 적용하며 단순 이름 통일만을 위한 파괴적 rename migration은 만들지 않는다.

## 2. 설계 규칙

- 학사 원천 데이터는 읽기 전용 projection으로 취급한다.
- FK, unique, check로 표현할 수 있는 정합성은 DB가 보장한다.
- CHECK는 NULL도 통과하므로 nullable 값·빈 배열을 별도로 검증한다. 같은 학생 소유여야 하는 부모/자식 관계는 학생 키를 포함한 복합 FK로 보장한다.
- 상태 전이·배정·코멘트·권유는 event table에 append-only로 쌓는다.
- 화면 표시용 파생값과 통계는 원본 행에 중복 저장하지 않고 query/view/API에서 계산한다. 성능상 물질화가 필요하면 갱신 계약을 함께 정의한다.
- JSONB는 구조가 실제로 가변적인 payload/snapshot에만 쓴다. 검색·join·권한 판정 필드는 정규 컬럼으로 둔다.
- 모든 목록 API는 예상 filter/sort/pagination query와 이를 받치는 index를 작업지시서에 적는다.
- 개인정보와 역할 권한은 API에서 검사하며 프론트 필터를 보안 경계로 쓰지 않는다.
- migration은 additive 우선, backfill 후 constraint 강화 순서로 작성한다.

## 3. 핵심 ERD

```mermaid
erDiagram
    PERSON ||--o| STUDENT : "is"
    PERSON ||--o| STAFF : "is"
    DEPARTMENT |o--o{ STUDENT : "contains"
    DEPARTMENT ||--o{ ORG_ASSIGNMENT : "scopes"
    STAFF ||--o{ ORG_ASSIGNMENT : "holds"
    STAFF ||--o{ ADVISOR_ASSIGNMENT : "advises"
    STUDENT ||--o{ ADVISOR_ASSIGNMENT : "assigned"

    STUDENT ||--o{ COUNSEL_REQUEST : "requests"
    STAFF |o--o{ COUNSEL_REQUEST : "handles"
    COUNSEL_REQUEST ||--o| COUNSEL_RECORD : "produces"
    COUNSEL_REQUEST ||--o{ COUNSEL_EVENT : "records"
    STUDENT ||--o{ ADVISOR_ASSIGNMENT : "assignment history"
    STAFF ||--o{ ADVISOR_ASSIGNMENT : "advises"

    STUDENT ||--o{ DIAGNOSIS_ATTEMPT : "takes"
    DIAGNOSIS_ATTEMPT ||--o| DIAGNOSIS_RESULT : "has"
    STUDENT ||--o{ STUDENT_TYPE_EVENT : "classified"

    PROGRAM ||--o{ PROGRAM_APPLY : "receives"
    STUDENT ||--o{ PROGRAM_APPLY : "submits"
    PROGRAM ||--o{ PROGRAM_WISHLIST : "saved"
    STUDENT ||--o{ PROGRAM_WISHLIST : "owns"

    STUDENT ||--o| ROADMAP : "owns"
    ROADMAP ||--o{ ROADMAP_AXIS : "contains"
    ROADMAP_AXIS ||--o{ ROADMAP_ITEM : "contains"
    STUDENT ||--o{ ROADMAP_SNAPSHOT : "retains"
    STUDENT ||--o{ ROADMAP_EVENT : "records"

    STUDENT ||--o| GROWTH_PROFILE : "owns"
    GROWTH_PROFILE ||--o{ GROWTH_ENTRY : "contains"
    GROWTH_PROFILE ||--o{ GROWTH_EVENT : "records"
    GROWTH_ENTRY |o--o{ GROWTH_EVENT : "references"
    GROWTH_ENTRY ||--o{ GROWTH_ENTRY_FILE : "attaches"

    COMPANY |o--o{ JOB_POSTING : "publishes"
    JOB_POSTING ||--o{ JOB_STAGE : "defines"
    JOB_POSTING ||--o{ JOB_APPLICATION : "receives"
    STUDENT ||--o{ JOB_APPLICATION : "submits"
    JOB_APPLICATION ||--o{ JOB_APPLICATION_ATTEMPT : "retries"
    JOB_APPLICATION ||--o{ JOB_APPLICATION_EVENT : "records"

    STUDENT ||--o{ STUDENT_PORTFOLIO : "owns"
    STUDENT_PORTFOLIO ||--o{ STUDENT_PORTFOLIO_EVENT : "records"
    STUDENT_PORTFOLIO ||--o{ JOB_ATTEMPT_PORTFOLIO : "snapshotted"
    JOB_APPLICATION_ATTEMPT ||--o| JOB_ATTEMPT_PORTFOLIO : "attaches"
    JOB_ATTEMPT_PORTFOLIO ||--o{ JOB_ATTEMPT_PORTFOLIO_FILE : "references"
    FILE_OBJECT ||--o{ JOB_ATTEMPT_PORTFOLIO_FILE : "kept by"
```

ERD의 세부 보조·코드·권한·AI·파일 테이블은 아래 migration 인덱스와 실제 DDL을 따른다.

권한 범위 `dc.staff_student_scope` 는 테이블이 아니라 **뷰**다(009). `fixture_student_scope`(개발 fixture 명시 부여) ∪ `org_assignment` 파생(교직원↔학과, 학생의 `(college_code,dept_code)` 로 조인) ∪ `advisor_assignment` 활성 행(교수↔학생 1:1, 0003 예정). 권한을 행으로 복사해 동기화하지 않는다 — 배정 표가 곧 권한이다.
**179(0022, Astra 조건부 승인 · 로컬 적용·팀장 검증 2026-11-26, 서버 미배포)**: 다섯 번째 가지 `department_academic` 추가 — 활성 학과 배정(`dc.department_academic_grant` = `org_assignment` ∪ `department_staff_assignment`)의 **학사 학생 전체**(`dc.department_academic_student_scope`, 서비스 행 `dc.student` 유무 무관). `student_login_source` 와 같은 소속 규칙(학과=HAKBU_CD, 단대=그 학과 COL_CODE, override 우선)을 `hakbu_cd`·`intg_uid` 인덱스 순서로 다시 쓴 것이며 결과 동일성은 계약 테스트가 지킨다 — `student_login_source` 에 직접 조인하면 COALESCE 때문에 학과 술어가 인덱스로 못 내려간다. 같은 쌍이 여러 source 로 나올 수 있으므로 소비처는 EXISTS·집합으로만 읽는다.

`dc.seed_source.path` 는 **최초 import 시점의 원본 경로를 보관하는 키**다(`src_v2/data/…`·`src_admin/data/…`). 시드 파일의 물리 위치가 `backend/seeds/{v2,admin}/` 로 옮겨져도(0003) 키는 바뀌지 않는다 — `import_issue.source_path` FK 와 013·023·026·038 의 backfill 리터럴이 이 키를 참조한다. `seed.py` 가 물리 경로 → 키 매핑을 담당한다.

## 4. DDL migration 인덱스

| 번호 | 파일 | 소유 영역 |
|---|---|---|
| 001 | `001_foundation.sql` | person/student/학사 projection/역량 기초 |
| 002 | `002_counsel_roadmap.sql` | 상담·진단·프로그램·로드맵 기초 |
| 003–008 | `003_access.sql`–`008_precomputed_diagnosis.sql` | 접근 범위·idempotency·교수배정·진단 보강 |
| 009–014 | `009_administration.sql`–`014_counsel_topic_reference.sql` | 코드·권한·조직·메뉴·상담 주제 |
| 015–017 | `015_diagnosis_events.sql`–`017_factor_label_management.sql` | 진단 이벤트·요인 정의 |
| 018 | `018_program_operations.sql` | 비교과 운영·신청·벌점 |
| 019–021 | `019_ai_artifacts.sql`–`021_ai_resume_review.sql` | AI 실행·산출물·이력 |
| 022–023 | `022_job_operations.sql`–`023_job_seed.sql` | 채용·기업·지원·찜·자소서 |
| 024 | `024_roadmap_operations.sql` | 로드맵 생성·수정·요청·스냅샷 |
| 025–026 | `025_growth_operations.sql`–`026_roadmap_growth_backfill.sql` | 성장·포트폴리오·비교과 찜·backfill |
| 027 | `027_counsel_type_code.sql` | 상담 종류 코드 보정·필수화·트랙 정합성 |
| 028 | `028_followup_diagnosis_scores.sql` | 시연용 후속진단 결과 보정·적재 (운영 적용 위험은 아래 평가서 참조) |
| 029 | `029_constraint_null_gaps.sql` | 비교과 CHECK 두 개의 NULL·빈 배열 통과 구멍 교정 (F3) |
| 030 | `030_history_ownership_fk.sql` | 진단 코멘트·로드맵 요청이력의 학생 소유권 복합 FK (F5) |
| 031 | `031_diagnosis_lookup_index.sql` | 진단 코멘트·권유·유형이력 최신 1건 조회 인덱스 (F4) |
| 032 | `032_student_list_live_counts.sql` | 명단의 상담·비교과 집계를 roster JSON 에서 실적 조회로 교체 (F2) |
| 033–034 | `033_diagnosis_factor_identity.sql`–`034_diagnosis_factor_backfill.sql` | 진단 요인 정체성·backfill |
| 035 | `035_counsel_operations.sql` | 상담 운영(가용시간·제외시간·집단상담·운영 이벤트) |
| 036–037 | `036_communications.sql`–`037_notification_delivery.sql` | 공지·알림·알림 배달 트리거 |
| 038 | `038_counsel_fixture_backfill.sql` | 상담 운영 fixture backfill (시드 후 재실행) |
| 039–041 | `039_authority_inheritance.sql`–`041_admin_menu_seed.sql` | 권한 계승(`auth_role` 보강·`auth_user_event`)·권한 시드·관리자 메뉴 시드 |
| 042 | `042_student_list_truth.sql` | 0003 E1 — `dc.student_list` 재정의: 유형=`student_type_event`만, 이수·상담 건수=이벤트 count, `roster` jsonb 폴백 제거. 의존 뷰 `diagnosis_status` 재생성 |
| 043 | `043_student_department_backfill.sql` | 0003 E1 — 더미 학생 `(college_code,dept_code)` 유일성 가드 backfill (시드 후 재실행) |
| 044 | `044_staff_profile_merge.sql` | 0003 E2 — 교수 그룹 항목 키(`title·major·room`)를 `staff.profile`에 병합 |
| 045 | `045_advisor_assignment.sql` | 0003 E3 — `dc.advisor_assignment` + release-once 트리거 + `staff_student_scope` 뷰 세 번째 가지 + 학과 인덱스 2개 |
| 046 | `046_advisor_assignment_backfill.sql` | 0003 E3 — 배정 fixture·조교/교수 `org_assignment` fixture (시드 후 재실행) |
| 047 | `047_main_popup.sql` | 0003 E5a — `dc.main_popup`(학생 메인 캐러셀). 공지와 생명주기가 달라 별도 표(설계안 `notice.kind` 대신) |
| 048 | `048_main_popup_seed.sql` | 0003 E5a — 팝업 시드 (시드 후 재실행) |
| 049 | `049_counsel_topic_group_by_type.sql` | 0003 E4 — `counsel_request.topic_group` 생성식을 `type_code`로 분기(PROF→`PROF_COUNSEL_TYPE`). 교수상담 분류가 기존 코드 그룹으로 FK 검사됨 |
| 050 | `050_prof_counsel_record_backfill.sql` | 0003 E4 — 교수 발의 상담 fixture 7건 → `counsel_request(DONE)`+`counsel_record`+이벤트 (시드 후 재실행) |
| 051 | `051_professor_organization.sql` | 교수 소속의 유일한 대학·학과 일치만 코드 배정으로 이관. 미해결 소속은 import_issue 기록 |
| 052 | `052_gpa_policy.sql` | 명시적 GPA 정책·학기 순서, 수강학점 가중평균 함수와 학생 목록 연결. 정책 자동 활성화 없음 |
| 053 | `053_academic_mirror.sql` | 별도 `academic` 스키마에 학사 원본 9개 테이블·174개 컬럼과 검증 이력 `sync_run`. 원본 PK를 추정하지 않으며 중복 행도 보존. `dc` 업무 데이터 변경 없음 |
| 054 | `054_academic_staff_mirror.sql` | 상담사 등록·담당 단대·조교 담당 학과 원본 3개 테이블, 59컬럼 보관 |
| 055 | `055_academic_directory.sql` | 관리자 인원·조직·상담사·조교 배정·겸직 읽기 뷰. 원본 스키마와 비밀번호 노출 차단 |
| 056 | `056_academic_directory_menu.sql` | 회원관리의 학사 인원·조직 조회 메뉴 등록 |
| 057 | `057_psych_test_result.sql` | 0004 — `dc.psych_test_result`: 심리상담 신청 1건당 결과 1건(`request_id` UNIQUE), 척도 jsonb, DRAFT/DONE. 마지막 localStorage 업무 데이터(`dc_psych_tests`) 퇴역 |
| 058 | `058_psych_menu.sql` | 0004 — 심리상담사 `menu_auth`에서 진단 관리·집단상담 제거(CARE 7+ 소속), `counsel.6` 추가 심리상담신청 등록 |
| 062 | `062_retire_roster_dummies.sql` | 로스터 더미 학생(`studentsRoster.json` 112 + `counselSeedStudents.json` 5) 및 종속 행 전부 삭제. `person.source='fixture'` 이고 상세 3명이 아닌 학생만. append-only 가드는 이 마이그레이션 안에서만 내린다. 시드도 더 이상 더미를 만들지 않는다(`seed.py`) |
| 059 | `059_student_login.sql` | 학사 학생 로그인 조회 뷰·로컬 정보 재정의·8시간 세션 |
| 060 | `060_requested_student.sql` | 요청 학생 20180001 홍길동을 로컬 서비스 DB에 등록. 원본 변경 없음 |
| 061 | `061_student_login_enrollment_permissions.sql` | 확인된 학사 학생의 최초 로그인 등록 권한 |

다음 migration 번호는 작업 시작 시 `backend/migrations/`를 다시 조회해 결정한다. 이미 사용된 번호나 파일은 수정하지 않는다.

### 2026-09-16 추가분

| 번호 | 소유 영역 |
|---|---|
| 063–064 | 개발 학생 로그인·학번 fixture |
| 065–066 | 핵심역량 배점·집계·통계 |
| 067 | 심리상담센터 연계·상태 이벤트 |
| 068 | 개발용 직무별 로드맵 템플릿 |
| 069 | 진단 원문 보존 + 숫자 점수 projection |
| 070 | 비교과 분류·참가 대상 |
| 071–074 | 학과 교직원 배정·기업회원·학사 소속과 상담 배정 분리 |
| 075 | 성장 입력용 분류·자격·직무 카탈로그 |
| 076–078 | 학습 문항·주간 게시·학생 풀이·메뉴·초기 단어 |
| 079–082 | TOEIC 단어 정규 컬럼·게시 관계·단어 카탈로그·선택 수 |
| 083 | 심리검사 결과 `(request_id,student_uid)` 소유권 FK, 척도 배열·스냅샷 객체 CHECK |
| 084 | 상담 이력 `(request_id,created_at,id)` 조회 인덱스 |
| 085 | 상담 예약의 시작·종료 시각 쌍 및 날짜 CHECK. 날짜만 있는 상담 기록은 허용 |
| 086 | SMS 학생별 차단 현재 상태·버전 및 변경 불가 등록/해제 이력 |
| 087 | 관리자 로드맵 메뉴 비활성화, 비교과/SMS 블랙리스트 메뉴 및 관리자 권한 |
| 088 | `auth_role.portal`(admin/student/NULL)·`version`(역할별 `menu_auth` 집합 낙관적 잠금), `menu_auth` INSERT/DELETE 권한 — 메뉴관리 역할별 노출(0006) |
| 089 | 역할 `student`·`company`·`external` 등록, 기존 역할 포털, 학생 포털 메뉴 `stu-*` 42건 시드(+`menu_auth` student) |

### 2026-12-02 추가분 (0032)

| 번호 | 소유 영역 |
|---|---|
| 193 | 학사 사본 학생 범위 = 2014학번(입학일) 이후 + 재학·휴학. 규칙 함수 `academic.outside_student_cohort`(IMMUTABLE), 사람·수강·역량·전공 4표의 기존 행 정리(`dc.student` 보유 학생 보호, 재실행 0행, 동기화 advisory 잠금 480093 try-lock). 동기화가 같은 함수로 스테이징을 거른다 |
| 194 | `dc.diagnosis_status` 재정의 — 원천을 `dc.student_list` 에서 `dc.student_login_source`(학사 학생 전체)로. 앞 15열 이름·순서·타입 불변 + `hofc_sta_cd`·`has_account` 추가. 재학 한정은 API 가 건다 |
| 196 | 로드맵 칸 DB 실물 연결(0034·0035) — `dc.roadmap_item` 에 `link_kind`(PROGRAM·COURSE·ECO_PROGRAM, 코드표 `ROADMAP_LINK_KIND`)·`course_curi_num`·`course_term`·`course_state`·`eco_program_id`·`eco_topic_id`·`link_url`·`link_snapshot`·`source_refs`, 종류별 키 CHECK·축 CHECK, 학생별 실물 1회 부분 UNIQUE 3종. 확정 계획 모양 트리거 = 축별 BASE 칸 수 범위(IAP 0~5·CORE 0~8·GROWTH 1~5). 완료 출처 `COURSE_PASSED`·`ECO_COMPLETED`·`STUDENT_CHECK`. 동기화 사건은 actor NULL + 원인(ACADEMIC_SYNC·ECO_SYNC) 필수. `dc.roadmap_request` 선택형 요청 열(`change_op`·`change_link`). 개설강좌 학기 인덱스. 정합 함수 `dc.reconcile_roadmap_links`(소유자 실행). `dc_app` 읽기 뷰 8개 `dc.roadmap_*`(학사·이뤄드림, 성적·평점 비노출) |
| 197 | 강의 후보 점조회 인덱스 — `academic.dc_v_subj_inf(curi_num)`·`dc_v_curri_inf(curri_year,curi_num,dept_cd)`. 학생 1명 강의 후보 2.6~3.4초 → 44~86ms |

전체 구조·정규화 판단 및 적용 범위는 [2026-09-16 DB 리뷰](docs/DB_REVIEW_2026-09-16.md),
테이블별 모든 컬럼·제약·인덱스·트리거·앱 권한과 뷰 정의는
[전체 명세](docs/dbmeta/SCHEMA_INVENTORY_2026-09-16.md)를 본다.
심리검사 결과 저장은 편집 시작 시점의 `expectedVersion`을 필수로 받으며,
신규 작성은 0, 기존 결과는 조회 버전과 일치할 때만 저장한다(불일치 409).

2026-09-10 로컬 `dreamcatch` 읽기 전용 실측: migration 28개(029~032 적용 후 32개), 테이블 77개, view 5개, index 144개(PK/UNIQUE 포함), FK 172개, CHECK 139개. 운영 서버 실측값은 아니다. 구조 평가·미해결 사항은 [.ai/db/SCHEMA_REVIEW_2026-09-10.md](.ai/db/SCHEMA_REVIEW_2026-09-10.md)에 기록한다. 이 수치는 migration 추가 시 달라진다.

## 5. 변경 체크리스트

2026-10-02 AI 코멘트 저장(117/118): 기존 `ai_run`·`ai_comment`를 재사용한다. `ai_run.comment_scope`와 학생·종류·대상·열람 범위·최신 시각의 부분 인덱스, `ai_comment.metadata`(근거·안내·생성 시각·소요 시간)를 추가한다. 본문·입력 스냅샷·모델·요청자와 함께 하나의 트랜잭션으로 저장하고 기존 append-only 규칙을 유지한다. 상담/로드맵 검토 종류 코드는 별도 데이터 마이그레이션 118에서 등록한다. 최초 운영 기록은 [AI 코멘트 운영 기록](deploy/AI_COMMENTS_OPERATIONS.txt)을 따른다.

2026-10-08 최종 AI 프로세스는 위 열람 범위 분리 결정을 대체한다. 진단·종합 코멘트는 학생 범위 저장본을 학생과 관리자가 함께 열람한다. `counsel_ai_refresh`(119)는 학생별 상담 이력 분석 갱신 요청·revision·재시도·lease를 보관하며, 미처리 요청의 `retry_at` 부분 인덱스를 사용한다. `ai_comprehensive_claim`(120)은 학생+KST 날짜 PK와 고유 token·만료 시각으로 하루 생성 요청을 예약한다. 두 테이블은 학생 FK를 갖고 앱에는 SELECT/INSERT/UPDATE만 허용한다. 진로취업 AI 상담일지는 기존 append-only `ai_run`의 생성 receipt 및 입력 해시로 정식 저장을 검증하고 본문 직접 수정은 허용한다. 최종 업무 규칙은 `PROCESS.md`, 배포·복구는 [로컬 AI 운영 절차](docs/LOCAL_AI_WORKFLOW.md)를 따른다.

2026-09-16 퀘스트 성장 추가(090/091): `quest_growth_account`(학생별 XP 누계), `quest_attendance`(학생+출석일 PK), `growth_xp_event`(출처별 지급 원장). 운영 코드 `QUEST_XP_REWARD`, `QUEST_SEMESTER`. 관계·인덱스·권한·API·확정 정책은 [퀘스트 성장 명세](docs/QUEST_GROWTH.md)를 따른다. 관리자 퀘스트 등록 및 비교과 보상 화면은 후속 범위다.

- [ ] ERD 관계 반영
- [ ] 새 table/column/index/constraint 이름 표준 확인
- [ ] query와 index 대응표가 작업지시서에 있음
- [ ] seed/backfill/rollback 또는 roll-forward 복구 절차가 있음
- [ ] mock JSON → API response 계약 테스트가 있음
- [ ] `DB.md` §8-3 이관 상태 갱신

2026-09-16 경험일지 보완(092): 기존 `growth_entry(kind_code=JOURNAL)`·`growth_event`를 학생/상담사/자소서가 공유한다. 학생별/종류별 정렬 인덱스를 추가했다. 권한·API·검증·복구는 [경험일지 연결 명세](docs/GROWTH_JOURNAL.md)를 따른다.

2026-12-02 학사 사본 2014학번 이후 + admin 모집단 재학생(193·194, 0032 — Astra 승인 rev2 조건부, **구현 완료 · 격리 테스트 DB 적용·193 재실행 0행 확인 · 로컬 DB 적용 2026-12-02(백업 `local-before-migrate-20261202052747861.dump`) + A-3 VACUUM · 서버 미배포 · 팀장 검증 대기**): 193 = 규칙 함수 `academic.outside_student_cohort` + 사람·수강·역량·전공 4표 정리(`dc.student` 보호, advisory try-lock 480093). 동기화 `sync_academic.py` dc-views 가 스테이징 값 검증 뒤·`ROW_DROP` 전에 같은 함수로 거르고(`sourceRows`·`cohortExcluded` 보고, 거르는 4뷰는 `unchanged` 지름길 미사용, 사람 표 없이 학생 뷰만 스테이징되면 `SCHEMA_DRIFT/COHORT_SOURCE_MISSING`). 194 = `dc.diagnosis_status` 원천을 `dc.student_login_source` 로(앞 15열 불변 + `hofc_sta_cd`·`has_account`). API: `/stats/overview scope=all` 모집단·`/diagnosis/status`·`/summary` 대상 = 학사 재학생(`student_contact.ENROLLED`), 진단현황 행에 `hasAccount` 1개 추가 — 그 밖 키·타입 불변. 인덱스 추가 없음. **서버 반영 시 동기화 이미지와 193 을 같은 배포에.** 복구: 데이터는 백업 dump 에서 4표 `TRUNCATE` 후 `pg_restore --data-only -t …`(원장 193 유지), 194 는 새 마이그레이션으로 115 정의 재생성(`DROP VIEW` 후 재생성·`GRANT SELECT … TO dc_app`).

2026-12-01 교과 핵심역량 = 학점 × 평점 × 반영비율(189, 0029 보완 — Astra 승인 amendment-189 rev2, **구현 완료 · 격리 테스트 DB 001~189 적용·재실행 no-op 확인 · 로컬 DB 미적용(팀장이 `docker:migrate`) · 서버 미배포 · 팀장 검증 대기**): `dc.student_core_competency_course` 만 같은 열(`student_uid varchar(40)`·`competency_code text`·`score numeric`)로 `CREATE OR REPLACE`. 학교 산출식(사용자 제공 2026-12-01) — 188 의 마지막 이수 1행마다 `get_cdt × (등급 S → 4.5 · U → 0 · 그 밖 gpa)` 를 한 열로 고르고 축마다 `sum(w × cap_point × 0.01)`(나눗셈 대신 곱 — scale 최대 5). 학점·평점 NULL 이수는 0 기여, 반올림·환산 없음. 마지막 이수·대상 조건·인덱스·권한 불변(COMMENT 만 새 의미), API 키·타입 불변(값이 약 1/10 규모로 바뀜), 비교과 뷰 불변.

2026-11-30 교과 핵심역량 반복 이수 = 마지막 이수만(188, 0029 보완 — Astra 승인 amendment-188 rev2, **구현 완료 · 격리 테스트 DB 적용·재실행 no-op 확인 · 로컬 DB 적용 2026-11-30(`docker:migrate`, 백업 후) · 서버 미배포 · 팀장 검증 대기**): `dc.student_core_competency_course` 만 같은 열로 `CREATE OR REPLACE`. 과목 = (학생, `grad_div`, `curi_num`) 마다 `DISTINCT ON` 으로 마지막 이수(Y) 1건(`year` 내림차순, 같은 해 학기 1 → 3 → 2 → 4, 학기 NULL·모르는 코드는 같은 해 가장 이른 것, 동률은 `course_cls` 큰 쪽)의 배정만 합한다. 그 강좌에 배정이 없으면 0 기여. 인덱스·권한·대상 조건 불변(COMMENT 만 새 의미), API·화면 불변. `DB.md` §9 #55 해소.

2026-11-30 핵심역량 교과·비교과 분리(187, 0029 — Astra 조건부 승인 rev2, **구현 완료 · 격리 테스트 DB 적용·재실행 no-op 확인 · 로컬 DB 적용 2026-11-30(`docker:migrate`, 백업 후) · 서버 미배포 · 팀장 검증 대기**): 0026 합산 화면을 대체한다. 인덱스 `academic.ix_dc_v_lect_cap_inf_course (year, smt, grad_div, curi_num, course_cls) INCLUDE (cap_div, cap_cd, cap_point)`(비유일 — 사본은 원천 행 보존). 읽기 뷰 `dc.student_core_competency_course(student_uid, competency_code, score)` = 이수 완료(`finish_yn='Y'`) 수강 × 강의계획서 CORE ACE1~5 배정 원값 합(환산 없음, 학생당 수강⋈배정 1회), `dc.student_core_competency_program(student_uid, competency_code, score)` = 이뤄드림 지급 합. 둘 다 점조회 전용·소유자 권한·`dc_app` SELECT, 대상은 학사 원본 학생 중 override·fixture 제외(183 과 같음), 원천이 하나라도 있으면 5축(없는 축 0). 183 `student_core_competency_combined`·180 `academic_student_core_competency` 는 expand 단계라 남기고 COMMENT 로 DEPRECATED 표시 — DROP 은 새 API 가 모든 환경에 배포된 뒤 별도 마이그레이션. 프로필 API 새 키 `courseCompetencyScores`·`programCompetencyScores`(실학생 `coreCompetencySource` 는 null). 학사 동기화 보고에 `lectCapKeyDuplicates`(보고만). 상세·조건은 `.ai/handoff-db/0029-core-competency-course-program-split/`.

2026-11-30 원천 자동 복제·실패 알림(185·186, 0028 — Astra 조건부 승인 rev2, **구현 완료 · 격리 테스트 DB·로컬 적용 2026-11-30 · 서버 미배포**): 185 `dc.source_sync_run`(원천별 실행 1건=1행, `source` ACADEMIC|ECO · `plan` daily|weekly|manual · `status` SUCCESS|FAILED|SKIPPED · 고정 `failure_code` · 건수만 든 `summary`, append-only 트리거, `dc_app` SELECT) · `dc.source_sync_alert_ack`(`alert_key` = `RUN:<id>` 또는 `STALE:<원천>:<계획>:<최근 실행 id|NONE>`, 확인은 전역 1회, `dc_app` SELECT·INSERT). 186 이뤄드림 두 뷰의 원천 그대로 사본 `eco.vw_eco_roadmap_program_topic`(54컬럼, PK program_id+topic_id) · `eco.vw_eco_roadmap_application`(11컬럼, PK application_id, UNIQUE(application_id, student_id)) — 컬럼·타입은 `backend/eco/vendor_view_columns.json`(업체 메타 실측)에서 생성, JSON·HTML 은 `text` 원문. 지급 행 FK 를 새 사본으로 옮기고(`NOT VALID`·DEFERRABLE) `eco.roadmap_application` 을 퇴역(DROP, CASCADE 없음). 학사 사본은 스키마 변경 없이 공개만 「바뀐 행만」(행 텍스트 sha256 다중집합 diff)으로 바뀌었다. API `GET /system/source-sync/alerts` · `POST …/alerts/ack`(admin 전용). 실행·검증 기록은 `.ai/handoff-db/0028-nightly-source-sync/`, 절차는 [ACADEMIC_SYNC.md](docs/ACADEMIC_SYNC.md).

2026-11-27 내 성장 목표 기업(184, 0027 — Astra 조건부 승인 rev2, **구현 완료 · 격리 테스트 DB 적용·재실행 확인 · 로컬 적용 2026-11-27 · 서버 미배포**): `dc.growth_profile.target_company text NULL`(학생이 직접 적은 목표 기업, `ck_growth_profile_target_company` = 1~200자·앞뒤 공백 없음·제어문자 없음). 확정 로드맵에 상담사가 정한 기업(`roadmap.target_company` 객체의 `name`)이 있으면 화면은 그쪽을 보이고 학생 값은 보존만 한다 — 서로 복사하지 않는다. `PATCH /students/{id}/growth/profile` 은 보낸 키만 바꾸는 부분 갱신(생략≠null)으로 바뀌고 이력은 기존 `growth_event(PROFILE_UPDATE)` before/after 에 `targetCompany` 를 더한다. 기업 제출 포트폴리오·부트 프로필 `targetCompany` 에는 싣지 않는다. 인덱스 없음(PK 점조회). 상세·조건은 `.ai/handoff-db/0027-growth-target-company/`.

2026-11-27 핵심역량 교과+비교과 합산(183, 0026 — Astra 조건부 승인 rev2, **Sol 구현·로컬 적용 2026-11-27, 업체 수집(`--publish`) 전이라 로컬 `eco` 0행, 팀장 검증 대기, 서버 미배포**): 새 스키마 `eco`(이뤄드림 업체 사본, `dc_app` 권한 없음) — `eco.sync_run`(집계만·append-only)·`eco.roadmap_application`(지급 이력 있는 신청서 원값)·`eco.roadmap_application_skill_point`(원소 1행, `(student_id, essential) INCLUDE (point)`). 읽기 뷰 `dc.student_core_competency_combined(student_uid, competency_code, academic_score, program_score, score)` = 180 교과 + 업체 지급 합(환산 없음, 점조회 전용, 소유자 권한·`dc_app` SELECT). 대상은 학사 원본 학생만 — local·override·fixture 계정 제외. 교과가 5행·5코드가 아니면 학생 전체 제외(부분 합 금지). 프로필 API 는 `coreCompetencySource='ACADEMIC_PROGRAM'`(옛 `'ACADEMIC'` 대체), 프론트 판정은 `isRawCompetencySource()` 한 곳. 수집기 `backend/scripts/sync_eco_competency.py`(dry-run 기본·`--publish` 명시). `release_parity.py`·`audit_schema.py` 가 `eco` 를 함께 점검한다. 상세·조건은 `.ai/handoff-db/0026-core-competency-merge/`·`docs/CORE_COMPETENCY_DB.md`.

2026-11-27 학사 증명사진(182, 0025 — Astra 조건부 승인, **로컬 적용·팀장 검증 2026-11-27, 서버 미배포**): `dc.academic_student_details` 끝에 `CASE WHEN origin='source' THEN photo END AS photo_file`(학사 사진 서버 파일명) 1열을 붙인다(OR REPLACE, ACL 유지, 새 테이블·인덱스 없음). local 원천(테스트 계정)의 사진 값은 실학생 값 복사본이라 내지 않는다(2026-11-27 집계 local 7/7 다른 학번). 파일명은 어떤 API 응답에도 나가지 않는다 — 학생 본인 GET 과 범위 검사된 `GET /academic-students/{id}` 가 프록시 경로 `photoUrl` 만 내고, 바이트는 권한 검사 뒤 서버가 학사 사진 서버에서 받아 저장·캐시 없이(`private, no-store`) 내려준다. 두 사진 라우트는 상류 대기 중 DB 풀 커넥션을 쥐지 않는다(`pooled_principal`).

2026-11-27 학사 생년월일·입학일·이수학기·졸업예정·집전화·다전공 표시(181, 0024 — Astra 조건부 승인, **로컬 적용·팀장 검증 2026-11-27, 서버 미배포**): `dc.academic_student_details` 끝에 `enter_dt AS admission_date`·`isu_smt_cnt AS completed_semesters`·`age AS birth_date`(이름은 age 지만 생년월일)·`tel AS home_phone` 을 붙인다(OR REPLACE, ACL 유지). 새 읽기 뷰 `dc.academic_student_majors(student_uid, major_seq, type_code, type_label, major_code, major_name, status_code, status_label)` 는 `academic.dc_v_usr_major_inf`(다전공·부전공·융합 등, 주전공 없음)에 전공명·`MAJOR_TYPE`·`MAJOR_STAT` 라벨을 **LATERAL LIMIT 1** 로 붙인다 — `dc_v_code_inf(code_grp,code)`·`dc_v_major_inf.major_code` 유일성은 sync 보고형 검사뿐이라 원천 1행 = 뷰 1행을 구조로 보장한다. 소유자 권한·`dc_app` SELECT, 원천 인덱스는 176 것을 쓴다(새 인덱스 없음). 새 값은 0023 학사 연락처와 같은 경계 — 학생 본인 GET 과 범위 검사된 `GET /academic-students/{id}` 에서만 나가고 목록·export·PATCH 응답·`dc.idempotency` 에는 없다.

2026-11-27 학사 GPA·핵심역량·연락처 표시(180, 0023 — Astra 조건부 승인, 로컬 적용·팀장 검증 2026-11-27, 서버 미배포): `dc.academic_student_details` 끝에 학사 `post AS post_code`·`addr1 AS address` 를 붙인다(OR REPLACE, ACL 유지). 새 읽기 뷰 `dc.academic_student_core_competency(student_uid, competency_code, score)` 는 `academic.dc_v_stu_cap_inf` CORE 원점수를 ACE1~5 고정 대응으로 `dc.core_competency` 코드에 붙인다(100점 환산 없음, 점수 NULL 행 제외, 소유자 권한·`dc_app` SELECT). 학번당 행 수는 DB 제약이 아니라 동기화 공개 전 차단 검사(`studentIntgUidDuplicates`·`localIntgUidCollisions`)가 보장하고, 핵심역량 코드 중복은 보고형 검사뿐이라 API 가 「5행·5코드」일 때만 쓴다. 학사 연락처·주소는 학생 본인 포트폴리오 GET 과 범위 검사된 `GET /academic-students/{id}` 에서만 나가며 목록·export·`dc.idempotency` 에는 들어가지 않는다.

2026-11-06 프로그램 관리 필터·학생 명단(158, 로컬 적용 완료): `dc.program.certificate_issued`(참여 인증서 발급, 기본 true — 기존 행의 true 는 추정값이다)를 더했다. `dc.academic_student_details` 끝에 학사 `hp AS mobile`·`email` 을 붙였다. 연락처는 `POST /programs/export` 만 읽고 목록 응답에는 없다. 호출은 상담사이면서 `programs.1` 메뉴가 있어야 하고 `admin_event(entity=program_student_export)` 에 건수만 남는다. `program_apply.snapshot` 에 학사 기준 `studentStatus` 를 더했다.

2026-10-28 학생 외국인 여부(147, 로컬 적용 완료): `dc.academic_student_details`에 학사 `v_usr_inf.for_yn`을 `foreigner_code`(Y/N)로 덧붙였다(원본 쓰기·권한 확대 없음). `GET /academic-students/{id}`가 `foreigner`(true/false, 그 밖 null)를 내고 학생 상세 모달 식별 바에 표시한다. 목록 roster에는 넣지 않았다. 같은 날 `/academic-students/metadata`에 `options.collegeMajors`(`{대학: [학과]}`, 학적 행의 대학·학과 쌍)를 더했다 — 대학 필터를 고르면 학과 옵션을 좁힌다.

2026-10-27 상담사 상담 등록(마이그레이션 없음): `POST /counsel-requests/staff`(진로취업상담사만) → `counsel_request(type=진로취업, status=CONFIRMED, counselor=본인, source_payload.origin=CNS_ASSIGN, topic=상담사 지정 …, topic_code NULL, intake=[])` + `counsel_event(CONFIRM)` 한 트랜잭션. 학생 알림은 기존 CONFIRM 트리거(「상담 신청이 확정되었습니다」)가 보낸다 — REQUESTED 이벤트는 남기지 않는다(담당 상담사 본인에게 「새 신청」 알림이 가므로). 동의서(`counsel_consent`)·사전응답 없음. 잠금은 학생 신청과 같은 `care_gate`·`general_gate`(`GET /counsel-track-gates/{학생}`), 시간 겹침은 `check_slot`.

2026-10-27 유형별 상담질문(마이그레이션 없음 — 093 `template` jsonb 재사용): 진로취업 상담일지 `counsel_record.template.topicNotes` = `{주제코드: 답변}`. 키는 `COUNSEL_TOPIC` A01~A24만(그 밖 422), 답변 3000자 이내, 빈 답변·빈 객체는 저장하지 않아 기존 행·AI 입력 해시가 그대로 맞는다. 필수 아님·학생 비공개. 규칙은 [상담일지 템플릿 명세](docs/COUNSEL_TEMPLATE.md)「유형별 상담질문」.

2026-10-26 상담 신청 동의서 기록(146, 로컬 적용 완료): 학생이 상담·심리검사를 신청할 때 동의한 서식(`CAREER` 진로취업·교수 / `PSYCH` 심리상담·심리검사)·버전·항목별 응답·서명·동의 시각을 `dc.counsel_consent`에 신청과 한 트랜잭션으로 남긴다(신청 1건당 1행, UPDATE 금지, 교수 상담 삭제 시 함께 삭제). 학생 신청에는 필수이며 서버가 서식·버전·전 항목 「예」를 검사한다. 원문은 `CounselConsentModal.tsx`, 버전 대조는 `backend/app/counsel_consent.py` FORMS. 동의서 문구의 「5년 보관 후 폐기」 자동 파기는 아직 없다.

2026-10-26 심리상담 상담일지 양식(145, 로컬 적용 완료): `counsel_record.psych_journal`에 학생상담센터 상담일지 서식을 저장한다. 진로취업 `template`과 분리한다. 규칙은 [상담일지 템플릿 명세](docs/COUNSEL_TEMPLATE.md)「심리상담 상담일지 양식」.

2026-09-17 상담일지 공용 템플릿(093/094, 로컬 적용 완료): `counsel_record.template`에 구조화된 내부 기록을 저장한다. `current_student_type`은 `student_type_event`의 상담 확정 유형을 재진단 결과보다 우선하는 공통 조회 뷰다. 학생 목록·상세·상담·로드맵·취업·비교과의 유형 조회를 통일했다. 권한, 검증, 복구와 확정 입력 정책은 [상담일지 템플릿 명세](docs/COUNSEL_TEMPLATE.md)를 따른다.

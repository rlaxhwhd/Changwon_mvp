-- 0028: 이뤄드림(업체) 뷰 2개 전체 사본(전산원 학사 사본과 같은 패턴) · 지급 행 FK 교체 · eco.roadmap_application 퇴역.
-- 승인: .ai/handoff-db/0028-nightly-source-sync/ work-order rev2 §3-3, architecture-review ASTRA_APPROVED(rev2, 조건부).
-- 사본 DDL 은 backend/eco/vendor_view_columns.json(업체 information_schema 실측 2026-11-30)에서
-- backend/scripts/generate_eco_copy_ddl.py 로 한 번 생성한 정적 SQL 이다(GENERATED 구간 — 손으로 고치지 않는다, 시험이 대조한다).
-- 사본: 컬럼명·순서 원천 그대로, JSON·HTML 은 text 원문, PK·UNIQUE 만(그 밖 NOT NULL·CHECK 없음 — 원천의 모든 행 보존).
-- 사본에는 원천 밖 컬럼이 없다. 기준 시각은 eco.sync_run. 스키마 eco 는 dc_app 권한이 없다(183).
-- 이 마이그레이션과 새 수집기(sync_eco_competency.py 0028)는 같은 배포 단위다 — 옛 수집기는 표가 없어 실패한다(실패 = 미공개, 안전).
-- 롤백(수동, 새 마이그레이션, CASCADE 금지): 183 의 eco.roadmap_application 재생성 → 지급 행 FK 를 옛 표로 되돌림
--   → 옛 수집기 --publish 1회(업체가 원천이라 재수집으로 복구) → 두 사본 DROP.
SET LOCAL lock_timeout = '5s';

-- BEGIN GENERATED (backend/scripts/generate_eco_copy_ddl.py)
CREATE TABLE eco.vw_eco_roadmap_program_topic (
  "program_id" bigint,
  "program_name" text,
  "topic_id" bigint,
  "topic_name" text,
  "program_intro" text,
  "program_detail" text,
  "operation_method_code" bigint,
  "operation_method" text,
  "program_format_code" text,
  "program_format" text,
  "category1_code" bigint,
  "category1" text,
  "category2_code" bigint,
  "category2" text,
  "operator_code" text,
  "operator" text,
  "basis" text,
  "application_method_code" text,
  "application_method" text,
  "application_url" text,
  "signin_type_code" text,
  "signin_type" text,
  "target_role" text,
  "target_status" text,
  "target_grade" text,
  "target_campus" text,
  "target_iidx" text,
  "target_didx" text,
  "target_jidx" text,
  "target_gender" text,
  "target_course_use" text,
  "target_course_data" text,
  "target_user_condition" bigint,
  "target_user_data" text,
  "operation_year" bigint,
  "operation_semester" bigint,
  "signin_start_date" timestamp(0) without time zone,
  "signin_end_date" timestamp(0) without time zone,
  "start_date" timestamp(0) without time zone,
  "end_date" timestamp(0) without time zone,
  "status_code" text,
  "status" text,
  "confirm_status" text,
  "complete_status" text,
  "topic_is_complete" text,
  "max_capacity" bigint,
  "applicant_count" bigint,
  "participant_count" bigint,
  "mileage" numeric(12,3),
  "essential_skills" text,
  "is_public" text,
  "is_deleted" text,
  "created_at" timestamp(0) without time zone,
  "updated_at" timestamp(0) without time zone,
  PRIMARY KEY ("program_id", "topic_id")
);
CREATE TABLE eco.vw_eco_roadmap_application (
  "application_id" bigint,
  "student_id" text,
  "program_id" bigint,
  "topic_id" bigint,
  "applied_at" timestamp(0) without time zone,
  "application_status_code" text,
  "application_status" text,
  "is_completed" text,
  "completion_date" timestamp(0) without time zone,
  "skill_scores" text,
  "updated_at" timestamp(0) without time zone,
  PRIMARY KEY ("application_id"),
  UNIQUE ("application_id", "student_id")
);
-- END GENERATED

-- 지급 행 FK: 옛 표 → 전체 사본. NOT VALID — 186 시점 새 사본은 비어 있고 기존 지급 행(화면 점수)은 남아야 한다.
-- 새로 쓰는 행은 즉시 검사된다. DEFERRABLE INITIALLY DEFERRED — 공개 트랜잭션 안 순서와 무관하게 커밋 때 검사.
-- VALIDATE CONSTRAINT 는 서버 첫 성공 공개 후 별도 마이그레이션(DB.md §9).
ALTER TABLE eco.roadmap_application_skill_point
  DROP CONSTRAINT roadmap_application_skill_point_application_id_student_id_fkey;
ALTER TABLE eco.roadmap_application_skill_point
  ADD CONSTRAINT skill_point_application_fk FOREIGN KEY (application_id, student_id)
  REFERENCES eco.vw_eco_roadmap_application (application_id, student_id) DEFERRABLE INITIALLY DEFERRED NOT VALID;

-- 옛 부분 사본(지급 행이 있는 신청서 9컬럼) 퇴역 — 전체 사본과 의미가 겹치고 읽는 곳이 없다. 의존을 위에서 먼저 끊었다.
DROP TABLE eco.roadmap_application;

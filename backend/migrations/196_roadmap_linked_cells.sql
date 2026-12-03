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

-- 지연 제약 3개(shape 트리거·정렬 유니크·entry_event FK)가 backfill 행마다 대기 이벤트를 쌓으면 아래
-- ALTER TABLE 이 「pending trigger events」로 실패한다(rev2 초안 그대로는 program 칸이 1행이라도 있으면 실패).
-- backfill 동안만 즉시 검사(②의 새 범위)로 돌리고 원래대로 지연시킨다 — 대기 이벤트가 남지 않는다.
SET CONSTRAINTS dc.roadmap_item_shape, dc.roadmap_item_slot, dc.roadmap_item_entry_event_fk IMMEDIATE;
UPDATE dc.roadmap_item SET link_kind='PROGRAM' WHERE program_id IS NOT NULL;
SET CONSTRAINTS dc.roadmap_item_shape, dc.roadmap_item_slot, dc.roadmap_item_entry_event_fk DEFERRED;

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
--    공개 트랜잭션 밖, 공개 직후 별도 트랜잭션에서 부른다. 집합 SQL 이라 멱등(두 번째 실행은 사건 0).
--    사건: actor NULL + cause(ACADEMIC_SYNC|ECO_SYNC, 실행 id) + 실행당 transaction_id 1개. 계획 lock_version 은 올리지 않는다.
CREATE FUNCTION dc.reconcile_roadmap_links(p_source text, p_run_id text) RETURNS jsonb
 LANGUAGE plpgsql AS $$
DECLARE
  v_cause text;
  v_code text;
  v_tx uuid := gen_random_uuid();
  v_done_total integer;
  v_reopen integer;
  v_completed integer := 0;
  v_reopened integer := 0;
  v_held integer := 0;
  v_released integer := 0;
BEGIN
  IF p_source = 'ACADEMIC' THEN
    v_cause := 'ACADEMIC_SYNC'; v_code := 'COURSE_PASSED';
  ELSIF p_source = 'ECO' THEN
    v_cause := 'ECO_SYNC'; v_code := 'ECO_COMPLETED';
  ELSE
    RAISE EXCEPTION 'reconcile_roadmap_links: unknown source %', p_source USING ERRCODE='22023';
  END IF;
  IF p_run_id IS NULL OR btrim(p_run_id) = '' THEN
    RAISE EXCEPTION 'reconcile_roadmap_links: run id is required' USING ERRCODE='22023';
  END IF;
  -- 학사 동기화는 같은 키를 세션 잠금으로 이미 쥐고 있다(재진입). 이뤄드림은 여기서 로드맵 쓰기와 직렬화된다.
  PERFORM pg_advisory_xact_lock(480093);

  IF p_source = 'ACADEMIC' THEN
    -- 대량 되돌림 방지: 원천 사본 이상(행 대량 삭제)으로 이행률이 무너지지 않게 실행 전체를 거부한다.
    SELECT count(*) INTO v_done_total FROM dc.roadmap_item
     WHERE link_kind='COURSE' AND completion_source_code=v_code;
    SELECT count(*) INTO v_reopen FROM dc.roadmap_item i
     WHERE i.link_kind='COURSE' AND i.status='DONE' AND i.completion_source_code=v_code
       AND NOT EXISTS(SELECT 1 FROM academic.dc_v_stu_sugang_inf s
         WHERE s.intg_uid=i.student_uid AND s.curi_num=i.course_curi_num AND s.finish_yn='Y'
           AND COALESCE(btrim(s.grade),'') NOT IN ('9','U'));
    IF v_reopen > greatest(20, ceil(v_done_total * 0.1)) THEN
      RAISE EXCEPTION 'reconcile_roadmap_links: % reopen(s) of % % cells exceed the guard', v_reopen, v_done_total, v_code;
    END IF;

    -- (a) 완료 — 같은 과목번호(분반·학기 무관)의 이수 행. 근거는 가장 최근 이수 학기. 성적 값은 남기지 않는다.
    WITH target AS (
      SELECT i.student_uid, i.id, i.version, to_jsonb(i) AS before, p.year, p.smt
        FROM dc.roadmap_item i
        CROSS JOIN LATERAL (SELECT s.year, s.smt FROM academic.dc_v_stu_sugang_inf s
          WHERE s.intg_uid=i.student_uid AND s.curi_num=i.course_curi_num AND s.finish_yn='Y'
            AND COALESCE(btrim(s.grade),'') NOT IN ('9','U')
          ORDER BY s.year DESC, s.smt DESC LIMIT 1) p
       WHERE i.link_kind='COURSE' AND i.status='TODO'
       FOR UPDATE OF i
    ), changed AS (
      UPDATE dc.roadmap_item i SET status='DONE', completed_at=now(), completion_source_code=v_code,
             completion_ref=jsonb_build_object('curiNum', i.course_curi_num, 'year', t.year, 'smt', t.smt),
             version=i.version+1
        FROM target t WHERE i.student_uid=t.student_uid AND i.id=t.id
      RETURNING i.student_uid, i.id, t.version AS version_before, i.version AS version_after,
                t.before, to_jsonb(i) AS after
    )
    INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,schema_version,
      roadmap_version,action_code,cause_kind,cause_id,item_version_before,item_version_after,transaction_id)
    SELECT c.student_uid, c.id, NULL, c.before, c.after, 2, r.version, 'COMPLETE', v_cause, p_run_id,
           c.version_before, c.version_after, v_tx
      FROM changed c JOIN dc.roadmap r ON r.student_uid=c.student_uid;
    GET DIAGNOSTICS v_completed = ROW_COUNT;

    -- (b) 되돌림 — 학사 이수로 닫힌 칸인데 근거 행이 사라졌다(성적 정정·이수 취소).
    WITH target AS (
      SELECT i.student_uid, i.id, i.version, to_jsonb(i) AS before
        FROM dc.roadmap_item i
       WHERE i.link_kind='COURSE' AND i.status='DONE' AND i.completion_source_code=v_code
         AND NOT EXISTS(SELECT 1 FROM academic.dc_v_stu_sugang_inf s
           WHERE s.intg_uid=i.student_uid AND s.curi_num=i.course_curi_num AND s.finish_yn='Y'
             AND COALESCE(btrim(s.grade),'') NOT IN ('9','U'))
       FOR UPDATE OF i
    ), changed AS (
      UPDATE dc.roadmap_item i SET status='TODO', completed_at=NULL, completion_source_code=NULL,
             completion_ref=NULL, version=i.version+1
        FROM target t WHERE i.student_uid=t.student_uid AND i.id=t.id
      RETURNING i.student_uid, i.id, t.version AS version_before, i.version AS version_after,
                t.before, to_jsonb(i) AS after
    )
    INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,schema_version,
      roadmap_version,action_code,cause_kind,cause_id,item_version_before,item_version_after,transaction_id)
    SELECT c.student_uid, c.id, NULL, c.before, c.after, 2, r.version, 'REOPEN', v_cause, p_run_id,
           c.version_before, c.version_after, v_tx
      FROM changed c JOIN dc.roadmap r ON r.student_uid=c.student_uid;
    GET DIAGNOSTICS v_reopened = ROW_COUNT;

  ELSE
    SELECT count(*) INTO v_done_total FROM dc.roadmap_item
     WHERE link_kind='ECO_PROGRAM' AND completion_source_code=v_code;
    SELECT count(*) INTO v_reopen FROM dc.roadmap_item i
     WHERE i.link_kind='ECO_PROGRAM' AND i.status='DONE' AND i.completion_source_code=v_code
       AND NOT EXISTS(SELECT 1 FROM eco.vw_eco_roadmap_application a
         WHERE a.student_id=i.student_uid AND a.program_id=i.eco_program_id AND a.topic_id=i.eco_topic_id
           AND a.is_completed='TRUE');
    IF v_reopen > greatest(20, ceil(v_done_total * 0.1)) THEN
      RAISE EXCEPTION 'reconcile_roadmap_links: % reopen(s) of % % cells exceed the guard', v_reopen, v_done_total, v_code;
    END IF;

    -- (a) 완료 — 그 토픽 신청 행의 이수.
    WITH target AS (
      SELECT i.student_uid, i.id, i.version, to_jsonb(i) AS before,
             a.application_id, a.completion_date
        FROM dc.roadmap_item i
        CROSS JOIN LATERAL (SELECT x.application_id, x.completion_date FROM eco.vw_eco_roadmap_application x
          WHERE x.student_id=i.student_uid AND x.program_id=i.eco_program_id AND x.topic_id=i.eco_topic_id
            AND x.is_completed='TRUE'
          ORDER BY x.completion_date DESC NULLS LAST, x.application_id DESC LIMIT 1) a
       WHERE i.link_kind='ECO_PROGRAM' AND i.status='TODO'
       FOR UPDATE OF i
    ), changed AS (
      UPDATE dc.roadmap_item i SET status='DONE', completed_at=now(), completion_source_code=v_code,
             completion_ref=jsonb_build_object('applicationId', t.application_id, 'programId', i.eco_program_id,
               'topicId', i.eco_topic_id, 'completionDate', t.completion_date),
             version=i.version+1
        FROM target t WHERE i.student_uid=t.student_uid AND i.id=t.id
      RETURNING i.student_uid, i.id, t.version AS version_before, i.version AS version_after,
                t.before, to_jsonb(i) AS after
    )
    INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,schema_version,
      roadmap_version,action_code,cause_kind,cause_id,item_version_before,item_version_after,transaction_id)
    SELECT c.student_uid, c.id, NULL, c.before, c.after, 2, r.version, 'COMPLETE', v_cause, p_run_id,
           c.version_before, c.version_after, v_tx
      FROM changed c JOIN dc.roadmap r ON r.student_uid=c.student_uid;
    GET DIAGNOSTICS v_completed = ROW_COUNT;

    -- (b) 되돌림 — 이뤄드림 이수로 닫힌 칸인데 근거가 사라졌다.
    WITH target AS (
      SELECT i.student_uid, i.id, i.version, to_jsonb(i) AS before
        FROM dc.roadmap_item i
       WHERE i.link_kind='ECO_PROGRAM' AND i.status='DONE' AND i.completion_source_code=v_code
         AND NOT EXISTS(SELECT 1 FROM eco.vw_eco_roadmap_application a
           WHERE a.student_id=i.student_uid AND a.program_id=i.eco_program_id AND a.topic_id=i.eco_topic_id
             AND a.is_completed='TRUE')
       FOR UPDATE OF i
    ), changed AS (
      UPDATE dc.roadmap_item i SET status='TODO', completed_at=NULL, completion_source_code=NULL,
             completion_ref=NULL, version=i.version+1
        FROM target t WHERE i.student_uid=t.student_uid AND i.id=t.id
      RETURNING i.student_uid, i.id, t.version AS version_before, i.version AS version_after,
                t.before, to_jsonb(i) AS after
    )
    INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,schema_version,
      roadmap_version,action_code,cause_kind,cause_id,item_version_before,item_version_after,transaction_id)
    SELECT c.student_uid, c.id, NULL, c.before, c.after, 2, r.version, 'REOPEN', v_cause, p_run_id,
           c.version_before, c.version_after, v_tx
      FROM changed c JOIN dc.roadmap r ON r.student_uid=c.student_uid;
    GET DIAGNOSTICS v_reopened = ROW_COUNT;

    -- (c) 보류 — 신청 행이 있으면 만료 없음(NULL), 없으면 신청 마감 날짜 다음 날 00:00 KST.
    --     토픽 행이 사라졌으면 생성 시점 스냅샷(signinEnd)으로 되돌린다. 바뀌는 칸만 건드린다.
    WITH target AS (
      SELECT i.student_uid, i.id, i.version, to_jsonb(i) AS before, x.expires
        FROM dc.roadmap_item i
        CROSS JOIN LATERAL (SELECT CASE
            WHEN EXISTS(SELECT 1 FROM eco.vw_eco_roadmap_application a
              WHERE a.student_id=i.student_uid AND a.program_id=i.eco_program_id AND a.topic_id=i.eco_topic_id)
              THEN NULL::timestamptz
            ELSE COALESCE(
              (SELECT ((t.signin_end_date::date + 1)::timestamp AT TIME ZONE 'Asia/Seoul')
                 FROM eco.vw_eco_roadmap_program_topic t
                WHERE t.program_id=i.eco_program_id AND t.topic_id=i.eco_topic_id),
              CASE WHEN NOT EXISTS(SELECT 1 FROM eco.vw_eco_roadmap_program_topic t
                         WHERE t.program_id=i.eco_program_id AND t.topic_id=i.eco_topic_id)
                    AND i.link_snapshot->>'signinEnd' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
                   THEN ((left(i.link_snapshot->>'signinEnd',10)::date + 1)::timestamp AT TIME ZONE 'Asia/Seoul')
              END)
          END AS expires) x
       WHERE i.link_kind='ECO_PROGRAM' AND i.status='TODO' AND i.expires_at IS DISTINCT FROM x.expires
       FOR UPDATE OF i
    ), changed AS (
      UPDATE dc.roadmap_item i SET expires_at=t.expires, version=i.version+1
        FROM target t WHERE i.student_uid=t.student_uid AND i.id=t.id
      RETURNING i.student_uid, i.id, t.version AS version_before, i.version AS version_after,
                t.before, to_jsonb(i) AS after, (t.expires IS NULL) AS held
    ), logged AS (
      INSERT INTO dc.roadmap_item_event(student_uid,item_id,actor_uid,before_value,after_value,schema_version,
        roadmap_version,action_code,cause_kind,cause_id,item_version_before,item_version_after,transaction_id)
      SELECT c.student_uid, c.id, NULL, c.before, c.after, 2, r.version, 'PROGRAM_SYNC', v_cause, p_run_id,
             c.version_before, c.version_after, v_tx
        FROM changed c JOIN dc.roadmap r ON r.student_uid=c.student_uid
      RETURNING item_id
    )
    SELECT count(*) FILTER (WHERE held), count(*) FILTER (WHERE NOT held)
      INTO v_held, v_released FROM changed;
  END IF;

  RETURN jsonb_build_object('completed', v_completed, 'reopened', v_reopened,
                            'held', v_held, 'released', v_released);
END $$;
REVOKE ALL ON FUNCTION dc.reconcile_roadmap_links(text,text) FROM PUBLIC;

-- ⑨ 후보·연결 값 읽기 경로(팀장 결정 2026-12-03, Astra 확인 대기). API 역할 dc_app 에는 academic·eco 스키마 USAGE 가
--    없다(186 경계 유지). 176·179·183·187 과 같이 소유자 뷰를 dc 에 두고 SELECT 만 준다 — 필요한 열만, SECURITY 옵션 없음.
--    이미 있는 것은 재사용한다: 학년·학적·과정 = dc.student_login_source, 부·복수전공 = dc.academic_student_majors,
--    교육과정 연도 = dc.academic_student_details.
--    롤백: DROP VIEW 아래 8개(다른 객체가 참조하지 않는다).
CREATE VIEW dc.roadmap_student_academic AS          -- 소속 학과·전공 코드(강의 후보의 소속 매칭)
SELECT u.intg_uid, u.hakbu_cd, u.major_cd
  FROM academic.usr_inf u WHERE u.user_ty_cd = '0001';
CREATE VIEW dc.roadmap_lecture_open AS              -- 개설 강좌(분반 행). 인덱스 ⑦ 이 (year,smt,grad_div) 조건에 그대로 쓰인다
SELECT o.year, o.smt, o.grad_div, o.curi_num, o.comdiv_cd, o.open_dept_cd, o.target_dept_cd, o.target_grade,
       o.open_stat, o.lect_goal
  FROM academic.dc_v_lect_open_inf o;
CREATE VIEW dc.roadmap_subject AS                   -- 과목명·학점
SELECT s.curi_num, s.curi_nm, s.cdt_num, s.use_yn FROM academic.dc_v_subj_inf s;
CREATE VIEW dc.roadmap_curriculum AS                -- 교육과정 권장 학년·필수 여부(순위용)
SELECT c.curri_year, c.dept_cd, c.grad_div, c.curi_num, c.rec_grade, c.req_yn FROM academic.dc_v_curri_inf c;
CREATE VIEW dc.roadmap_comdiv_code AS               -- 이수구분 라벨(COMDIV_CD 그룹만)
SELECT x.code, x.code_nm, x.use_yn, x.sort_no FROM academic.dc_v_code_inf x WHERE x.code_grp = 'COMDIV_CD';
-- 학생 수강 이력. 성적·평점 값은 내보내지 않는다 — 이수 판정(finish_yn='Y' 이고 F(9)·U 아님)만 passed 로 준다.
-- 같은 판정을 ⑧ 정합 함수가 원천 표에서 직접 한다.
CREATE VIEW dc.roadmap_student_course AS
SELECT s.intg_uid, s.year, s.smt, s.curi_num, s.comdiv_cd, s.finish_yn,
       (s.finish_yn = 'Y' AND COALESCE(btrim(s.grade), '') NOT IN ('9', 'U')) AS passed
  FROM academic.dc_v_stu_sugang_inf s;
CREATE VIEW dc.roadmap_eco_topic AS                 -- 이뤄드림 토픽(후보 조건·표시 열만)
SELECT t.program_id, t.topic_id, t.program_name, t.topic_name, t.category1, t.category2,
       t.signin_start_date, t.signin_end_date, t.application_url, t.essential_skills, t.status,
       t.is_public, t.is_deleted, t.target_grade, t.target_status, t.target_role
  FROM eco.vw_eco_roadmap_program_topic t;
CREATE VIEW dc.roadmap_eco_application AS           -- 이뤄드림 신청(미신청·보류 판정). 역량 점수·신청서 본문 없음
SELECT a.student_id, a.program_id, a.topic_id, a.application_status, a.is_completed, a.completion_date
  FROM eco.vw_eco_roadmap_application a;
GRANT SELECT ON dc.roadmap_student_academic, dc.roadmap_lecture_open, dc.roadmap_subject, dc.roadmap_curriculum,
  dc.roadmap_comdiv_code, dc.roadmap_student_course, dc.roadmap_eco_topic, dc.roadmap_eco_application TO dc_app;

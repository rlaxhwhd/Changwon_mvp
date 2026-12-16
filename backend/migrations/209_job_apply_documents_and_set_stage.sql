-- 추천채용 지원: 추가 서류 여러 개 + 지원자 단계 직접 지정(2026-12-16 사용자 확정).
-- 1) 추가 서류(자격증명서 등)는 새 슬롯 APPLY_DOCUMENT 로 올린다. 소유자는 RESUME 와 같은 지원 회차
--    (owner_kind JOB_APPLICATION_ATTEMPT, owner_id = attempt id)라 다운로드 권한 판정(/job-files/{id})을 그대로 쓴다.
--    목록은 기존 인덱스 file_object_owner(owner_kind,owner_id,slot)로 읽는다 — 새 테이블 없음.
-- 2) 교직원이 지원자 단계를 드롭다운으로 바로 지정한다(앞·뒤 이동, 지원·최종합격·탈락 포함).
--    이력은 append-only 로 남기되 ADVANCE/PASS/REJECT 와 구분하려 action SET_STAGE 를 연다.
-- Rollback(forward-only): 새 마이그레이션에서 두 CHECK 를 이전 값으로 되돌린다(그 전에 해당 행이 없어야 한다).
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE dc.file_object
 DROP CONSTRAINT file_object_slot_check,
 ADD CONSTRAINT file_object_slot_check CHECK(slot IN
  ('LOGO','ATTACHMENT','RESUME','PORTFOLIO_ATTACHMENT','PROGRAM_ATTACHMENT','PROGRAM_APPLICATION_ATTACHMENT',
   'COUNSEL_ATTACHMENT','PORTFOLIO_PHOTO','PORTFOLIO_DOCUMENT','APPLY_DOCUMENT'));

ALTER TABLE dc.job_application_event
 DROP CONSTRAINT job_application_event_action_check,
 ADD CONSTRAINT job_application_event_action_check CHECK(action IN
  ('APPLY','REAPPLY','ADVANCE','REJECT','PASS','CANCEL','IMPORT','SET_STAGE'));

-- 단계 직접 지정도 학생에게 상태 변경 알림을 보낸다(ADVANCE/PASS/REJECT 와 같다). 함수 본문은 143 그대로이고 SET_STAGE 만 더한다.
CREATE OR REPLACE FUNCTION dc.notify_source_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r record; target text; heading text;
BEGIN
 IF TG_TABLE_NAME='counsel_event' THEN
  SELECT * INTO r FROM dc.counsel_request WHERE id=NEW.request_id;
  IF NEW.kind='REQUESTED' THEN
   PERFORM dc.deliver_notification(r.counselor_uid,'counsel',NEW.id::text,'counsel','새 상담 신청이 접수되었습니다',r.topic,
    CASE WHEN r.type_code='PROF' THEN '/professor/counsel/requests' ELSE '/counsel/requests' END,NEW.created_at);
  ELSIF NEW.kind IN ('CONFIRM','RESCHEDULE','REASSIGN','CANCEL','COMPLETE') THEN
   heading:=CASE NEW.kind WHEN 'CONFIRM' THEN '상담 신청이 확정되었습니다' WHEN 'RESCHEDULE' THEN '상담 일정이 변경되었습니다'
    WHEN 'REASSIGN' THEN '상담 담당자가 변경되었습니다' WHEN 'CANCEL' THEN '상담이 취소되었습니다' ELSE '상담이 완료되었습니다' END;
   PERFORM dc.deliver_notification(r.student_uid,'counsel',NEW.id::text,'counsel',heading,'상담 내역에서 확인해 주세요.','/counsel/record',NEW.created_at);
  END IF;
 ELSIF TG_TABLE_NAME='diagnosis_nudge' THEN
  PERFORM dc.deliver_notification(NEW.student_uid,'nudge',NEW.id::text,'diagnosis','진단 응시가 요청되었습니다',NEW.test_id,'/diagnosis/employment',NEW.created_at);
 ELSIF TG_TABLE_NAME='diagnosis_attempt' AND to_jsonb(NEW)->>'status_code'='DONE' AND (to_jsonb(NEW)->>'attempt_no')::integer>1 THEN
  FOR target IN SELECT DISTINCT s.staff_uid FROM dc.staff_student_scope s JOIN dc.staff t ON t.intg_uid=s.staff_uid WHERE s.student_uid=NEW.student_uid AND t.role_code IN ('career','psych') LOOP
   PERFORM dc.deliver_notification(target,'retake',NEW.id,'diagnosis','담당 학생이 진단에 재응시했습니다',NEW.test_id,'/diagnosis/status',NEW.completed_at);
  END LOOP;
 ELSIF TG_TABLE_NAME='roadmap_request_event' THEN
  IF NEW.action='CREATE' THEN
   FOR target IN SELECT DISTINCT s.staff_uid FROM dc.staff_student_scope s JOIN dc.staff t ON t.intg_uid=s.staff_uid WHERE s.student_uid=NEW.student_uid AND t.role_code='career' LOOP
    PERFORM dc.deliver_notification(target,'roadmap',NEW.id::text,'roadmap','로드맵 변경 요청이 접수되었습니다','','/roadmap/requests',NEW.created_at);
   END LOOP;
  ELSIF NEW.action IN ('APPLY','REJECT') THEN
   PERFORM dc.deliver_notification(NEW.student_uid,'roadmap',NEW.id::text,'roadmap',CASE NEW.action WHEN 'APPLY' THEN '로드맵 변경 요청이 반영되었습니다' ELSE '로드맵 변경 요청이 반려되었습니다' END,'','/growth/roadmap-status',NEW.created_at);
  END IF;
 ELSIF TG_TABLE_NAME='job_application_event' THEN
  SELECT * INTO r FROM dc.job_application WHERE id=NEW.application_id;
  IF NEW.action IN ('APPLY','REAPPLY') THEN
   FOR target IN SELECT DISTINCT s.staff_uid FROM dc.staff_student_scope s JOIN dc.staff t ON t.intg_uid=s.staff_uid WHERE s.student_uid=r.student_uid AND t.role_code='career' LOOP
    PERFORM dc.deliver_notification(target,'job',NEW.id,'job','새 추천채용 지원이 접수되었습니다','','/jobs/applicants/'||r.posting_id,NEW.occurred_at);
   END LOOP;
  ELSIF NEW.action IN ('ADVANCE','PASS','REJECT','SET_STAGE') THEN
   PERFORM dc.deliver_notification(r.student_uid,'job',NEW.id,'job','추천채용 지원 상태가 변경되었습니다',NEW.to_stage_name,'/mypage/applications',NEW.occurred_at);
  END IF;
 ELSIF TG_TABLE_NAME='program_apply_event' AND to_jsonb(NEW)->>'action'='SELECTION' THEN
  SELECT * INTO r FROM dc.program_apply WHERE program_id=NEW.program_id AND student_uid=NEW.student_uid;
  IF r.selection_code IN ('SELECTED','REJECTED') THEN
   PERFORM dc.deliver_notification(NEW.student_uid,'program',NEW.id::text,'program',CASE r.selection_code WHEN 'SELECTED' THEN '비교과 프로그램에 선발되었습니다' ELSE '비교과 선발 결과가 안내되었습니다' END,'','/program/status',NEW.changed_at);
  END IF;
 END IF;
 RETURN NULL;
END $$;

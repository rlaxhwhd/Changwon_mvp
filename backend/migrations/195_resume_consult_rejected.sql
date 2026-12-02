-- 0031 amendment 195 — 자소서 컨설팅 신청 「반려」(사용자 확인 2026-12-02). Astra 승인(amendment-195.md rev2).
-- DeepResume 은 신청 후 7일 안에 컨설턴트가 컨설팅하지 않으면 신청을 자동으로 「반려」 상태로 바꾼다(Deep 측 답변).
-- 우리 신청도 같은 상태로 닫는다: status REJECTED + 이력 action REJECT(1회). 진행 중 유일 인덱스(ux_resume_consult_open)는
-- REQUESTED 만 보므로, 반려된 자소서는 다시 신청할 수 있다(Deep 도 중복 신청을 막지 않는다).
-- REJECT 는 사람이 아니라 Deep 이 자동으로 한 일이다 — 행위자를 상담사로 적으면 「상담사가 반려했다」는 거짓 이력이 된다.
-- 160 psych_screening_referral_event 와 같은 방식으로 시스템 행위만 actor_uid NULL 을 허용한다(다른 action 은 여전히 필수).
-- 되돌리기(forward-only): 새 마이그레이션에서 REJECTED 행을 남긴 채 CHECK 를 되돌리면 실패한다 — 되돌리지 않는다.
SET LOCAL lock_timeout = '3s';

ALTER TABLE dc.resume_consult_request DROP CONSTRAINT resume_consult_request_status_code_check;
ALTER TABLE dc.resume_consult_request ADD CONSTRAINT resume_consult_request_status_code_check
 CHECK (status_code IN ('REQUESTED','DONE','CANCELLED','REJECTED'));

ALTER TABLE dc.resume_consult_event DROP CONSTRAINT resume_consult_event_action_check;
ALTER TABLE dc.resume_consult_event ADD CONSTRAINT resume_consult_event_action_check
 CHECK (action IN ('REQUEST','COMPLETE','CANCEL','REJECT'));

ALTER TABLE dc.resume_consult_event ALTER COLUMN actor_uid DROP NOT NULL;
ALTER TABLE dc.resume_consult_event ADD CONSTRAINT resume_consult_event_system_actor
 CHECK ((action = 'REJECT') = (actor_uid IS NULL));

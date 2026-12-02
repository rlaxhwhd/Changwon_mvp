-- 0031 자소서 컨설턴트 컨설팅 신청(사용자 지시 2026-12-02). Astra 승인 rev2(.ai/handoff-db/0031-resume-consultant-request/architecture-review.md).
-- 학생이 자기 자소서로 진로취업상담사 1명에게 컨설팅을 신청한다. 신청·상태·이력만 저장한다 —
-- 컨설팅 의견은 우리 DB에 저장하지 않는다(사용자 확정, 0030).
-- 자소서는 제자리 수정되고 job_resume_event 에 본문 이력이 없다 → 신청 시점 본문을 resume_content 에 복사한다.
-- 본문은 jsonb 스냅샷과 분리한다(목록 조회가 최대 100,000자 본문을 읽지 않게).
-- 되돌리기(forward-only): 새 마이그레이션에서 counsel.11 을 is_active=false 로. 추가 테이블은 남겨도 된다. version 은 되돌리지 않는다.
SET LOCAL lock_timeout = '3s';

CREATE TABLE dc.resume_consult_request (
 id               text PRIMARY KEY CHECK (id ~ '^rcr_[0-9a-f]{12}$'),
 resume_id        text NOT NULL REFERENCES dc.job_resume(id),
 student_uid      text NOT NULL REFERENCES dc.student(intg_uid),
 counselor_uid    text NOT NULL REFERENCES dc.staff(intg_uid),
 status_code      text NOT NULL DEFAULT 'REQUESTED' CHECK (status_code IN ('REQUESTED','DONE','CANCELLED')),
 message          text NOT NULL DEFAULT '' CHECK (length(message) <= 1000),
 -- 신청 시점 스냅샷(규칙 2). student: studentNo·name·major·grade·collegeCode·deptCode,
 -- resume: title·company·jobType·position·categoryCode, counselorName. 본문은 아래 열에만 둔다.
 snapshot         jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object' AND snapshot ? 'student' AND snapshot ? 'resume'),
 resume_version   bigint NOT NULL CHECK (resume_version > 0),
 resume_content   text NOT NULL,
 requested_at     timestamptz NOT NULL DEFAULT now(),
 closed_at        timestamptz,
 version          bigint NOT NULL DEFAULT 1 CHECK (version > 0),
 CONSTRAINT resume_consult_closed CHECK ((status_code = 'REQUESTED') = (closed_at IS NULL))
);
-- 한 자소서에 진행 중 신청은 하나(경쟁은 job_resume FOR UPDATE 가 먼저 직렬화하고, 이 인덱스가 최종 방어).
CREATE UNIQUE INDEX ux_resume_consult_open ON dc.resume_consult_request(resume_id) WHERE status_code = 'REQUESTED';
-- 상담사 받은 신청 목록(최신순·상태 필터) / 학생 내 신청 목록(최신순).
CREATE INDEX ix_resume_consult_counselor ON dc.resume_consult_request(counselor_uid, requested_at DESC, id);
CREATE INDEX ix_resume_consult_student ON dc.resume_consult_request(student_uid, requested_at DESC, id);

-- append-only 이력. 수명주기가 직선(REQUEST 1회 → COMPLETE 또는 CANCEL 1회)이라 (요청, 동작)은 한 번뿐이다.
CREATE TABLE dc.resume_consult_event (
 id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 request_id  text NOT NULL REFERENCES dc.resume_consult_request(id),
 action      text NOT NULL CHECK (action IN ('REQUEST','COMPLETE','CANCEL')),
 actor_uid   text NOT NULL REFERENCES dc.person(intg_uid),
 occurred_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT ux_resume_consult_event_action UNIQUE (request_id, action)
);
CREATE TRIGGER resume_consult_event_immutable BEFORE UPDATE OR DELETE ON dc.resume_consult_event
 FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();

GRANT SELECT, INSERT, UPDATE ON dc.resume_consult_request TO dc_app;
GRANT SELECT, INSERT ON dc.resume_consult_event TO dc_app;

-- 상담 관리 > 자소서 컨설팅(진로취업상담사). 코드 = navConfig counsel 자식 배열 인덱스 11(089) — 배열 끝에 붙인다.
INSERT INTO dc.menu(menu_code,parent_code,portal,label,route,sort_order) VALUES
 ('counsel.11','counsel','admin','자소서 컨설팅','/counsel/resume-consults',9)
ON CONFLICT DO NOTHING;
INSERT INTO dc.menu_auth(menu_code,role_code) VALUES ('counsel.11','career') ON CONFLICT DO NOTHING;
-- 174 와 같은 이유: 이 변경 전에 열어 둔 메뉴관리 화면의 전체 치환이 새 grant 를 지우지 못하게 역할 집계 version 을 올린다(409).
UPDATE dc.auth_role SET version = version + 1 WHERE role_code = 'career';

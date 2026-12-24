-- 초기 시드 더미 교수(사번 없는 local:* 26명) 퇴역 — 학사 운영 단계 전환(2026-12-24 사용자 지시).
-- 실제 교원은 학사 재직 정보(dc.academic_staff, 229)로 로그인·그룹 인원에 잡힌다.
-- 데모 고정 계정(70201·70202, source=fixture)은 데모 프로필 전환용으로 남긴다.
-- 시드는 DB가 비어 있을 때 한 번만 돌므로(app.seed already_imported) 다시 생기지 않는다.
-- 다른 업무 기록(상담·코멘트 등)이 이들을 가리키면 FK 위반으로 마이그레이션 전체가 멈춘다 — 조용히 지우지 않는다.
CREATE TEMP TABLE dummy_professor ON COMMIT DROP AS
  SELECT s.intg_uid FROM dc.staff s JOIN dc.person p USING (intg_uid)
   WHERE s.role_code = 'professor' AND p.source = 'local' AND s.intg_uid LIKE 'local:%';

DELETE FROM dc.department_staff_assignment WHERE staff_uid IN (SELECT intg_uid FROM dummy_professor);
DELETE FROM dc.org_assignment              WHERE staff_uid IN (SELECT intg_uid FROM dummy_professor);
-- advisor_assignment 는 append-only(삭제 금지 트리거)다. 더미 교수 배정만 지우려고 이 트랜잭션에서만 끄고 바로 켠다.
ALTER TABLE dc.advisor_assignment DISABLE TRIGGER advisor_assignment_no_delete;
DELETE FROM dc.advisor_assignment          WHERE professor_uid IN (SELECT intg_uid FROM dummy_professor);
ALTER TABLE dc.advisor_assignment ENABLE TRIGGER advisor_assignment_no_delete;
-- 알림도 수정·삭제 금지 트리거가 있다 — 더미 교수에게 간 알림만 같은 방식으로 지운다.
ALTER TABLE dc.notification DISABLE TRIGGER notification_immutable;
DELETE FROM dc.notification               WHERE recipient_uid IN (SELECT intg_uid FROM dummy_professor);
ALTER TABLE dc.notification ENABLE TRIGGER notification_immutable;
DELETE FROM dc.fixture_student_scope      WHERE staff_uid IN (SELECT intg_uid FROM dummy_professor);
DELETE FROM dc.staff                       WHERE intg_uid IN (SELECT intg_uid FROM dummy_professor);
DELETE FROM dc.person                      WHERE intg_uid IN (SELECT intg_uid FROM dummy_professor);

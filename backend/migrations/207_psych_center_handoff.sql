-- 심리상담의 학생상담센터 이관(2026-12-15 사용자 확정 기획안).
-- 1) C-5(PHQ-9·GAD-7) 검사를 폐지한다. T5(취약관리형)는 후속진단이 없고, CARE 7+ 대상이 아닌 학생상담센터 연계 유형이 된다.
--    규칙: follow_up_test IS NULL = 학생상담센터 연계 유형(gates.diagnosis_gate · care7_cycle.annual_status 가 같은 규칙을 읽는다).
--    기존 C-5 응시·결과·진단 연계(psych_screening_referral) 행은 이력으로 남긴다 — 지우지 않는다.
-- 2) 학생 메뉴에서 심리상담(stu-counsel.1)·심리검사 신청(stu-counsel.4)을 뺀다. 메뉴 행은 남기고 학생 권한만 지운다
--    (/admin/system/menus 에서 다시 켤 수 있지만 학생 라우트는 /counsel/career 로 돌려보낸다).
-- Rollback(forward-only): 새 마이그레이션에서 T5 follow_up_test 를 'C5' 로 되돌리고 NOT NULL 을 다시 건 뒤 menu_auth 두 행을 넣는다.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE dc.student_type_rule ALTER COLUMN follow_up_test DROP NOT NULL;
UPDATE dc.student_type_rule
   SET follow_up_test = NULL, payload = payload || '{"followUpTest": null}'::jsonb
 WHERE code = 'T5';

DELETE FROM dc.menu_auth WHERE role_code = 'student' AND menu_code IN ('stu-counsel.1', 'stu-counsel.4');

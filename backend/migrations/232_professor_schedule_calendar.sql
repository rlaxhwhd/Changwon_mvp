-- 교수 상담 설정을 진로상담사 「가능 시간대」(요일 기본 + 날짜별, 202) 화면으로 통일(2026-12-24 사용자 지시).
-- 옛 교수 「상담 제한일정」(kind=EXCLUDED) 화면이 사라지므로, 남은 제한 행은 보이지도 지울 수도 없이 예약만 막게 된다.
-- 교수의 제한 행을 지우고 같은 담당자의 일정 버전을 올려 열린 편집 화면이 409로 새로 읽게 한다.
UPDATE dc.counsel_schedule c SET version = c.version + 1
 WHERE EXISTS (SELECT 1 FROM dc.counsel_schedule_slot s JOIN dc.staff st ON st.intg_uid = s.staff_uid
                WHERE s.staff_uid = c.staff_uid AND s.kind = 'EXCLUDED' AND st.role_code = 'professor');

DELETE FROM dc.counsel_schedule_slot s USING dc.staff st
 WHERE st.intg_uid = s.staff_uid AND s.kind = 'EXCLUDED' AND st.role_code = 'professor';

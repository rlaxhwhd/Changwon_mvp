-- 학생상담센터 하위 메뉴 이름 정리 + 출석 기록 메뉴 끄기(2026-12-17 사용자 요청).
-- 진로취업 상담 · 교수 상담 · 상담현황. 심리 두 칸(stu-counsel.1·.4)은 207 에서 학생 권한을 지운 그대로 둔다.
-- 출석 기록(/mypage/attendance)은 화면을 삭제했다 — 메뉴 행은 남기고 끈다(navConfig 인덱스 자리 유지).
-- Rollback(forward-only): 새 마이그레이션에서 라벨을 진로취업상담·지도교수상담·상담 현황으로, stu-mypage.3 을 is_active=true 로 되돌린다.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

UPDATE dc.menu AS m SET label = v.label, version = m.version + 1
  FROM (VALUES ('stu-counsel.0', '진로취업 상담'),
               ('stu-counsel.2', '교수 상담'),
               ('stu-counsel.3', '상담현황')) AS v(menu_code, label)
 WHERE m.menu_code = v.menu_code AND m.label IS DISTINCT FROM v.label;

UPDATE dc.menu SET is_active = false, version = version + 1
 WHERE menu_code = 'stu-mypage.3' AND is_active = true;

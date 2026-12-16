-- 교내공고 관리 표(/jobs/manage)를 채용공고 메뉴에 다시 연다(2026-12-16 사용자 요청 — 비교과 「프로그램 관리」와 같은 관리 표).
-- 156 이 내린 jobs.1 만 되살린다. jobs.2(공고 등록)는 목록·관리 화면 버튼으로 가므로 꺼 둔 채로 둔다.
-- 역할 권한(dc.menu_auth: career)은 156 이 지우지 않아 그대로 있다 — 행 추가 없음.
-- Rollback(forward-only): 새 마이그레이션에서 jobs.1 을 다시 is_active=false 로 내리고 navConfig 항목을 뺀다.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

UPDATE dc.menu SET is_active = true, version = version + 1
 WHERE menu_code = 'jobs.1' AND is_active = false;

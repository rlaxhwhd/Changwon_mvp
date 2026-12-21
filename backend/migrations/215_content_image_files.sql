-- 공고 이미지를 base64 대신 파일로(2026-12-21 사용자 요청, Astra 승인).
-- 비교과 썸네일·본문(PROGRAM_IMAGE, 소유 PROGRAM)과 채용공고 본문(JOB_IMAGE, 소유 JOB_POSTING) 이미지를
-- 기존 업로드 저장소(dc.file_object + 볼륨)에 둔다. 새 테이블·컬럼 없음 — 슬롯 CHECK 만 넓힌다(목록은 209 + 2).
-- 기존 data URL 은 python -m app.content_images backfill 이 옮긴다(로컬·서버 DB 각각 실행).
-- Rollback(forward-only): 새 마이그레이션에서 209 목록으로 되돌린다. 그 전에 두 슬롯 행이 없어야 한다.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE dc.file_object
 DROP CONSTRAINT file_object_slot_check,
 ADD CONSTRAINT file_object_slot_check CHECK(slot IN
  ('LOGO','ATTACHMENT','RESUME','PORTFOLIO_ATTACHMENT','PROGRAM_ATTACHMENT','PROGRAM_APPLICATION_ATTACHMENT',
   'COUNSEL_ATTACHMENT','PORTFOLIO_PHOTO','PORTFOLIO_DOCUMENT','APPLY_DOCUMENT','PROGRAM_IMAGE','JOB_IMAGE'));

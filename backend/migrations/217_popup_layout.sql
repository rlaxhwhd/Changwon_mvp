-- Migration 217 performs the initial placement, without attributing it to a staff account.
-- Roll back the application only. Restore DB and file volume together.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';
ALTER TABLE dc.main_popup
 ADD COLUMN pos_x integer NOT NULL DEFAULT 5000 CHECK(pos_x BETWEEN 0 AND 10000),
 ADD COLUMN pos_y integer NOT NULL DEFAULT 5000 CHECK(pos_y BETWEEN 0 AND 10000),
 ADD COLUMN width_px integer NOT NULL DEFAULT 340 CHECK(width_px BETWEEN 180 AND 1200);
WITH ranked AS (
 SELECT id, row_number() OVER (ORDER BY sort_order,id) AS n, count(*) OVER () AS total FROM dc.main_popup
)
UPDATE dc.main_popup p SET pos_x=CASE WHEN total=1 THEN 5000 ELSE round(10000.0*(n-1)/(total-1))::integer END,
 version=version+1,updated_at=now() FROM ranked WHERE p.id=ranked.id;
ALTER TABLE dc.file_object
 DROP CONSTRAINT file_object_owner_kind_check,
 ADD CONSTRAINT file_object_owner_kind_check CHECK(owner_kind IN
 ('JOB_POSTING','JOB_APPLICATION_ATTEMPT','GROWTH_ENTRY','PROGRAM','PROGRAM_APPLICATION','COUNSEL_REQUEST',
 'STUDENT_PORTFOLIO','MAIN_POPUP')),
 DROP CONSTRAINT file_object_slot_check,
 ADD CONSTRAINT file_object_slot_check CHECK(slot IN
 ('LOGO','ATTACHMENT','RESUME','PORTFOLIO_ATTACHMENT','PROGRAM_ATTACHMENT','PROGRAM_APPLICATION_ATTACHMENT',
 'COUNSEL_ATTACHMENT','PORTFOLIO_PHOTO','PORTFOLIO_DOCUMENT','APPLY_DOCUMENT','PROGRAM_IMAGE','JOB_IMAGE','POPUP_IMAGE'));

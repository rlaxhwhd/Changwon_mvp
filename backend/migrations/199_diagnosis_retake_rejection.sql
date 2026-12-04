-- A rejected student request retains its original, unapproved audit history.
-- Rollback: revert application code first and preserve rejected rows. Do not
-- restore migration 149's CHECK while unapproved CANCELLED requests exist.
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='30s';
ALTER TABLE dc.diagnosis_retake
 DROP CONSTRAINT diagnosis_retake_check,
 ADD CONSTRAINT diagnosis_retake_check CHECK (
   (status='PENDING' AND approved_at IS NULL AND completed_attempt_id IS NULL AND cancelled_at IS NULL AND cancelled_by IS NULL)
   OR (status='APPROVED' AND approved_at IS NOT NULL AND completed_attempt_id IS NULL AND cancelled_at IS NULL AND cancelled_by IS NULL)
   OR (status='COMPLETED' AND approved_at IS NOT NULL AND completed_attempt_id IS NOT NULL AND cancelled_at IS NULL AND cancelled_by IS NULL)
   OR (status='CANCELLED'
       AND (approved_at IS NOT NULL OR (source='STUDENT' AND approved_at IS NULL AND approved_by IS NULL))
       AND completed_attempt_id IS NULL AND cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL)
 );

BEGIN;
SET LOCAL lock_timeout = '5s';
CREATE TABLE IF NOT EXISTS public.resident_feedback (
 feedback_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 complaint_id UUID NOT NULL UNIQUE REFERENCES public.complaints(complaint_id) ON DELETE CASCADE,
 resident_id UUID NOT NULL REFERENCES public.users(user_id) ON DELETE RESTRICT,
 rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
 feedback_text TEXT CHECK (feedback_text IS NULL OR char_length(feedback_text) BETWEEN 1 AND 2000),
 submitted_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS idx_resident_feedback_resident ON public.resident_feedback(resident_id, submitted_at DESC);
DO $$ BEGIN
 IF to_regclass('public.complaint_status_history') IS NOT NULL THEN
 ALTER TABLE public.complaint_status_history DROP CONSTRAINT IF EXISTS complaint_status_history_previous_status_check;
 ALTER TABLE public.complaint_status_history DROP CONSTRAINT IF EXISTS complaint_status_history_new_status_check;
 ALTER TABLE public.complaint_status_history ADD CONSTRAINT complaint_status_history_previous_status_check CHECK (previous_status IN ('submitted','under_review','awaiting_resident_response','in_progress','resolved','rejected'));
 ALTER TABLE public.complaint_status_history ADD CONSTRAINT complaint_status_history_new_status_check CHECK (new_status IN ('submitted','under_review','awaiting_resident_response','in_progress','resolved','rejected'));
 END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'civicpulse_user') THEN
 GRANT SELECT, INSERT, UPDATE, DELETE ON public.resident_feedback, public.complaint_messages TO civicpulse_user;
 END IF;
END $$;
COMMIT;

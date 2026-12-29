BEGIN;
ALTER TABLE public.civic_departments ADD COLUMN IF NOT EXISTS gmail_recipient text;
COMMIT;

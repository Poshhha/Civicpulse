-- Phase 4: existing officers remain unassigned until explicitly provisioned.
BEGIN;
ALTER TABLE public.users ADD COLUMN IF NOT EXISTS government_scope text;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.users'::regclass AND conname = 'users_government_scope_check') THEN
        ALTER TABLE public.users ADD CONSTRAINT users_government_scope_check
            CHECK (government_scope IS NULL OR
                (role = 'officer' AND government_scope IN ('MBPP','MBSP','STATE')));
    END IF;
END $$;
ALTER TABLE public.council_referrals ADD COLUMN IF NOT EXISTS governance_scoped boolean NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS complaints_government_scope_idx ON public.complaints(council);
COMMIT;

-- Phase 3: Additive migration for anonymous and identity-protected reporting.
-- Safe to run multiple times (idempotent).

BEGIN;

-- Allow anonymous guest submissions to have no user_id.
ALTER TABLE public.complaints
    ALTER COLUMN user_id DROP NOT NULL;

-- Reporting mode: normal, identity_protected, or anonymous.
ALTER TABLE public.complaints
    ADD COLUMN IF NOT EXISTS reporting_mode TEXT NOT NULL DEFAULT 'normal';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'complaints_reporting_mode_check'
          AND conrelid = 'public.complaints'::regclass
    ) THEN
        ALTER TABLE public.complaints
            ADD CONSTRAINT complaints_reporting_mode_check
            CHECK (reporting_mode IN ('normal', 'identity_protected', 'anonymous'));
    END IF;
END $$;

ALTER TABLE public.complaints
    ADD COLUMN IF NOT EXISTS is_anonymous BOOLEAN NOT NULL DEFAULT FALSE;

-- SHA-256 hex digest of the one-time anonymous guest tracking token.
-- Plaintext tokens are never stored in the database.
ALTER TABLE public.complaints
    ADD COLUMN IF NOT EXISTS tracking_token_hash TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_complaints_tracking_token_hash
    ON public.complaints (tracking_token_hash)
    WHERE tracking_token_hash IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_complaints_reporting_mode
    ON public.complaints (reporting_mode);

COMMIT;

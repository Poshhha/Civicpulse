-- Run as complaints owner in a transaction, after a verified backup.
-- NULL is the manual-review category. The original six-category CHECK still applies.
ALTER TABLE public.complaints
    ALTER COLUMN category DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS detected_category varchar(50),
    ADD COLUMN IF NOT EXISTS category_state text NOT NULL DEFAULT 'legacy'
        CHECK (category_state IN ('legacy','suggested','review','disputed','confirmed')),
    ADD COLUMN IF NOT EXISTS council_confirmed boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS sharing_consent_at timestamptz,
    ADD COLUMN IF NOT EXISTS is_demo boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS public.complaint_review_events (
    event_id uuid PRIMARY KEY,
    complaint_id uuid NOT NULL REFERENCES public.complaints,
    actor_id uuid NOT NULL REFERENCES public.users,
    event text NOT NULL,
    details jsonb NOT NULL DEFAULT '{}',
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS review_events_complaint ON public.complaint_review_events (complaint_id, occurred_at);

-- Frozen, officer-approved message and PDF, one referral per complaint.
CREATE TABLE IF NOT EXISTS public.council_referrals (
    complaint_id uuid PRIMARY KEY REFERENCES public.complaints,
    approved_by uuid NOT NULL REFERENCES public.users,
    approved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    analysis_at timestamptz NOT NULL,
    council text NOT NULL CHECK (council IN ('MBPP','MBSP')),
    mode text NOT NULL CHECK (mode IN ('capture','smtp')),
    recipient text NOT NULL,
    message bytea NOT NULL,
    delivery text NOT NULL DEFAULT 'queued' CHECK (delivery IN
        ('queued','sending','failed','uncertain','sent','captured')),
    attempts integer NOT NULL DEFAULT 0,
    next_attempt timestamptz DEFAULT clock_timestamp(),
    last_error text,
    delivered_at timestamptz,
    acknowledged_at timestamptz,
    external_reference text
);
CREATE INDEX IF NOT EXISTS referral_due ON public.council_referrals (next_attempt) WHERE delivery='queued';

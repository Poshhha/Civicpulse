-- Phase 6: additive migration. Confirm the target database before applying.
-- Existing complaints start with empty activity tables. No backfill is performed.

BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE TABLE IF NOT EXISTS public.complaint_notes (
    note_id UUID PRIMARY KEY,
    complaint_id UUID NOT NULL REFERENCES public.complaints(complaint_id) ON DELETE CASCADE,
    officer_id UUID NOT NULL REFERENCES public.users(user_id),
    note_text TEXT NOT NULL CHECK (char_length(note_text) BETWEEN 1 AND 4000 AND note_text ~ '[^[:space:]]'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS idx_complaint_notes_complaint_created
    ON public.complaint_notes (complaint_id, created_at, note_id);

CREATE TABLE IF NOT EXISTS public.complaint_status_history (
    history_id UUID PRIMARY KEY,
    complaint_id UUID NOT NULL REFERENCES public.complaints(complaint_id) ON DELETE CASCADE,
    previous_status TEXT NOT NULL CHECK (
        previous_status IN ('submitted', 'under_review', 'awaiting_resident_response', 'in_progress', 'resolved', 'rejected')
    ),
    new_status TEXT NOT NULL CHECK (
        new_status IN ('submitted', 'under_review', 'awaiting_resident_response', 'in_progress', 'resolved', 'rejected')
    ),
    changed_by UUID NOT NULL REFERENCES public.users(user_id),
    changed_at TIMESTAMPTZ NOT NULL,
    CHECK (previous_status <> new_status)
);

CREATE INDEX IF NOT EXISTS idx_complaint_status_history_complaint_changed
    ON public.complaint_status_history (complaint_id, changed_at, history_id);

COMMIT;


BEGIN;

CREATE TABLE IF NOT EXISTS public.notifications (
    notification_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    user_id UUID NOT NULL
        REFERENCES public.users(user_id)
        ON DELETE CASCADE,

    complaint_id UUID
        REFERENCES public.complaints(complaint_id)
        ON DELETE CASCADE,

    notification_type VARCHAR(50) NOT NULL,
    title VARCHAR(180) NOT NULL,
    message TEXT NOT NULL,

    is_read BOOLEAN NOT NULL DEFAULT FALSE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at TIMESTAMPTZ
);

-- Efficiently retrieve each user's newest notifications and unread count.
CREATE INDEX IF NOT EXISTS idx_notifications_user_created
ON public.notifications (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_user_unread
ON public.notifications (user_id, is_read, created_at DESC);

-- Retrieve notifications associated with a particular complaint.
CREATE INDEX IF NOT EXISTS idx_notifications_complaint
ON public.notifications (complaint_id, created_at DESC);

-- Allow the application database user to manage notifications.
DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'civicpulse_user') THEN GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.notifications TO civicpulse_user; END IF; END $$;

COMMIT;

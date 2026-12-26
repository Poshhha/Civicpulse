
BEGIN;

-- =====================================================
-- 1. UPDATE THE COMPLAINT STATUS CONSTRAINT
-- =====================================================

ALTER TABLE public.complaints
DROP CONSTRAINT IF EXISTS complaints_status_check;

ALTER TABLE public.complaints
ADD CONSTRAINT complaints_status_check
CHECK (
    status IN (
        'submitted',
        'under_review',
        'awaiting_resident_response',
        'in_progress',
        'resolved',
        'rejected'
    )
);

-- =====================================================
-- 2. CREATE COMPLAINT MESSAGES TABLE
-- =====================================================

CREATE TABLE IF NOT EXISTS public.complaint_messages (
    message_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    complaint_id UUID NOT NULL
        REFERENCES public.complaints(complaint_id)
        ON DELETE CASCADE,

    sender_id UUID NOT NULL
        REFERENCES public.users(user_id)
        ON DELETE RESTRICT,

    message_type VARCHAR(30) NOT NULL DEFAULT 'general'
        CHECK (
            message_type IN (
                'general',
                'clarification_request',
                'resident_response'
            )
        ),

    message_text TEXT,

    attachment_path TEXT,
    attachment_name VARCHAR(255),
    attachment_content_type VARCHAR(100),

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT complaint_messages_content_check
        CHECK (
            (
                message_text IS NOT NULL
                AND length(btrim(message_text)) > 0
            )
            OR attachment_path IS NOT NULL
        ),

    CONSTRAINT complaint_messages_attachment_check
        CHECK (
            (
                attachment_path IS NULL
                AND attachment_name IS NULL
                AND attachment_content_type IS NULL
            )
            OR
            (
                attachment_path IS NOT NULL
                AND attachment_name IS NOT NULL
                AND attachment_content_type IN (
                    'image/jpeg',
                    'image/png',
                    'image/webp'
                )
            )
        )
);

-- =====================================================
-- 3. CREATE INDEXES
-- =====================================================

CREATE INDEX IF NOT EXISTS
    idx_complaint_messages_complaint_created
ON public.complaint_messages (
    complaint_id,
    created_at
);

CREATE INDEX IF NOT EXISTS
    idx_complaint_messages_sender
ON public.complaint_messages (
    sender_id
);

COMMIT;

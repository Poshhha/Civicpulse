-- For empty isolated demo databases only.

CREATE TABLE IF NOT EXISTS public.users (
    user_id UUID PRIMARY KEY, full_name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, role TEXT NOT NULL, is_active BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS public.complaints (
    complaint_id UUID PRIMARY KEY, user_id UUID REFERENCES public.users(user_id),
    title TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL,
    latitude DOUBLE PRECISION, longitude DOUBLE PRECISION, address TEXT, region TEXT,
    council TEXT, image_path TEXT, status TEXT NOT NULL, data_origin TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, resolved_at TIMESTAMPTZ
);

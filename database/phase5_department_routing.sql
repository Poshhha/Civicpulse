-- CivicPulse prototype departments; NOT an official local-government directory.
BEGIN;
CREATE TABLE IF NOT EXISTS public.civic_departments (
    council text NOT NULL CHECK (council IN ('MBPP','MBSP')),
    code text NOT NULL CHECK (code ~ '^[a-z][a-z0-9_]{1,39}$'),
    name_en text NOT NULL CHECK (length(name_en) BETWEEN 2 AND 100),
    name_ms text NOT NULL CHECK (length(name_ms) BETWEEN 2 AND 100),
    capture_recipient text NOT NULL CHECK (capture_recipient ~ '^[a-z0-9._+-]+@capture[.]invalid$'),
    active boolean NOT NULL DEFAULT TRUE,
    PRIMARY KEY (council,code)
);
INSERT INTO public.civic_departments(council,code,name_en,name_ms,capture_recipient)
SELECT council,code,name_en,name_ms,lower(council)||'.'||code||'@capture.invalid'
FROM (VALUES ('MBPP'),('MBSP')) AS c(council)
CROSS JOIN (VALUES
    ('drainage','Drainage','Saliran'),
    ('engineering','Engineering','Kejuruteraan'),
    ('roads','Road Maintenance','Penyelenggaraan Jalan'),
    ('waste','Solid Waste Management','Pengurusan Sisa Pepejal'),
    ('lighting','Public Lighting','Lampu Awam'),
    ('environment','Environmental Health','Kesihatan Persekitaran')
) AS d(code,name_en,name_ms)
ON CONFLICT (council,code) DO NOTHING;
ALTER TABLE public.complaints ADD COLUMN IF NOT EXISTS department_code text;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.complaints'::regclass AND conname='complaints_department_fk') THEN
        ALTER TABLE public.complaints ADD CONSTRAINT complaints_department_fk FOREIGN KEY(council,department_code)
            REFERENCES public.civic_departments(council,code);
    END IF;
END $$;
ALTER TABLE public.council_referrals ADD COLUMN IF NOT EXISTS department_code text;
ALTER TABLE public.council_referrals ADD COLUMN IF NOT EXISTS department_name text;
CREATE INDEX IF NOT EXISTS complaints_department_idx ON public.complaints(council,department_code);
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='civicpulse_user') THEN
        GRANT SELECT,INSERT,UPDATE ON public.civic_departments TO civicpulse_user;
    END IF;
END $$;
COMMIT;

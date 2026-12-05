
-- ============================================================
-- CrowdSentinel AI
-- Migration 007: Public Feedback & Report an Issue Centre
--
-- Purpose:
--   Store visitor-submitted reports and feedback.
--   Allow authorised backend operations through service_role.
--
-- Security model:
--   Public visitors submit through FastAPI.
--   Committee access is authenticated and venue-scoped
--   in the backend using trusted app_metadata.
--   No direct public table access is granted.
--
-- IMPORTANT:
--   venue_id is TEXT to match the existing
--   public_crowd_status. No FK is added until the
--   actual venues.id type and relationship are verified.
-- ============================================================

-- 1. Create the public reports table.
-- No DROP TABLE: existing visitor data must never be deleted.

CREATE TABLE IF NOT EXISTS public.public_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    venue_id TEXT NOT NULL,

    category TEXT NOT NULL CHECK (
        category IN (
            'general_feedback',
            'safety_concern',
            'blocked_pathway',
            'overcrowding',
            'infrastructure',
            'environmental',
            'other'
        )
    ),

    location_area TEXT,

    description TEXT NOT NULL,

    image_url TEXT,

    -- Private reporter information.
    -- Never expose this field through public API responses.
    contact_info TEXT,

    -- SUBMITTED -> UNDER_REVIEW -> IN_PROGRESS
    -- -> RESOLVED / REJECTED
    status TEXT NOT NULL DEFAULT 'submitted'
        CHECK (
            status IN (
                'submitted',
                'under_review',
                'in_progress',
                'resolved',
                'rejected'
            )
        ),

    -- Private committee notes.
    internal_notes TEXT,

    -- Resolution information recorded by committee.
    resolution_info TEXT,

    -- Abuse prevention metadata.
    -- Store a hash rather than the original IP address.
    ip_hash TEXT,

    submission_count INTEGER NOT NULL DEFAULT 1
        CHECK (submission_count >= 1),

    last_submission_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    resolved_at TIMESTAMPTZ
);

-- 2. Enable Row Level Security.

ALTER TABLE public.public_reports
ENABLE ROW LEVEL SECURITY;

-- 3. Remove any previous policies with these names.
-- This does not remove records or disable RLS.

DROP POLICY IF EXISTS "Public can submit reports"
ON public.public_reports;

DROP POLICY IF EXISTS "Committee can view reports"
ON public.public_reports;

DROP POLICY IF EXISTS "Committee can update reports"
ON public.public_reports;

DROP POLICY IF EXISTS "Service role manages public reports"
ON public.public_reports;

-- 4. Restrict direct table operations.
-- Public visitors must use the FastAPI endpoints.
-- Authenticated committee users must also use the
-- backend, which validates their trusted venue assignment.

REVOKE ALL PRIVILEGES
ON TABLE public.public_reports
FROM PUBLIC, anon, authenticated;

GRANT ALL PRIVILEGES
ON TABLE public.public_reports
TO service_role;

-- 5. Explicit service-role policy.
-- Supabase service_role also bypasses RLS.
-- Backend authorization is still mandatory.

CREATE POLICY "Service role manages public reports"
ON public.public_reports
FOR ALL
TO service_role
USING (true)
WITH CHECK (true);

-- 6. Indexes for common report queries.

CREATE INDEX IF NOT EXISTS idx_public_reports_venue
ON public.public_reports (venue_id);

CREATE INDEX IF NOT EXISTS idx_public_reports_status
ON public.public_reports (status);

CREATE INDEX IF NOT EXISTS idx_public_reports_created
ON public.public_reports (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_public_reports_category
ON public.public_reports (category);

CREATE INDEX IF NOT EXISTS idx_public_reports_venue_status
ON public.public_reports (venue_id, status);

CREATE INDEX IF NOT EXISTS idx_public_reports_venue_created
ON public.public_reports (venue_id, created_at DESC);

-- 7. Dedicated updated_at trigger function.
-- Avoids replacing a generic function that other tables
-- might already depend on.

CREATE OR REPLACE FUNCTION public.set_public_reports_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

-- 8. Install the updated_at trigger.

DROP TRIGGER IF EXISTS update_public_reports_timestamp
ON public.public_reports;

CREATE TRIGGER update_public_reports_timestamp
BEFORE UPDATE ON public.public_reports
FOR EACH ROW
EXECUTE FUNCTION public.set_public_reports_updated_at();

-- 9. Verify RLS is enabled.

DO $$
BEGIN
    IF NOT (
        SELECT relrowsecurity
        FROM pg_class
        WHERE oid = 'public.public_reports'::regclass
    ) THEN
        RAISE EXCEPTION
            'RLS is not enabled on public.public_reports';
    END IF;
END;
$$;

-- ============================================================
-- END OF MIGRATION 007
-- ============================================================

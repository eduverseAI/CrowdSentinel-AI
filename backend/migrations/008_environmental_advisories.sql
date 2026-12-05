-- ============================================================
-- Migration 008: Environmental Risk Intelligence
-- CrowdSentinel AI
--
-- Purpose:
--   1. Add venue coordinates for weather intelligence.
--   2. Create venue-scoped environmental advisories.
--   3. Apply committee and volunteer RLS policies.
--   4. Automatically update updated_at on advisory updates.
--
-- IMPORTANT:
--   Review this migration before executing it in Supabase.
--   This script does not execute itself.
-- ============================================================


-- ============================================================
-- 1. ADD VENUE COORDINATES
-- ============================================================

ALTER TABLE public.venues
    ADD COLUMN IF NOT EXISTS latitude NUMERIC,
    ADD COLUMN IF NOT EXISTS longitude NUMERIC;


-- ============================================================
-- 2. CREATE ENVIRONMENTAL ADVISORIES TABLE
-- ============================================================

CREATE TABLE IF NOT EXISTS public.environmental_advisories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    venue_id TEXT NOT NULL
        REFERENCES public.venues (id)
        ON DELETE CASCADE,

    title TEXT NOT NULL,
    description TEXT NOT NULL,
    concern_category TEXT NOT NULL,
    location_area TEXT,
    recommended_precautions TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'withdrawn', 'expired')),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    expires_at TIMESTAMP WITH TIME ZONE,

    created_by UUID NOT NULL
        REFERENCES auth.users (id)
        ON DELETE CASCADE
);


-- ============================================================
-- 3. ENABLE ROW LEVEL SECURITY
-- ============================================================

ALTER TABLE public.environmental_advisories
    ENABLE ROW LEVEL SECURITY;


-- ============================================================
-- 4. CREATE INDEXES
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_environmental_advisories_venue
    ON public.environmental_advisories (venue_id);

CREATE INDEX IF NOT EXISTS idx_environmental_advisories_status
    ON public.environmental_advisories (status);

CREATE INDEX IF NOT EXISTS idx_environmental_advisories_created
    ON public.environmental_advisories (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_environmental_advisories_category
    ON public.environmental_advisories (concern_category);


-- ============================================================
-- 5. REMOVE EXISTING POLICIES BEFORE RECREATION
-- ============================================================

DROP POLICY IF EXISTS "Committee can view advisories"
    ON public.environmental_advisories;

DROP POLICY IF EXISTS "Committee can create advisories"
    ON public.environmental_advisories;

DROP POLICY IF EXISTS "Committee can update advisories"
    ON public.environmental_advisories;

DROP POLICY IF EXISTS "Volunteers can view active advisories"
    ON public.environmental_advisories;


-- ============================================================
-- 6. COMMITTEE SELECT POLICY
-- Committee members can view advisories belonging to
-- their assigned venue.
-- ============================================================

CREATE POLICY "Committee can view advisories"
ON public.environmental_advisories
FOR SELECT
TO authenticated
USING (
    venue_id = public.current_crowdsentinel_venue()
    AND public.current_crowdsentinel_role() = 'committee'
);


-- ============================================================
-- 7. COMMITTEE INSERT POLICY
-- Committee members can create advisories for their venue.
-- created_by must match the authenticated Supabase user.
-- ============================================================

CREATE POLICY "Committee can create advisories"
ON public.environmental_advisories
FOR INSERT
TO authenticated
WITH CHECK (
    venue_id = public.current_crowdsentinel_venue()
    AND public.current_crowdsentinel_role() = 'committee'
    AND created_by = auth.uid()
);


-- ============================================================
-- 8. COMMITTEE UPDATE POLICY
-- Committee members can update any advisory belonging
-- to their venue (team collaboration).
-- ============================================================

CREATE POLICY "Committee can update advisories"
ON public.environmental_advisories
FOR UPDATE
TO authenticated
USING (
    venue_id = public.current_crowdsentinel_venue()
    AND public.current_crowdsentinel_role() = 'committee'
)
WITH CHECK (
    venue_id = public.current_crowdsentinel_venue()
    AND public.current_crowdsentinel_role() = 'committee'
);


-- ============================================================
-- 9. VOLUNTEER SELECT POLICY
-- Volunteers can read active advisories for their venue only.
-- They cannot insert, update, or delete advisories.
-- ============================================================

CREATE POLICY "Volunteers can view active advisories"
ON public.environmental_advisories
FOR SELECT
TO authenticated
USING (
    venue_id = public.current_crowdsentinel_venue()
    AND public.current_crowdsentinel_role() = 'volunteer'
    AND status = 'active'
);


-- ============================================================
-- 10. TABLE-SPECIFIC UPDATED_AT FUNCTION
-- ============================================================

CREATE OR REPLACE FUNCTION public.set_environmental_advisories_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;


-- ============================================================
-- 11. TABLE-SPECIFIC UPDATED_AT TRIGGER
-- ============================================================

DROP TRIGGER IF EXISTS update_environmental_advisories_timestamp
ON public.environmental_advisories;

CREATE TRIGGER update_environmental_advisories_timestamp
BEFORE UPDATE ON public.environmental_advisories
FOR EACH ROW
EXECUTE FUNCTION public.set_environmental_advisories_updated_at();


-- ============================================================
-- 12. TABLE PRIVILEGES
-- ============================================================

-- No direct anonymous/public table access.
-- Public environmental information is served through
-- the backend API using the service role.

REVOKE ALL ON TABLE public.environmental_advisories
FROM PUBLIC, anon;

GRANT SELECT, INSERT, UPDATE
ON TABLE public.environmental_advisories
TO authenticated;

GRANT ALL
ON TABLE public.environmental_advisories
TO service_role;


-- ============================================================
-- 13. SET DEMO VENUE COORDINATES
-- Fill missing coordinates only.
-- Do not overwrite coordinates already configured.
-- ============================================================

UPDATE public.venues
SET
    latitude = COALESCE(latitude, 22.5726),
    longitude = COALESCE(longitude, 88.3639)
WHERE
    id = 'demo-riverfront-stadium'
    AND (
        latitude IS NULL
        OR longitude IS NULL
    );


-- ============================================================
-- END OF MIGRATION 008
-- ============================================================

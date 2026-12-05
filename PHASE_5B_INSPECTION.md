# Phase 5B — Environmental Risk Intelligence
## Initial Inspection Summary

### 1. Existing Architecture
- **Backend**: FastAPI with Supabase REST (service role), venue-scoped RLS
- **Auth**: Committee/Volunteer roles in JWT `app_metadata`; committee authorization via `require_committee_user` dependency
- **Dashboards**: CommitteeDashboard and VolunteerDashboard using DashboardLayout with nav arrays
- **Venue data**: `venues` table (id, name, is_demo) — demo venue "demo-riverfront-stadium" exists
- **No coordinates** stored in venues table currently

### 2. Public Feedback (Phase 4D)
- `public_reports` table with `environmental` category already defined
- Public POST `/public/feedback` (no auth), Committee GET/PATCH `/public/feedback` (auth)
- Status workflow: `submitted` → `under_review` → `in_progress` → `resolved`/`rejected`
- Committee can add `internal_notes` and `resolution_info`
- **Ready to reuse** for environmental reports

### 3. CommitteeDashboard & VolunteerDashboard
- Committee nav: Overview, Video Analysis, Live Map, Alerts, Incidents, Security Team, Reports, Communication Centre, Settings
- Volunteer nav: My Duty, Instructions, Report Incident, Request Help, Shift Info, Communication Centre
- **Need to add** "Environmental" nav items to both

### 4. Weather/Environmental (Phase 4G)
- Referenced in docs (public_help.py FAQ, Public Safety Guide) but **NOT IMPLEMENTED**
- No weather API integration, no environmental indicators, no advisories table
- This phase will implement it properly

### 5. Database Migrations
- Existing: 001 (venues), 003 (areas), 006 (public_crowd_status), 007 (public_reports)
- **New migration needed**: `environmental_advisories` table (and possibly venue coordinates)

### 6. Tests
- Backend tests use unittest + mock Supabase REST
- Frontend uses `npm test` (node --test) and `npm run build` (tsc + vite)

---

## Implementation Plan

### Backend
1. **Weather service** (`backend/app/environmental/weather.py`): Open-Meteo integration (no API key, free tier)
2. **Indicators** (`backend/app/environmental/indicators.py`): Assessment logic per spec table
3. **Advisories API** (`backend/app/api/routes/environmental.py`): CRUD for committee-approved advisories
4. **Weather API** (`backend/app/api/routes/weather.py`): Venue weather summary (committee + public)
5. **Migration** (`backend/migrations/008_environmental_advisories.sql`): advisories table + venue coordinates
6. **Dependencies**: Add `httpx` for async HTTP calls

### Frontend
1. **Dashboard nav**: Add "Environmental" to committeeNav and volunteerNav
2. **Committee component**: `EnvironmentalRiskIntelligence` — weather cards, indicators, reports, advisories CRUD
3. **Volunteer component**: `EnvironmentalAwareness` — verified observations, active advisories
4. **Public component** (optional): Brief environmental safety on homepage
5. **Styles**: Weather cards, indicator badges, advisory cards, loading/error states

### Testing
- Backend: Weather provider success/failure, missing coords, stale data, indicator calculations, auth, advisory CRUD
- Frontend: TypeScript checks, build, component states

---

## Key Design Decisions
- **Open-Meteo**: Free, no API key, reliable; supports current + forecast; rate limits respected
- **Venue coordinates**: Add `lat`, `lon` to `venues` table; required for weather; clear config if missing
- **Advisories**: Explicit committee action only; never auto-publish from weather
- **Reports**: Reuse `public_reports` with `environmental` category; committee sees all, public submits
- **Verified vs unverified**: Reports = unverified; committee marks `verified`; advisories = human-reviewed only
- **Volunteer view**: Only verified observations + active committee advisories
- **Public view**: Only active committee advisories with precautions
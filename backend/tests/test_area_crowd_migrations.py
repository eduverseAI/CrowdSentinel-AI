import unittest
from pathlib import Path


MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


class AreaCrowdMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.migration_003 = (MIGRATIONS / "003_area_crowd_monitoring.sql").read_text(
            encoding="utf-8"
        ).lower()
        cls.migration_004 = (
            MIGRATIONS / "004_area_observation_integrity.sql"
        ).read_text(encoding="utf-8").lower()

    def test_existing_area_measurement_and_observation_fields_are_checked(self) -> None:
        for column in ("observed_count", "source", "verification_status"):
            self.assertIn(f"add column if not exists {column}", self.migration_003)
        self.assertIn("area_m2 numeric", self.migration_003)
        self.assertIn("format_type(a.atttypid, a.atttypmod)", self.migration_003)
        self.assertIn("venue_areas_area_m2_positive_check", self.migration_003)
        self.assertIn("crowd_observations_count_nonnegative_check", self.migration_003)
        self.assertIn("crowd_observations_source_not_blank_check", self.migration_003)
        self.assertIn("crowd_observations_verification_status_check", self.migration_003)
        self.assertIn("crowd_observations_verified_data_complete_check", self.migration_003)
        self.assertIn("not valid", self.migration_003)
        self.assertIn("validate constraint", self.migration_003)
        self.assertIn("grant all on public.venue_areas to service_role", self.migration_003)
        self.assertIn(
            "revoke all on public.venue_areas from public, anon, authenticated",
            self.migration_003,
        )
        self.assertNotIn("to authenticated", self.migration_003)

    def test_area_reference_is_composite_and_preserves_legacy_rows(self) -> None:
        self.assertIn("add column if not exists area_id text", self.migration_004)
        self.assertIn(
            "foreign key (venue_id, area_id)", self.migration_004
        )
        self.assertIn(
            "references public.venue_areas (venue_id, id)",
            self.migration_004,
        )
        self.assertIn("crowd_observations_venue_area_fkey", self.migration_004)
        self.assertIn("not valid", self.migration_004)
        self.assertIn("raise warning", self.migration_004)
        self.assertIn("validate constraint", self.migration_004)
        self.assertNotRegex(self.migration_004, r"\b(delete|truncate)\s+from\b")
        self.assertNotRegex(self.migration_004, r"\bupdate\s+public\.crowd_observations\b")

    def test_volunteer_rls_is_area_scoped_without_changing_committee_branch(self) -> None:
        self.assertIn("create policy crowd_observations_assigned_area_guard", self.migration_004)
        self.assertIn("as restrictive", self.migration_004)
        self.assertIn("for select to authenticated", self.migration_004)
        self.assertIn("public.current_crowdsentinel_role() = 'committee'", self.migration_004)
        self.assertIn("venue_id = public.current_crowdsentinel_venue()", self.migration_004)
        self.assertIn("public.current_crowdsentinel_role() = 'volunteer'", self.migration_004)
        self.assertIn("volunteer_id = auth.uid()", self.migration_004)
        self.assertIn("area_id = coalesce(", self.migration_004)
        self.assertIn("from public.volunteer_status vs", self.migration_004)
        self.assertIn("auth.jwt() -> 'app_metadata' ->> 'zone_id'", self.migration_004)
        self.assertIn(
            "area_id is null",
            self.migration_004,
        )
        self.assertIn("zone_id = coalesce(", self.migration_004)
        self.assertNotIn("grant select on public.venue_areas to authenticated", self.migration_004)

    def test_numeric_observation_cannot_be_unscoped_or_unverified(self) -> None:
        self.assertIn(
            "crowd_observations_count_requires_area_check", self.migration_004
        )
        self.assertIn(
            "check (observed_count is null or area_id is not null)",
            self.migration_004,
        )
        self.assertIn("crowd_observations_verified_area_check", self.migration_004)
        self.assertIn(
            "check (verification_status <> 'verified' or area_id is not null)",
            self.migration_004,
        )


if __name__ == "__main__":
    unittest.main()

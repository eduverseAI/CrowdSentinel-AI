import asyncio
import unittest
from collections.abc import Callable
from unittest.mock import AsyncMock, patch
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError

from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies import (
    AuthenticatedPrincipal,
    require_authenticated_user,
    require_committee_user,
)
from app.api.routes.communication import _conversation_for_user
from app.api.routes.volunteer_sync import (
    VolunteerEventCreate,
    _require_role,
    get_committee_sync,
    get_volunteer_sync,
    create_volunteer_event,
)
from app.api.supabase_rest import supabase_request


class SupabaseRestAuthTests(unittest.TestCase):
    def test_postgrest_uses_server_service_role_key(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self) -> bytes:
                return b"[]"

        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
            },
        ), patch(
            "app.api.supabase_rest.urlopen",
            return_value=FakeResponse(),
        ) as open_url:
            result = supabase_request("venues")

        request = open_url.call_args.args[0]
        self.assertEqual(result, [])
        self.assertEqual(request.get_header("Apikey"), "test-service-role-key")
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer test-service-role-key",
        )


class VolunteerEventTests(unittest.TestCase):
    def test_committee_role_is_accepted_from_authenticated_principal(self) -> None:
        principal = AuthenticatedPrincipal(
            user_id="committee-id",
            role="committee",
            venue_id="demo-riverfront-stadium",
        )

        authorized = asyncio.run(require_committee_user(principal))

        self.assertEqual(authorized.user_id, "committee-id")

    def test_role_and_venue_are_read_only_from_trusted_app_metadata(self) -> None:
        user = {
            "id": "volunteer-id",
            "app_metadata": {
                "role": "volunteer",
                "venue_id": "demo-riverfront-stadium",
            },
            "user_metadata": {
                "role": "committee",
                "venue_id": "attacker-selected-venue",
            },
        }
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-token",
        )

        with patch(
            "app.api.dependencies.run_in_threadpool",
            new=AsyncMock(return_value=user),
        ):
            principal = asyncio.run(require_authenticated_user(credentials))

        self.assertEqual(principal.role, "volunteer")
        self.assertEqual(principal.venue_id, "demo-riverfront-stadium")

    def test_committee_sync_queries_are_limited_to_trusted_venue(self) -> None:
        principal = AuthenticatedPrincipal(
            user_id="committee-id",
            role="committee",
            venue_id="demo-riverfront-stadium",
        )
        database_calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
        sync_fixtures = {
            "volunteer_status": [
                {
                    "volunteer_id": "volunteer-id",
                    "venue_id": "demo-riverfront-stadium",
                    "status": "On Duty",
                    "assignment": "North Gate",
                    "zone_id": "north",
                }
            ],
            "activity_logs": [
                {
                    "id": "activity-id",
                    "volunteer_id": "volunteer-id",
                    "venue_id": "demo-riverfront-stadium",
                    "event_type": "incident_report",
                    "details": {"incident_type": "Medical", "zone_id": "north"},
                }
            ],
            "incident_reports": [
                {
                    "id": "incident-id",
                    "activity_id": "activity-id",
                    "volunteer_id": "volunteer-id",
                    "venue_id": "demo-riverfront-stadium",
                    "incident_type": "Medical",
                    "status": "Open",
                }
            ],
            "crowd_observations": [
                {
                    "id": "area-observation-id",
                    "venue_id": "demo-riverfront-stadium",
                    "area_id": "north",
                    "observed_count": 24,
                },
                {
                    "id": "other-area-observation-id",
                    "venue_id": "demo-riverfront-stadium",
                    "area_id": "south",
                    "observed_count": 50,
                },
            ],
            "rpc/list_crowdsentinel_users": [
                {"user_id": "volunteer-id", "full_name": "Test Volunteer"}
            ],
        }

        def fake_supabase_request(*args: object, **kwargs: object) -> list[object]:
            database_calls.append((args, kwargs))
            return sync_fixtures[args[0]]

        async def run_database_work(
            operation: Callable[[], tuple[object, ...]],
        ) -> tuple[object, ...]:
            return operation()

        with patch(
            "app.api.routes.volunteer_sync.run_in_threadpool",
            new=AsyncMock(side_effect=run_database_work),
        ), patch(
            "app.api.routes.volunteer_sync.supabase_request",
            side_effect=fake_supabase_request,
        ):
            result = asyncio.run(
                get_committee_sync(
                    volunteer_id=None,
                    zone_id="north",
                    event_type=None,
                    incident_type=None,
                    record_status=None,
                    principal=principal,
                )
            )

        self.assertEqual(result["venue_id"], "demo-riverfront-stadium")
        self.assertEqual(result["volunteers"][0]["assignment"], "North Gate")
        self.assertEqual(result["activities"][0]["id"], "activity-id")
        self.assertEqual(result["incidents"][0]["id"], "incident-id")
        self.assertEqual(
            [row["id"] for row in result["observations"]],
            ["area-observation-id"],
        )
        self.assertEqual(len(database_calls), 5)
        for args, kwargs in database_calls[:4]:
            params = kwargs["params"]
            self.assertIsInstance(params, dict)
            self.assertEqual(
                params["venue_id"],
                "eq.demo-riverfront-stadium",
            )
        self.assertEqual(database_calls[4][0][0], "rpc/list_crowdsentinel_users")
        self.assertEqual(
            database_calls[4][1]["payload"],
            {
                "p_role": "volunteer",
                "p_venue_id": "demo-riverfront-stadium",
            },
        )

    def test_incident_requires_complete_details(self) -> None:
        with self.assertRaises(ValidationError):
            VolunteerEventCreate(event_type="incident_report")

    def test_event_details_use_trusted_zone_claim(self) -> None:
        principal = AuthenticatedPrincipal(
            user_id="volunteer-id",
            role="volunteer",
            venue_id="venue-id",
            zone_id="north",
        )
        event = VolunteerEventCreate(
            event_type="duty_status",
            status="On Duty",
            venue_id="attacker-selected-venue",
            volunteer_id="attacker-selected-user",
        )

        self.assertEqual(event.details(principal), {"status": "On Duty", "zone_id": "north"})

    def test_event_write_uses_authenticated_user_and_venue(self) -> None:
        principal = AuthenticatedPrincipal(
            user_id="volunteer-id",
            role="volunteer",
            venue_id="venue-id",
        )
        event = VolunteerEventCreate(event_type="duty_status", status="On Break")
        saved = {"id": "activity-id", "created_at": "2025-01-01T00:00:00Z"}

        with patch(
            "app.api.routes.volunteer_sync.run_in_threadpool",
            new=AsyncMock(return_value=saved),
        ) as database_call:
            result = asyncio.run(create_volunteer_event(event, principal))

        self.assertEqual(result, saved)
        call = database_call.call_args
        self.assertEqual(call.args[1], "rpc/record_volunteer_event")
        self.assertEqual(
            call.kwargs["payload"],
            {
                "p_volunteer_id": "volunteer-id",
                "p_venue_id": "venue-id",
                "p_event_type": "duty_status",
                "p_details": {"status": "On Break"},
            },
        )

    def test_wrong_role_and_missing_venue_are_rejected(self) -> None:
        with self.assertRaises(HTTPException) as wrong_role:
            _require_role(
                AuthenticatedPrincipal(user_id="committee-id", role="committee", venue_id="venue-id"),
                "volunteer",
            )
        self.assertEqual(wrong_role.exception.status_code, 403)

        with self.assertRaises(HTTPException) as missing_venue:
            _require_role(
                AuthenticatedPrincipal(user_id="volunteer-id", role="volunteer"),
                "volunteer",
            )
        self.assertEqual(missing_venue.exception.status_code, 403)


class AreaCrowdMonitoringTests(unittest.TestCase):
    venue_id = "demo-riverfront-stadium"
    zone_id = "north"
    principal = AuthenticatedPrincipal(
        user_id="volunteer-id",
        role="volunteer",
        venue_id=venue_id,
        zone_id=zone_id,
    )

    def get_snapshot(
        self,
        *,
        areas: list[dict[str, object]] | None = None,
        observations: list[dict[str, object]] | None = None,
    ) -> tuple[dict[str, object], list[tuple[str, dict[str, object]]]]:
        calls: list[tuple[str, dict[str, object]]] = []
        fixtures: dict[str, object] = {
            "volunteer_status": [],
            "activity_logs": [],
            "venues": [{"id": self.venue_id, "name": "Riverfront Stadium"}],
            "venue_areas": areas or [
                {
                    "id": self.zone_id,
                    "venue_id": self.venue_id,
                    "name": "North Stand",
                    "area_m2": 120.0,
                }
            ],
            "crowd_observations": observations or [],
        }

        def fake_supabase_request(
            table: str, *, params: dict[str, object]
        ) -> object:
            calls.append((table, params))
            return fixtures[table]

        async def run_database_work(operation: Callable[[], object]) -> object:
            return operation()

        with patch(
            "app.api.routes.volunteer_sync.run_in_threadpool",
            new=AsyncMock(side_effect=run_database_work),
        ), patch(
            "app.api.routes.volunteer_sync.supabase_request",
            side_effect=fake_supabase_request,
        ):
            result = asyncio.run(get_volunteer_sync(self.principal))
        return result, calls

    def test_verified_assigned_area_observation_is_returned(self) -> None:
        result, calls = self.get_snapshot(
            observations=[
                {
                    "id": "observation-id",
                    "venue_id": self.venue_id,
                    "area_id": self.zone_id,
                    "observed_count": 24,
                    "source": "manual",
                    "verification_status": "verified",
                    "created_at": "2026-01-01T10:00:00Z",
                }
            ]
        )

        monitoring = result["area_crowd_monitoring"]
        self.assertEqual(result["venue_name"], "Riverfront Stadium")
        self.assertEqual(monitoring["area"]["name"], "North Stand")
        self.assertEqual(monitoring["area"]["area_m2"], 120.0)
        self.assertEqual(monitoring["observation"]["observed_count"], 24)
        self.assertEqual(monitoring["observation"]["status"], "verified")
        self.assertAlmostEqual(monitoring["density_per_m2"], 0.2)
        observation_params = next(
            params for table, params in calls if table == "crowd_observations"
        )
        self.assertEqual(observation_params["venue_id"], f"eq.{self.venue_id}")
        self.assertEqual(observation_params["area_id"], f"eq.{self.zone_id}")
        self.assertEqual(observation_params["verification_status"], "eq.verified")

    def test_missing_verified_observation_is_unavailable(self) -> None:
        result, _ = self.get_snapshot()

        self.assertIsNone(result["area_crowd_monitoring"]["observation"])
        self.assertEqual(result["area_crowd_monitoring"]["area"]["name"], "North Stand")

    def test_missing_area_measurement_does_not_create_density_input(self) -> None:
        result, _ = self.get_snapshot(
            areas=[
                {
                    "id": self.zone_id,
                    "venue_id": self.venue_id,
                    "name": "North Stand",
                    "area_m2": None,
                }
            ],
            observations=[
                {
                    "venue_id": self.venue_id,
                    "area_id": self.zone_id,
                    "observed_count": 24,
                    "source": "manual",
                    "verification_status": "verified",
                    "created_at": "2026-01-01T10:00:00Z",
                }
            ],
        )

        self.assertEqual(
            result["area_crowd_monitoring"]["observation"]["observed_count"],
            24,
        )
        self.assertIsNone(result["area_crowd_monitoring"]["area"]["area_m2"])
        self.assertIsNone(result["area_crowd_monitoring"]["density_per_m2"])

    def test_observation_for_another_area_is_not_returned(self) -> None:
        result, _ = self.get_snapshot(
            observations=[
                {
                    "venue_id": self.venue_id,
                    "area_id": "south",
                    "observed_count": 999,
                    "source": "manual",
                    "verification_status": "verified",
                    "created_at": "2026-01-01T10:00:00Z",
                }
            ]
        )

        self.assertIsNone(result["area_crowd_monitoring"]["observation"])


class ConversationAuthorizationTests(unittest.TestCase):
    def test_volunteer_cannot_read_another_volunteers_conversation(self) -> None:
        conversation_id = UUID("00000000-0000-0000-0000-000000000001")
        principal = AuthenticatedPrincipal(
            user_id="volunteer-a",
            role="volunteer",
            venue_id="venue-id",
        )
        conversation = {
            "id": str(conversation_id),
            "venue_id": "venue-id",
            "volunteer_id": "volunteer-b",
            "assigned_committee_id": "committee-id",
        }

        with patch(
            "app.api.routes.communication._db",
            new=AsyncMock(return_value=[conversation]),
        ):
            with self.assertRaises(HTTPException) as denied:
                asyncio.run(_conversation_for_user(conversation_id, principal, "venue-id"))

        self.assertEqual(denied.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()

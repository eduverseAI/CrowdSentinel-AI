"""Tests for Volunteer-to-Committee Urgent Alert System and Help Centre removal."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.api.dependencies import AuthenticatedPrincipal, CommitteePrincipal, require_authenticated_user, require_committee_user
from app.api.supabase_rest import SupabaseRestError
from app.main import app


VOLUNTEER_PRINCIPAL = AuthenticatedPrincipal(
    user_id="11111111-1111-1111-1111-111111111111",
    role="volunteer",
    venue_id="demo-riverfront-stadium",
    zone_id="zone-a",
    assignment="Gate A",
)

COMMITTEE_PRINCIPAL = AuthenticatedPrincipal(
    user_id="22222222-2222-2222-2222-222222222222",
    role="committee",
    venue_id="demo-riverfront-stadium",
)

COMMITTEE_USER = CommitteePrincipal(
    user_id="22222222-2222-2222-2222-222222222222",
    venue_id="demo-riverfront-stadium",
)

OTHER_VENUE_COMMITTEE = CommitteePrincipal(
    user_id="33333333-3333-3333-3333-333333333333",
    venue_id="other-venue",
)


class UrgentAlertSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def test_unauthenticated_cannot_create_or_list_or_acknowledge_alerts(self) -> None:
        self.assertEqual(self.client.post("/urgent-alerts", json={}).status_code, 401)
        self.assertEqual(self.client.get("/urgent-alerts").status_code, 401)
        self.assertEqual(
            self.client.post("/urgent-alerts/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/acknowledge").status_code,
            401,
        )

    def test_committee_user_cannot_create_volunteer_urgent_alert(self) -> None:
        app.dependency_overrides[require_authenticated_user] = lambda: COMMITTEE_PRINCIPAL
        resp = self.client.post("/urgent-alerts", json={})
        self.assertEqual(resp.status_code, 403)

    def test_volunteer_cannot_spoof_another_venue_or_volunteer_id(self) -> None:
        app.dependency_overrides[require_authenticated_user] = lambda: VOLUNTEER_PRINCIPAL
        bad_venue = self.client.post("/urgent-alerts", json={"venue_id": "other-venue"})
        self.assertEqual(bad_venue.status_code, 403)

        bad_volunteer = self.client.post(
            "/urgent-alerts",
            json={"volunteer_id": "99999999-9999-9999-9999-999999999999"},
        )
        self.assertEqual(bad_volunteer.status_code, 403)

        bad_list = self.client.get("/urgent-alerts?venue_id=other-venue")
        self.assertEqual(bad_list.status_code, 403)

    def test_authenticated_volunteer_creates_urgent_alert(self) -> None:
        app.dependency_overrides[require_authenticated_user] = lambda: VOLUNTEER_PRINCIPAL
        inserted_payload: dict[str, object] = {}

        def fake_supabase(path, *, method="GET", params=None, payload=None, prefer=None):
            if path == "urgent_alerts" and method == "GET":
                return []
            if path == "venues":
                return [{"id": "demo-riverfront-stadium", "name": "Riverfront Stadium"}]
            if path == "rpc/list_crowdsentinel_users":
                return [{"user_id": VOLUNTEER_PRINCIPAL.user_id, "full_name": "Asha Volunteer"}]
            if path == "urgent_alerts" and method == "POST":
                inserted_payload.update(payload or {})
                return [
                    {
                        "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                        **(payload or {}),
                        "created_at": "2026-12-08T12:00:00+00:00",
                        "acknowledged_by": None,
                        "acknowledged_by_name": None,
                        "acknowledged_at": None,
                        "resolved_by": None,
                        "resolved_by_name": None,
                        "resolved_at": None,
                    }
                ]
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_supabase):
            resp = self.client.post("/urgent-alerts", json={"note": "Medical support at Gate A"})

        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["status"], "PENDING")
        self.assertEqual(body["venue_id"], "demo-riverfront-stadium")
        self.assertEqual(body["venue_name"], "Riverfront Stadium")
        self.assertEqual(body["volunteer_id"], VOLUNTEER_PRINCIPAL.user_id)
        self.assertEqual(body["volunteer_name"], "Asha Volunteer")
        self.assertEqual(body["zone_id"], "zone-a")
        self.assertEqual(inserted_payload["status"], "PENDING")

    def test_duplicate_pending_alert_and_cooldown_protection(self) -> None:
        app.dependency_overrides[require_authenticated_user] = lambda: VOLUNTEER_PRINCIPAL

        def fake_pending(path, *, method="GET", params=None, payload=None, prefer=None):
            if path == "urgent_alerts" and method == "GET" and params and params.get("status") == "eq.PENDING":
                return [{"id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "status": "PENDING", "created_at": datetime.now(timezone.utc).isoformat()}]
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_pending):
            resp = self.client.post("/urgent-alerts", json={})
        self.assertEqual(resp.status_code, 409)

        def fake_recent_cooldown(path, *, method="GET", params=None, payload=None, prefer=None):
            if path == "urgent_alerts" and method == "GET":
                if params and params.get("status") == "eq.PENDING":
                    return []
                return [{"id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "created_at": datetime.now(timezone.utc).isoformat()}]
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_recent_cooldown):
            cooldown_resp = self.client.post("/urgent-alerts", json={})
        self.assertEqual(cooldown_resp.status_code, 429)

        def fake_db_unique_conflict(path, *, method="GET", params=None, payload=None, prefer=None):
            if path == "urgent_alerts" and method == "GET":
                return []
            if path == "urgent_alerts" and method == "POST":
                raise SupabaseRestError(
                    status_code=409,
                    detail="duplicate key",
                    upstream_status_code=409,
                    resource="urgent_alerts",
                    error_code="23505",
                    diagnosis="duplicate",
                )
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_db_unique_conflict):
            db_conflict_resp = self.client.post("/urgent-alerts", json={})
        self.assertEqual(db_conflict_resp.status_code, 409)

    def test_committee_acknowledges_and_resolves_authorised_alert(self) -> None:
        app.dependency_overrides[require_committee_user] = lambda: COMMITTEE_USER
        stored_alert = {
            "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "venue_id": "demo-riverfront-stadium",
            "volunteer_id": VOLUNTEER_PRINCIPAL.user_id,
            "volunteer_name": "Asha Volunteer",
            "zone_id": "zone-a",
            "assignment": "Gate A",
            "note": "Need supervisor at Gate A",
            "status": "PENDING",
            "created_at": "2026-12-08T12:00:00+00:00",
            "acknowledged_by": None,
            "acknowledged_by_name": None,
            "acknowledged_at": None,
            "resolved_by": None,
            "resolved_by_name": None,
            "resolved_at": None,
        }

        def fake_supabase(path, *, method="GET", params=None, payload=None, prefer=None):
            if path == "urgent_alerts" and method == "GET":
                return [dict(stored_alert)]
            if path == "venues":
                return [{"id": "demo-riverfront-stadium", "name": "Riverfront Stadium"}]
            if path == "rpc/list_crowdsentinel_users":
                return [{"user_id": COMMITTEE_USER.user_id, "full_name": "Rohan Lead"}]
            if path == "urgent_alerts" and method == "PATCH":
                stored_alert.update(payload or {})
                return [dict(stored_alert)]
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_supabase):
            ack_resp = self.client.post("/urgent-alerts/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/acknowledge")
            self.assertEqual(ack_resp.status_code, 200)
            ack_body = ack_resp.json()
            self.assertEqual(ack_body["status"], "ACKNOWLEDGED")
            self.assertEqual(ack_body["acknowledged_by"], COMMITTEE_USER.user_id)
            self.assertEqual(ack_body["acknowledged_by_name"], "Rohan Lead")
            self.assertIsNotNone(ack_body["acknowledged_at"])

            res_resp = self.client.post("/urgent-alerts/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/resolve")
            self.assertEqual(res_resp.status_code, 200)
            res_body = res_resp.json()
            self.assertEqual(res_body["status"], "RESOLVED")
            self.assertEqual(res_body["resolved_by_name"], "Rohan Lead")

    def test_acknowledge_race_returns_409_if_concurrently_resolved_and_200_if_acknowledged(self) -> None:
        app.dependency_overrides[require_committee_user] = lambda: COMMITTEE_USER
        alert_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

        pending_row = {
            "id": alert_id,
            "venue_id": "demo-riverfront-stadium",
            "volunteer_id": VOLUNTEER_PRINCIPAL.user_id,
            "status": "PENDING",
            "created_at": "2026-12-08T12:00:00+00:00",
        }
        resolved_row = {
            **pending_row,
            "status": "RESOLVED",
            "acknowledged_by": COMMITTEE_USER.user_id,
            "acknowledged_by_name": "Other Official",
            "acknowledged_at": "2026-12-08T12:00:05+00:00",
            "resolved_by": COMMITTEE_USER.user_id,
            "resolved_by_name": "Other Official",
            "resolved_at": "2026-12-08T12:00:05+00:00",
        }
        acknowledged_row = {
            **pending_row,
            "status": "ACKNOWLEDGED",
            "acknowledged_by": COMMITTEE_USER.user_id,
            "acknowledged_by_name": "Other Official",
            "acknowledged_at": "2026-12-08T12:00:05+00:00",
        }

        get_calls = 0

        def fake_concurrent_resolve(path, *, method="GET", params=None, payload=None, prefer=None):
            nonlocal get_calls
            if path == "urgent_alerts" and method == "GET":
                get_calls += 1
                return [dict(pending_row if get_calls == 1 else resolved_row)]
            if path == "venues":
                return [{"id": "demo-riverfront-stadium", "name": "Riverfront Stadium"}]
            if path == "rpc/list_crowdsentinel_users":
                return [{"user_id": COMMITTEE_USER.user_id, "full_name": "Rohan Lead"}]
            if path == "urgent_alerts" and method == "PATCH":
                return []
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_concurrent_resolve):
            conflict_resp = self.client.post(f"/urgent-alerts/{alert_id}/acknowledge")
        self.assertEqual(conflict_resp.status_code, 409)

        ack_get_calls = 0

        def fake_concurrent_acknowledge(path, *, method="GET", params=None, payload=None, prefer=None):
            nonlocal ack_get_calls
            if path == "urgent_alerts" and method == "GET":
                ack_get_calls += 1
                return [dict(pending_row if ack_get_calls == 1 else acknowledged_row)]
            if path == "venues":
                return [{"id": "demo-riverfront-stadium", "name": "Riverfront Stadium"}]
            if path == "rpc/list_crowdsentinel_users":
                return [{"user_id": COMMITTEE_USER.user_id, "full_name": "Rohan Lead"}]
            if path == "urgent_alerts" and method == "PATCH":
                return []
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_concurrent_acknowledge):
            idempotent_resp = self.client.post(f"/urgent-alerts/{alert_id}/acknowledge")
        self.assertEqual(idempotent_resp.status_code, 200)
        self.assertEqual(idempotent_resp.json()["status"], "ACKNOWLEDGED")
        self.assertEqual(idempotent_resp.json()["acknowledged_by_name"], "Other Official")

    def test_unauthorised_roles_or_cross_venue_committee_cannot_acknowledge(self) -> None:
        # Volunteer cannot pass require_committee_user
        app.dependency_overrides[require_authenticated_user] = lambda: VOLUNTEER_PRINCIPAL
        vol_ack = self.client.post("/urgent-alerts/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/acknowledge")
        self.assertEqual(vol_ack.status_code, 403)
        app.dependency_overrides.clear()

        # Cross-venue committee cannot acknowledge another venue's alert
        app.dependency_overrides[require_committee_user] = lambda: OTHER_VENUE_COMMITTEE

        def fake_other_venue(path, *, method="GET", params=None, payload=None, prefer=None):
            if path == "urgent_alerts" and method == "GET":
                return [{"id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "venue_id": "demo-riverfront-stadium", "status": "PENDING"}]
            return []

        with patch("app.api.routes.urgent_alerts.supabase_request", side_effect=fake_other_venue):
            cross_resp = self.client.post("/urgent-alerts/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/acknowledge")
        self.assertEqual(cross_resp.status_code, 403)

    def test_help_centre_removed_while_other_public_routes_remain_intact(self) -> None:
        self.assertEqual(self.client.post("/public/help/chat", json={"message": "hello"}).status_code, 404)
        self.assertEqual(self.client.get("/public/help/faq").status_code, 404)
        self.assertEqual(self.client.get("/public/help/health").status_code, 404)

        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.head("/").status_code, 200)
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.head("/health").status_code, 200)

        paths = set(app.openapi()["paths"].keys())
        self.assertNotIn("/public/help/chat", paths)
        self.assertNotIn("/public/help/faq", paths)
        self.assertNotIn("/public/help/health", paths)
        self.assertIn("/public/crowd-status", paths)
        self.assertIn("/public/feedback", paths)
        self.assertIn("/environmental/weather", paths)
        self.assertIn("/urgent-alerts", paths)
        self.assertIn("/urgent-alerts/{alert_id}/acknowledge", paths)

    def test_migration_009_defines_rls_duplicate_index_and_realtime(self) -> None:
        migration_path = Path(__file__).resolve().parents[1] / "migrations" / "009_urgent_alerts.sql"
        sql = " ".join(migration_path.read_text(encoding="utf-8").lower().split())
        self.assertIn("create table if not exists public.urgent_alerts", sql)
        self.assertIn("idx_urgent_alerts_one_pending_per_volunteer", sql)
        self.assertIn("enable row level security", sql)
        self.assertIn("urgent_alerts_select_authorized", sql)
        self.assertIn("urgent_alerts_insert_volunteer", sql)
        self.assertIn("urgent_alerts_update_committee", sql)
        self.assertIn("supabase_realtime add table public.urgent_alerts", sql)

    def test_migration_009_revokes_direct_writes_and_pins_trigger_search_path(self) -> None:
        migration_path = Path(__file__).resolve().parents[1] / "migrations" / "009_urgent_alerts.sql"
        sql = " ".join(migration_path.read_text(encoding="utf-8").lower().split())
        self.assertIn("set search_path = public, pg_temp", sql)
        self.assertIn(
            "revoke all on table public.urgent_alerts from public, anon, authenticated;",
            sql,
        )
        self.assertIn("grant select on table public.urgent_alerts to authenticated;", sql)
        self.assertIn("grant all on table public.urgent_alerts to service_role;", sql)
        self.assertNotIn("grant select, insert", sql)
        self.assertNotIn("to authenticated; grant", sql.replace("grant select on table public.urgent_alerts to authenticated;", ""))
        self.assertRegex(sql, r"grant select on table public\.urgent_alerts to authenticated;")
        self.assertNotRegex(sql, r"grant[^;]*\b(insert|update|delete)\b[^;]*to\s+authenticated\b")

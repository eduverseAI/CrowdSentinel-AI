import base64
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.provision_volunteer import (
    DEMO_VENUE_ID,
    ProvisioningError,
    _load_backend_credentials,
    _preflight,
    provision_volunteer,
)

USER_ID = "0088d6a0-4d07-4c75-9b87-1d3bb2d8e6e3"


class ProvisionVolunteerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.user = SimpleNamespace(
            id=USER_ID,
            app_metadata={
                "venue_id": "previous-venue",
                "zone_id": "north",
                "custom_flag": True,
            },
        )
        self.client = Mock()
        self.client.auth.admin.get_user_by_id.return_value = SimpleNamespace(
            user=self.user
        )
        self.client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = (
            SimpleNamespace(
                data=[{"id": DEMO_VENUE_ID, "is_demo": True}]
            )
        )

    def test_preflight_validates_user_and_approved_venue(self) -> None:
        metadata = _preflight(self.client, USER_ID)

        self.assertEqual(metadata["venue_id"], "previous-venue")
        self.client.auth.admin.get_user_by_id.assert_called_once_with(USER_ID)
        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_dry_run_does_not_update_metadata(self) -> None:
        metadata = provision_volunteer(self.client, USER_ID, apply=False)

        self.assertEqual(metadata["role"], "volunteer")
        self.assertEqual(metadata["venue_id"], DEMO_VENUE_ID)
        self.assertEqual(metadata["zone_id"], "north")
        self.assertTrue(metadata["custom_flag"])
        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_apply_updates_only_target_metadata_and_preserves_other_fields(self) -> None:
        updated_metadata = {
            **self.user.app_metadata,
            "role": "volunteer",
            "venue_id": DEMO_VENUE_ID,
        }
        self.client.auth.admin.update_user_by_id.return_value = SimpleNamespace(
            user=SimpleNamespace(id=USER_ID, app_metadata=updated_metadata)
        )

        result = provision_volunteer(self.client, USER_ID, apply=True)

        self.client.auth.admin.update_user_by_id.assert_called_once_with(
            USER_ID,
            {"app_metadata": updated_metadata},
        )
        self.assertEqual(result["zone_id"], "north")
        self.assertTrue(result["custom_flag"])

    def test_invalid_user_id_is_rejected_before_admin_calls(self) -> None:
        with self.assertRaises(ProvisioningError):
            provision_volunteer(self.client, "not-a-uuid", apply=True)

        self.client.auth.admin.get_user_by_id.assert_not_called()
        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_mismatched_target_account_is_rejected_before_update(self) -> None:
        self.user.id = "c9cb1b90-269d-4c2b-bbdc-40ea95e46818"

        with self.assertRaises(ProvisioningError):
            provision_volunteer(self.client, USER_ID, apply=True)

        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_existing_authorised_account_is_not_reassigned(self) -> None:
        for role in ("committee", "volunteer"):
            with self.subTest(role=role):
                self.user.app_metadata["role"] = role
                with self.assertRaises(ProvisioningError):
                    provision_volunteer(self.client, USER_ID, apply=True)
                self.client.auth.admin.update_user_by_id.assert_not_called()
        self.user.app_metadata.pop("role")

    def test_unapproved_or_missing_venue_is_rejected_before_update(self) -> None:
        self.client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = (
            SimpleNamespace(data=[])
        )

        with self.assertRaises(ProvisioningError):
            provision_volunteer(self.client, USER_ID, apply=True)

        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_environment_loader_requires_real_backend_credentials(self) -> None:
        with patch(
            "scripts.provision_volunteer.dotenv_values",
            return_value={
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "your-server-only-service-role-key",
            },
        ), patch.object(Path, "is_file", return_value=True):
            with self.assertRaises(ProvisioningError):
                _load_backend_credentials(Path("backend/.env"))

    def test_environment_loader_rejects_non_supabase_hosts(self) -> None:
        with patch(
            "scripts.provision_volunteer.dotenv_values",
            return_value={
                "SUPABASE_URL": "https://attacker.example",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch.object(Path, "is_file", return_value=True):
            with self.assertRaises(ProvisioningError):
                _load_backend_credentials(Path("backend/.env"))

    def test_environment_loader_accepts_supabase_secret_key_format(self) -> None:
        expected = ("https://example.supabase.co", "sb_secret_" + "a" * 32)
        with patch(
                "scripts.provision_volunteer.dotenv_values",
                return_value={
                    "SUPABASE_URL": expected[0],
                    "SUPABASE_SERVICE_ROLE_KEY": expected[1],
                },
        ), patch.object(Path, "is_file", return_value=True):
                self.assertEqual(
                    _load_backend_credentials(Path("backend/.env")),
                    expected,
                )

    def test_environment_loader_accepts_service_role_jwt(self) -> None:
        payload = base64.urlsafe_b64encode(
                json.dumps({"role": "service_role"}).encode()
        ).decode().rstrip("=")
        token = f"header.{payload}.signature"
        with patch(
                "scripts.provision_volunteer.dotenv_values",
                return_value={
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_SERVICE_ROLE_KEY": token,
                },
        ), patch.object(Path, "is_file", return_value=True):
                self.assertEqual(
                    _load_backend_credentials(Path("backend/.env"))[1],
                    token,
                )

    def test_environment_loader_rejects_non_admin_jwt(self) -> None:
        payload = base64.urlsafe_b64encode(
                json.dumps({"role": "anon"}).encode()
        ).decode().rstrip("=")
        with patch(
                "scripts.provision_volunteer.dotenv_values",
                return_value={
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_SERVICE_ROLE_KEY": f"header.{payload}.signature",
                },
        ), patch.object(Path, "is_file", return_value=True):
                with self.assertRaises(ProvisioningError):
                    _load_backend_credentials(Path("backend/.env"))

    def test_apply_requires_matching_confirmation_before_credentials(self) -> None:
        from scripts.provision_volunteer import main

        with patch("scripts.provision_volunteer._load_backend_credentials") as load:
                result = main(
                    [
                        USER_ID,
                        "--apply",
                        "--confirm-user-id",
                        "c9cb1b90-269d-4c2b-bbdc-40ea95e46818",
                    ]
                )

        self.assertEqual(result, 1)
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.provision_committee import (
    ProvisioningError,
    main,
    provision_first_committee,
)

USER_ID = "0088d6a0-4d07-4c75-9b87-1d3bb2d8e6e3"
VENUE_ID = "verified-venue"


class ProvisionCommitteeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.user = SimpleNamespace(
            id=USER_ID,
            app_metadata={"department": "safety"},
        )
        self.client = Mock()
        self.client.auth.admin.get_user_by_id.return_value = SimpleNamespace(
            user=self.user
        )
        self.client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = (
            SimpleNamespace(data=[{"id": VENUE_ID}])
        )

    def test_preflight_returns_trusted_claims_without_updating(self) -> None:
        claims = provision_first_committee(
            self.client,
            USER_ID,
            VENUE_ID,
            apply=False,
        )

        self.assertEqual(claims["role"], "committee")
        self.assertEqual(claims["venue_id"], VENUE_ID)
        self.assertEqual(claims["department"], "safety")
        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_apply_preserves_existing_metadata(self) -> None:
        metadata = {
            "department": "safety",
            "role": "committee",
            "venue_id": VENUE_ID,
        }
        self.client.auth.admin.update_user_by_id.return_value = SimpleNamespace(
            user=SimpleNamespace(id=USER_ID, app_metadata=metadata)
        )

        result = provision_first_committee(
            self.client,
            USER_ID,
            VENUE_ID,
            apply=True,
        )

        self.client.auth.admin.update_user_by_id.assert_called_once_with(
            USER_ID,
            {"app_metadata": metadata},
        )
        self.assertEqual(result, metadata)

    def test_existing_authorised_account_is_never_overwritten(self) -> None:
        self.user.app_metadata = {
            "role": "volunteer",
            "venue_id": "existing-venue",
        }

        with self.assertRaises(ProvisioningError):
            provision_first_committee(
                self.client,
                USER_ID,
                VENUE_ID,
                apply=True,
            )

        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_unknown_venue_is_rejected_without_update(self) -> None:
        self.client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = (
            SimpleNamespace(data=[])
        )

        with self.assertRaises(ProvisioningError):
            provision_first_committee(
                self.client,
                USER_ID,
                VENUE_ID,
                apply=True,
            )

        self.client.auth.admin.update_user_by_id.assert_not_called()

    def test_apply_requires_matching_confirmation_before_credentials(self) -> None:
        with patch(
            "scripts.provision_committee._load_backend_credentials"
        ) as load:
            result = main(
                [
                    USER_ID,
                    "--venue-id",
                    VENUE_ID,
                    "--apply",
                    "--confirm-user-id",
                    "c9cb1b90-269d-4c2b-bbdc-40ea95e46818",
                ]
            )

        self.assertEqual(result, 1)
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()

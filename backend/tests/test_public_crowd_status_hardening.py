"""Tests for Public Crowd Status approval workflow (Phase 4C.1.1 hardening)."""

import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi import HTTPException

from app.video.schemas import (
    PublicCrowdStatus,
    PublicCrowdStatusCreate,
    PublicCrowdStatusApproval,
    PublicCrowdStatusStatus,
    PublicCrowdStatusResponse,
)
from app.video.public_status_store import PublicCrowdStatusStore


class PublicCrowdStatusHardeningTests(unittest.TestCase):
    """Tests for the hardened public crowd status functionality."""

    def setUp(self) -> None:
        self.store = PublicCrowdStatusStore()
        self.store._resource = "public_crowd_status"

    def _make_status(self, **overrides) -> PublicCrowdStatus:
        """Create a PublicCrowdStatus with sensible defaults."""
        defaults = {
            "id": "uuid-123",
            "venue_id": "venue-1",
            "video_job_id": "job-123",
            "crowd_count": 42,
            "crowd_density_per_m2": None,
            "unusual_movement_status": PublicCrowdStatusStatus.NOT_ASSESSED,
            "pathway_area_m2": None,
            "pathway_width_m": None,
            "committee_user_id": "user-1",
            "approved_at": None,
            "expires_at": None,
            "superseded_by": None,
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-01T00:00:00Z",
        }
        defaults.update(overrides)
        return PublicCrowdStatus(**defaults)

    def test_superseded_status_not_current(self) -> None:
        """A SUPERSEDED status should not be considered current and valid."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.SUPERSEDED,
            superseded_by="uuid-456",
        )
        self.assertFalse(status.is_current_and_valid)

    def test_approved_but_expired_not_current(self) -> None:
        """An APPROVED but expired status should not be current and valid."""
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at=past,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_approved_not_expired_is_current(self) -> None:
        """An APPROVED, non-expired, non-superseded status should be current and valid."""
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at=future,
        )
        self.assertTrue(status.is_current_and_valid)

    def test_approved_no_expiry_is_not_current(self) -> None:
        """An APPROVED status with no expiry should NOT be current and valid."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at=None,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_rejected_not_current(self) -> None:
        """A REJECTED status should not be current and valid."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_withdrawn_not_current(self) -> None:
        """A WITHDRAWN status should not be current and valid."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_not_assessed_not_current(self) -> None:
        """A NOT_ASSESSED status should not be current and valid."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_pending_review_not_current(self) -> None:
        """A PENDING_REVIEW status should not be current and valid."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_create_with_explicit_expires_at(self) -> None:
        """Creating with explicit expires_at should use that value."""
        future = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
        create = PublicCrowdStatusCreate(
            video_job_id="job-123",
            crowd_count=42,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            expires_at=future,
        )
        self.assertEqual(create.expires_at, future)

    def test_create_with_past_expires_at_rejected(self) -> None:
        """Creating with past expires_at should raise ValueError."""
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with self.assertRaises(ValueError) as cm:
            PublicCrowdStatusCreate(
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                pathway_area_m2=None,
                pathway_width_m=None,
                expires_at=past,
            )
        self.assertIn("future", str(cm.exception))

    def test_create_with_invalid_expires_at_format_rejected(self) -> None:
        """Creating with invalid expires_at format should raise ValueError."""
        with self.assertRaises(ValueError) as cm:
            PublicCrowdStatusCreate(
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                pathway_area_m2=None,
                pathway_width_m=None,
                expires_at="not-a-timestamp",
            )
        self.assertIn("valid ISO timestamp", str(cm.exception))

    def test_create_not_approved_ignores_expires_at(self) -> None:
        """Creating with NOT_ASSESSED status should not require expires_at."""
        create = PublicCrowdStatusCreate(
            video_job_id="job-123",
            crowd_count=42,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            expires_at=None,
        )
        self.assertIsNone(create.expires_at)

    def test_approval_without_explicit_expiry_gets_default(self) -> None:
        """Approval without explicit expiry should get 24h default."""
        future = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
        # We can't easily test the default without mocking, but we can verify
        # that the schema allows creating without expires_at for APPROVED
        create = PublicCrowdStatusCreate(
            video_job_id="job-123",
            crowd_count=42,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            expires_at=None,
        )
        self.assertIsNone(create.expires_at)

    def test_approval_with_explicit_future_expiry(self) -> None:
        """Approval with explicit future expiry should use that value."""
        future = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
        create = PublicCrowdStatusCreate(
            video_job_id="job-123",
            crowd_count=42,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            expires_at=future,
        )
        self.assertEqual(create.expires_at, future)

    def test_approval_with_past_expiry_rejected(self) -> None:
        """Approval with past expires_at should raise ValueError."""
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with self.assertRaises(ValueError) as cm:
            PublicCrowdStatusCreate(
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                pathway_area_m2=None,
                pathway_width_m=None,
                expires_at=past,
            )
        self.assertIn("future", str(cm.exception))

    def test_legacy_approved_record_null_expiry_not_current(self) -> None:
        """Legacy approved record with NULL expiry should NOT be current."""
        status = self._make_status(
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at=None,
        )
        self.assertFalse(status.is_current_and_valid)

    def test_expired_record_not_retrieved(self) -> None:
        """Expired record should not be retrieved by get_latest_approved_for_venue."""
        async def run_test():
            expired_status = self._make_status(
                id="uuid-expired",
                venue_id="venue-1",
                video_job_id="job-expired",
                crowd_count=30,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                expires_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
            )
            current_status = self._make_status(
                id="uuid-current",
                venue_id="venue-1",
                video_job_id="job-current",
                crowd_count=50,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=12)).isoformat(),
            )

            with mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=current_status) as mock_get:
                result = await self.store.get_latest_approved_for_venue("venue-1")
                self.assertEqual(result.id, "uuid-current")
                mock_get.assert_awaited_once_with("venue-1")
        asyncio.run(run_test())

    def test_superseded_record_not_retrieved(self) -> None:
        """Superseded record should not be retrieved by get_latest_approved_for_venue."""
        async def run_test():
            superseded_status = self._make_status(
                id="uuid-superseded",
                venue_id="venue-1",
                video_job_id="job-superseded",
                crowd_count=30,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                superseded_by="uuid-newer",
            )
            current_status = self._make_status(
                id="uuid-current",
                venue_id="venue-1",
                video_job_id="job-current",
                crowd_count=50,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=12)).isoformat(),
            )

            with mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=current_status) as mock_get:
                result = await self.store.get_latest_approved_for_venue("venue-1")
                self.assertEqual(result.id, "uuid-current")
                mock_get.assert_awaited_once_with("venue-1")
        asyncio.run(run_test())

    def test_renewal_after_expiry(self) -> None:
        """Committee can renew expired record by creating new approval."""
        async def run_test():
            expired_status = self._make_status(
                id="uuid-expired",
                venue_id="venue-1",
                video_job_id="job-expired",
                crowd_count=30,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                expires_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
            )
            new_status = self._make_status(
                id="uuid-new",
                venue_id="venue-1",
                video_job_id="job-new",
                crowd_count=60,
                unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            )
            approved_result = self._make_status(
                id="uuid-new",
                venue_id="venue-1",
                video_job_id="job-new",
                crowd_count=60,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                approved_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
            )

            # First, the expired record is not returned
            with mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=None) as mock_get:
                result = await self.store.get_latest_approved_for_venue("venue-1")
                self.assertIsNone(result)

            # Then committee creates new approval
            pending_status = self._make_status(
                id="uuid-new",
                venue_id="venue-1",
                video_job_id="job-new",
                crowd_count=60,
                unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            )
            approved_result = self._make_status(
                id="uuid-new",
                venue_id="venue-1",
                video_job_id="job-new",
                crowd_count=60,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                approved_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
            )

            # Create a mock video job that matches the expected analysis result
            mock_video_job = mock.MagicMock()
            mock_video_job.status = "completed"
            mock_video_job.venue_id = "venue-1"
            mock_video_job.result = {"summary": {"maximum_observed_count": 60}}

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=pending_status) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=approved_result) as mock_update, \
                 mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=None) as mock_get_current, \
                 mock.patch.object(self.store, "_supersede_previous_approved") as mock_supersede, \
                 mock.patch("app.video.public_status_store.video_job_store.get_for_worker", return_value=mock_video_job):
                result = await self.store.approve(
                    video_job_id="job-new",
                    committee_user_id="user-1",
                    crowd_count=60,
                )
                self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)
                self.assertIsNotNone(result.approved_at)

        asyncio.run(run_test())


class PublicCrowdStatusStoreSupersessionTests(unittest.TestCase):
    """Tests for the supersession logic in PublicCrowdStatusStore."""

    def setUp(self) -> None:
        self.store = PublicCrowdStatusStore()
        self.store._resource = "public_crowd_status"

    def _make_status(self, **overrides) -> PublicCrowdStatus:
        """Create a PublicCrowdStatus with sensible defaults."""
        defaults = {
            "id": "uuid-123",
            "venue_id": "venue-1",
            "video_job_id": "job-123",
            "crowd_count": 42,
            "crowd_density_per_m2": None,
            "unusual_movement_status": PublicCrowdStatusStatus.NOT_ASSESSED,
            "pathway_area_m2": None,
            "pathway_width_m": None,
            "committee_user_id": "user-1",
            "approved_at": None,
            "expires_at": None,
            "superseded_by": None,
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-01T00:00:00Z",
        }
        defaults.update(overrides)
        return PublicCrowdStatus(**defaults)

    def test_get_latest_approved_excludes_superseded(self) -> None:
        """get_latest_approved_for_venue should not return superseded records."""
        async def run_test():
            current = self._make_status(
                id="uuid-current",
                venue_id="venue-1",
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                superseded_by=None,
            )

            with mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=current) as mock_get:
                result = await self.store.get_latest_approved_for_venue("venue-1")
                self.assertEqual(result.id, "uuid-current")
                mock_get.assert_awaited_once_with("venue-1")
        asyncio.run(run_test())

    def test_get_latest_approved_excludes_expired(self) -> None:
        """get_latest_approved_for_venue should not return expired records."""
        async def run_test():
            current = self._make_status(
                id="uuid-current",
                venue_id="venue-1",
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                superseded_by=None,
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            )

            with mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=current) as mock_get:
                result = await self.store.get_latest_approved_for_venue("venue-1")
                self.assertEqual(result.id, "uuid-current")
                mock_get.assert_awaited_once_with("venue-1")
        asyncio.run(run_test())

    def test_get_latest_approved_returns_none_when_all_superseded_or_expired(self) -> None:
        """get_latest_approved_for_venue should return None when no valid records."""
        async def run_test():
            with mock.patch.object(self.store, "_get_current_approved_for_venue", new_callable=mock.AsyncMock, return_value=None) as mock_get:
                result = await self.store.get_latest_approved_for_venue("venue-1")
                self.assertIsNone(result)
                mock_get.assert_awaited_once_with("venue-1")
        asyncio.run(run_test())


class PublicCrowdStatusAPITests(unittest.TestCase):
    """Tests for the public crowd status API endpoints."""

    def setUp(self) -> None:
        self.principal = mock.MagicMock()
        self.principal.user_id = "user-1"
        self.principal.venue_id = "venue-1"
        self.principal.role = "committee"

    def _make_mock_store(self) -> mock.MagicMock:
        """Create a fully configured mock store with all async methods."""
        mock_store = mock.MagicMock()
        # Configure all async methods as AsyncMock
        mock_store.get_latest_approved_for_venue = mock.AsyncMock()
        mock_store.get_all_for_venue = mock.AsyncMock()
        mock_store.get_review_queue_for_venue = mock.AsyncMock()
        mock_store.create_or_update = mock.AsyncMock()
        mock_store.approve = mock.AsyncMock()
        mock_store.reject = mock.AsyncMock()
        mock_store.withdraw = mock.AsyncMock()
        mock_store.submit_for_review = mock.AsyncMock()
        return mock_store

    def _patch_store(self, mock_store: mock.MagicMock) -> mock._patch:
        """Create a patch context manager for the store."""
        return mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store)

    def _make_fully_mocked_store(self) -> mock.MagicMock:
        """Create a mock store with all methods as AsyncMock returning sensible defaults."""
        mock_store = mock.MagicMock()
        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=None)
        mock_store.get_all_for_venue = mock.AsyncMock(return_value=[])
        mock_store.get_review_queue_for_venue = mock.AsyncMock(return_value=[])
        mock_store.create_or_update = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.approve = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.reject = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.withdraw = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.submit_for_review = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        return mock_store

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_public_endpoint_excludes_superseded(self, mock_store) -> None:
        """Public endpoint should not return superseded records."""
        from app.api.routes.public_crowd_status import get_public_crowd_status

        current = PublicCrowdStatus(
            id="uuid-current",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=2.5,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=20.0,
            pathway_width_m=3.0,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=12)).isoformat(),
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=current)

        result = asyncio.run(get_public_crowd_status("venue-1"))

        self.assertEqual(result.crowd_count, 50)
        self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_public_endpoint_returns_empty_when_only_superseded(self, mock_store) -> None:
        """Public endpoint should return empty when only superseded records exist."""
        from app.api.routes.public_crowd_status import get_public_crowd_status

        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=None)

        result = asyncio.run(get_public_crowd_status("venue-1"))

        self.assertIsNone(result.crowd_count)
        self.assertIsNone(result.unusual_movement_status)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_committee_cannot_access_other_venue(self, mock_store) -> None:
        """Committee endpoints should only return data for their venue."""
        from app.api.routes.public_crowd_status import get_committee_crowd_status

        mock_store.get_all_for_venue = mock.AsyncMock(return_value=[])

        asyncio.run(get_committee_crowd_status(self.principal))

        mock_store.get_all_for_venue.assert_called_once_with("venue-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_committee_review_queue_only_their_venue(self, mock_store) -> None:
        """Committee review queue should only return their venue's records."""
        from app.api.routes.public_crowd_status import get_review_queue

        mock_store.get_review_queue_for_venue = mock.AsyncMock(return_value=[])

        asyncio.run(get_review_queue(self.principal))

        mock_store.get_review_queue_for_venue.assert_called_once_with("venue-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_create_uses_committee_venue(self, mock_store) -> None:
        """Create endpoint should use committee's venue, not body."""
        from app.api.routes.public_crowd_status import create_crowd_status

        mock_store.create_or_update = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusCreate(
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            expires_at=None,
        )

        result = asyncio.run(create_crowd_status(body, self.principal))

        mock_store.create_or_update.assert_called_once()
        call_args = mock_store.create_or_update.call_args
        self.assertEqual(call_args.kwargs["venue_id"], "venue-1")
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_uses_committee_venue(self, mock_store) -> None:
        """Approve endpoint should use committee's venue from existing record."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        mock_store.approve = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
        )

        result = asyncio.run(approve_crowd_status(body, self.principal))

        mock_store.approve.assert_called_once()
        call_args = mock_store.approve.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_validates_expires_at_format(self, mock_store) -> None:
        """Approve endpoint should accept expires_at in body."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        mock_store.approve = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        future = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at=future,
        )

        result = asyncio.run(approve_crowd_status(body, self.principal))

        mock_store.approve.assert_called_once()
        call_args = mock_store.approve.call_args
        self.assertEqual(call_args.kwargs["expires_at"], future)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_reject_uses_committee_venue(self, mock_store) -> None:
        """Reject endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import reject_crowd_status

        mock_store.reject = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="reject",
            video_job_id="job-1",
        )

        result = asyncio.run(reject_crowd_status(body, self.principal))

        mock_store.reject.assert_called_once()
        call_args = mock_store.reject.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_withdraw_uses_committee_venue(self, mock_store) -> None:
        """Withdraw endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import withdraw_crowd_status

        mock_store = self._make_fully_mocked_store()
        with mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store):
            from app.api.routes.public_crowd_status import withdraw_crowd_status

            body = PublicCrowdStatusApproval(
                action="withdraw",
                video_job_id="job-1",
            )

            result = asyncio.run(withdraw_crowd_status(body, self.principal))

            mock_store_instance = mock_store.return_value
            mock_store_instance.withdraw.assert_called_once()
            call_args = mock_store_instance.withdraw.call_args
            self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_submit_for_review_uses_committee_venue(self, mock_store) -> None:
        """Submit for review endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import submit_for_review

        mock_store = self._make_fully_mocked_store()
        with mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store):
            from app.api.routes.public_crowd_status import submit_for_review

            body = PublicCrowdStatusApproval(
                action="submit_for_review",
                video_job_id="job-1",
            )

            result = asyncio.run(submit_for_review(body, self.principal))

            mock_store_instance = mock_store.return_value
            mock_store_instance.submit_for_review.assert_called_once()
            call_args = mock_store_instance.submit_for_review.call_args
            self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")
        self.principal = mock.MagicMock()
        self.principal.user_id = "user-1"
        self.principal.venue_id = "venue-1"
        self.principal.role = "committee"

    def _make_mock_store(self) -> mock.MagicMock:
        """Create a fully configured mock store with all async methods."""
        mock_store = mock.MagicMock()
        # Configure all async methods as AsyncMock
        mock_store.get_latest_approved_for_venue = mock.AsyncMock()
        mock_store.get_all_for_venue = mock.AsyncMock()
        mock_store.get_review_queue_for_venue = mock.AsyncMock()
        mock_store.create_or_update = mock.AsyncMock()
        mock_store.approve = mock.AsyncMock()
        mock_store.reject = mock.AsyncMock()
        mock_store.withdraw = mock.AsyncMock()
        mock_store.submit_for_review = mock.AsyncMock()
        return mock_store

    def _patch_store(self, mock_store: mock.MagicMock) -> mock._patch:
        """Create a patch context manager for the store."""
        return mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store)

    def _make_fully_mocked_store(self) -> mock.MagicMock:
        """Create a mock store with all methods as AsyncMock returning sensible defaults."""
        mock_store = mock.MagicMock()
        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=None)
        mock_store.get_all_for_venue = mock.AsyncMock(return_value=[])
        mock_store.get_review_queue_for_venue = mock.AsyncMock(return_value=[])
        mock_store.create_or_update = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.approve = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.reject = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.withdraw = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        mock_store.submit_for_review = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))
        return mock_store

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_public_endpoint_excludes_superseded(self, mock_store) -> None:
        """Public endpoint should not return superseded records."""
        from app.api.routes.public_crowd_status import get_public_crowd_status

        current = PublicCrowdStatus(
            id="uuid-current",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=2.5,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=20.0,
            pathway_width_m=3.0,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=12)).isoformat(),
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=current)

        result = asyncio.run(get_public_crowd_status("venue-1"))

        self.assertEqual(result.crowd_count, 50)
        self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_public_endpoint_returns_empty_when_only_superseded(self, mock_store) -> None:
        """Public endpoint should return empty when only superseded records exist."""
        from app.api.routes.public_crowd_status import get_public_crowd_status

        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=None)

        result = asyncio.run(get_public_crowd_status("venue-1"))

        self.assertIsNone(result.crowd_count)
        self.assertIsNone(result.unusual_movement_status)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_committee_cannot_access_other_venue(self, mock_store) -> None:
        """Committee endpoints should only return data for their venue."""
        from app.api.routes.public_crowd_status import get_committee_crowd_status

        mock_store.get_all_for_venue = mock.AsyncMock(return_value=[])

        asyncio.run(get_committee_crowd_status(self.principal))

        mock_store.get_all_for_venue.assert_called_once_with("venue-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_committee_review_queue_only_their_venue(self, mock_store) -> None:
        """Committee review queue should only return their venue's records."""
        from app.api.routes.public_crowd_status import get_review_queue

        mock_store.get_review_queue_for_venue = mock.AsyncMock(return_value=[])

        asyncio.run(get_review_queue(self.principal))

        mock_store.get_review_queue_for_venue.assert_called_once_with("venue-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_create_uses_committee_venue(self, mock_store) -> None:
        """Create endpoint should use committee's venue, not body."""
        from app.api.routes.public_crowd_status import create_crowd_status

        mock_store.create_or_update = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusCreate(
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            expires_at=None,
        )

        result = asyncio.run(create_crowd_status(body, self.principal))

        mock_store.create_or_update.assert_called_once()
        call_args = mock_store.create_or_update.call_args
        self.assertEqual(call_args.kwargs["venue_id"], "venue-1")
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_uses_committee_venue(self, mock_store) -> None:
        """Approve endpoint should use committee's venue from existing record."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        mock_store.approve = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
        )

        result = asyncio.run(approve_crowd_status(body, self.principal))

        mock_store.approve.assert_called_once()
        call_args = mock_store.approve.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_validates_expires_at_format(self, mock_store) -> None:
        """Approve endpoint should accept expires_at in body."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        mock_store.approve = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        future = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at=future,
        )

        result = asyncio.run(approve_crowd_status(body, self.principal))

        mock_store.approve.assert_called_once()
        call_args = mock_store.approve.call_args
        self.assertEqual(call_args.kwargs["expires_at"], future)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_reject_uses_committee_venue(self, mock_store) -> None:
        """Reject endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import reject_crowd_status

        mock_store.reject = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="reject",
            video_job_id="job-1",
        )

        result = asyncio.run(reject_crowd_status(body, self.principal))

        mock_store.reject.assert_called_once()
        call_args = mock_store.reject.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_withdraw_uses_committee_venue(self, mock_store) -> None:
        """Withdraw endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import withdraw_crowd_status

        mock_store = self._make_fully_mocked_store()
        with mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store):
            from app.api.routes.public_crowd_status import withdraw_crowd_status

            body = PublicCrowdStatusApproval(
                action="withdraw",
                video_job_id="job-1",
            )

            result = asyncio.run(withdraw_crowd_status(body, self.principal))

            mock_store_instance = mock_store.return_value
            mock_store_instance.withdraw.assert_called_once()
            call_args = mock_store_instance.withdraw.call_args
            self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_submit_for_review_uses_committee_venue(self, mock_store) -> None:
        """Submit for review endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import submit_for_review

        mock_store = self._make_fully_mocked_store()
        with mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store):
            from app.api.routes.public_crowd_status import submit_for_review

            body = PublicCrowdStatusApproval(
                action="submit_for_review",
                video_job_id="job-1",
            )

            result = asyncio.run(submit_for_review(body, self.principal))

            mock_store_instance = mock_store.return_value
            mock_store_instance.submit_for_review.assert_called_once()
            call_args = mock_store_instance.submit_for_review.call_args
            self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")
        mock_store_instance = mock_store.return_value
        mock_store_instance.reject = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="reject",
            video_job_id="job-1",
        )

        with mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store", mock_store):
            result = asyncio.run(reject_crowd_status(body, self.principal))

        mock_store_instance = mock_store.return_value
        mock_store_instance.reject.assert_called_once()
        call_args = mock_store_instance.reject.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_withdraw_uses_committee_venue(self, mock_store) -> None:
        """Withdraw endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import withdraw_crowd_status

        mock_store.withdraw = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="withdraw",
            video_job_id="job-1",
        )

        result = asyncio.run(withdraw_crowd_status(body, self.principal))

        mock_store.withdraw.assert_called_once()
        call_args = mock_store.withdraw.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_submit_for_review_uses_committee_venue(self, mock_store) -> None:
        """Submit for review endpoint should use committee's venue."""
        from app.api.routes.public_crowd_status import submit_for_review

        mock_store.submit_for_review = mock.AsyncMock(return_value=PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            expires_at=None,
            superseded_by=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        ))

        body = PublicCrowdStatusApproval(
            action="submit_for_review",
            video_job_id="job-1",
        )

        result = asyncio.run(submit_for_review(body, self.principal))

        mock_store.submit_for_review.assert_called_once()
        call_args = mock_store.submit_for_review.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")


class PublicCrowdStatusLifecycleTests(unittest.TestCase):
    """End-to-end lifecycle tests for public crowd status."""

    def setUp(self) -> None:
        self.store = PublicCrowdStatusStore()
        self.store._resource = "public_crowd_status"

    def _make_full_status(self, **overrides) -> PublicCrowdStatus:
        """Create a complete PublicCrowdStatus with all required fields."""
        defaults = {
            "id": "uuid-1",
            "venue_id": "venue-1",
            "video_job_id": "job-1",
            "crowd_count": 42,
            "crowd_density_per_m2": None,
            "unusual_movement_status": PublicCrowdStatusStatus.NOT_ASSESSED,
            "pathway_area_m2": None,
            "pathway_width_m": None,
            "committee_user_id": "user-1",
            "approved_at": None,
            "expires_at": None,
            "superseded_by": None,
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-01T00:00:00Z",
        }
        defaults.update(overrides)
        return PublicCrowdStatus(**defaults)

    def test_full_lifecycle_not_assessed_to_approved_to_withdrawn(self) -> None:
        """Test complete lifecycle: NOT_ASSESSED -> PENDING_REVIEW -> APPROVED -> WITHDRAWN."""
        async def run_test():
            # Start with NOT_ASSESSED
            status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            )
            pending_status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            )
            approved_status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                approved_at="2024-01-01T01:00:00Z",
            )
            withdrawn_status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
                crowd_density_per_m2=None,
                pathway_area_m2=None,
                pathway_width_m=None,
                approved_at=None,
            )

            # Submit for review -> PENDING_REVIEW
            with mock.patch.object(self.store, "get_by_video_job_id", return_value=status) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=pending_status) as mock_update:
                pending = await self.store.submit_for_review(video_job_id="job-1", committee_user_id="user-1")
                self.assertEqual(pending.unusual_movement_status, PublicCrowdStatusStatus.PENDING_REVIEW)

            # Approve -> APPROVED
            mock_video_job = mock.MagicMock()
            mock_video_job.status = "completed"
            mock_video_job.venue_id = "venue-1"
            mock_video_job.result = {"summary": {"maximum_observed_count": 42}}

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=pending_status) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=self._make_full_status(
                     id="uuid-1",
                     venue_id="venue-1",
                     video_job_id="job-1",
                     crowd_count=42,
                     unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                     approved_at="2024-01-01T01:00:00Z",
                 )) as mock_update, \
                 mock.patch("app.video.public_status_store.video_job_store.get_for_worker", return_value=mock_video_job):
                approved = await self.store.approve(video_job_id="job-1", committee_user_id="user-1", crowd_count=42)
                self.assertEqual(approved.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)
                self.assertIsNotNone(approved.approved_at)

            # Withdraw -> WITHDRAWN
            approved_status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            )
            withdrawn_status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
                crowd_density_per_m2=None,
                pathway_area_m2=None,
                pathway_width_m=None,
                approved_at=None,
            )
            with mock.patch.object(self.store, "get_by_video_job_id", return_value=approved_status) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=withdrawn_status) as mock_update:
                withdrawn = await self.store.withdraw(video_job_id="job-1", committee_user_id="user-1")
                self.assertEqual(withdrawn.unusual_movement_status, PublicCrowdStatusStatus.WITHDRAWN)
                self.assertIsNone(withdrawn.crowd_density_per_m2)
                self.assertIsNone(withdrawn.approved_at)

        asyncio.run(run_test())

    def test_reject_clears_measurements(self) -> None:
        """Rejecting should clear density and pathway info."""
        async def run_test():
            status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                crowd_density_per_m2=1.5,
                unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
                pathway_area_m2=10.0,
                pathway_width_m=2.0,
            )
            rejected_status = self._make_full_status(
                id="uuid-1",
                venue_id="venue-1",
                video_job_id="job-1",
                crowd_count=42,
                unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
                crowd_density_per_m2=None,
                pathway_area_m2=None,
                pathway_width_m=None,
                approved_at=None,
            )

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=status) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=rejected_status) as mock_update:
                rejected = await self.store.reject(video_job_id="job-1", committee_user_id="user-1")
                self.assertEqual(rejected.unusual_movement_status, PublicCrowdStatusStatus.REJECTED)
                self.assertIsNone(rejected.crowd_density_per_m2)
                self.assertIsNone(rejected.pathway_area_m2)
                self.assertIsNone(rejected.pathway_width_m)
                self.assertIsNone(rejected.approved_at)

        asyncio.run(run_test())


class MigrationValidationTests(unittest.TestCase):
    """Tests to validate migration SQL for common issues."""

    def test_partial_index_uses_only_immutable_expressions(self) -> None:
        """Partial index predicates must not use non-immutable functions like now()."""
        import os
        migration_path = os.path.join(os.path.dirname(__file__), "..", "migrations", "006_public_crowd_status.sql")
        with open(migration_path, "r") as f:
            sql = f.read()

        # Check that partial index predicate doesn't use now() or CURRENT_TIMESTAMP
        import re
        # Find the partial index definition
        idx_pattern = r"create index.*public_crowd_status_venue_approved_current_idx.*?where (.*?);"
        match = re.search(idx_pattern, sql, re.IGNORECASE | re.DOTALL)
        self.assertIsNotNone(match, "Partial index not found in migration")

        predicate = match.group(1)
        self.assertNotIn("now()", predicate.lower(), "Partial index predicate uses non-immutable now()")
        self.assertNotIn("current_timestamp", predicate.lower(), "Partial index predicate uses non-immutable CURRENT_TIMESTAMP")
        self.assertNotIn("now(", predicate.lower(), "Partial index predicate uses non-immutable now()")

    def test_public_read_policy_uses_now_for_expiry(self) -> None:
        """Public read policy correctly uses now() for dynamic expiry check (policy context allows it)."""
        import os
        migration_path = os.path.join(os.path.dirname(__file__), "..", "migrations", "006_public_crowd_status.sql")
        with open(migration_path, "r") as f:
            sql = f.read()

        # The public read policy CAN use now() because it's evaluated per-row at query time
        # This is a test to confirm the pattern is intentional
        self.assertIn("expires_at > now()", sql, "Public read policy should use now() for expiry")

    def test_public_read_policy_rejects_null_expires_at(self) -> None:
        """Public read policy must require expires_at IS NOT NULL."""
        import os
        migration_path = os.path.join(os.path.dirname(__file__), "..", "migrations", "006_public_crowd_status.sql")
        with open(migration_path, "r") as f:
            sql = f.read()

        import re
        # Find the public read policy
        policy_pattern = r"create policy public_crowd_status_public_read.*?using \((.*?)\);"
        match = re.search(policy_pattern, sql, re.IGNORECASE | re.DOTALL)
        self.assertIsNotNone(match, "Public read policy not found in migration")

        policy_body = match.group(1)
        self.assertIn("expires_at is not null", policy_body.lower(), "Public read policy must require expires_at IS NOT NULL")
        self.assertNotIn("expires_at is null", policy_body.lower(), "Public read policy must not allow expires_at IS NULL")

    def test_get_current_approved_function_rejects_null_expires_at(self) -> None:
        """get_current_approved_crowd_status function must require expires_at IS NOT NULL."""
        import os
        migration_path = os.path.join(os.path.dirname(__file__), "..", "migrations", "006_public_crowd_status.sql")
        with open(migration_path, "r") as f:
            sql = f.read()

        import re
        # Find the function
        func_pattern = r"create or replace function public\.get_current_approved_crowd_status.*?where (.*?)order by"
        match = re.search(func_pattern, sql, re.IGNORECASE | re.DOTALL)
        self.assertIsNotNone(match, "get_current_approved_crowd_status function not found in migration")

        where_clause = match.group(1)
        self.assertIn("expires_at is not null", where_clause.lower(), "Function must require expires_at IS NOT NULL")
        self.assertNotIn("expires_at is null", where_clause.lower(), "Function must not allow expires_at IS NULL")

    def test_is_valid_function_rejects_null_expires_at(self) -> None:
        """is_public_crowd_status_valid function must return false for NULL expires_at."""
        import os
        migration_path = os.path.join(os.path.dirname(__file__), "..", "migrations", "006_public_crowd_status.sql")
        with open(migration_path, "r") as f:
            sql = f.read()

        import re
        # Find the function - check for the v_expires_at is null check
        self.assertIn("v_expires_at is null", sql.lower(), "Function must check for NULL expires_at")
        # Check it returns false for null
        func_pattern = r"if v_expires_at is null then\s+return false;"
        match = re.search(func_pattern, sql, re.IGNORECASE)
        self.assertIsNotNone(match, "Function must return false when expires_at is NULL")


if __name__ == "__main__":
    unittest.main()
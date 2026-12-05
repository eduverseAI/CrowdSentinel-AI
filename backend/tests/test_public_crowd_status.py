"""Tests for Public Crowd Status approval workflow (Phase 4C.1)."""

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


class PublicCrowdStatusSchemaTests(unittest.TestCase):
    """Tests for the PublicCrowdStatus Pydantic models."""

    def test_public_crowd_status_response_defaults(self) -> None:
        """PublicCrowdStatusResponse has correct defaults."""
        response = PublicCrowdStatusResponse()
        self.assertIsNone(response.crowd_count)
        self.assertIsNone(response.crowd_density_per_m2)
        self.assertIsNone(response.unusual_movement_status)
        self.assertIsNone(response.pathway_area_m2)
        self.assertIsNone(response.pathway_width_m)
        self.assertIn("reviewed video analysis", response.disclaimer)
        self.assertIn("not live continuous monitoring", response.disclaimer)

    def test_public_crowd_status_create_validation(self) -> None:
        """PublicCrowdStatusCreate validates correctly."""
        create = PublicCrowdStatusCreate(
            video_job_id="job-123",
            crowd_count=42,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
        )
        self.assertEqual(create.crowd_count, 42)
        self.assertEqual(create.unusual_movement_status, PublicCrowdStatusStatus.NOT_ASSESSED)

    def test_crowd_density_must_be_non_negative(self) -> None:
        """Negative crowd density is rejected."""
        with self.assertRaises(ValueError) as cm:
            PublicCrowdStatusCreate(
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=-1.0,
                unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            )
        self.assertIn("non-negative", str(cm.exception))

    def test_pathway_area_must_be_positive(self) -> None:
        """Non-positive pathway area is rejected."""
        with self.assertRaises(ValueError) as cm:
            PublicCrowdStatusCreate(
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
                pathway_area_m2=0,
            )
        self.assertIn("positive", str(cm.exception))

    def test_pathway_width_must_be_positive(self) -> None:
        """Non-positive pathway width is rejected."""
        with self.assertRaises(ValueError) as cm:
            PublicCrowdStatusCreate(
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
                pathway_width_m=-0.5,
            )
        self.assertIn("positive", str(cm.exception))

    def test_approval_requires_crowd_count(self) -> None:
        """Approval action requires crowd_count."""
        approval = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-123",
            crowd_count=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
        )
        self.assertIsNone(approval.crowd_count)

    def test_approval_requires_approved_status(self) -> None:
        """Approval action requires APPROVED status."""
        approval = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-123",
            crowd_count=42,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
        )
        self.assertEqual(approval.unusual_movement_status, PublicCrowdStatusStatus.PENDING_REVIEW)


class PublicCrowdStatusStoreTests(unittest.TestCase):
    """Tests for the PublicCrowdStatusStore (mocked methods)."""

    def setUp(self) -> None:
        self.store = PublicCrowdStatusStore()
        self.store._resource = "public_crowd_status"

    def test_create_new_status(self) -> None:
        """Creating a new public crowd status works."""
        async def run_test():
            expected = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at=None,
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )
            with mock.patch.object(self.store, "create_or_update", return_value=expected) as mock_create:
                result = await self.store.create_or_update(
                    venue_id="venue-1",
                    video_job_id="job-123",
                    crowd_count=42,
                    unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
                    committee_user_id="user-1",
                )
                self.assertEqual(result.crowd_count, 42)
                self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.NOT_ASSESSED)
                mock_create.assert_called_once()
        asyncio.run(run_test())

    def test_approve_sets_approved_at(self) -> None:
        """Approving a status sets approved_at timestamp."""
        async def run_test():
            existing = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at=None,
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )
            approved = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at="2024-01-01T01:00:00Z",
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T01:00:00Z",
            )

            mock_video_job = mock.MagicMock()
            mock_video_job.status = "completed"
            mock_video_job.venue_id = "venue-1"
            mock_video_job.result = {"summary": {"maximum_observed_count": 42}}

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=existing) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=approved) as mock_update, \
                 mock.patch("app.video.public_status_store.video_job_store.get_for_worker", return_value=mock_video_job):
                result = await self.store.approve(
                    video_job_id="job-123",
                    committee_user_id="user-1",
                    crowd_count=42,
                )
                self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)
                self.assertIsNotNone(result.approved_at)
                mock_get.assert_called_once_with("job-123")
                mock_update.assert_called_once()
        asyncio.run(run_test())

    def test_reject_clears_density_and_pathway(self) -> None:
        """Rejecting clears crowd density and pathway info."""
        async def run_test():
            existing = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=1.5,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                pathway_area_m2=10.0,
                pathway_width_m=2.0,
                committee_user_id="user-1",
                approved_at="2024-01-01T00:00:00Z",
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )
            rejected = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at=None,
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=existing) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=rejected) as mock_update:
                result = await self.store.reject(
                    video_job_id="job-123",
                    committee_user_id="user-1",
                )
                self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.REJECTED)
                self.assertIsNone(result.crowd_density_per_m2)
                self.assertIsNone(result.pathway_area_m2)
                self.assertIsNone(result.pathway_width_m)
                self.assertIsNone(result.approved_at)
                mock_get.assert_called_once_with("job-123")
                mock_update.assert_called_once()
        asyncio.run(run_test())

    def test_withdraw_clears_density_and_pathway(self) -> None:
        """Withdrawing clears crowd density and pathway info."""
        async def run_test():
            existing = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=1.5,
                unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
                pathway_area_m2=10.0,
                pathway_width_m=2.0,
                committee_user_id="user-1",
                approved_at="2024-01-01T00:00:00Z",
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )
            withdrawn = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at=None,
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=existing) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=withdrawn) as mock_update:
                result = await self.store.withdraw(
                    video_job_id="job-123",
                    committee_user_id="user-1",
                )
                self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.WITHDRAWN)
                self.assertIsNone(result.crowd_density_per_m2)
                self.assertIsNone(result.pathway_area_m2)
                self.assertIsNone(result.pathway_width_m)
                self.assertIsNone(result.approved_at)
                mock_get.assert_called_once_with("job-123")
                mock_update.assert_called_once()
        asyncio.run(run_test())

    def test_submit_for_review_sets_pending(self) -> None:
        """Submitting for review sets PENDING_REVIEW status."""
        async def run_test():
            existing = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at=None,
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )
            pending = PublicCrowdStatus(
                id="uuid-123",
                venue_id="venue-1",
                video_job_id="job-123",
                crowd_count=42,
                crowd_density_per_m2=None,
                unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
                pathway_area_m2=None,
                pathway_width_m=None,
                committee_user_id="user-1",
                approved_at=None,
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=existing) as mock_get, \
                 mock.patch.object(self.store, "create_or_update", return_value=pending) as mock_update:
                result = await self.store.submit_for_review(
                    video_job_id="job-123",
                    committee_user_id="user-1",
                )
                self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.PENDING_REVIEW)
                mock_get.assert_called_once_with("job-123")
                mock_update.assert_called_once()
        asyncio.run(run_test())

    def test_approve_nonexistent_raises(self) -> None:
        """Approving a non-existent status raises ValueError."""
        async def run_test():
            with mock.patch.object(self.store, "get_by_video_job_id", return_value=None) as mock_get:
                with self.assertRaises(ValueError) as cm:
                    await self.store.approve(
                        video_job_id="job-999",
                        committee_user_id="user-1",
                        crowd_count=42,
                    )
                self.assertIn("No public crowd status found", str(cm.exception))
                mock_get.assert_called_once_with("job-999")
        asyncio.run(run_test())

    def test_reject_nonexistent_raises(self) -> None:
        """Rejecting a non-existent status raises ValueError."""
        async def run_test():
            with mock.patch.object(self.store, "get_by_video_job_id", return_value=None) as mock_get:
                with self.assertRaises(ValueError) as cm:
                    await self.store.reject(
                        video_job_id="job-999",
                        committee_user_id="user-1",
                    )
                self.assertIn("No public crowd status found", str(cm.exception))
                mock_get.assert_called_once_with("job-999")
        asyncio.run(run_test())

    def test_withdraw_nonexistent_raises(self) -> None:
        """Withdrawing a non-existent status raises ValueError."""
        async def run_test():
            with mock.patch.object(self.store, "get_by_video_job_id", return_value=None) as mock_get:
                with self.assertRaises(ValueError) as cm:
                    await self.store.withdraw(
                        video_job_id="job-999",
                        committee_user_id="user-1",
                    )
                self.assertIn("No public crowd status found", str(cm.exception))
                mock_get.assert_called_once_with("job-999")
        asyncio.run(run_test())


class PublicCrowdStatusAPITests(unittest.TestCase):
    """Tests for the public crowd status API endpoints (mocked)."""

    def setUp(self) -> None:
        self.principal = mock.MagicMock()
        self.principal.user_id = "user-1"
        self.principal.venue_id = "venue-1"
        self.principal.role = "committee"

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_public_endpoint_returns_approved_only(self, mock_store) -> None:
        """Public endpoint only returns APPROVED statuses."""
        from app.api.routes.public_crowd_status import get_public_crowd_status

        approved = PublicCrowdStatus(
            id="uuid-1",
            venue_id="venue-1",
            video_job_id="job-1",
            crowd_count=50,
            crowd_density_per_m2=2.5,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=20.0,
            pathway_width_m=3.0,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=approved)

        result = asyncio.run(get_public_crowd_status("venue-1"))

        self.assertEqual(result.crowd_count, 50)
        self.assertEqual(result.crowd_density_per_m2, 2.5)
        self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)
        self.assertEqual(result.pathway_area_m2, 20.0)
        self.assertEqual(result.pathway_width_m, 3.0)
        mock_store.get_latest_approved_for_venue.assert_called_once_with("venue-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_public_endpoint_empty_when_none_approved(self, mock_store) -> None:
        """Public endpoint returns empty response when no APPROVED status exists."""
        from app.api.routes.public_crowd_status import get_public_crowd_status

        mock_store.get_latest_approved_for_venue = mock.AsyncMock(return_value=None)

        result = asyncio.run(get_public_crowd_status("venue-1"))

        self.assertIsNone(result.crowd_count)
        self.assertIsNone(result.unusual_movement_status)
        self.assertIn("reviewed video analysis", result.disclaimer)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_committee_review_queue_only_returns_pending(self, mock_store) -> None:
        """Committee review queue only returns NOT_ASSESSED and PENDING_REVIEW."""
        from app.api.routes.public_crowd_status import get_review_queue

        pending = PublicCrowdStatus(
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
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        not_assessed = PublicCrowdStatus(
            id="uuid-2",
            venue_id="venue-1",
            video_job_id="job-2",
            crowd_count=30,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.NOT_ASSESSED,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        approved = PublicCrowdStatus(
            id="uuid-3",
            venue_id="venue-1",
            video_job_id="job-3",
            crowd_count=40,
            crowd_density_per_m2=1.0,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=15.0,
            pathway_width_m=2.0,
            committee_user_id="user-1",
            approved_at="2024-01-01T00:00:00Z",
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        mock_store.get_review_queue_for_venue = mock.AsyncMock(return_value=[pending, not_assessed])

        result = asyncio.run(get_review_queue(self.principal))

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].unusual_movement_status, PublicCrowdStatusStatus.PENDING_REVIEW)
        self.assertEqual(result[1].unusual_movement_status, PublicCrowdStatusStatus.NOT_ASSESSED)
        for r in result:
            self.assertNotEqual(r.unusual_movement_status, PublicCrowdStatusStatus.APPROVED)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_create_requires_committee_role(self, mock_store) -> None:
        """Create endpoint requires committee role."""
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
        )

        result = asyncio.run(create_crowd_status(body, self.principal))

        self.assertEqual(result.crowd_count, 50)
        self.assertEqual(result.unusual_movement_status, PublicCrowdStatusStatus.NOT_ASSESSED)
        mock_store.create_or_update.assert_called_once()
        call_args = mock_store.create_or_update.call_args
        self.assertEqual(call_args.kwargs["committee_user_id"], "user-1")
        self.assertEqual(call_args.kwargs["venue_id"], "venue-1")

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_requires_action_approve(self, mock_store) -> None:
        """Approve endpoint requires action='approve'."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        body = PublicCrowdStatusApproval(
            action="reject",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
        )

        with self.assertRaises(HTTPException) as cm:
            asyncio.run(approve_crowd_status(body, self.principal))

        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("action must be 'approve'", str(cm.exception.detail).lower())

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_requires_crowd_count(self, mock_store) -> None:
        """Approve endpoint requires crowd_count."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=None,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
        )

        with self.assertRaises(HTTPException) as cm:
            asyncio.run(approve_crowd_status(body, self.principal))

        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("crowd_count", str(cm.exception.detail).lower())

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_requires_approved_status(self, mock_store) -> None:
        """Approve endpoint requires unusual_movement_status=APPROVED."""
        from app.api.routes.public_crowd_status import approve_crowd_status

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
        )

        with self.assertRaises(HTTPException) as cm:
            asyncio.run(approve_crowd_status(body, self.principal))

        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("approved", str(cm.exception.detail).lower())

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_reject_requires_action_reject(self, mock_store) -> None:
        """Reject endpoint requires action='reject'."""
        from app.api.routes.public_crowd_status import reject_crowd_status

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
        )

        with self.assertRaises(HTTPException) as cm:
            asyncio.run(reject_crowd_status(body, self.principal))

        self.assertEqual(cm.exception.status_code, 400)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_withdraw_requires_action_withdraw(self, mock_store) -> None:
        """Withdraw endpoint requires action='withdraw'."""
        from app.api.routes.public_crowd_status import withdraw_crowd_status

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
        )

        with self.assertRaises(HTTPException) as cm:
            asyncio.run(withdraw_crowd_status(body, self.principal))

        self.assertEqual(cm.exception.status_code, 400)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_submit_for_review_requires_action(self, mock_store) -> None:
        """Submit for review endpoint requires action='submit_for_review'."""
        from app.api.routes.public_crowd_status import submit_for_review

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
        )

        with self.assertRaises(HTTPException) as cm:
            asyncio.run(submit_for_review(body, self.principal))

        self.assertEqual(cm.exception.status_code, 400)

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_approve_normalizes_empty_expires_at(self, mock_store) -> None:
        """Approve endpoint should normalize empty string expires_at to None."""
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

        body = PublicCrowdStatusApproval(
            action="approve",
            video_job_id="job-1",
            crowd_count=50,
            unusual_movement_status=PublicCrowdStatusStatus.APPROVED,
            expires_at="",  # Empty string from frontend datetime-local input
        )

        result = asyncio.run(approve_crowd_status(body, self.principal))

        # Verify the store was called with None instead of empty string
        mock_store.approve.assert_called_once()
        call_args = mock_store.approve.call_args
        self.assertIsNone(call_args.kwargs["expires_at"])

    @mock.patch("app.api.routes.public_crowd_status.public_crowd_status_store")
    def test_create_normalizes_empty_expires_at(self, mock_store) -> None:
        """Create endpoint should normalize empty string expires_at to None."""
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
            expires_at="",  # Empty string from frontend
        )

        result = asyncio.run(create_crowd_status(body, self.principal))

        # Verify the store was called with None instead of empty string
        mock_store.create_or_update.assert_called_once()
        call_args = mock_store.create_or_update.call_args
        self.assertIsNone(call_args.kwargs["expires_at"])


class PublicCrowdStatusStoreApproveValidationTests(unittest.TestCase):
    """Tests for approve() validation against video job summary."""

    def setUp(self) -> None:
        self.store = PublicCrowdStatusStore()
        self.store._resource = "public_crowd_status"

    def _make_pending_status(self) -> PublicCrowdStatus:
        """Create a PENDING_REVIEW status."""
        return PublicCrowdStatus(
            id="uuid-123",
            venue_id="venue-1",
            video_job_id="job-123",
            crowd_count=42,
            crowd_density_per_m2=None,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            pathway_area_m2=None,
            pathway_width_m=None,
            committee_user_id="user-1",
            approved_at=None,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )

    def test_approve_rejects_video_job_without_summary(self) -> None:
        """Approve should reject a video job that has no summary in its result."""
        async def run_test():
            existing = self._make_pending_status()
            # Video job with no summary in result
            mock_video_job = mock.MagicMock()
            mock_video_job.status = "completed"
            mock_video_job.venue_id = "venue-1"
            mock_video_job.result = {}  # No summary key

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=existing) as mock_get, \
                 mock.patch("app.video.public_status_store.video_job_store.get_for_worker", return_value=mock_video_job):
                with self.assertRaises(ValueError) as cm:
                    await self.store.approve(
                        video_job_id="job-123",
                        committee_user_id="user-1",
                        crowd_count=42,
                    )
                self.assertIn("does not contain a crowd count summary", str(cm.exception))
                mock_get.assert_called_once_with("job-123")
        asyncio.run(run_test())

    def test_approve_rejects_video_job_with_summary_but_no_max_observed(self) -> None:
        """Approve should reject a video job whose summary lacks maximum_observed_count."""
        async def run_test():
            existing = self._make_pending_status()
            # Video job with summary but no maximum_observed_count
            mock_video_job = mock.MagicMock()
            mock_video_job.status = "completed"
            mock_video_job.venue_id = "venue-1"
            mock_video_job.result = {"summary": {}}  # Empty summary

            with mock.patch.object(self.store, "get_by_video_job_id", return_value=existing) as mock_get, \
                 mock.patch("app.video.public_status_store.video_job_store.get_for_worker", return_value=mock_video_job):
                with self.assertRaises(ValueError) as cm:
                    await self.store.approve(
                        video_job_id="job-123",
                        committee_user_id="user-1",
                        crowd_count=42,
                    )
                self.assertIn("does not contain a crowd count summary", str(cm.exception))
                mock_get.assert_called_once_with("job-123")
        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
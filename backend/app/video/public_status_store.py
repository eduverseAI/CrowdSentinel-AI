"""Persistence layer for public crowd status (Phase 4C.1).

Uses Supabase REST API via the existing supabase_request helper.
All operations are scoped to a venue for committee isolation.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import status
from app.api.supabase_rest import SupabaseRestError, supabase_request
from app.video.schemas import (
    PublicCrowdStatus,
    PublicCrowdStatusCreate,
    PublicCrowdStatusStatus,
)
from app.video.store import video_job_store

# Default validity period for approved records (24 hours for recorded video analysis)
DEFAULT_APPROVED_VALIDITY = timedelta(hours=24)


class PublicCrowdStatusStore:
    """Store for public crowd status approval workflow."""

    def __init__(self) -> None:
        self._resource = "public_crowd_status"

    def _records(self, value: object) -> list[dict[str, object]]:
        if not isinstance(value, list):
            raise SupabaseRestError(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Supabase returned an invalid records response.",
                upstream_status_code=0,
                resource=self._resource,
                error_code="INVALID_RESPONSE",
                diagnosis="invalid response format",
            )
        return [record for record in value if isinstance(record, dict)]

    async def _get_current_approved_for_venue(self, venue_id: str) -> Optional[PublicCrowdStatus]:
        """Get the current valid approved status for a venue (not superseded, not expired, has valid expiry)."""
        try:
            result = supabase_request(
                self._resource,
                params={
                    "select": "*",
                    "venue_id": f"eq.{venue_id}",
                    "unusual_movement_status": f"eq.{PublicCrowdStatusStatus.APPROVED.value}",
                    "superseded_by": "is.null",
                    "expires_at": f"gt.{datetime.now(timezone.utc).isoformat()}",
                    "order": "approved_at.desc",
                    "limit": "1",
                },
            )
        except SupabaseRestError as error:
            raise SupabaseRestError(
                status_code=error.status_code,
                detail=f"Failed to get current approved public crowd status: {error.detail}",
                upstream_status_code=error.upstream_status_code,
                resource=self._resource,
                error_code=error.error_code,
                diagnosis=error.diagnosis,
            ) from error
        records = self._records(result)
        if not records:
            return None
        return PublicCrowdStatus.model_validate(records[0])

    async def _supersede_previous_approved(self, venue_id: str, new_record_id: str, committee_user_id: str) -> None:
        """Mark the previous approved record for this venue as superseded."""
        current = await self._get_current_approved_for_venue(venue_id)
        if current and current.id != new_record_id:
            now = datetime.now(timezone.utc).isoformat()
            try:
                supabase_request(
                    self._resource,
                    method="PATCH",
                    params={
                        "select": "*",
                        "id": f"eq.{current.id}",
                    },
                    payload={
                        "unusual_movement_status": PublicCrowdStatusStatus.SUPERSEDED.value,
                        "superseded_by": new_record_id,
                        "updated_at": now,
                    },
                    prefer="return=representation",
                )
            except SupabaseRestError as error:
                raise SupabaseRestError(
                    status_code=error.status_code,
                    detail=f"Failed to supersede previous approved status: {error.detail}",
                    upstream_status_code=error.upstream_status_code,
                    resource=self._resource,
                    error_code=error.error_code,
                    diagnosis=error.diagnosis,
                ) from error

    async def create_or_update(
        self,
        *,
        venue_id: str,
        video_job_id: str,
        crowd_count: int,
        unusual_movement_status: PublicCrowdStatusStatus,
        crowd_density_per_m2: float | None = None,
        pathway_area_m2: float | None = None,
        pathway_width_m: float | None = None,
        committee_user_id: str,
        expires_at: str | None = None,
    ) -> PublicCrowdStatus:
        """Create a new public crowd status or update existing one for the same video_job_id."""
        # Check if a record already exists for this video_job_id
        existing = await self.get_by_video_job_id(video_job_id)
        now = datetime.now(timezone.utc).isoformat()

        # Compute expires_at for APPROVED records
        computed_expires_at = expires_at
        if unusual_movement_status == PublicCrowdStatusStatus.APPROVED and computed_expires_at is None:
            computed_expires_at = (datetime.now(timezone.utc) + DEFAULT_APPROVED_VALIDITY).isoformat()

        if existing:
            # Update existing record
            approved_at = existing.approved_at
            if (
                unusual_movement_status == PublicCrowdStatusStatus.APPROVED
                and existing.unusual_movement_status != PublicCrowdStatusStatus.APPROVED
            ):
                approved_at = now
            elif unusual_movement_status != PublicCrowdStatusStatus.APPROVED:
                approved_at = None

            payload = {
                "venue_id": venue_id,
                "video_job_id": video_job_id,
                "crowd_count": crowd_count,
                "crowd_density_per_m2": crowd_density_per_m2,
                "unusual_movement_status": unusual_movement_status.value,
                "pathway_area_m2": pathway_area_m2,
                "pathway_width_m": pathway_width_m,
                "committee_user_id": committee_user_id,
                "approved_at": approved_at,
                "expires_at": computed_expires_at,
                "updated_at": now,
            }
            records = await self._update_by_video_job_id(video_job_id, payload)

            # If this record was just approved, supersede the previous approved record for the same venue
            if unusual_movement_status == PublicCrowdStatusStatus.APPROVED and records:
                new_record = PublicCrowdStatus.model_validate(records[0])
                await self._supersede_previous_approved(venue_id, new_record.id, committee_user_id)
        else:
            # Create new record
            approved_at = now if unusual_movement_status == PublicCrowdStatusStatus.APPROVED else None
            payload = {
                "venue_id": venue_id,
                "video_job_id": video_job_id,
                "crowd_count": crowd_count,
                "crowd_density_per_m2": crowd_density_per_m2,
                "unusual_movement_status": unusual_movement_status.value,
                "pathway_area_m2": pathway_area_m2,
                "pathway_width_m": pathway_width_m,
                "committee_user_id": committee_user_id,
                "approved_at": approved_at,
                "expires_at": computed_expires_at,
            }
            records = await self._insert(payload)

            # If this record was created as APPROVED, supersede the previous approved record
            if unusual_movement_status == PublicCrowdStatusStatus.APPROVED and records:
                new_record = PublicCrowdStatus.model_validate(records[0])
                await self._supersede_previous_approved(venue_id, new_record.id, committee_user_id)

        if len(records) != 1:
            raise SupabaseRestError(
                "Failed to create or update public crowd status.",
                resource=self._resource,
                error_code="INSERT_FAILED",
            )
        return PublicCrowdStatus.model_validate(records[0])

    async def _insert(self, payload: dict) -> list[dict]:
        """Insert a new record via Supabase REST API."""
        try:
            result = supabase_request(
                self._resource,
                method="POST",
                params={"select": "*"},
                payload=payload,
                prefer="return=representation",
            )
        except SupabaseRestError as error:
            # Re-raise with context
            raise SupabaseRestError(
                status_code=error.status_code,
                detail=f"Failed to insert public crowd status: {error.detail}",
                upstream_status_code=error.upstream_status_code,
                resource=self._resource,
                error_code=error.error_code,
                diagnosis=error.diagnosis,
            ) from error
        return self._records(result)

    async def _update_by_video_job_id(
        self, video_job_id: str, payload: dict
    ) -> list[dict]:
        """Update a record by video_job_id via Supabase REST API."""
        try:
            result = supabase_request(
                self._resource,
                method="PATCH",
                params={
                    "select": "*",
                    "video_job_id": f"eq.{video_job_id}",
                },
                payload=payload,
                prefer="return=representation",
            )
        except SupabaseRestError as error:
            raise SupabaseRestError(
                status_code=error.status_code,
                detail=f"Failed to update public crowd status: {error.detail}",
                upstream_status_code=error.upstream_status_code,
                resource=self._resource,
                error_code=error.error_code,
                diagnosis=error.diagnosis,
            ) from error
        return self._records(result)

    async def get_by_video_job_id(self, video_job_id: str) -> Optional[PublicCrowdStatus]:
        """Get a public crowd status by video job ID."""
        try:
            result = supabase_request(
                self._resource,
                params={
                    "select": "*",
                    "video_job_id": f"eq.{video_job_id}",
                    "limit": "1",
                },
            )
        except SupabaseRestError as error:
            raise SupabaseRestError(
                status_code=error.status_code,
                detail=f"Failed to get public crowd status: {error.detail}",
                upstream_status_code=error.upstream_status_code,
                resource=self._resource,
                error_code=error.error_code,
                diagnosis=error.diagnosis,
            ) from error
        records = self._records(result)
        if not records:
            return None
        return PublicCrowdStatus.model_validate(records[0])

    async def get_latest_approved_for_venue(
        self, venue_id: str
    ) -> Optional[PublicCrowdStatus]:
        """Get the current valid APPROVED public crowd status for a venue (public API)."""
        return await self._get_current_approved_for_venue(venue_id)

    async def get_review_queue_for_venue(
        self, venue_id: str
    ) -> list[PublicCrowdStatus]:
        """Get all public crowd statuses for a venue that need committee review."""
        try:
            result = supabase_request(
                self._resource,
                params={
                    "select": "*",
                    "venue_id": f"eq.{venue_id}",
                    "unusual_movement_status": f"in.(NOT_ASSESSED,PENDING_REVIEW)",
                    "order": "created_at.desc",
                },
            )
        except SupabaseRestError as error:
            raise SupabaseRestError(
                status_code=error.status_code,
                detail=f"Failed to get review queue: {error.detail}",
                upstream_status_code=error.upstream_status_code,
                resource=self._resource,
                error_code=error.error_code,
                diagnosis=error.diagnosis,
            ) from error
        records = self._records(result)
        return [PublicCrowdStatus.model_validate(r) for r in records]

    async def get_all_for_venue(self, venue_id: str) -> list[PublicCrowdStatus]:
        """Get all public crowd statuses for a venue (committee view)."""
        try:
            result = supabase_request(
                self._resource,
                params={
                    "select": "*",
                    "venue_id": f"eq.{venue_id}",
                    "order": "created_at.desc",
                },
            )
        except SupabaseRestError as error:
            raise SupabaseRestError(
                status_code=error.status_code,
                detail=f"Failed to get public crowd statuses: {error.detail}",
                upstream_status_code=error.upstream_status_code,
                resource=self._resource,
                error_code=error.error_code,
                diagnosis=error.diagnosis,
            ) from error
        records = self._records(result)
        return [PublicCrowdStatus.model_validate(r) for r in records]

    async def approve(
        self,
        *,
        video_job_id: str,
        committee_user_id: str,
        crowd_count: int | None = None,
        crowd_density_per_m2: float | None = None,
        unusual_movement_status: PublicCrowdStatusStatus | None = None,
        pathway_area_m2: float | None = None,
        pathway_width_m: float | None = None,
        expires_at: str | None = None,
    ) -> PublicCrowdStatus:
        """Approve a public crowd status."""
        existing = await self.get_by_video_job_id(video_job_id)
        if not existing:
            raise ValueError("No public crowd status found for this video job.")

        # Validate against the actual video analysis: must exist, be completed, and belong to the same venue
        video_job = video_job_store.get_for_worker(video_job_id)
        if video_job is None:
            raise ValueError("Video analysis job not found.")
        if video_job.status != "completed":
            raise ValueError("Video analysis is not completed.")
        if video_job.venue_id != existing.venue_id:
            raise ValueError("Video analysis venue does not match the public status venue.")

        # Use the maximum observed count from the actual analysis summary as fallback
        # but allow committee to override with their edited value
        analysis_crowd_count = video_job.result.get("summary", {}).get("maximum_observed_count") if video_job.result else None
        if analysis_crowd_count is None and crowd_count is None:
            raise ValueError("Video analysis result does not contain a crowd count summary and no crowd count was provided.")

        # Use committee's edited crowd_count if provided, otherwise fall back to analysis value
        final_crowd_count = crowd_count if crowd_count is not None else analysis_crowd_count

        return await self.create_or_update(
            venue_id=existing.venue_id,
            video_job_id=video_job_id,
            crowd_count=final_crowd_count,
            crowd_density_per_m2=crowd_density_per_m2,
            unusual_movement_status=unusual_movement_status or PublicCrowdStatusStatus.APPROVED,
            pathway_area_m2=pathway_area_m2,
            pathway_width_m=pathway_width_m,
            committee_user_id=committee_user_id,
            expires_at=expires_at,
        )

    async def reject(
        self,
        *,
        video_job_id: str,
        committee_user_id: str,
    ) -> PublicCrowdStatus:
        """Reject a public crowd status (mark as REJECTED)."""
        existing = await self.get_by_video_job_id(video_job_id)
        if not existing:
            raise ValueError("No public crowd status found for this video job.")

        return await self.create_or_update(
            venue_id=existing.venue_id,
            video_job_id=video_job_id,
            crowd_count=existing.crowd_count,
            crowd_density_per_m2=None,  # Rejected status clears density
            unusual_movement_status=PublicCrowdStatusStatus.REJECTED,
            pathway_area_m2=None,  # Rejected status clears pathway info
            pathway_width_m=None,
            committee_user_id=committee_user_id,
        )

    async def withdraw(
        self,
        *,
        video_job_id: str,
        committee_user_id: str,
    ) -> PublicCrowdStatus:
        """Withdraw an approved public crowd status (mark as WITHDRAWN)."""
        existing = await self.get_by_video_job_id(video_job_id)
        if not existing:
            raise ValueError("No public crowd status found for this video job.")

        return await self.create_or_update(
            venue_id=existing.venue_id,
            video_job_id=video_job_id,
            crowd_count=existing.crowd_count,
            crowd_density_per_m2=None,  # Withdrawn status clears density
            unusual_movement_status=PublicCrowdStatusStatus.WITHDRAWN,
            pathway_area_m2=None,  # Withdrawn status clears pathway info
            pathway_width_m=None,
            committee_user_id=committee_user_id,
        )

    async def submit_for_review(
        self,
        *,
        video_job_id: str,
        committee_user_id: str,
    ) -> PublicCrowdStatus:
        """Submit a NOT_ASSESSED status for review (mark as PENDING_REVIEW)."""
        existing = await self.get_by_video_job_id(video_job_id)
        if not existing:
            raise ValueError("No public crowd status found for this video job.")

        return await self.create_or_update(
            venue_id=existing.venue_id,
            video_job_id=video_job_id,
            crowd_count=existing.crowd_count,
            crowd_density_per_m2=existing.crowd_density_per_m2,
            unusual_movement_status=PublicCrowdStatusStatus.PENDING_REVIEW,
            pathway_area_m2=existing.pathway_area_m2,
            pathway_width_m=existing.pathway_width_m,
            committee_user_id=committee_user_id,
        )

    async def update(
        self,
        *,
        video_job_id: str,
        committee_user_id: str,
        crowd_count: int | None = None,
        crowd_density_per_m2: float | None = None,
        unusual_movement_status: PublicCrowdStatusStatus | None = None,
        pathway_area_m2: float | None = None,
        pathway_width_m: float | None = None,
        expires_at: str | None = None,
    ) -> PublicCrowdStatus:
        """Update a public crowd status without changing its workflow status."""
        existing = await self.get_by_video_job_id(video_job_id)
        if not existing:
            raise ValueError("No public crowd status found for this video job.")

        # Validate against the actual video analysis
        video_job = video_job_store.get_for_worker(video_job_id)
        if video_job is None:
            raise ValueError("Video analysis job not found.")
        if video_job.status != "completed":
            raise ValueError("Video analysis is not completed.")
        if video_job.venue_id != existing.venue_id:
            raise ValueError("Video analysis venue does not match the public status venue.")

        # Use provided values or fall back to existing values
        final_crowd_count = crowd_count if crowd_count is not None else existing.crowd_count
        final_density = crowd_density_per_m2 if crowd_density_per_m2 is not None else existing.crowd_density_per_m2
        final_status = unusual_movement_status if unusual_movement_status is not None else existing.unusual_movement_status
        final_pathway_area = pathway_area_m2 if pathway_area_m2 is not None else existing.pathway_area_m2
        final_pathway_width = pathway_width_m if pathway_width_m is not None else existing.pathway_width_m

        return await self.create_or_update(
            venue_id=existing.venue_id,
            video_job_id=video_job_id,
            crowd_count=final_crowd_count,
            crowd_density_per_m2=final_density,
            unusual_movement_status=final_status,
            pathway_area_m2=final_pathway_area,
            pathway_width_m=final_pathway_width,
            committee_user_id=committee_user_id,
            expires_at=expires_at,
        )


public_crowd_status_store = PublicCrowdStatusStore()

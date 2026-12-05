"""Public crowd status API routes (Phase 4C.1).

Provides:
- Public endpoint for approved crowd status (anon access)
- Committee endpoints for review, approve, reject, withdraw
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import CommitteePrincipal, require_committee_user
from app.api.supabase_rest import SupabaseRestError
from app.video.public_status_store import public_crowd_status_store
from app.video.schemas import (
    PublicCrowdStatus,
    PublicCrowdStatusApproval,
    PublicCrowdStatusCreate,
    PublicCrowdStatusResponse,
    PublicCrowdStatusStatus,
)

router = APIRouter(prefix="/public/crowd-status", tags=["public crowd status"])


def _normalize_expires_at(value: str | None) -> str | None:
    """Convert empty string to None for timestamp fields."""
    if value is None or value == "":
        return None
    return value


# ======================================================================
# Public endpoint (anon access)
# ======================================================================

@router.get("", response_model=PublicCrowdStatusResponse)
async def get_public_crowd_status(venue_id: str) -> PublicCrowdStatusResponse:
    """Get the latest APPROVED public crowd status for a venue.

    Only returns APPROVED statuses. Returns empty response with disclaimer
    if no approved status exists. Returns 503 if the backend data service
    is unavailable.
    """
    try:
        approved = await public_crowd_status_store.get_latest_approved_for_venue(venue_id)
    except SupabaseRestError as error:
        # Database unavailable or other error - return 503 Service Unavailable
        # This distinguishes database outage from "no data" for the frontend.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Crowd information is temporarily unavailable. Please try again later.",
        ) from error

    if approved is None:
        return PublicCrowdStatusResponse()

    return PublicCrowdStatusResponse(
        crowd_count=approved.crowd_count,
        crowd_density_per_m2=approved.crowd_density_per_m2,
        unusual_movement_status=approved.unusual_movement_status,
        pathway_area_m2=approved.pathway_area_m2,
        pathway_width_m=approved.pathway_width_m,
    )


# ======================================================================
# Committee endpoints (authenticated committee user required)
# ======================================================================

@router.get("/committee", response_model=list[PublicCrowdStatus])
async def get_committee_crowd_status(
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> list[PublicCrowdStatus]:
    """Get all public crowd statuses for the committee's venue (review queue + history)."""
    return await public_crowd_status_store.get_all_for_venue(principal.venue_id)


@router.get("/committee/review-queue", response_model=list[PublicCrowdStatus])
async def get_review_queue(
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> list[PublicCrowdStatus]:
    """Get public crowd statuses that need committee review (NOT_ASSESSED or PENDING_REVIEW)."""
    return await public_crowd_status_store.get_review_queue_for_venue(principal.venue_id)


@router.post("/committee/create", response_model=PublicCrowdStatus, status_code=status.HTTP_201_CREATED)
async def create_crowd_status(
    body: PublicCrowdStatusCreate,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicCrowdStatus:
    """Create a new public crowd status entry (defaults to NOT_ASSESSED)."""
    return await public_crowd_status_store.create_or_update(
        venue_id=principal.venue_id,
        video_job_id=body.video_job_id,
        crowd_count=body.crowd_count,
        crowd_density_per_m2=body.crowd_density_per_m2,
        unusual_movement_status=body.unusual_movement_status,
        pathway_area_m2=body.pathway_area_m2,
        pathway_width_m=body.pathway_width_m,
        committee_user_id=principal.user_id,
        expires_at=_normalize_expires_at(body.expires_at),
    )


@router.post("/committee/approve", response_model=PublicCrowdStatus)
async def approve_crowd_status(
    body: PublicCrowdStatusApproval,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicCrowdStatus:
    """Approve a public crowd status (mark as APPROVED)."""
    if body.action != "approve":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Action must be 'approve' for this endpoint.",
        )
    if body.unusual_movement_status is None:
        # Default to APPROVED when approving
        body.unusual_movement_status = PublicCrowdStatusStatus.APPROVED
    if body.unusual_movement_status != PublicCrowdStatusStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Approving requires unusual_movement_status=APPROVED.",
        )
    # crowd_count is optional - backend will use analysis-derived value if not provided

    return await public_crowd_status_store.approve(
        video_job_id=body.video_job_id,
        committee_user_id=principal.user_id,
        crowd_count=body.crowd_count,
        crowd_density_per_m2=body.crowd_density_per_m2,
        unusual_movement_status=body.unusual_movement_status,
        pathway_area_m2=body.pathway_area_m2,
        pathway_width_m=body.pathway_width_m,
        expires_at=_normalize_expires_at(body.expires_at),
    )


@router.post("/committee/reject", response_model=PublicCrowdStatus)
async def reject_crowd_status(
    body: PublicCrowdStatusApproval,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicCrowdStatus:
    """Reject a public crowd status (mark as REJECTED)."""
    if body.action != "reject":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Action must be 'reject' for this endpoint.",
        )

    return await public_crowd_status_store.reject(
        video_job_id=body.video_job_id,
        committee_user_id=principal.user_id,
    )


@router.post("/committee/withdraw", response_model=PublicCrowdStatus)
async def withdraw_crowd_status(
    body: PublicCrowdStatusApproval,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicCrowdStatus:
    """Withdraw an approved public crowd status (mark as WITHDRAWN)."""
    if body.action != "withdraw":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Action must be 'withdraw' for this endpoint.",
        )

    return await public_crowd_status_store.withdraw(
        video_job_id=body.video_job_id,
        committee_user_id=principal.user_id,
    )


@router.post("/committee/submit-for-review", response_model=PublicCrowdStatus)
async def submit_for_review(
    body: PublicCrowdStatusApproval,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicCrowdStatus:
    """Submit a NOT_ASSESSED status for review (mark as PENDING_REVIEW)."""
    if body.action != "submit_for_review":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Action must be 'submit_for_review' for this endpoint.",
        )

    return await public_crowd_status_store.submit_for_review(
        video_job_id=body.video_job_id,
        committee_user_id=principal.user_id,
    )


@router.post("/committee/update", response_model=PublicCrowdStatus)
async def update_crowd_status(
    body: PublicCrowdStatusApproval,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicCrowdStatus:
    """Update a public crowd status without changing its workflow status."""
    if body.action != "update":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Action must be 'update' for this endpoint.",
        )

    return await public_crowd_status_store.update(
        video_job_id=body.video_job_id,
        committee_user_id=principal.user_id,
        crowd_count=body.crowd_count,
        crowd_density_per_m2=body.crowd_density_per_m2,
        unusual_movement_status=body.unusual_movement_status,
        pathway_area_m2=body.pathway_area_m2,
        pathway_width_m=body.pathway_width_m,
        expires_at=_normalize_expires_at(body.expires_at),
    )
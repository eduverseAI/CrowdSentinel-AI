"""Public Feedback & Report an Issue Centre API routes (Phase 4D).

Provides:
- Public endpoint for submitting feedback/reports (no auth required)
- Committee endpoint for viewing and managing reports (authenticated)
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.dependencies import CommitteePrincipal, require_committee_user
from app.api.supabase_rest import SupabaseRestError, supabase_request

router = APIRouter(prefix="/public/feedback", tags=["public feedback"])


# -----------------------------------------------------------
# Data models (Pydantic)
# -----------------------------------------------------------

class PublicFeedbackCreate(BaseModel):
    """Input model for public feedback submission."""
    venue_id: str
    category: str
    location_area: Optional[str] = None
    description: str
    image_basename: Optional[str] = None  # filename only, stored separately
    contact_info: Optional[str] = None


class PublicFeedbackResponse(BaseModel):
    """Response model for public feedback submission."""
    id: str
    venue_id: str
    category: str
    location_area: Optional[str]
    description: str
    image_url: Optional[str]
    contact_info: Optional[str]
    status: str
    created_at: str
    submission_count: int


class PublicFeedbackUpdate(BaseModel):
    """Input model for committee report update."""
    status: str
    internal_notes: Optional[str] = None
    resolution_info: Optional[str] = None


# -----------------------------------------------------------
# Helpers
# -----------------------------------------------------------

ALLOWED_STATUSES = {
    "submitted",
    "under_review",
    "in_progress",
    "resolved",
    "rejected",
}


def _validate_category(category: str) -> str:
    """Validate the report category."""
    allowed = {
        "general_feedback",
        "safety_concern",
        "blocked_pathway",
        "overcrowding",
        "infrastructure",
        "environmental",
        "other",
    }
    if category not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid category. Allowed: {', '.join(allowed)}",
        )
    return category


def _validate_status(status_value: str) -> str:
    """Validate the report status against the database CHECK constraint."""
    if status_value not in ALLOWED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Allowed: {', '.join(sorted(ALLOWED_STATUSES))}",
        )
    return status_value


# -----------------------------------------------------------
# Public endpoint: Submit feedback (no auth required)
# -----------------------------------------------------------

@router.post("", response_model=PublicFeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: PublicFeedbackCreate,
    request: Request,
) -> PublicFeedbackResponse:
    """Submit a public feedback report (no account required).

    Rate limiting and ip_hash protection are applied at the Supabase level.
    """
    # Validate category
    category = _validate_category(payload.category)

    # Generate ip_hash for spam protection
    import hashlib

    # Derive client IP from the request. Only trust request.client.host;
    # do not use X-Forwarded-For or X-Real-IP unless a trusted proxy
    # middleware is explicitly configured (this deployment has none).
    client_ip = "unknown"
    if request.client is not None:
        client_ip = request.client.host

    ip_hash = hashlib.sha256(
        f"{payload.venue_id}:{payload.description}:{client_ip}".encode()
    ).hexdigest()[:16]

    # Insert the report
    import uuid
    import datetime

    report_id = str(uuid.uuid4())
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # Use supabase_request to insert
    try:
        result = supabase_request(
            "public_reports",
            method="POST",
            params={"select": "*"},
            payload={
                "id": report_id,
                "venue_id": payload.venue_id,
                "category": category,
                "location_area": payload.location_area,
                "description": payload.description,
                "image_url": payload.image_basename
                if payload.image_basename
                else None,
                "contact_info": payload.contact_info,
                "status": "submitted",
                "created_at": now,
                "updated_at": now,
                "submission_count": 1,
                "last_submission_at": now,
                "ip_hash": ip_hash,
            },
            prefer="return=representation",
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to submit feedback: {error.detail}",
        ) from error

    # Return response
    if not result or len(result) == 0:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create feedback report.",
        )

    row = result[0]
    return PublicFeedbackResponse(
        id=row["id"],
        venue_id=row["venue_id"],
        category=row["category"],
        location_area=row["location_area"],
        description=row["description"],
        image_url=row["image_url"],
        contact_info=row["contact_info"],
        status=row["status"],
        created_at=row["created_at"],
        submission_count=row["submission_count"],
    )


# -----------------------------------------------------------
# Committee endpoint: View reports (authenticated)
# -----------------------------------------------------------

@router.get("", response_model=list[PublicFeedbackResponse])
async def list_feedback_reports(
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> list[PublicFeedbackResponse]:
    """List all feedback reports for the committee's venue.

    Filterable by status and category via query parameters.
    """
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "public_reports",
            params={
                "select": "*",
                "venue_id": f"eq.{venue_id}",
                "order": "created_at.desc",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load feedback reports: {error.detail}",
        ) from error

    rows = result if result else []
    return [
        PublicFeedbackResponse(
            id=row["id"],
            venue_id=row["venue_id"],
            category=row["category"],
            location_area=row.get("location_area"),
            description=row["description"],
            image_url=row.get("image_url"),
            contact_info=row.get("contact_info"),
            status=row["status"],
            created_at=row["created_at"],
            submission_count=row.get("submission_count", 1),
        )
        for row in rows
    ]


# -----------------------------------------------------------
# Committee endpoint: View single report details
# -----------------------------------------------------------

@router.get("/{report_id}", response_model=PublicFeedbackResponse)
async def get_feedback_report(
    report_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicFeedbackResponse:
    """Get details of a single feedback report."""
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "public_reports",
            params={
                "select": "*",
                "id": f"eq.{report_id}",
                "venue_id": f"eq.{venue_id}",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load feedback report: {error.detail}",
        ) from error

    rows = result if result else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback report not found or access denied.",
        )

    row = rows[0]
    return PublicFeedbackResponse(
        id=row["id"],
        venue_id=row["venue_id"],
        category=row["category"],
        location_area=row.get("location_area"),
        description=row["description"],
        image_url=row.get("image_url"),
        contact_info=row.get("contact_info"),
        status=row["status"],
        created_at=row["created_at"],
        submission_count=row.get("submission_count", 1),
    )


# -----------------------------------------------------------
# Committee endpoint: Update report status
# -----------------------------------------------------------

@router.post("/{report_id}/update", response_model=PublicFeedbackResponse)
async def update_feedback_report(
    report_id: str,
    payload: PublicFeedbackUpdate,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> PublicFeedbackResponse:
    """Update a feedback report status and add internal notes."""
    venue_id = principal.venue_id

    # Validate status against database CHECK constraint
    validated_status = _validate_status(payload.status)

    try:
        result = supabase_request(
            "public_reports",
            method="PATCH",
            params={
                "select": "*",
                "id": f"eq.{report_id}",
                "venue_id": f"eq.{venue_id}",
            },
            payload={
                "status": validated_status,
                "internal_notes": payload.internal_notes,
                "resolution_info": payload.resolution_info,
                "updated_at": "now()",
            },
            prefer="return=representation",
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to update feedback report: {error.detail}",
        ) from error

    rows = result if result else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback report not found or access denied.",
        )

    row = rows[0]
    return PublicFeedbackResponse(
        id=row["id"],
        venue_id=row["venue_id"],
        category=row["category"],
        location_area=row.get("location_area"),
        description=row["description"],
        image_url=row.get("image_url"),
        contact_info=row.get("contact_info"),
        status=row["status"],
        created_at=row["created_at"],
        submission_count=row.get("submission_count", 1),
    )

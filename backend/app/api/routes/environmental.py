"""Environmental advisories API routes (Phase 5B).

Provides:
- Committee endpoints for creating, updating, withdrawing advisories
- Public endpoint for active verified advisories
- Integration with public_reports for environmental observations
"""

from typing import Optional, List
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import CommitteePrincipal, require_committee_user
from app.api.supabase_rest import SupabaseRestError, supabase_request
from app.environmental.indicators import (
    EnvironmentalIndicator,
    build_environmental_assessment,
)
from app.environmental.weather import (
    WeatherObservation,
    WeatherResponse,
    get_venue_coordinates,
    get_weather_provider,
)

router = APIRouter(prefix="/environmental", tags=["environmental intelligence"])


# ======================================================================
# Data models (Pydantic)
# ======================================================================

class EnvironmentalAdvisoryCreate(BaseModel):
    """Input model for creating an environmental advisory."""
    title: str
    description: str
    concern_category: str  # rain, heat, wind, severe_weather, waterlogging, etc.
    location_area: Optional[str] = None
    recommended_precautions: str
    expires_at: Optional[str] = None  # ISO timestamp


class EnvironmentalAdvisoryUpdate(BaseModel):
    """Input model for updating an advisory."""
    title: Optional[str] = None
    description: Optional[str] = None
    concern_category: Optional[str] = None
    location_area: Optional[str] = None
    recommended_precautions: Optional[str] = None
    status: Optional[str] = None  # active, withdrawn, expired
    expires_at: Optional[str] = None


class EnvironmentalAdvisoryResponse(BaseModel):
    """Response model for environmental advisory."""
    id: str
    venue_id: str
    title: str
    description: str
    concern_category: str
    location_area: Optional[str]
    recommended_precautions: str
    status: str
    created_at: str
    updated_at: str
    expires_at: Optional[str]
    created_by: str


class EnvironmentalReportResponse(BaseModel):
    """Response model for environmental report."""
    id: str
    venue_id: str
    category: str
    location_area: Optional[str]
    description: str
    image_url: Optional[str]
    contact_info: Optional[str]
    status: str
    created_at: str
    updated_at: Optional[str]
    submission_count: int
    internal_notes: Optional[str]
    resolution_info: Optional[str]


class EnvironmentalWeatherResponse(BaseModel):
    """Public weather response model."""
    venue_id: str
    venue_name: str
    coordinates: dict
    current_conditions: Optional[dict]
    forecast_available: bool
    forecast_days: List[dict] = []
    data_source: str
    last_update: Optional[str]
    observed_at: Optional[str] = None
    fetched_at: Optional[str] = None
    is_stale: bool = False
    provider_status: str = "unavailable"
    data_freshness: str
    error: Optional[str]
    active_advisories: List[dict]
    indicators: List[dict] = []
    verified_observations: List[dict] = []


class EnvironmentalAssessmentResponse(BaseModel):
    """Environmental assessment response model."""
    venue_id: str
    venue_name: str
    assessment_time: str
    data_source: str
    weather_freshness: str
    indicators: List[dict]
    verified_observations: List[dict]


# ======================================================================
# Helpers
# ======================================================================

ALLOWED_CATEGORIES = {
    "rain",
    "heavy_rain",
    "heat",
    "wind",
    "severe_weather",
    "waterlogging",
    "poor_drainage",
    "slippery_pathway",
    "excessive_heat",
    "strong_wind",
    "fallen_object",
    "unstable_structure",
    "environmental_hazard",
    "other",
}

ALLOWED_STATUSES = {"active", "withdrawn", "expired"}


def _validate_category(category: str) -> str:
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid concern category. Allowed: {', '.join(sorted(ALLOWED_CATEGORIES))}",
        )
    return category


def _validate_status(status: str) -> str:
    if status not in ALLOWED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Allowed: {', '.join(sorted(ALLOWED_STATUSES))}",
        )
    return status


async def _get_verified_environmental_reports(venue_id: str) -> List[dict]:
    """Fetch committee-verified environmental reports for a venue."""
    try:
        result = supabase_request(
            "public_reports",
            params={
                "select": "id,venue_id,category,location_area,description,status,created_at,internal_notes,resolution_info",
                "venue_id": f"eq.{venue_id}",
                "category": "eq.environmental",
                "status": "eq.verified",
                "order": "created_at.desc",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load environmental reports: {error.detail}",
        ) from error

    rows = result if result else []
    return [
        {
            "id": row["id"],
            "venue_id": row["venue_id"],
            "category": row.get("category"),
            "location_area": row.get("location_area"),
            "description": row.get("description"),
            "status": row.get("status"),
            "created_at": row.get("created_at"),
            "internal_notes": row.get("internal_notes"),
            "resolution_info": row.get("resolution_info"),
        }
        for row in rows
    ]


# ======================================================================
# Public endpoint: Weather summary + active advisories
# ======================================================================

@router.get("/weather", response_model=EnvironmentalWeatherResponse)
async def get_weather_summary(venue_id: str) -> EnvironmentalWeatherResponse:
    """Get current weather summary for a venue (public, no auth).

    Returns weather observation, forecast, and active environmental advisories.
    """
    coordinates = get_venue_coordinates(venue_id)
    if not coordinates:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Venue coordinates not configured. Weather data is unavailable. "
                "Configure latitude/longitude for this venue to enable weather intelligence."
            ),
        )

    provider = get_weather_provider()
    weather = await provider.fetch_weather(coordinates)

    # Fetch active advisories
    try:
        advisories_result = supabase_request(
            "environmental_advisories",
            params={
                "select": "*",
                "venue_id": f"eq.{venue_id}",
                "status": "eq.active",
                "order": "created_at.desc",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load advisories: {error.detail}",
        ) from error

    advisories = advisories_result if advisories_result else []

    verified_reports: List[dict] = []
    try:
        verified_reports = await _get_verified_environmental_reports(venue_id)
    except HTTPException:
        verified_reports = []

    assessment = build_environmental_assessment(
        venue_id=venue_id,
        venue_name=coordinates.venue_name,
        observation=weather.observation,
        verified_reports=verified_reports,
        weather_freshness=weather.data_freshness,
    )

    # Build response
    observation = weather.observation
    fetched_at_iso = (
        weather.fetched_at.isoformat()
        if weather.fetched_at
        else (weather.last_successful_update.isoformat() if weather.last_successful_update else None)
    )
    observed_at_iso = (
        weather.observed_at.isoformat()
        if weather.observed_at
        else (observation.observation_time.isoformat() if observation else None)
    )
    response = {
        "venue_id": weather.venue_id,
        "venue_name": weather.venue_name,
        "coordinates": {
            "latitude": weather.latitude,
            "longitude": weather.longitude,
        },
        "current_conditions": None,
        "forecast_available": weather.forecast is not None,
        "forecast_days": weather.forecast.daily if weather.forecast else [],
        "data_source": weather.observation.source if weather.observation else "WeatherAPI.com",
        "last_update": fetched_at_iso,
        "observed_at": observed_at_iso,
        "fetched_at": fetched_at_iso,
        "is_stale": weather.is_stale,
        "provider_status": weather.provider_status,
        "data_freshness": weather.data_freshness,
        "error": weather.error,
        "active_advisories": [
            {
                "id": a["id"],
                "title": a["title"],
                "description": a["description"],
                "concern_category": a["concern_category"],
                "location_area": a.get("location_area"),
                "recommended_precautions": a["recommended_precautions"],
                "created_at": a["created_at"],
                "expires_at": a.get("expires_at"),
            }
            for a in advisories
        ],
        "indicators": [
            {
                "concern_type": ind.concern_type,
                "title": ind.title,
                "description": ind.description,
                "precaution": ind.precaution,
                "severity": ind.severity,
                "source": ind.source,
                "details": ind.details,
            }
            for ind in assessment.indicators
        ],
        "verified_observations": assessment.verified_observations,
    }

    if observation:
        response["current_conditions"] = {
            "temperature_celsius": observation.temperature_celsius,
            "apparent_temperature_celsius": observation.apparent_temperature_celsius,
            "precipitation_mm": observation.precipitation_mm,
            "precipitation_probability": observation.precipitation_probability,
            "wind_speed_kmh": observation.wind_speed_kmh,
            "wind_gusts_kmh": observation.wind_gusts_kmh,
            "wind_direction_degrees": observation.wind_direction_degrees,
            "wind_direction_compass": observation.wind_direction_compass,
            "humidity_percent": observation.humidity_percent,
            "cloud_cover_percent": observation.cloud_cover_percent,
            "visibility_km": observation.visibility_km,
            "uv_index": observation.uv_index,
            "condition_icon_url": observation.condition_icon_url,
            "weather_code": observation.weather_code,
            "weather_description": observation.weather_description,
            "observation_time": observation.observation_time.isoformat(),
        }

    return response


@router.get("/assessment", response_model=EnvironmentalAssessmentResponse)
async def get_environmental_assessment(venue_id: str) -> EnvironmentalAssessmentResponse:
    """Get full environmental assessment for a venue (public, no auth).

    Combines weather observations with verified environmental reports
    to produce understandable indicators with precautions.
    """
    coordinates = get_venue_coordinates(venue_id)
    if not coordinates:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Venue coordinates not configured. Environmental assessment is unavailable. "
                "Configure latitude/longitude for this venue."
            ),
        )

    provider = get_weather_provider()
    weather = await provider.fetch_weather(coordinates)
    verified_reports = await _get_verified_environmental_reports(venue_id)

    assessment = build_environmental_assessment(
        venue_id=venue_id,
        venue_name=coordinates.venue_name,
        observation=weather.observation,
        verified_reports=verified_reports,
        weather_freshness=weather.data_freshness,
    )

    return {
        "venue_id": assessment.venue_id,
        "venue_name": assessment.venue_name,
        "assessment_time": assessment.assessment_time,
        "data_source": assessment.data_source,
        "weather_freshness": assessment.weather_freshness,
        "indicators": [
            {
                "concern_type": ind.concern_type,
                "title": ind.title,
                "description": ind.description,
                "precaution": ind.precaution,
                "severity": ind.severity,
                "source": ind.source,
                "details": ind.details,
            }
            for ind in assessment.indicators
        ],
        "verified_observations": assessment.verified_observations,
    }


# ======================================================================
# Committee endpoints: Advisory management
# ======================================================================

@router.get("/advisories", response_model=List[EnvironmentalAdvisoryResponse])
async def list_advisories(
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> List[EnvironmentalAdvisoryResponse]:
    """List all environmental advisories for the committee's venue."""
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "environmental_advisories",
            params={
                "select": "*",
                "venue_id": f"eq.{venue_id}",
                "order": "created_at.desc",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load advisories: {error.detail}",
        ) from error

    rows = result if result else []
    return [
        EnvironmentalAdvisoryResponse(
            id=row["id"],
            venue_id=row["venue_id"],
            title=row["title"],
            description=row["description"],
            concern_category=row["concern_category"],
            location_area=row.get("location_area"),
            recommended_precautions=row["recommended_precautions"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            expires_at=row.get("expires_at"),
            created_by=row["created_by"],
        )
        for row in rows
    ]


@router.post("/advisories", response_model=EnvironmentalAdvisoryResponse, status_code=status.HTTP_201_CREATED)
async def create_advisory(
    payload: EnvironmentalAdvisoryCreate,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> EnvironmentalAdvisoryResponse:
    """Create a new environmental advisory (committee only)."""
    venue_id = principal.venue_id
    category = _validate_category(payload.concern_category)

    import uuid
    import datetime

    advisory_id = str(uuid.uuid4())
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    try:
        result = supabase_request(
            "environmental_advisories",
            method="POST",
            params={"select": "*"},
            payload={
                "id": advisory_id,
                "venue_id": venue_id,
                "title": payload.title,
                "description": payload.description,
                "concern_category": category,
                "location_area": payload.location_area,
                "recommended_precautions": payload.recommended_precautions,
                "status": "active",
                "created_at": now,
                "updated_at": now,
                "expires_at": payload.expires_at,
                "created_by": principal.user_id,
            },
            prefer="return=representation",
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to create advisory: {error.detail}",
        ) from error

    if not result or len(result) == 0:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create advisory.",
        )

    row = result[0]
    return EnvironmentalAdvisoryResponse(
        id=row["id"],
        venue_id=row["venue_id"],
        title=row["title"],
        description=row["description"],
        concern_category=row["concern_category"],
        location_area=row.get("location_area"),
        recommended_precautions=row["recommended_precautions"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        expires_at=row.get("expires_at"),
        created_by=row["created_by"],
    )


@router.get("/advisories/{advisory_id}", response_model=EnvironmentalAdvisoryResponse)
async def get_advisory(
    advisory_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> EnvironmentalAdvisoryResponse:
    """Get a single advisory by ID."""
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "environmental_advisories",
            params={
                "select": "*",
                "id": f"eq.{advisory_id}",
                "venue_id": f"eq.{venue_id}",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load advisory: {error.detail}",
        ) from error

    rows = result if result else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Advisory not found or access denied.",
        )

    row = rows[0]
    return EnvironmentalAdvisoryResponse(
        id=row["id"],
        venue_id=row["venue_id"],
        title=row["title"],
        description=row["description"],
        concern_category=row["concern_category"],
        location_area=row.get("location_area"),
        recommended_precautions=row["recommended_precautions"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        expires_at=row.get("expires_at"),
        created_by=row["created_by"],
    )


@router.post("/advisories/{advisory_id}/update", response_model=EnvironmentalAdvisoryResponse)
async def update_advisory(
    advisory_id: str,
    payload: EnvironmentalAdvisoryUpdate,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> EnvironmentalAdvisoryResponse:
    """Update an environmental advisory."""
    venue_id = principal.venue_id

    update_data = {"updated_at": "now()"}
    if payload.title is not None:
        update_data["title"] = payload.title
    if payload.description is not None:
        update_data["description"] = payload.description
    if payload.concern_category is not None:
        update_data["concern_category"] = _validate_category(payload.concern_category)
    if payload.location_area is not None:
        update_data["location_area"] = payload.location_area
    if payload.recommended_precautions is not None:
        update_data["recommended_precautions"] = payload.recommended_precautions
    if payload.status is not None:
        update_data["status"] = _validate_status(payload.status)
    if payload.expires_at is not None:
        update_data["expires_at"] = payload.expires_at

    try:
        result = supabase_request(
            "environmental_advisories",
            method="PATCH",
            params={
                "select": "*",
                "id": f"eq.{advisory_id}",
                "venue_id": f"eq.{venue_id}",
            },
            payload=update_data,
            prefer="return=representation",
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to update advisory: {error.detail}",
        ) from error

    rows = result if result else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Advisory not found or access denied.",
        )

    row = rows[0]
    return EnvironmentalAdvisoryResponse(
        id=row["id"],
        venue_id=row["venue_id"],
        title=row["title"],
        description=row["description"],
        concern_category=row["concern_category"],
        location_area=row.get("location_area"),
        recommended_precautions=row["recommended_precautions"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        expires_at=row.get("expires_at"),
        created_by=row["created_by"],
    )


@router.post("/advisories/{advisory_id}/withdraw", response_model=EnvironmentalAdvisoryResponse)
async def withdraw_advisory(
    advisory_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> EnvironmentalAdvisoryResponse:
    """Withdraw an active advisory (mark as withdrawn)."""
    return await update_advisory(
        advisory_id,
        EnvironmentalAdvisoryUpdate(status="withdrawn"),
        principal,
    )


# ======================================================================
# Committee endpoint: Environmental reports (reuse public_reports)
# ======================================================================

@router.get("/reports", response_model=List[EnvironmentalReportResponse])
async def list_environmental_reports(
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> List[EnvironmentalReportResponse]:
    """List environmental reports for the committee's venue (all statuses)."""
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "public_reports",
            params={
                "select": "id,venue_id,category,location_area,description,image_url,contact_info,status,created_at,updated_at,submission_count,internal_notes,resolution_info",
                "venue_id": f"eq.{venue_id}",
                "category": "eq.environmental",
                "order": "created_at.desc",
            },
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to load environmental reports: {error.detail}",
        ) from error

    rows = result if result else []
    return [
        EnvironmentalReportResponse(
            id=row["id"],
            venue_id=row["venue_id"],
            category=row["category"],
            location_area=row.get("location_area"),
            description=row["description"],
            image_url=row.get("image_url"),
            contact_info=row.get("contact_info"),
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row.get("updated_at"),
            submission_count=row.get("submission_count", 1),
            internal_notes=row.get("internal_notes"),
            resolution_info=row.get("resolution_info"),
        )
        for row in rows
    ]


@router.post("/reports/{report_id}/verify")
async def verify_environmental_report(
    report_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> dict:
    """Mark an environmental report as verified (committee action)."""
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "public_reports",
            method="PATCH",
            params={
                "select": "*",
                "id": f"eq.{report_id}",
                "venue_id": f"eq.{venue_id}",
                "category": "eq.environmental",
            },
            payload={
                "status": "verified",
                "updated_at": "now()",
            },
            prefer="return=representation",
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to verify report: {error.detail}",
        ) from error

    rows = result if result else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environmental report not found or access denied.",
        )

    row = rows[0]
    return {
        "id": row["id"],
        "status": row["status"],
        "message": "Report marked as verified. It will now appear in environmental assessments.",
    }


@router.post("/reports/{report_id}/reject")
async def reject_environmental_report(
    report_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> dict:
    """Mark an environmental report as rejected (committee action)."""
    venue_id = principal.venue_id

    try:
        result = supabase_request(
            "public_reports",
            method="PATCH",
            params={
                "select": "*",
                "id": f"eq.{report_id}",
                "venue_id": f"eq.{venue_id}",
                "category": "eq.environmental",
            },
            payload={
                "status": "rejected",
                "updated_at": "now()",
            },
            prefer="return=representation",
        )
    except SupabaseRestError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=f"Failed to reject report: {error.detail}",
        ) from error

    rows = result if result else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environmental report not found or access denied.",
        )

    row = rows[0]
    return {
        "id": row["id"],
        "status": row["status"],
        "message": "Report marked as rejected. It will not appear in environmental assessments.",
    }
import math
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import AuthenticatedPrincipal, require_authenticated_user
from app.api.supabase_rest import SupabaseRestError, supabase_request
from app.video.store import video_job_store

router = APIRouter(prefix="/sync", tags=["volunteer synchronization"])

IncidentType = Literal[
    "Overcrowding",
    "Medical",
    "Fire/Smoke",
    "Suspicious Activity",
    "Lost Person",
    "Gate Blockage",
    "Blocked Pathway",
    "Other",
]
Severity = Literal["low", "medium", "high", "critical"]
DutyStatus = Literal["On Duty", "On Break", "Off Duty"]
EventType = Literal[
    "duty_status",
    "incident_report",
    "crowd_observation",
    "blocked_pathway",
    "assistance_request",
]


class VolunteerEventCreate(BaseModel):
    event_type: EventType
    status: DutyStatus | None = None
    incident_type: IncidentType | None = None
    severity: Severity | None = None
    location: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    observation_type: str | None = Field(default=None, min_length=1, max_length=80)
    request_type: Literal["Medical", "Security", "Crowd Control", "Supervisor"] | None = None

    @model_validator(mode="after")
    def validate_event_details(self) -> "VolunteerEventCreate":
        if self.event_type == "duty_status" and self.status is None:
            raise ValueError("A duty status is required.")
        if self.event_type == "incident_report":
            if not all((self.incident_type, self.severity, self.location, self.description)):
                raise ValueError(
                    "Incident type, severity, location, and description are required."
                )
        if self.event_type == "crowd_observation":
            if not all((self.observation_type, self.location, self.description)):
                raise ValueError(
                    "Observation type, location, and details are required."
                )
        if self.event_type == "blocked_pathway":
            if not all((self.location, self.description)):
                raise ValueError("Location and a pathway description are required.")
        if self.event_type == "assistance_request" and self.request_type is None:
            raise ValueError("An assistance request type is required.")
        return self

    def details(self, principal: AuthenticatedPrincipal) -> dict[str, str]:
        values = self.model_dump(exclude={"event_type"}, exclude_none=True)
        if principal.zone_id:
            values["zone_id"] = principal.zone_id
        return values


def _require_role(principal: AuthenticatedPrincipal, role: str) -> None:
    if principal.role != role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This endpoint is available to {role} accounts only.",
        )
    if not principal.venue_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "This account has no assigned venue in trusted app_metadata. "
                "Set app_metadata.venue_id before using synchronization."
            ),
        )


def _records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid records response.",
        )
    return [record for record in value if isinstance(record, dict)]


def _optional_area_request(
    resource: str,
    params: dict[str, str | list[str]],
) -> object:
    try:
        return supabase_request(resource, params=params)
    except SupabaseRestError as error:
        missing_optional_schema_codes = {
            "PGRST204",
            "PGRST205",
            "42703",
            "42P01",
        }
        if (
            error.resource == resource
            and error.error_code in missing_optional_schema_codes
        ):
            return []
        raise


@router.get("/volunteer")
async def get_volunteer_sync(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    _require_role(principal, "volunteer")
    venue_id = principal.venue_id
    if venue_id is None:
        raise HTTPException(status_code=403, detail="A venue assignment is required.")
    status_rows, activities, venues = await run_in_threadpool(
        lambda: (
            supabase_request(
                "volunteer_status",
                params={
                    "select": "*",
                    "volunteer_id": f"eq.{principal.user_id}",
                    "venue_id": f"eq.{venue_id}",
                    "limit": "1",
                },
            ),
            supabase_request(
                "activity_logs",
                params={
                    "select": "*",
                    "volunteer_id": f"eq.{principal.user_id}",
                    "venue_id": f"eq.{venue_id}",
                    "order": "created_at.desc",
                    "limit": "100",
                },
            ),
            supabase_request(
                "venues",
                params={
                    "select": "id,name",
                    "id": f"eq.{venue_id}",
                    "limit": "1",
                },
            ),
        )
    )
    saved_statuses = _records(status_rows)
    saved_status = saved_statuses[0] if saved_statuses else None
    assigned_zone_id = (saved_status or {}).get("zone_id") or principal.zone_id
    area_rows: list[dict[str, object]] = []
    observation_rows: list[dict[str, object]] = []
    if isinstance(assigned_zone_id, str) and assigned_zone_id:
        area_value, observations_value = await run_in_threadpool(
            lambda: (
                _optional_area_request(
                    "venue_areas",
                    params={
                        "select": "id,venue_id,name,area_m2",
                        "id": f"eq.{assigned_zone_id}",
                        "venue_id": f"eq.{venue_id}",
                        "limit": "1",
                    },
                ),
                _optional_area_request(
                    "crowd_observations",
                    params={
                        "select": (
                            "id,venue_id,area_id,observed_count,source,"
                            "verification_status,created_at"
                        ),
                        "venue_id": f"eq.{venue_id}",
                        "area_id": f"eq.{assigned_zone_id}",
                        "verification_status": "eq.verified",
                        "order": "created_at.desc",
                        "limit": "1",
                    },
                ),
            )
        )
        area_rows = _records(area_value)
        observation_rows = _records(observations_value)

    assigned_area = next(
        (
            area
            for area in area_rows
            if area.get("id") == assigned_zone_id
            and area.get("venue_id") == venue_id
            and isinstance(area.get("name"), str)
            and bool(area["name"].strip())
        ),
        None,
    )
    latest_observation = next(
        (
            observation
            for observation in observation_rows
            if observation.get("venue_id") == venue_id
            and observation.get("area_id") == assigned_zone_id
            and observation.get("verification_status") == "verified"
            and isinstance(observation.get("observed_count"), int)
            and not isinstance(observation.get("observed_count"), bool)
            and observation["observed_count"] >= 0
            and isinstance(observation.get("source"), str)
            and bool(observation["source"].strip())
            and isinstance(observation.get("created_at"), str)
        ),
        None,
    )
    area_m2 = assigned_area.get("area_m2") if assigned_area else None
    if (
        not isinstance(area_m2, (int, float))
        or isinstance(area_m2, bool)
        or not math.isfinite(area_m2)
        or area_m2 <= 0
    ):
        area_m2 = None
    density_per_m2 = None
    observation_count = (
        latest_observation.get("observed_count")
        if latest_observation
        else None
    )
    if (
        isinstance(observation_count, int)
        and not isinstance(observation_count, bool)
        and area_m2 is not None
    ):
        calculated_density = observation_count / area_m2
        if math.isfinite(calculated_density):
            density_per_m2 = calculated_density
    venue_rows = _records(venues)
    venue_name = next(
        (
            venue.get("name")
            for venue in venue_rows
            if venue.get("id") == venue_id
            and isinstance(venue.get("name"), str)
            and bool(venue["name"].strip())
        ),
        None,
    )
    return {
        "venue_id": venue_id,
        "venue_name": venue_name,
        "volunteer_id": principal.user_id,
        "assigned_zone_id": assigned_zone_id,
        "assigned_assignment": (saved_status or {}).get("assignment") or principal.assignment,
        "area_crowd_monitoring": {
            "area": (
                {
                    "id": assigned_area["id"],
                    "name": assigned_area["name"],
                    "area_m2": area_m2,
                }
                if assigned_area
                else None
            ),
            "density_per_m2": density_per_m2,
            "observation": (
                {
                    "observed_count": latest_observation["observed_count"],
                    "source": latest_observation["source"],
                    "status": latest_observation["verification_status"],
                    "created_at": latest_observation["created_at"],
                }
                if latest_observation
                else None
            ),
        },
        "latest_video_analysis": video_job_store.latest_completed_for_venue(
            venue_id
        ),
        "status": saved_status,
        "activities": _records(activities),
        "synced_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/volunteer/events", status_code=status.HTTP_201_CREATED)
async def create_volunteer_event(
    body: VolunteerEventCreate,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    _require_role(principal, "volunteer")
    venue_id = principal.venue_id
    if venue_id is None:
        raise HTTPException(status_code=403, detail="A venue assignment is required.")
    created = await run_in_threadpool(
        supabase_request,
        "rpc/record_volunteer_event",
        method="POST",
        payload={
            "p_volunteer_id": principal.user_id,
            "p_venue_id": venue_id,
            "p_event_type": body.event_type,
            "p_details": body.details(principal),
        },
    )
    if not isinstance(created, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not return the saved volunteer activity.",
        )
    return created


@router.get("/committee")
async def get_committee_sync(
    volunteer_id: str | None = Query(default=None, max_length=64),
    zone_id: str | None = Query(default=None, max_length=160),
    event_type: str | None = Query(default=None, max_length=40),
    incident_type: str | None = Query(default=None, max_length=80),
    record_status: str | None = Query(default=None, max_length=32, alias="status"),
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    _require_role(principal, "committee")
    venue_id = principal.venue_id
    if venue_id is None:
        raise HTTPException(status_code=403, detail="A venue assignment is required.")
    status_params = {
        "select": "*",
        "venue_id": f"eq.{venue_id}",
        "order": "updated_at.desc",
        "limit": "500",
    }
    activity_params = {
        "select": "*",
        "venue_id": f"eq.{venue_id}",
        "order": "created_at.desc",
        "limit": "500",
    }
    if volunteer_id:
        status_params["volunteer_id"] = f"eq.{volunteer_id}"
        activity_params["volunteer_id"] = f"eq.{volunteer_id}"
    if event_type:
        activity_params["event_type"] = f"eq.{event_type}"

    incident_params = {
        "select": "*",
        "venue_id": f"eq.{venue_id}",
        "order": "created_at.desc",
        "limit": "500",
    }
    if volunteer_id:
        incident_params["volunteer_id"] = f"eq.{volunteer_id}"
    if incident_type:
        incident_params["incident_type"] = f"eq.{incident_type}"
    if record_status:
        incident_params["status"] = f"eq.{record_status}"

    status_value, activity_value, incidents_value, observations_value, volunteers_value = await run_in_threadpool(
        lambda: (
            supabase_request("volunteer_status", params=status_params),
            supabase_request("activity_logs", params=activity_params),
            supabase_request("incident_reports", params=incident_params),
            supabase_request(
                "crowd_observations",
                params={
                    "select": "*",
                    "venue_id": f"eq.{venue_id}",
                    "order": "created_at.desc",
                    "limit": "500",
                    **({"volunteer_id": f"eq.{volunteer_id}"} if volunteer_id else {}),
                },
            ),
            supabase_request(
                "rpc/list_crowdsentinel_users",
                method="POST",
                payload={"p_role": "volunteer", "p_venue_id": venue_id},
            ),
        )
    )
    statuses = _records(status_value)
    activities = _records(activity_value)
    incidents = _records(incidents_value)
    observations = _records(observations_value)
    volunteers = _records(volunteers_value)
    status_by_volunteer = {
        str(item.get("volunteer_id")): item
        for item in statuses
    }
    roster = [
        {
            **volunteer,
            **status_by_volunteer.get(str(volunteer.get("user_id")), {}),
        }
        for volunteer in volunteers
    ]
    if zone_id:
        statuses = [row for row in statuses if row.get("zone_id") == zone_id]
        roster = [row for row in roster if row.get("zone_id") == zone_id]
        activities = [
            row
            for row in activities
            if isinstance(row.get("details"), dict)
            and row["details"].get("zone_id") == zone_id
        ]
        observations = [
            row
            for row in observations
            if row.get("zone_id") == zone_id or row.get("area_id") == zone_id
        ]
    if record_status:
        statuses = [row for row in statuses if row.get("status") == record_status]
        roster = [row for row in roster if row.get("status") == record_status]
        activities = [
            row
            for row in activities
            if isinstance(row.get("details"), dict)
            and row["details"].get("status") == record_status
        ]
    return {
        "venue_id": venue_id,
        "volunteers": roster,
        "statuses": statuses,
        "activities": activities,
        "incidents": incidents,
        "observations": observations,
        "synced_at": datetime.now(timezone.utc).isoformat(),
    }

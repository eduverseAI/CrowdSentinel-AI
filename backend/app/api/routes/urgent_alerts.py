"""Volunteer-to-Committee Urgent Alert API routes.

Provides human-reported urgent alert creation (volunteers only), venue-scoped
listing, and committee acknowledgement / resolution with server-side role and
venue validation plus duplicate submission protection.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import (
    AuthenticatedPrincipal,
    CommitteePrincipal,
    require_authenticated_user,
    require_committee_user,
)
from app.api.supabase_rest import SupabaseRestError, supabase_request

router = APIRouter(prefix="/urgent-alerts", tags=["urgent alerts"])

AlertStatus = Literal["PENDING", "ACKNOWLEDGED", "RESOLVED"]
_RECENT_ALERT_COOLDOWN_SECONDS = 30


class UrgentAlertCreate(BaseModel):
    """Optional metadata supplied when confirming an urgent alert.

    Any volunteer_id or venue_id supplied here is validated strictly against the
    authenticated principal and never trusted as an authorization source.
    """

    note: Optional[str] = Field(default=None, max_length=500)
    venue_id: Optional[str] = Field(default=None, max_length=160)
    volunteer_id: Optional[str] = Field(default=None, max_length=160)

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


def _records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid urgent alerts response.",
        )
    return [row for row in value if isinstance(row, dict)]


async def _db(
    path: str,
    *,
    method: str = "GET",
    params: dict[str, str | list[str]] | None = None,
    payload: object | None = None,
    prefer: str | None = None,
) -> object:
    try:
        return await run_in_threadpool(
            supabase_request,
            path,
            method=method,
            params=params,
            payload=payload,
            prefer=prefer,
        )
    except SupabaseRestError as error:
        if error.status_code == 409 or error.error_code == "23505":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An urgent alert from you is already pending committee acknowledgement.",
            ) from error
        raise HTTPException(
            status_code=error.status_code,
            detail=error.detail,
        ) from error


async def _venue_name(venue_id: str) -> str:
    try:
        rows = _records(
            await _db(
                "venues",
                params={"select": "id,name", "id": f"eq.{venue_id}", "limit": "1"},
            )
        )
        if rows and isinstance(rows[0].get("name"), str) and rows[0]["name"].strip():
            return rows[0]["name"].strip()
    except HTTPException:
        pass
    return venue_id


async def _resolve_user_name(role: str, venue_id: str, user_id: str) -> str | None:
    try:
        rows = _records(
            await _db(
                "rpc/list_crowdsentinel_users",
                method="POST",
                payload={"p_role": role, "p_venue_id": venue_id},
            )
        )
        for row in rows:
            if str(row.get("user_id") or "") == user_id:
                full_name = row.get("full_name")
                if isinstance(full_name, str) and full_name.strip():
                    return full_name.strip()
    except HTTPException:
        pass
    return None


async def _resolve_volunteer_context(
    principal: AuthenticatedPrincipal,
) -> tuple[str | None, str | None]:
    zone_id = principal.zone_id
    assignment = principal.assignment
    if zone_id and assignment:
        return zone_id, assignment
    try:
        rows = _records(
            await _db(
                "volunteer_status",
                params={
                    "select": "zone_id,assignment",
                    "volunteer_id": f"eq.{principal.user_id}",
                    "venue_id": f"eq.{principal.venue_id}",
                    "limit": "1",
                },
            )
        )
        if rows:
            row = rows[0]
            if not zone_id and isinstance(row.get("zone_id"), str) and row["zone_id"].strip():
                zone_id = row["zone_id"].strip()
            if not assignment and isinstance(row.get("assignment"), str) and row["assignment"].strip():
                assignment = row["assignment"].strip()
    except HTTPException:
        pass
    return zone_id, assignment


def _enrich_alert(row: dict[str, object], venue_name: str) -> dict[str, object]:
    enriched = dict(row)
    enriched["venue_name"] = venue_name
    return enriched


def _parse_iso_timestamp(raw: object) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


@router.get("")
async def list_urgent_alerts(
    venue_id: Optional[str] = None,
    alert_status: Optional[AlertStatus] = Query(default=None, alias="status"),
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    """List urgent alerts for the authenticated user's authorised venue."""
    if venue_id is not None and venue_id.strip() and venue_id.strip() != principal.venue_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to view urgent alerts for another venue.",
        )

    params: dict[str, str | list[str]] = {
        "select": "*",
        "venue_id": f"eq.{principal.venue_id}",
        "order": "created_at.desc",
        "limit": "100",
    }
    if principal.role == "volunteer":
        params["volunteer_id"] = f"eq.{principal.user_id}"
    if alert_status is not None:
        params["status"] = f"eq.{alert_status}"

    rows = _records(await _db("urgent_alerts", params=params))
    v_name = await _venue_name(principal.venue_id)
    alerts = [_enrich_alert(row, v_name) for row in rows]
    pending_count = sum(1 for row in alerts if row.get("status") == "PENDING")

    return {
        "venue_id": principal.venue_id,
        "venue_name": v_name,
        "pending_count": pending_count,
        "alerts": alerts,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_urgent_alert(
    payload: UrgentAlertCreate = Body(default_factory=UrgentAlertCreate),
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, object]:
    """Create a human-reported urgent alert from an authenticated volunteer."""
    if principal.role != "volunteer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authenticated volunteers can send urgent alerts.",
        )
    if payload.venue_id is not None and payload.venue_id.strip() and payload.venue_id.strip() != principal.venue_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to send urgent alerts for another venue.",
        )
    if payload.volunteer_id is not None and payload.volunteer_id.strip() and payload.volunteer_id.strip() != principal.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Volunteer identity does not match the authenticated account.",
        )

    existing_pending = _records(
        await _db(
            "urgent_alerts",
            params={
                "select": "id,status,created_at",
                "volunteer_id": f"eq.{principal.user_id}",
                "venue_id": f"eq.{principal.venue_id}",
                "status": "eq.PENDING",
                "limit": "1",
            },
        )
    )
    if existing_pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An urgent alert from you is already pending committee acknowledgement.",
        )

    recent_alerts = _records(
        await _db(
            "urgent_alerts",
            params={
                "select": "id,created_at",
                "volunteer_id": f"eq.{principal.user_id}",
                "venue_id": f"eq.{principal.venue_id}",
                "order": "created_at.desc",
                "limit": "1",
            },
        )
    )
    if recent_alerts:
        last_ts = _parse_iso_timestamp(recent_alerts[0].get("created_at"))
        if last_ts is not None:
            elapsed = (datetime.now(timezone.utc) - last_ts).total_seconds()
            if 0 <= elapsed < _RECENT_ALERT_COOLDOWN_SECONDS:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="An urgent alert was sent very recently. Please wait briefly before sending another.",
                )

    v_name = await _venue_name(principal.venue_id)
    volunteer_name = (
        await _resolve_user_name("volunteer", principal.venue_id, principal.user_id)
        or f"Volunteer ({principal.user_id[:8]})"
    )
    zone_id, assignment = await _resolve_volunteer_context(principal)

    inserted = _records(
        await _db(
            "urgent_alerts",
            method="POST",
            payload={
                "venue_id": principal.venue_id,
                "volunteer_id": principal.user_id,
                "volunteer_name": volunteer_name,
                "zone_id": zone_id,
                "assignment": assignment,
                "note": payload.note,
                "status": "PENDING",
            },
            prefer="return=representation",
        )
    )
    if not inserted:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Urgent alert could not be recorded.",
        )
    return _enrich_alert(inserted[0], v_name)


@router.post("/{alert_id}/acknowledge")
async def acknowledge_urgent_alert(
    alert_id: UUID,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> dict[str, object]:
    """Acknowledge a pending urgent alert as an authorised committee official."""
    rows = _records(
        await _db(
            "urgent_alerts",
            params={"select": "*", "id": f"eq.{alert_id}", "limit": "1"},
        )
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Urgent alert not found.",
        )
    alert = rows[0]
    if alert.get("venue_id") != principal.venue_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to acknowledge alerts for another venue.",
        )

    v_name = await _venue_name(principal.venue_id)
    current_status = alert.get("status")
    if current_status == "RESOLVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This urgent alert has already been resolved.",
        )
    if current_status == "ACKNOWLEDGED":
        return _enrich_alert(alert, v_name)

    committee_name = (
        await _resolve_user_name("committee", principal.venue_id, principal.user_id)
        or f"Committee ({principal.user_id[:8]})"
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    updated = _records(
        await _db(
            "urgent_alerts",
            method="PATCH",
            params={
                "id": f"eq.{alert_id}",
                "venue_id": f"eq.{principal.venue_id}",
                "status": "eq.PENDING",
            },
            payload={
                "status": "ACKNOWLEDGED",
                "acknowledged_by": principal.user_id,
                "acknowledged_by_name": committee_name,
                "acknowledged_at": now_iso,
            },
            prefer="return=representation",
        )
    )
    if updated:
        return _enrich_alert(updated[0], v_name)

    refetched = _records(
        await _db(
            "urgent_alerts",
            params={"select": "*", "id": f"eq.{alert_id}", "limit": "1"},
        )
    )
    if refetched:
        latest = refetched[0]
        if latest.get("venue_id") != principal.venue_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to acknowledge alerts for another venue.",
            )
        if latest.get("status") == "RESOLVED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This urgent alert has already been resolved.",
            )
        return _enrich_alert(latest, v_name)
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Urgent alert not found.",
    )


@router.post("/{alert_id}/resolve")
async def resolve_urgent_alert(
    alert_id: UUID,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> dict[str, object]:
    """Resolve an urgent alert for the committee official's authorised venue."""
    rows = _records(
        await _db(
            "urgent_alerts",
            params={"select": "*", "id": f"eq.{alert_id}", "limit": "1"},
        )
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Urgent alert not found.",
        )
    alert = rows[0]
    if alert.get("venue_id") != principal.venue_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to resolve alerts for another venue.",
        )

    v_name = await _venue_name(principal.venue_id)
    if alert.get("status") == "RESOLVED":
        return _enrich_alert(alert, v_name)

    committee_name = (
        await _resolve_user_name("committee", principal.venue_id, principal.user_id)
        or f"Committee ({principal.user_id[:8]})"
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    patch_payload: dict[str, object] = {
        "status": "RESOLVED",
        "resolved_by": principal.user_id,
        "resolved_by_name": committee_name,
        "resolved_at": now_iso,
    }
    if not alert.get("acknowledged_at"):
        patch_payload["acknowledged_by"] = principal.user_id
        patch_payload["acknowledged_by_name"] = committee_name
        patch_payload["acknowledged_at"] = now_iso

    updated = _records(
        await _db(
            "urgent_alerts",
            method="PATCH",
            params={"id": f"eq.{alert_id}", "venue_id": f"eq.{principal.venue_id}"},
            payload=patch_payload,
            prefer="return=representation",
        )
    )
    if updated:
        return _enrich_alert(updated[0], v_name)
    return _enrich_alert(alert, v_name)

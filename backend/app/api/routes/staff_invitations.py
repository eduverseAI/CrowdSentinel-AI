import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import (
    AuthenticatedPrincipal,
    VerifiedEmailPrincipal,
    require_authenticated_user,
    require_verified_email_user,
)
from app.api.supabase_rest import supabase_request

router = APIRouter(prefix="/auth", tags=["staff invitations"])
INVITATION_TTL = timedelta(hours=24)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvitationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class InvitationRedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=32, max_length=128)
    full_name: str = Field(min_length=2, max_length=100)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Enter your full name.")
        return normalized


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid invitation response.",
        )
    return [record for record in value if isinstance(record, dict)]


def _create_invitation(
    *,
    email: str,
    role: Literal["committee", "volunteer"],
    venue_id: str,
    created_by: str,
    token: str,
    now: datetime,
) -> datetime:
    venues = _records(
        supabase_request(
            "venues",
            params={"select": "id", "id": f"eq.{venue_id}", "limit": "1"},
        )
    )
    if not any(venue.get("id") == venue_id for venue in venues):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The trusted venue assignment is not an active venue.",
        )

    expires_at = now + INVITATION_TTL
    created = _records(
        supabase_request(
            "staff_invitations",
            method="POST",
            params={"select": "email,role,venue_id,expires_at"},
            payload={
                "token_hash": _token_digest(token),
                "email": email,
                "role": role,
                "venue_id": venue_id,
                "invited_by": created_by,
                "expires_at": expires_at.isoformat(),
            },
            prefer="return=representation",
        )
    )
    if (
        len(created) != 1
        or created[0].get("email") != email
        or created[0].get("role") != role
        or created[0].get("venue_id") != venue_id
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not confirm the staff invitation.",
        )
    return expires_at


def _claim_invitation(token: str, now: datetime) -> dict[str, object]:
    records = _records(
        supabase_request(
            "staff_invitations",
            method="PATCH",
            params={
                "select": "email,role,venue_id",
                "token_hash": f"eq.{_token_digest(token)}",
                "redeemed_at": "is.null",
                "expires_at": f"gt.{now.isoformat()}",
            },
            payload={"redeemed_at": now.isoformat()},
            prefer="return=representation",
        )
    )
    if len(records) != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This invitation is invalid, expired, or has already been used.",
        )

    invitation = records[0]
    if (
        not isinstance(invitation.get("email"), str)
        or not EMAIL_PATTERN.fullmatch(str(invitation["email"]))
        or invitation.get("role") not in {"committee", "volunteer"}
        or not isinstance(invitation.get("venue_id"), str)
        or not invitation["venue_id"].strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The stored invitation is invalid.",
        )
    return invitation


def _admin_auth_configuration() -> tuple[str, str]:
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    parsed_url = urlparse(supabase_url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.netloc
        or parsed_url.path not in ("", "/")
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.query
        or parsed_url.fragment
        or not service_role_key
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backend Supabase administrative authentication is not configured.",
        )
    return supabase_url, service_role_key


def _admin_create_pending_invited_user(
    *,
    email: str,
    full_name: str,
    password: str,
) -> dict[str, object]:
    supabase_url, service_role_key = _admin_auth_configuration()

    payload = {
        "email": email,
        "password": password,
        "email_confirm": False,
        "user_metadata": {"full_name": full_name},
    }
    request = Request(
        f"{supabase_url}/auth/v1/admin/users",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        error.close()
        if error.code in {409, 422}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists or could not be registered.",
            ) from error
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase could not create the invited staff account.",
        ) from error
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The Supabase authentication service could not be reached.",
        ) from error

    if (
        not isinstance(result, dict)
        or not isinstance(result.get("id"), str)
        or not isinstance(result.get("email"), str)
        or result["email"].strip().lower() != email
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not confirm the pending invited account.",
        )
    return result


def _attach_invited_user(token: str, user_id: str) -> None:
    records = _records(
        supabase_request(
            "staff_invitations",
            method="PATCH",
            params={
                "select": "id",
                "token_hash": f"eq.{_token_digest(token)}",
                "redeemed_at": "not.is.null",
                "redeemed_user_id": "is.null",
            },
            payload={"redeemed_user_id": user_id},
            prefer="return=representation",
        )
    )
    if len(records) != 1:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase could not associate the pending account with its invitation.",
        )


def _admin_delete_pending_invited_user(user_id: str) -> None:
    supabase_url, service_role_key = _admin_auth_configuration()
    request = Request(
        f"{supabase_url}/auth/v1/admin/users/{user_id}",
        headers={
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Accept": "application/json",
        },
        method="DELETE",
    )
    try:
        with urlopen(request, timeout=12):
            return
    except HTTPError as error:
        error.close()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase could not clean up the unlinked pending account.",
        ) from error
    except (URLError, TimeoutError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The Supabase authentication service could not be reached for cleanup.",
        ) from error


def _claim_invitation_completion(
    principal: VerifiedEmailPrincipal,
    now: datetime,
    attempt_id: str,
) -> dict[str, object]:
    records = _records(
        supabase_request(
            "staff_invitations",
            method="PATCH",
            params={
                "select": "id,email,role,venue_id,completion_state,completion_attempt_id",
                "redeemed_user_id": f"eq.{principal.user_id}",
                "email": f"eq.{principal.email}",
                "redeemed_at": "not.is.null",
                "expires_at": f"gt.{now.isoformat()}",
                "completion_state": "eq.pending",
                "completed_at": "is.null",
            },
            payload={
                "completion_state": "processing",
                "completion_attempt_id": attempt_id,
                "completion_started_at": now.isoformat(),
            },
            prefer="return=representation",
        )
    )
    if len(records) != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "This invitation is invalid, expired, or already being "
                "completed."
            ),
        )

    invitation = records[0]
    if (
        not isinstance(invitation.get("id"), str)
        or not isinstance(invitation.get("email"), str)
        or str(invitation["email"]).strip().lower() != principal.email
        or invitation.get("role") not in {"committee", "volunteer"}
        or not isinstance(invitation.get("venue_id"), str)
        or not invitation["venue_id"].strip()
        or invitation.get("completion_state") != "processing"
        or invitation.get("completion_attempt_id") != attempt_id
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid invitation completion claim.",
        )
    return invitation


def _finalize_invitation_completion(
    *,
    invitation_id: str,
    user_id: str,
    attempt_id: str,
    now: datetime,
) -> None:
    records = _records(
        supabase_request(
            "staff_invitations",
            method="PATCH",
            params={
                "select": "id",
                "id": f"eq.{invitation_id}",
                "redeemed_user_id": f"eq.{user_id}",
                "completion_state": "eq.processing",
                "completion_attempt_id": f"eq.{attempt_id}",
                "completed_at": "is.null",
            },
            payload={
                "completion_state": "completed",
                "completed_at": now.isoformat(),
            },
            prefer="return=representation",
        )
    )
    if len(records) != 1:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Auth access may have been updated, but invitation completion "
                "could not be recorded. The invitation remains fail-closed; "
                "contact an administrator."
            ),
        )


def _admin_assign_invited_user_role(
    *,
    user_id: str,
    role: Literal["committee", "volunteer"],
    venue_id: str,
) -> None:
    supabase_url, service_role_key = _admin_auth_configuration()
    request = Request(
        f"{supabase_url}/auth/v1/admin/users/{user_id}",
        data=json.dumps(
            {"app_metadata": {"role": role, "venue_id": venue_id}}
        ).encode("utf-8"),
        headers={
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="PUT",
    )
    try:
        with urlopen(request, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        error.close()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase could not activate the verified invited account.",
        ) from error
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The Supabase authentication service could not be reached.",
        ) from error

    metadata = result.get("app_metadata") if isinstance(result, dict) else None
    if (
        not isinstance(result, dict)
        or result.get("id") != user_id
        or not isinstance(metadata, dict)
        or metadata.get("role") != role
        or metadata.get("venue_id") != venue_id
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase did not confirm the invited account's trusted access claims.",
        )


def _require_committee_venue(principal: AuthenticatedPrincipal) -> str:
    if principal.role != "committee":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only committee accounts can invite staff.",
        )
    return principal.venue_id


async def _issue_invitation(
    *,
    role: Literal["committee", "volunteer"],
    body: InvitationCreateRequest,
    principal: AuthenticatedPrincipal,
    response: Response,
) -> dict[str, str]:
    venue_id = _require_committee_venue(principal)
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires_at = await run_in_threadpool(
        _create_invitation,
        email=body.email,
        role=role,
        venue_id=venue_id,
        created_by=principal.user_id,
        token=token,
        now=now,
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "email": body.email,
        "role": role,
        "venue_id": venue_id,
        "token": token,
        "expires_at": expires_at.isoformat(),
    }


@router.post("/invitations/volunteer", status_code=status.HTTP_201_CREATED)
async def invite_volunteer(
    body: InvitationCreateRequest,
    response: Response,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, str]:
    return await _issue_invitation(
        role="volunteer",
        body=body,
        principal=principal,
        response=response,
    )


@router.post("/invitations/committee", status_code=status.HTTP_201_CREATED)
async def invite_committee(
    body: InvitationCreateRequest,
    response: Response,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
) -> dict[str, str]:
    return await _issue_invitation(
        role="committee",
        body=body,
        principal=principal,
        response=response,
    )


@router.post("/invitations/redeem", status_code=status.HTTP_202_ACCEPTED)
async def redeem_invitation(
    body: InvitationRedeemRequest,
    response: Response,
) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    invitation = await run_in_threadpool(
        _claim_invitation,
        body.token,
        now,
    )
    user = await run_in_threadpool(
        _admin_create_pending_invited_user,
        email=str(invitation["email"]),
        full_name=body.full_name,
        password=secrets.token_urlsafe(48),
    )
    try:
        await run_in_threadpool(
            _attach_invited_user,
            body.token,
            str(user["id"]),
        )
    except HTTPException as attach_error:
        try:
            await run_in_threadpool(
                _admin_delete_pending_invited_user,
                str(user["id"]),
            )
        except HTTPException as cleanup_error:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "The pending account could not be linked or cleaned up. "
                    "Contact an administrator before retrying."
                ),
            ) from cleanup_error
        raise attach_error
    response.headers["Cache-Control"] = "no-store"
    return {
        "email": str(invitation["email"]),
        "message": "Verify this email address to finish setting up your staff account.",
    }


@router.post("/invitations/complete")
async def complete_invitation(
    response: Response,
    principal: VerifiedEmailPrincipal = Depends(require_verified_email_user),
) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    attempt_id = str(uuid4())
    try:
        invitation = await run_in_threadpool(
            _claim_invitation_completion,
            principal,
            now,
            attempt_id,
        )
    except HTTPException as error:
        if error.status_code == status.HTTP_400_BAD_REQUEST:
            raise
        raise HTTPException(
            status_code=error.status_code,
            detail=(
                "The completion claim could not be confirmed. It may be "
                "locked; do not retry and contact an administrator."
            ),
        ) from error

    try:
        await run_in_threadpool(
            _admin_assign_invited_user_role,
            user_id=principal.user_id,
            role=invitation["role"],
            venue_id=str(invitation["venue_id"]),
        )
    except HTTPException as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=(
                "Invitation completion is locked after an Auth update attempt. "
                "Do not retry; contact an administrator for review."
            ),
        ) from error

    try:
        await run_in_threadpool(
            _finalize_invitation_completion,
            invitation_id=str(invitation["id"]),
            user_id=principal.user_id,
            attempt_id=attempt_id,
            now=datetime.now(timezone.utc),
        )
    except HTTPException as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Auth access may have been updated, but invitation completion "
                "could not be recorded. The invitation remains fail-closed; "
                "contact an administrator."
            ),
        ) from error

    response.headers["Cache-Control"] = "no-store"
    return {
        "role": str(invitation["role"]),
        "venue_id": str(invitation["venue_id"]),
        "message": "Your verified staff account is ready.",
    }

import ipaddress
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Request as FastAPIRequest, status
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/auth", tags=["development authentication"])

DEMO_VENUE_ID = "demo-riverfront-stadium"


class CommitteeSignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Enter your full name.")
        return normalized

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


def _is_enabled() -> bool:
    return os.environ.get("ALLOW_DEMO_COMMITTEE_SIGNUP", "").strip().lower() == "true"


def _is_local_request(request: FastAPIRequest) -> bool:
    client_host = request.client.host if request.client else ""
    try:
        if not ipaddress.ip_address(client_host).is_loopback:
            return False
    except ValueError:
        return False

    origin = request.headers.get("origin")
    if origin is None:
        return True

    parsed_origin = urlparse(origin)
    if (
        parsed_origin.scheme != "http"
        or parsed_origin.username is not None
        or parsed_origin.password is not None
        or parsed_origin.path not in {"", "/"}
        or parsed_origin.query
        or parsed_origin.fragment
    ):
        return False

    hostname = parsed_origin.hostname
    if not hostname:
        return False
    if hostname.lower() == "localhost":
        return True

    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _admin_create_user(
    *,
    supabase_url: str,
    service_role_key: str,
    full_name: str,
    email: str,
    password: str,
) -> dict[str, object]:
    base_url = supabase_url.rstrip("/")
    parsed_url = urlparse(base_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The backend Supabase URL is not configured correctly.",
        )

    payload = {
        "email": email,
        "password": password,
        "email_confirm": True,
        "user_metadata": {"full_name": full_name},
        "app_metadata": {
            "role": "committee",
            "venue_id": DEMO_VENUE_ID,
        },
    }
    request = Request(
        f"{base_url}/auth/v1/admin/users",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Content-Type": "application/json",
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
            detail="Supabase could not create the demo committee account.",
        ) from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The Supabase authentication service could not be reached.",
        ) from error

    if not isinstance(result, dict) or not isinstance(result.get("id"), str):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid account-creation response.",
        )

    return result


@router.post("/demo-committee-signup", status_code=status.HTTP_201_CREATED)
def create_demo_committee_account(
    body: CommitteeSignupRequest,
    request: FastAPIRequest,
) -> dict[str, str]:
    if not _is_enabled():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo committee registration is disabled on this backend.",
        )
    if not _is_local_request(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo committee registration is available only to local development clients.",
        )

    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    service_role_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_role_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Demo committee registration requires SUPABASE_URL and "
                "SUPABASE_SERVICE_ROLE_KEY in the backend environment."
            ),
        )

    created_user = _admin_create_user(
        supabase_url=supabase_url,
        service_role_key=service_role_key,
        full_name=body.full_name.strip(),
        email=body.email.strip(),
        password=body.password,
    )

    return {
        "user_id": str(created_user["id"]),
        "email": body.email.strip(),
        "role": "committee",
        "venue_id": DEMO_VENUE_ID,
        "message": "Demo committee account created. Sign in with your new credentials.",
    }

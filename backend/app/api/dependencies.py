
import json
import logging
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


class CommitteePrincipal(BaseModel):
    user_id: str
    venue_id: str


class AuthenticatedPrincipal(BaseModel):
    user_id: str
    role: str
    venue_id: str
    zone_id: str | None = None
    assignment: str | None = None
    assigned_committee_id: str | None = None


class VerifiedEmailPrincipal(BaseModel):
    user_id: str
    email: str


def _supabase_user_for_token(access_token: str) -> dict[str, object]:
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")

    # Use a publishable key (or legacy anon key) for the Auth API.
    auth_api_key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
        or os.environ.get("SUPABASE_ANON_KEY", "").strip()
    )

    parsed_url = urlparse(supabase_url)

    if (
        parsed_url.scheme != "https"
        or not parsed_url.netloc
        or parsed_url.path not in ("", "/")
        or not auth_api_key
    ):
        logger.error(
            "Backend Supabase Auth configuration is incomplete or invalid."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backend Supabase authentication is not configured.",
        )

    request = Request(
        f"{supabase_url}/auth/v1/user",
        headers={
            "apikey": auth_api_key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
        method="GET",
    )

    try:
        with urlopen(request, timeout=8) as response:
            user = json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        try:
            error_body = error.read(2048).decode(
                "utf-8", errors="replace"
            )
        finally:
            error.close()

        # Diagnostic only: never log the access token or API key.
        logger.error(
            "Supabase Auth returned HTTP %s: %s",
            error.code,
            error_body[:500],
        )

        if error.code in {401, 403}:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="The Supabase session is invalid or expired.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from error

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication service is temporarily unavailable.",
        ) from error

    except (URLError, TimeoutError) as error:
        logger.error(
            "Supabase Auth network request failed: %s",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase could not be reached to validate the current session.",
        ) from error

    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        logger.error(
            "Supabase Auth returned an invalid JSON response."
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid session response.",
        ) from error

    if not isinstance(user, dict) or not isinstance(user.get("id"), str):
        logger.error("Supabase Auth returned an unexpected user response.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid session response.",
        )

    return user


async def require_verified_email_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> VerifiedEmailPrincipal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Verify your invitation email to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await run_in_threadpool(
        _supabase_user_for_token,
        credentials.credentials,
    )
    email = user.get("email")
    if (
        not isinstance(email, str)
        or not email.strip()
        or not isinstance(user.get("email_confirmed_at"), str)
        or not user["email_confirmed_at"].strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verify the invited email address before continuing.",
        )

    return VerifiedEmailPrincipal(
        user_id=str(user["id"]),
        email=email.strip().lower(),
    )


async def require_authenticated_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> AuthenticatedPrincipal:

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in with a CrowdSentinel account to use this feature.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await run_in_threadpool(
        _supabase_user_for_token,
        credentials.credentials,
    )

    app_metadata = user.get("app_metadata")

    role = (
        app_metadata.get("role")
        if isinstance(app_metadata, dict)
        else None
    )

    # Only trusted app_metadata is used for authorization.
    if role not in {"committee", "volunteer"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have a trusted CrowdSentinel role.",
        )

    def metadata_value(name: str) -> str | None:
        value = (
            app_metadata.get(name)
            if isinstance(app_metadata, dict)
            else None
        )
        return (
            value.strip()
            if isinstance(value, str) and value.strip()
            else None
        )

    venue_id = metadata_value("venue_id")
    if venue_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has no trusted venue assignment.",
        )

    return AuthenticatedPrincipal(
        user_id=str(user["id"]),
        role=role,
        venue_id=venue_id,
        zone_id=metadata_value("zone_id"),
        assignment=metadata_value("assignment"),
        assigned_committee_id=metadata_value("assigned_committee_id"),
    )


async def require_committee_user(
    principal: AuthenticatedPrincipal = Depends(
        require_authenticated_user
    ),
) -> CommitteePrincipal:

    if principal.role != "committee":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature is available to venue committee accounts only.",
        )

    return CommitteePrincipal(
        user_id=principal.user_id,
        venue_id=principal.venue_id,
    )

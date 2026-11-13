import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from fastapi import HTTPException, status


def supabase_request(
    path: str,
    *,
    method: str = "GET",
    params: dict[str, str | list[str]] | None = None,
    payload: object | None = None,
    prefer: str | None = None,
) -> object:
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    service_role_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    parsed_url = urlparse(supabase_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc or not service_role_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Backend Supabase data access is not configured. Set SUPABASE_URL "
                "and SUPABASE_SERVICE_ROLE_KEY on the backend."
            ),
        )

    query = urlencode(params or {}, doseq=True)
    url = f"{supabase_url}/rest/v1/{path.lstrip('/')}"
    if query:
        url = f"{url}?{query}"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer

    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=12) as response:
            body = response.read()
    except HTTPError as error:
        error_body = error.read(2048).decode("utf-8", errors="replace")
        error.close()
        if error.code == 404:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "CrowdSentinel synchronization schema is not installed. "
                    "Apply the backend/migrations SQL files in numeric order."
                ),
            ) from error
        if error.code in {401, 403}:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase rejected the backend data-service credentials.",
            ) from error
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Supabase data request failed (HTTP {error.code}): {error_body}",
        ) from error
    except (URLError, TimeoutError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Supabase data service could not be reached.",
        ) from error

    if not body:
        return []
    try:
        return json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid data response.",
        ) from error

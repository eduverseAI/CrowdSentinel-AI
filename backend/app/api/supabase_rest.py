import json
import logging
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

_ERROR_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_MISSING_COLUMN_PATTERN = re.compile(
    r"column\s+['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?"
    r"(?:\s+of\s+relation\s+['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?)?",
    re.IGNORECASE,
)


class SupabaseRestError(HTTPException):
    def __init__(
        self,
        *,
        status_code: int,
        detail: str,
        upstream_status_code: int,
        resource: str,
        error_code: str | None,
        diagnosis: str,
    ) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.upstream_status_code = upstream_status_code
        self.resource = resource
        self.error_code = error_code
        self.diagnosis = diagnosis


def _resource_label(path: str) -> str:
    resource_path = path.split("?", 1)[0].strip("/")
    segments = [segment for segment in resource_path.split("/") if segment]
    if not segments:
        return "unknown"
    if (
        segments[0] == "rpc"
        and len(segments) > 1
        and _IDENTIFIER_PATTERN.fullmatch(segments[1])
    ):
        return f"rpc/{segments[1]}"
    if _IDENTIFIER_PATTERN.fullmatch(segments[0]):
        return segments[0]
    return "unknown"


def _error_payload(body: str) -> dict[str, object]:
    try:
        value = json.loads(body)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _error_code(payload: dict[str, object]) -> str | None:
    value = payload.get("code")
    if isinstance(value, str) and _ERROR_CODE_PATTERN.fullmatch(value):
        return value
    return None


def _missing_column_detail(payload: dict[str, object]) -> str | None:
    for field in ("message", "details"):
        value = payload.get(field)
        if not isinstance(value, str):
            continue
        match = _MISSING_COLUMN_PATTERN.search(value)
        if match:
            column, relation = match.groups()
            if relation:
                return f"column {column!r} on relation {relation!r}"
            return f"column {column!r}"
    return None


def _http_error_diagnosis(
    status_code: int,
    payload: dict[str, object],
) -> str:
    code = _error_code(payload)
    if code in {"PGRST205", "42P01"}:
        return "missing table or view"
    if code in {"PGRST204", "42703"}:
        detail = _missing_column_detail(payload)
        return f"missing {detail}" if detail else "missing column"
    if code in {"PGRST202", "42883"}:
        return "missing RPC/function"
    if status_code != 404:
        return "Supabase REST request failed"
    return "resource not found; Supabase did not identify the resource type"


def _log_http_error(
    *,
    method: str,
    resource: str,
    status_code: int,
    payload: dict[str, object],
    diagnosis: str,
) -> None:
    code = _error_code(payload) or "unavailable"
    logger.warning(
        "Supabase REST request failed: method=%s resource=%s "
        "http_status=%s error_code=%s diagnosis=%s",
        method,
        resource,
        status_code,
        code,
        diagnosis,
    )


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
        payload = _error_payload(error_body)
        resource = _resource_label(path)
        diagnosis = _http_error_diagnosis(error.code, payload)
        _log_http_error(
            method=method,
            resource=resource,
            status_code=error.code,
            payload=payload,
            diagnosis=diagnosis,
        )
        if error.code == 404:
            raise SupabaseRestError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Supabase REST request for {method} resource "
                    f"'{resource}' returned HTTP 404: {diagnosis} "
                    f"(Supabase error code: {_error_code(payload) or 'unavailable'})."
                ),
                upstream_status_code=error.code,
                resource=resource,
                error_code=_error_code(payload),
                diagnosis=diagnosis,
            ) from error
        if error.code in {401, 403}:
            raise SupabaseRestError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase rejected the backend data-service credentials.",
                upstream_status_code=error.code,
                resource=resource,
                error_code=_error_code(payload),
                diagnosis=diagnosis,
            ) from error
        raise SupabaseRestError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                f"Supabase data request failed (HTTP {error.code}) "
                f"for resource '{resource}': {diagnosis} "
                f"(Supabase error code: {_error_code(payload) or 'unavailable'})."
            ),
            upstream_status_code=error.code,
            resource=resource,
            error_code=_error_code(payload),
            diagnosis=diagnosis,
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

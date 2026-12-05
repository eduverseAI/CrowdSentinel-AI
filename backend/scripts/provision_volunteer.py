import argparse
import base64
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from dotenv import dotenv_values

DEMO_VENUE_ID = "demo-riverfront-stadium"
BACKEND_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


class ProvisioningError(ValueError):
    pass


def _is_service_role_key(value: str) -> bool:
    if value.startswith("sb_secret_"):
        secret = value[len("sb_secret_") :]
        return re.fullmatch(r"[A-Za-z0-9_-]{20,}", secret) is not None

    parts = value.split(".")
    if len(parts) != 3 or not parts[1]:
        return False
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (ValueError, json.JSONDecodeError):
        return False
    return isinstance(payload, dict) and payload.get("role") == "service_role"


def _validate_user_id(value: str) -> str:
    try:
        return str(UUID(value.strip()))
    except (AttributeError, ValueError) as error:
        raise ProvisioningError("The target account ID must be a valid UUID.") from error


def _load_backend_credentials(env_path: Path) -> tuple[str, str]:
    if not env_path.is_file():
        raise ProvisioningError(
            f"Backend environment file not found: {env_path}. "
            "Create backend/.env from backend/.env.example."
        )

    values = dotenv_values(env_path)
    supabase_url = values.get("SUPABASE_URL")
    service_role_key = values.get("SUPABASE_SERVICE_ROLE_KEY")
    if not isinstance(supabase_url, str) or not supabase_url.strip():
        raise ProvisioningError("SUPABASE_URL is missing from backend/.env.")
    if not isinstance(service_role_key, str) or not service_role_key.strip():
        raise ProvisioningError(
            "SUPABASE_SERVICE_ROLE_KEY is missing from backend/.env."
        )

    supabase_url = supabase_url.strip().rstrip("/")
    parsed_url = urlparse(supabase_url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
        or not parsed_url.hostname.lower().endswith(".supabase.co")
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.path
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise ProvisioningError(
            "SUPABASE_URL must be an HTTPS Supabase project URL without a path or credentials."
        )

    service_role_key = service_role_key.strip()
    normalized_key = service_role_key.lower()
    if (
        normalized_key.startswith("your-")
        or "placeholder" in normalized_key
        or not _is_service_role_key(service_role_key)
    ):
        raise ProvisioningError(
            "SUPABASE_SERVICE_ROLE_KEY must be a Supabase secret API key or "
            "a service-role JWT; no update was made."
        )
    return supabase_url, service_role_key


def _field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _preflight(client: Any, user_id: str) -> dict[str, Any]:
    response = client.auth.admin.get_user_by_id(user_id)
    user = _field(response, "user")
    found_id = _field(user, "id")
    if not isinstance(found_id, str) or found_id.lower() != user_id:
        raise ProvisioningError(
            "Supabase did not return the exact requested account; no update was made."
        )

    existing_metadata = _field(user, "app_metadata")
    if existing_metadata is None:
        existing_metadata = {}
    if not isinstance(existing_metadata, dict):
        raise ProvisioningError(
            "The target account has invalid app_metadata; no update was made."
        )
    if existing_metadata.get("role") in {"committee", "volunteer"}:
        raise ProvisioningError(
            "The target account already has an authorised CrowdSentinel role; "
            "no update was made."
        )

    venue_response = (
        client.table("venues")
        .select("id,is_demo")
        .eq("id", DEMO_VENUE_ID)
        .limit(1)
        .execute()
    )
    venues = _field(venue_response, "data")
    if (
        not isinstance(venues, list)
        or len(venues) != 1
        or _field(venues[0], "id") != DEMO_VENUE_ID
        or _field(venues[0], "is_demo") is not True
    ):
        raise ProvisioningError(
            f"Approved demo venue {DEMO_VENUE_ID!r} was not found; no update was made."
        )

    return existing_metadata


def provision_volunteer(client: Any, user_id: str, *, apply: bool) -> dict[str, Any]:
    normalized_user_id = _validate_user_id(user_id)
    existing_metadata = _preflight(client, normalized_user_id)
    updated_metadata = {
        **existing_metadata,
        "role": "volunteer",
        "venue_id": DEMO_VENUE_ID,
    }

    if not apply:
        return updated_metadata

    response = client.auth.admin.update_user_by_id(
        normalized_user_id,
        {"app_metadata": updated_metadata},
    )
    updated_user = _field(response, "user")
    if (
        _field(updated_user, "id") is None
        or str(_field(updated_user, "id")).lower() != normalized_user_id
    ):
        raise ProvisioningError(
            "Supabase did not confirm the requested account update."
        )

    confirmed_metadata = _field(updated_user, "app_metadata")
    if (
        not isinstance(confirmed_metadata, dict)
        or confirmed_metadata.get("role") != "volunteer"
        or confirmed_metadata.get("venue_id") != DEMO_VENUE_ID
        or any(
            confirmed_metadata.get(key) != value
            for key, value in existing_metadata.items()
            if key not in {"role", "venue_id"}
        )
    ):
        raise ProvisioningError(
            "Supabase returned unexpected app_metadata after the update."
        )
    return confirmed_metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Provision one existing account as a volunteer for the approved "
            "demo venue. Without --apply, this only performs preflight checks."
        )
    )
    parser.add_argument("user_id", help="UUID of the existing Supabase account")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="apply the metadata update after all preflight checks pass",
    )
    parser.add_argument(
        "--confirm-user-id",
        help="repeat the account UUID to confirm an --apply operation",
    )
    args = parser.parse_args(argv)

    try:
        user_id = _validate_user_id(args.user_id)
        if args.apply and args.confirm_user_id != user_id:
            raise ProvisioningError(
                "For --apply, --confirm-user-id must exactly match the target UUID."
            )
        if not args.apply and args.confirm_user_id is not None:
            raise ProvisioningError("--confirm-user-id can only be used with --apply.")

        supabase_url, service_role_key = _load_backend_credentials(BACKEND_ENV_PATH)
        from supabase import create_client

        client = create_client(supabase_url, service_role_key)
        metadata = provision_volunteer(client, user_id, apply=args.apply)
    except ProvisioningError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"ERROR: Supabase provisioning failed ({type(error).__name__}): {error}",
            file=sys.stderr,
        )
        return 1

    if args.apply:
        print(
            f"SUCCESS: Account {user_id} is provisioned as volunteer at "
            f"{DEMO_VENUE_ID}. Existing app_metadata fields were preserved."
        )
    else:
        print(
            f"PRE-FLIGHT PASSED: Account {user_id} exists and venue "
            f"{DEMO_VENUE_ID} is approved. No changes were made. "
            "Review the target, then rerun with --apply and --confirm-user-id."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

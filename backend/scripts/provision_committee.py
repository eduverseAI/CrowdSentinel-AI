import argparse
import re
import sys
from typing import Any

from scripts.provision_volunteer import (
    BACKEND_ENV_PATH,
    ProvisioningError,
    _load_backend_credentials,
    _validate_user_id,
)


def _validate_venue_id(value: str) -> str:
    normalized = value.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", normalized):
        raise ProvisioningError("The venue ID has an invalid format.")
    return normalized


def _field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def provision_first_committee(
    client: Any,
    user_id: str,
    venue_id: str,
    *,
    apply: bool,
) -> dict[str, Any]:
    normalized_user_id = _validate_user_id(user_id)
    normalized_venue_id = _validate_venue_id(venue_id)
    response = client.auth.admin.get_user_by_id(normalized_user_id)
    user = _field(response, "user")
    if str(_field(user, "id")).lower() != normalized_user_id:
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
            "The target account already has an authorised CrowdSentinel role; no update was made."
        )

    venue_response = (
        client.table("venues")
        .select("id")
        .eq("id", normalized_venue_id)
        .limit(1)
        .execute()
    )
    venues = _field(venue_response, "data")
    if (
        not isinstance(venues, list)
        or len(venues) != 1
        or _field(venues[0], "id") != normalized_venue_id
    ):
        raise ProvisioningError(
            "The target venue was not found; no update was made."
        )

    updated_metadata = {
        **existing_metadata,
        "role": "committee",
        "venue_id": normalized_venue_id,
    }
    if not apply:
        return updated_metadata

    update_response = client.auth.admin.update_user_by_id(
        normalized_user_id,
        {"app_metadata": updated_metadata},
    )
    updated_user = _field(update_response, "user")
    confirmed_metadata = _field(updated_user, "app_metadata")
    if (
        str(_field(updated_user, "id")).lower() != normalized_user_id
        or not isinstance(confirmed_metadata, dict)
        or confirmed_metadata.get("role") != "committee"
        or confirmed_metadata.get("venue_id") != normalized_venue_id
        or any(
            confirmed_metadata.get(key) != value
            for key, value in existing_metadata.items()
            if key not in {"role", "venue_id"}
        )
    ):
        raise ProvisioningError(
            "Supabase did not confirm the requested committee assignment."
        )
    return confirmed_metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Assign an existing Supabase Auth user as the first committee "
            "account for a verified venue. Without --apply, no changes are made."
        )
    )
    parser.add_argument("user_id", help="UUID of the Auth user created by an operator")
    parser.add_argument("--venue-id", required=True, help="existing venue ID")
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
        venue_id = _validate_venue_id(args.venue_id)
        if args.apply and args.confirm_user_id != user_id:
            raise ProvisioningError(
                "For --apply, --confirm-user-id must exactly match the target UUID."
            )
        if not args.apply and args.confirm_user_id is not None:
            raise ProvisioningError("--confirm-user-id can only be used with --apply.")

        supabase_url, service_role_key = _load_backend_credentials(BACKEND_ENV_PATH)
        from supabase import create_client

        client = create_client(supabase_url, service_role_key)
        provision_first_committee(client, user_id, venue_id, apply=args.apply)
    except ProvisioningError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"ERROR: Supabase provisioning failed ({type(error).__name__}).",
            file=sys.stderr,
        )
        return 1

    action = "SUCCESS" if args.apply else "PRE-FLIGHT PASSED"
    suffix = "Committee access assigned." if args.apply else "No changes were made."
    print(f"{action}: {suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

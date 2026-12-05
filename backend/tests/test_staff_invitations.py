import asyncio
import hashlib
import io
import json
import threading
import unittest
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException, Response
from pydantic import ValidationError

from app.main import app
from app.api.dependencies import (
    AuthenticatedPrincipal,
    VerifiedEmailPrincipal,
    _supabase_user_for_token,
    require_authenticated_user,
    require_committee_user,
    require_verified_email_user,
)
from app.api.routes.staff_invitations import (
    INVITATION_TTL,
    InvitationCreateRequest,
    InvitationRedeemRequest,
    _admin_assign_invited_user_role,
    _admin_create_pending_invited_user,
    _attach_invited_user,
    _claim_invitation,
    _claim_invitation_completion,
    _create_invitation,
    complete_invitation,
    invite_committee,
    invite_volunteer,
    redeem_invitation,
)

USER_ID = "0088d6a0-4d07-4c75-9b87-1d3bb2d8e6e3"
VENUE_ID = "north-venue"
TOKEN = "a-secure-test-invitation-token-that-is-long-enough"


class MockCompletionStore:
    def __init__(
        self,
        *,
        expires_at: datetime | None = None,
        claim_barrier: threading.Barrier | None = None,
    ) -> None:
        self.invitation_id = "invitation-id"
        self.user_id = USER_ID
        self.email = "invite@example.com"
        self.role = "committee"
        self.venue_id = VENUE_ID
        self.expires_at = expires_at or (
            datetime.now(timezone.utc) + timedelta(hours=1)
        )
        self.state = "pending"
        self.attempt_id: str | None = None
        self.started_at: str | None = None
        self.completed_at: str | None = None
        self.auth_metadata: dict[str, str] = {}
        self.admin_calls: list[tuple[str, str, str]] = []
        self.fail_auth_update = False
        self.fail_finalization = False
        self.claim_barrier = claim_barrier
        self.lock = threading.Lock()

    def request(
        self,
        resource: str,
        *,
        method: str = "GET",
        params: dict[str, str | list[str]] | None = None,
        payload: object | None = None,
        **_: object,
    ) -> list[dict[str, object]]:
        if resource != "staff_invitations" or method != "PATCH":
            raise AssertionError("Unexpected mocked invitation database request.")
        if not isinstance(params, dict) or not isinstance(payload, dict):
            raise AssertionError("Invitation requests require params and payload.")

        if payload.get("completion_state") == "processing":
            if self.claim_barrier is not None:
                self.claim_barrier.wait(timeout=5)
            now = datetime.fromisoformat(str(params["expires_at"]).split("gt.", 1)[1])
            with self.lock:
                if (
                    self.state != "pending"
                    or params.get("completion_state") != "eq.pending"
                    or params.get("completed_at") != "is.null"
                    or params.get("redeemed_at") != "not.is.null"
                    or params.get("redeemed_user_id") != f"eq.{self.user_id}"
                    or params.get("email") != f"eq.{self.email}"
                    or self.expires_at <= now
                ):
                    return []
                self.state = "processing"
                self.attempt_id = str(payload["completion_attempt_id"])
                self.started_at = str(payload["completion_started_at"])
                return [{
                    "id": self.invitation_id,
                    "email": self.email,
                    "role": self.role,
                    "venue_id": self.venue_id,
                    "completion_state": self.state,
                    "completion_attempt_id": self.attempt_id,
                }]

        if payload.get("completion_state") == "completed":
            with self.lock:
                if self.fail_finalization or (
                    self.state != "processing"
                    or params.get("id") != f"eq.{self.invitation_id}"
                    or params.get("redeemed_user_id") != f"eq.{self.user_id}"
                    or params.get("completion_state") != "eq.processing"
                    or params.get("completion_attempt_id")
                    != f"eq.{self.attempt_id}"
                    or params.get("completed_at") != "is.null"
                ):
                    return []
                self.state = "completed"
                self.completed_at = str(payload["completed_at"])
                return [{"id": self.invitation_id}]

        raise AssertionError("Unexpected invitation completion state transition.")

    def assign_auth_metadata(
        self,
        *,
        user_id: str,
        role: str,
        venue_id: str,
    ) -> None:
        with self.lock:
            self.admin_calls.append((user_id, role, venue_id))
            if self.fail_auth_update:
                raise HTTPException(
                    status_code=502,
                    detail="Mock Auth update failure.",
                )
            self.auth_metadata = {"role": role, "venue_id": venue_id}


async def dispatch(method: str, path: str) -> int:
    messages: list[dict[str, object]] = []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 43210),
        "server": ("127.0.0.1", 8000),
    }

    request_sent = False

    async def receive() -> dict[str, object]:
        nonlocal request_sent
        if request_sent:
            return {"type": "http.disconnect"}
        request_sent = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        messages.append(message)

    await app(scope, receive, send)
    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    return int(start["status"])


class StaffInvitationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.committee = AuthenticatedPrincipal(
            user_id=USER_ID,
            role="committee",
            venue_id=VENUE_ID,
        )
        self.volunteer = AuthenticatedPrincipal(
            user_id="volunteer-id",
            role="volunteer",
            venue_id=VENUE_ID,
        )

    def _complete_with_store(
        self,
        store: MockCompletionStore,
        principal: VerifiedEmailPrincipal | None = None,
    ) -> dict[str, str]:
        verified_principal = principal or VerifiedEmailPrincipal(
            user_id=USER_ID,
            email="invite@example.com",
        )
        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            side_effect=store.request,
        ), patch(
            "app.api.routes.staff_invitations._admin_assign_invited_user_role",
            side_effect=store.assign_auth_metadata,
        ):
            return asyncio.run(
                complete_invitation(Response(), verified_principal)
            )

    def test_create_invitation_uses_server_role_and_trusted_venue(self) -> None:
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        calls: list[tuple[str, dict[str, object]]] = []

        def fake_supabase_request(resource: str, **kwargs: object) -> object:
            calls.append((resource, kwargs))
            if resource == "venues":
                return [{"id": VENUE_ID}]
            return [{
                "email": "new.volunteer@example.com",
                "role": "volunteer",
                "venue_id": VENUE_ID,
                "expires_at": (now + INVITATION_TTL).isoformat(),
            }]

        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            side_effect=fake_supabase_request,
        ):
            expires_at = _create_invitation(
                email="new.volunteer@example.com",
                role="volunteer",
                venue_id=VENUE_ID,
                created_by=USER_ID,
                token=TOKEN,
                now=now,
            )

        self.assertEqual(expires_at, now + INVITATION_TTL)
        insert = calls[1][1]
        payload = insert["payload"]
        self.assertEqual(payload["role"], "volunteer")
        self.assertEqual(payload["venue_id"], VENUE_ID)
        self.assertEqual(payload["invited_by"], USER_ID)
        self.assertEqual(
            payload["token_hash"],
            hashlib.sha256(TOKEN.encode("utf-8")).hexdigest(),
        )
        self.assertNotEqual(payload["token_hash"], TOKEN)

    def test_browser_cannot_submit_role_or_venue_fields(self) -> None:
        with self.assertRaises(ValidationError):
            InvitationCreateRequest.model_validate(
                {
                    "email": "person@example.com",
                    "role": "committee",
                    "venue_id": "attacker-venue",
                }
            )

    def test_volunteer_cannot_issue_committee_invitation(self) -> None:
        async def run() -> None:
            with self.assertRaises(HTTPException) as raised:
                await invite_committee(
                    InvitationCreateRequest(email="person@example.com"),
                    Response(),
                    principal=self.volunteer,
                )
            self.assertEqual(raised.exception.status_code, 403)

        asyncio.run(run())

    def test_redemption_creates_pending_account_and_attaches_it_to_invitation(self) -> None:
        async def run_database_operation(function: object, *args: object, **kwargs: object) -> object:
            return function(*args, **kwargs)

        body = InvitationRedeemRequest(
            token=TOKEN,
            full_name="Invited Volunteer",
        )
        invitation = {
            "email": "invite@example.com",
            "role": "volunteer",
            "venue_id": VENUE_ID,
        }
        created_user = {"id": USER_ID}
        with patch(
            "app.api.routes.staff_invitations.run_in_threadpool",
            new=AsyncMock(side_effect=run_database_operation),
        ), patch(
            "app.api.routes.staff_invitations._claim_invitation",
            return_value=invitation,
        ), patch(
            "app.api.routes.staff_invitations._admin_create_pending_invited_user",
            return_value=created_user,
        ) as create_user, patch(
            "app.api.routes.staff_invitations._attach_invited_user",
        ) as attach_user:
            response = asyncio.run(redeem_invitation(body, Response()))

        self.assertEqual(response["email"], "invite@example.com")
        self.assertNotIn("role", response)
        self.assertNotIn("venue_id", response)
        create_user.assert_called_once_with(
            email="invite@example.com",
            full_name="Invited Volunteer",
            password=create_user.call_args.kwargs["password"],
        )
        self.assertGreaterEqual(len(create_user.call_args.kwargs["password"]), 32)
        attach_user.assert_called_once_with(TOKEN, USER_ID)

    def test_failed_invitation_attachment_cleans_up_pending_auth_user(self) -> None:
        async def run_database_operation(function: object, *args: object, **kwargs: object) -> object:
            return function(*args, **kwargs)

        body = InvitationRedeemRequest(token=TOKEN, full_name="Invited Volunteer")
        with patch(
            "app.api.routes.staff_invitations.run_in_threadpool",
            new=AsyncMock(side_effect=run_database_operation),
        ), patch(
            "app.api.routes.staff_invitations._claim_invitation",
            return_value={
                "email": "invite@example.com",
                "role": "volunteer",
                "venue_id": VENUE_ID,
            },
        ), patch(
            "app.api.routes.staff_invitations._admin_create_pending_invited_user",
            return_value={"id": USER_ID, "email": "invite@example.com"},
        ), patch(
            "app.api.routes.staff_invitations._attach_invited_user",
            side_effect=HTTPException(status_code=502, detail="database failure"),
        ), patch(
            "app.api.routes.staff_invitations._admin_delete_pending_invited_user",
        ) as delete_user:
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(redeem_invitation(body, Response()))

        self.assertEqual(raised.exception.detail, "database failure")
        delete_user.assert_called_once_with(USER_ID)

    def test_invalid_or_expired_invitation_is_rejected_atomically(self) -> None:
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            return_value=[],
        ) as request:
            with self.assertRaises(HTTPException) as raised:
                _claim_invitation(TOKEN, now)

        self.assertEqual(raised.exception.status_code, 400)
        args, kwargs = request.call_args
        self.assertEqual(args[0], "staff_invitations")
        self.assertEqual(kwargs["method"], "PATCH")
        self.assertEqual(kwargs["params"]["redeemed_at"], "is.null")
        self.assertEqual(
            kwargs["params"]["expires_at"],
            f"gt.{now.isoformat()}",
        )
        self.assertEqual(
            kwargs["params"]["token_hash"],
            f"eq.{hashlib.sha256(TOKEN.encode('utf-8')).hexdigest()}",
        )
        self.assertNotIn(TOKEN, str(kwargs["params"]))

    def test_pending_user_attachment_uses_only_the_redeemed_invitation(self) -> None:
        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            return_value=[{"id": "invitation-id"}],
        ) as request:
            _attach_invited_user(TOKEN, USER_ID)

        args, kwargs = request.call_args
        self.assertEqual(args[0], "staff_invitations")
        self.assertEqual(kwargs["method"], "PATCH")
        self.assertEqual(
            kwargs["params"]["token_hash"],
            f"eq.{hashlib.sha256(TOKEN.encode('utf-8')).hexdigest()}",
        )
        self.assertEqual(kwargs["params"]["redeemed_at"], "not.is.null")
        self.assertEqual(kwargs["params"]["redeemed_user_id"], "is.null")
        self.assertEqual(kwargs["payload"], {"redeemed_user_id": USER_ID})
        self.assertNotIn(TOKEN, str(kwargs["params"]))

    def test_admin_creation_keeps_pending_account_unconfirmed_and_unassigned(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self) -> bytes:
                return ('{"id":"' + USER_ID + '","email":"invite@example.com"}').encode("utf-8")

        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch(
            "app.api.routes.staff_invitations.urlopen",
            return_value=FakeResponse(),
        ) as open_url:
            user = _admin_create_pending_invited_user(
                email="invite@example.com",
                full_name="Invited Staff",
                password="long-enough-test-password",
            )

        request = open_url.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(user["id"], USER_ID)
        self.assertFalse(payload["email_confirm"])
        self.assertNotIn("app_metadata", payload)
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer test-key",
        )

    def test_admin_role_assignment_uses_only_the_invitation_claims(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self) -> bytes:
                return (
                    '{"id":"'
                    + USER_ID
                    + '","app_metadata":{"role":"committee","venue_id":"'
                    + VENUE_ID
                    + '"}}'
                ).encode("utf-8")

        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch(
            "app.api.routes.staff_invitations.urlopen",
            return_value=FakeResponse(),
        ) as open_url:
            _admin_assign_invited_user_role(
                user_id=USER_ID,
                role="committee",
                venue_id=VENUE_ID,
            )

        request = open_url.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.method, "PUT")
        self.assertEqual(payload["app_metadata"], {
            "role": "committee",
            "venue_id": VENUE_ID,
        })

    def test_completion_claim_requires_matching_user_and_verified_email(self) -> None:
        store = MockCompletionStore()
        principal = VerifiedEmailPrincipal(
            user_id=USER_ID,
            email="different@example.com",
        )
        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            side_effect=store.request,
        ), patch(
            "app.api.routes.staff_invitations._admin_assign_invited_user_role",
            side_effect=store.assign_auth_metadata,
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(complete_invitation(Response(), principal))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(store.state, "pending")
        self.assertEqual(store.admin_calls, [])

        wrong_user = VerifiedEmailPrincipal(
            user_id="another-user-id",
            email="invite@example.com",
        )
        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            side_effect=store.request,
        ), patch(
            "app.api.routes.staff_invitations._admin_assign_invited_user_role",
            side_effect=store.assign_auth_metadata,
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(complete_invitation(Response(), wrong_user))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(store.admin_calls, [])

    def test_successful_completion_is_one_time(self) -> None:
        store = MockCompletionStore()
        response = self._complete_with_store(store)
        self.assertEqual(response["role"], "committee")
        self.assertEqual(response["venue_id"], VENUE_ID)
        self.assertEqual(store.state, "completed")
        self.assertEqual(
            store.auth_metadata,
            {"role": "committee", "venue_id": VENUE_ID},
        )
        self.assertEqual(store.admin_calls, [(USER_ID, "committee", VENUE_ID)])

    def test_repeated_completion_after_success_is_rejected(self) -> None:
        store = MockCompletionStore()
        self._complete_with_store(store)

        with self.assertRaises(HTTPException) as raised:
            self._complete_with_store(store)

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(store.state, "completed")
        self.assertEqual(len(store.admin_calls), 1)

    def test_completion_replay_cannot_restore_revoked_role(self) -> None:
        store = MockCompletionStore()
        self._complete_with_store(store)
        store.auth_metadata = {}

        with self.assertRaises(HTTPException):
            self._complete_with_store(store)

        self.assertEqual(store.auth_metadata, {})
        self.assertEqual(len(store.admin_calls), 1)

    def test_completion_replay_cannot_restore_previous_venue(self) -> None:
        store = MockCompletionStore()
        self._complete_with_store(store)
        store.auth_metadata = {"role": "committee", "venue_id": "new-venue"}

        with self.assertRaises(HTTPException):
            self._complete_with_store(store)

        self.assertEqual(
            store.auth_metadata,
            {"role": "committee", "venue_id": "new-venue"},
        )
        self.assertEqual(len(store.admin_calls), 1)

    def test_mocked_concurrent_completions_allow_only_one_winner(self) -> None:
        # This lock models an atomic conditional PATCH; it is not PostgreSQL.
        store = MockCompletionStore(claim_barrier=threading.Barrier(2))

        async def complete_twice() -> list[object]:
            with patch(
                "app.api.routes.staff_invitations.supabase_request",
                side_effect=store.request,
            ), patch(
                "app.api.routes.staff_invitations._admin_assign_invited_user_role",
                side_effect=store.assign_auth_metadata,
            ):
                return await asyncio.gather(
                    complete_invitation(Response(), VerifiedEmailPrincipal(
                        user_id=USER_ID,
                        email=store.email,
                    )),
                    complete_invitation(Response(), VerifiedEmailPrincipal(
                        user_id=USER_ID,
                        email=store.email,
                    )),
                    return_exceptions=True,
                )

        results = asyncio.run(complete_twice())
        self.assertEqual(sum(isinstance(result, dict) for result in results), 1)
        failures = [
            result for result in results if isinstance(result, HTTPException)
        ]
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].status_code, 400)
        self.assertEqual(store.state, "completed")
        self.assertEqual(len(store.admin_calls), 1)

    def test_expired_invitation_cannot_start_completion(self) -> None:
        store = MockCompletionStore(
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
        )

        with self.assertRaises(HTTPException) as raised:
            self._complete_with_store(store)

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(store.state, "pending")
        self.assertEqual(store.admin_calls, [])

    def test_auth_update_failure_leaves_completion_locked(self) -> None:
        store = MockCompletionStore()
        store.fail_auth_update = True

        with self.assertRaises(HTTPException):
            self._complete_with_store(store)

        self.assertEqual(store.state, "processing")
        store.fail_auth_update = False
        with self.assertRaises(HTTPException):
            self._complete_with_store(store)
        self.assertEqual(store.admin_calls, [(USER_ID, "committee", VENUE_ID)])
        self.assertEqual(store.auth_metadata, {})

    def test_finalization_failure_does_not_reapply_auth_metadata_on_retry(self) -> None:
        store = MockCompletionStore()
        store.fail_finalization = True

        with self.assertRaises(HTTPException) as raised:
            self._complete_with_store(store)

        self.assertEqual(raised.exception.status_code, 502)
        self.assertEqual(store.state, "processing")
        self.assertEqual(
            store.auth_metadata,
            {"role": "committee", "venue_id": VENUE_ID},
        )

        store.fail_finalization = False
        with self.assertRaises(HTTPException):
            self._complete_with_store(store)
        self.assertEqual(len(store.admin_calls), 1)
        self.assertEqual(store.state, "processing")

    def test_retry_after_interrupted_processing_is_fail_closed(self) -> None:
        store = MockCompletionStore()
        attempt_id = "11111111-1111-4111-8111-111111111111"
        with patch(
            "app.api.routes.staff_invitations.supabase_request",
            side_effect=store.request,
        ):
            claimed = _claim_invitation_completion(
                VerifiedEmailPrincipal(
                    user_id=USER_ID,
                    email=store.email,
                ),
                datetime.now(timezone.utc),
                attempt_id,
            )

        self.assertEqual(claimed["completion_state"], "processing")
        with self.assertRaises(HTTPException):
            self._complete_with_store(store)
        self.assertEqual(store.admin_calls, [])
        self.assertEqual(store.state, "processing")

    def test_existing_trusted_staff_claims_are_accepted(self) -> None:
        user = {
            "id": USER_ID,
            "app_metadata": {
                "role": "committee",
                "venue_id": VENUE_ID,
            },
        }
        with patch(
            "app.api.dependencies.run_in_threadpool",
            new=AsyncMock(return_value=user),
        ):
            principal = asyncio.run(
                require_authenticated_user(
                    type(
                        "Credentials",
                        (),
                        {"scheme": "Bearer", "credentials": "valid-token"},
                    )()
                )
            )

        self.assertEqual(principal.role, "committee")
        self.assertEqual(principal.venue_id, VENUE_ID)

    def test_unassigned_accounts_and_invalid_roles_are_rejected(self) -> None:
        for app_metadata in (
            {"role": "volunteer"},
            {"role": "visitor", "venue_id": VENUE_ID},
        ):
            with self.subTest(app_metadata=app_metadata), patch(
                "app.api.dependencies.run_in_threadpool",
                new=AsyncMock(
                    return_value={"id": USER_ID, "app_metadata": app_metadata}
                ),
            ):
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(
                        require_authenticated_user(
                            type(
                                "Credentials",
                                (),
                                {
                                    "scheme": "Bearer",
                                    "credentials": "valid-token",
                                },
                            )()
                        )
                    )
                self.assertEqual(raised.exception.status_code, 403)

    def test_missing_credentials_are_rejected(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(require_authenticated_user(None))

        self.assertEqual(raised.exception.status_code, 401)

    def test_verified_email_dependency_rejects_unconfirmed_accounts(self) -> None:
        credentials = type(
            "Credentials",
            (),
            {"scheme": "Bearer", "credentials": "valid-token"},
        )()
        with patch(
            "app.api.dependencies.run_in_threadpool",
            new=AsyncMock(
                return_value={
                    "id": USER_ID,
                    "email": "invite@example.com",
                }
            ),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_verified_email_user(credentials))

        self.assertEqual(raised.exception.status_code, 403)

    def test_verified_email_dependency_returns_normalized_verified_email(self) -> None:
        credentials = type(
            "Credentials",
            (),
            {"scheme": "Bearer", "credentials": "valid-token"},
        )()
        with patch(
            "app.api.dependencies.run_in_threadpool",
            new=AsyncMock(
                return_value={
                    "id": USER_ID,
                    "email": "Invite@Example.com",
                    "email_confirmed_at": "2026-01-01T00:00:00Z",
                }
            ),
        ):
            principal = asyncio.run(require_verified_email_user(credentials))

        self.assertEqual(principal.user_id, USER_ID)
        self.assertEqual(principal.email, "invite@example.com")

    def test_expired_supabase_session_is_rejected(self) -> None:
        expired_session = HTTPError(
            "https://example.supabase.co/auth/v1/user",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b"{}"),
        )
        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_ANON_KEY": "test-key",
            },
        ), patch(
            "app.api.dependencies.urlopen",
            side_effect=expired_session,
        ):
            with self.assertRaises(HTTPException) as raised:
                _supabase_user_for_token("expired-token")

        self.assertEqual(raised.exception.status_code, 401)

    def test_unauthenticated_requests_cannot_access_staff_endpoints(self) -> None:
        for path in (
            "/video-analyses",
            "/sync/committee",
            "/communication/tasks",
        ):
            with self.subTest(path=path):
                self.assertEqual(asyncio.run(dispatch("GET", path)), 401)

    def test_public_api_routes_remain_available_without_login(self) -> None:
        self.assertEqual(asyncio.run(dispatch("GET", "/")), 200)
        self.assertEqual(asyncio.run(dispatch("GET", "/health")), 200)

    def test_volunteer_cannot_use_committee_dependency(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(require_committee_user(self.volunteer))

        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

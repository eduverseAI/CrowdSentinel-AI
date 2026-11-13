import json
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request

from app.api.routes.demo_signup import (
    DEMO_VENUE_ID,
    CommitteeSignupRequest,
    _admin_create_user,
    create_demo_committee_account,
)


def build_request(
    client_host: str = "127.0.0.1",
    origin: str = "http://localhost:5173",
) -> Request:
    headers = [(b"origin", origin.encode("ascii"))] if origin else []
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/auth/demo-committee-signup",
            "raw_path": b"/auth/demo-committee-signup",
            "query_string": b"",
            "headers": headers,
            "client": (client_host, 43210),
            "server": ("127.0.0.1", 8000),
        }
    )


class DemoCommitteeSignupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.body = CommitteeSignupRequest(
            full_name="  Demo Committee  ",
            email="  DEMO@example.com ",
            password="not-a-real-password",
        )

    def test_registration_is_rejected_when_backend_flag_is_disabled(self) -> None:
        with patch.dict(os.environ, {"ALLOW_DEMO_COMMITTEE_SIGNUP": "false"}):
            with self.assertRaises(HTTPException) as raised:
                create_demo_committee_account(self.body, build_request())

        self.assertEqual(raised.exception.status_code, 403)

    def test_registration_is_rejected_for_non_local_client(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ALLOW_DEMO_COMMITTEE_SIGNUP": "true",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch("app.api.routes.demo_signup._admin_create_user") as admin_create:
            with self.assertRaises(HTTPException) as raised:
                create_demo_committee_account(
                    self.body,
                    build_request(client_host="203.0.113.10"),
                )

        self.assertEqual(raised.exception.status_code, 403)
        admin_create.assert_not_called()

    def test_local_frontend_origin_accepts_vite_custom_port(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ALLOW_DEMO_COMMITTEE_SIGNUP": "true",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch(
            "app.api.routes.demo_signup._admin_create_user",
            return_value={"id": "test-user-id"},
        ) as admin_create:
            response = create_demo_committee_account(
                self.body,
                build_request(origin="http://127.0.0.1:5176"),
            )

        self.assertEqual(response["role"], "committee")
        admin_create.assert_called_once()

    def test_non_local_origin_is_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ALLOW_DEMO_COMMITTEE_SIGNUP": "true",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch("app.api.routes.demo_signup._admin_create_user") as admin_create:
            with self.assertRaises(HTTPException) as raised:
                create_demo_committee_account(
                    self.body,
                    build_request(origin="https://attacker.example"),
                )

        self.assertEqual(raised.exception.status_code, 403)
        admin_create.assert_not_called()

    def test_local_registration_assigns_trusted_role_and_demo_venue(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ALLOW_DEMO_COMMITTEE_SIGNUP": "true",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            },
        ), patch(
            "app.api.routes.demo_signup._admin_create_user",
            return_value={"id": "test-user-id"},
        ) as admin_create:
            response = create_demo_committee_account(self.body, build_request())

        admin_create.assert_called_once_with(
            supabase_url="https://example.supabase.co",
            service_role_key="test-key",
            full_name="Demo Committee",
            email="demo@example.com",
            password="not-a-real-password",
        )
        self.assertEqual(response["role"], "committee")
        self.assertEqual(response["venue_id"], DEMO_VENUE_ID)
        self.assertEqual(response["user_id"], "test-user-id")

    def test_backend_requires_admin_configuration(self) -> None:
        with patch.dict(
            os.environ,
            {"ALLOW_DEMO_COMMITTEE_SIGNUP": "true"},
            clear=True,
        ), patch("app.api.routes.demo_signup._admin_create_user") as admin_create:
            with self.assertRaises(HTTPException) as raised:
                create_demo_committee_account(self.body, build_request())

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", raised.exception.detail)
        admin_create.assert_not_called()

    def test_admin_request_sets_role_and_venue_in_trusted_metadata(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self) -> bytes:
                return b'{"id":"test-user-id"}'

        with patch("app.api.routes.demo_signup.urlopen", return_value=FakeResponse()) as open_url:
            created = _admin_create_user(
                supabase_url="https://example.supabase.co/",
                service_role_key="test-key",
                full_name="Demo Committee",
                email="demo@example.com",
                password="not-a-real-password",
            )

        admin_request = open_url.call_args.args[0]
        payload = json.loads(admin_request.data.decode("utf-8"))
        self.assertEqual(created["id"], "test-user-id")
        self.assertEqual(
            payload["app_metadata"],
            {"role": "committee", "venue_id": DEMO_VENUE_ID},
        )
        self.assertEqual(payload["email_confirm"], True)
        self.assertEqual(
            admin_request.get_header("Authorization"),
            "Bearer test-key",
        )


if __name__ == "__main__":
    unittest.main()

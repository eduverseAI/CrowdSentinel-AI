import asyncio
import unittest

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.main import LOCAL_DEV_ORIGIN_REGEX, app, parse_cors_origins


async def send_request(
    method: str,
    path: str,
    origin: str,
    requested_method: str | None = None,
    requested_headers: str | None = None,
    target_app=app,
) -> dict[bytes, bytes]:
    headers = [(b"origin", origin.encode("ascii"))]
    if requested_method:
        headers.append(
            (b"access-control-request-method", requested_method.encode("ascii"))
        )
    if requested_headers:
        headers.append(
            (b"access-control-request-headers", requested_headers.encode("ascii"))
        )

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 43210),
        "server": ("127.0.0.1", 8000),
    }
    messages = []
    request_sent = False

    async def receive() -> dict[str, object]:
        nonlocal request_sent
        if request_sent:
            return {"type": "http.disconnect"}
        request_sent = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        messages.append(message)

    await target_app(scope, receive, send)
    return dict(messages[0]["headers"])


class CorsTests(unittest.TestCase):
    def test_local_vite_origins_can_preflight_invitation_redemption(self) -> None:
        for origin in (
            "http://127.0.0.1:5176",
            "http://localhost:5176",
            "http://127.0.0.1:5180",
        ):
            with self.subTest(origin=origin):
                headers = asyncio.run(
                    send_request(
                        "OPTIONS",
                        "/auth/invitations/redeem",
                        origin,
                        requested_method="POST",
                        requested_headers="content-type,authorization",
                    )
                )
                self.assertEqual(headers[b"access-control-allow-origin"], origin.encode())
                self.assertIn(b"POST", headers[b"access-control-allow-methods"])
                self.assertIn(
                    b"content-type",
                    headers[b"access-control-allow-headers"].lower(),
                )
                self.assertIn(
                    b"authorization",
                    headers[b"access-control-allow-headers"].lower(),
                )
                self.assertNotIn(b"access-control-allow-credentials", headers)

    def test_local_frontend_can_read_health_endpoint(self) -> None:
        headers = asyncio.run(
            send_request("GET", "/health", "http://127.0.0.1:5176")
        )
        self.assertEqual(
            headers[b"access-control-allow-origin"],
            b"http://127.0.0.1:5176",
        )

    def test_external_origin_is_not_allowed(self) -> None:
        headers = asyncio.run(
            send_request(
                "OPTIONS",
                "/auth/invitations/redeem",
                "https://example.com",
                requested_method="POST",
                requested_headers="content-type",
            )
        )
        self.assertNotIn(b"access-control-allow-origin", headers)

    def _build_cors_test_app(self, cors_origins_raw: str | None) -> FastAPI:
        test_app = FastAPI()
        test_app.add_middleware(
            CORSMiddleware,
            allow_origins=parse_cors_origins(cors_origins_raw),
            allow_origin_regex=LOCAL_DEV_ORIGIN_REGEX,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )

        @test_app.get("/health")
        def _health() -> dict[str, str]:
            return {"status": "ok"}

        return test_app

    def test_single_configured_vercel_origin_is_allowed_with_localhost(self) -> None:
        test_app = self._build_cors_test_app("https://your-project.vercel.app")
        vercel_headers = asyncio.run(
            send_request(
                "OPTIONS",
                "/health",
                "https://your-project.vercel.app",
                requested_method="GET",
                requested_headers="authorization,content-type",
                target_app=test_app,
            )
        )
        self.assertEqual(
            vercel_headers[b"access-control-allow-origin"],
            b"https://your-project.vercel.app",
        )
        self.assertNotIn(b"access-control-allow-credentials", vercel_headers)

        local_headers = asyncio.run(
            send_request(
                "GET",
                "/health",
                "http://localhost:5173",
                target_app=test_app,
            )
        )
        self.assertEqual(
            local_headers[b"access-control-allow-origin"],
            b"http://localhost:5173",
        )

    def test_multiple_origins_whitespace_and_empty_entries(self) -> None:
        raw = " , https://your-project.vercel.app/ , , https://your-custom-domain.com , https://your-project.vercel.app "
        parsed = parse_cors_origins(raw)
        self.assertEqual(
            parsed,
            ["https://your-project.vercel.app", "https://your-custom-domain.com"],
        )

        test_app = self._build_cors_test_app(raw)
        custom_headers = asyncio.run(
            send_request(
                "GET",
                "/health",
                "https://your-custom-domain.com",
                target_app=test_app,
            )
        )
        self.assertEqual(
            custom_headers[b"access-control-allow-origin"],
            b"https://your-custom-domain.com",
        )

        rejected_headers = asyncio.run(
            send_request(
                "GET",
                "/health",
                "https://unconfigured-site.example",
                target_app=test_app,
            )
        )
        self.assertNotIn(b"access-control-allow-origin", rejected_headers)

    def test_wildcard_or_invalid_cors_origins_raise_value_error(self) -> None:
        for bad in (
            "*",
            "https://*.vercel.app",
            "ftp://example.com",
            "https://example.com/path",
            "not-a-url",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_cors_origins(bad)

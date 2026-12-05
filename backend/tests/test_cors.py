import asyncio
import unittest

from app.main import app


async def send_request(
    method: str,
    path: str,
    origin: str,
    requested_method: str | None = None,
    requested_headers: str | None = None,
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

    await app(scope, receive, send)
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

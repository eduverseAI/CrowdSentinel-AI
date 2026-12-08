"""Tests for GET and HEAD probes on root and health endpoints."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from app.main import app


class HealthProbeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_root_get_returns_expected_json(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "name": "CrowdSentinel API",
                "version": app.version,
                "message": "Research and demonstration foundation API",
            },
        )

    def test_root_head_returns_200_with_empty_body(self) -> None:
        response = self.client.head("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")

    def test_health_get_returns_ok_json(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_head_returns_200_with_empty_body(self) -> None:
        response = self.client.head("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")

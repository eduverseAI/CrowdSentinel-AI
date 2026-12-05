"""Tests for the Public Help Centre API (Stage 7 - Genuine Gemini Assistant)."""

import asyncio
import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app.api.routes.public_help as public_help_module
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_rate_limit():
    """Reset rate limit store before each test."""
    public_help_module._request_counts.clear()
    yield
    public_help_module._request_counts.clear()


class _FakeApiError(Exception):
    def __init__(self, code: int, message: str = "API error"):
        super().__init__(message)
        self.code = code


class TestPublicHelpAPI:
    """Tests for the /public/help endpoints."""

    def test_health_check_never_exposes_key(self):
        response = client.get("/public/help/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "gemini_configured" in data
        assert "gemini_model_configured" in data
        assert "gemini_api_key" not in data

    def test_chat_empty_message(self):
        response = client.post("/public/help/chat", json={"message": ""})
        assert response.status_code in (400, 422)

    def test_chat_whitespace_only_message(self):
        response = client.post("/public/help/chat", json={"message": "   \n\t  "})
        assert response.status_code == 400

    def test_chat_message_too_long(self):
        response = client.post("/public/help/chat", json={"message": "x" * 2001})
        assert response.status_code == 422

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_chat_gemini_success_crowdsentinel(self, mock_call_gemini):
        mock_call_gemini.return_value = "CrowdSentinel is a crowd awareness platform for event venues."
        response = client.post("/public/help/chat", json={"message": "What is CrowdSentinel?"})
        assert response.status_code == 200
        data = response.json()
        assert data["source"] == "gemini"
        assert "CrowdSentinel" in data["response"]
        mock_call_gemini.assert_called_once()

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_chat_gemini_with_history(self, mock_call_gemini):
        mock_call_gemini.return_value = "It uses YOLO11n on sampled frames."
        response = client.post(
            "/public/help/chat",
            json={
                "message": "How does it work?",
                "conversation_history": [
                    {"role": "user", "content": "What is CrowdSentinel?"},
                    {"role": "assistant", "content": "A crowd awareness platform."},
                ],
            },
        )
        assert response.status_code == 200
        assert response.json()["source"] == "gemini"
        assert len(mock_call_gemini.call_args[0][1]) == 2

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("google.genai.Client")
    def test_chat_gemini_history_validation(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = "Valid response."
        mock_client.models.generate_content.return_value = mock_response

        response = client.post(
            "/public/help/chat",
            json={
                "message": "Test",
                "conversation_history": [
                    {"role": "user", "content": "Valid"},
                    {"role": "assistant", "content": "Also valid"},
                    {"role": "invalid_role", "content": "Ignored"},
                    {"role": "user", "content": ""},
                ],
            },
        )
        assert response.status_code == 200
        contents = mock_client.models.generate_content.call_args[1]["contents"]
        assert len(contents) == 5
        assert contents[2].role == "user"
        assert contents[3].role == "model"

    @patch.dict(os.environ, {}, clear=True)
    @patch("app.api.routes.public_help.GEMINI_API_KEY", None)
    def test_missing_api_key_returns_503_not_faq(self):
        response = client.post("/public/help/chat", json={"message": "What is CrowdSentinel?"})
        assert response.status_code == 503
        assert "unavailable" in response.json()["detail"].lower()

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_gemini_400_returns_400(self, mock_call_gemini):
        mock_call_gemini.side_effect = _FakeApiError(400, "Bad request")
        response = client.post("/public/help/chat", json={"message": "Hello"})
        assert response.status_code == 400

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_gemini_401_and_403_return_503_without_leaking_key(self, mock_call_gemini):
        for code in (401, 403):
            mock_call_gemini.side_effect = _FakeApiError(code, "Invalid API key secret-xyz")
            response = client.post("/public/help/chat", json={"message": "Hello"})
            assert response.status_code == 503
            detail = response.json()["detail"]
            assert "secret-xyz" not in detail
            assert "test-key" not in detail

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_gemini_429_returns_429_single_call(self, mock_call_gemini):
        mock_call_gemini.side_effect = _FakeApiError(429, "Quota exceeded")
        response = client.post("/public/help/chat", json={"message": "Hello"})
        assert response.status_code == 429
        mock_call_gemini.assert_called_once()

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_gemini_500_returns_503(self, mock_call_gemini):
        mock_call_gemini.side_effect = _FakeApiError(500, "Internal server error")
        response = client.post("/public/help/chat", json={"message": "Hello"})
        assert response.status_code == 503

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_gemini_timeout_returns_504(self, mock_call_gemini):
        mock_call_gemini.side_effect = asyncio.TimeoutError("Request timeout")
        response = client.post("/public/help/chat", json={"message": "Hello"})
        assert response.status_code == 504

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_rate_limiting(self, mock_call_gemini):
        mock_call_gemini.return_value = "OK"
        for i in range(10):
            r = client.post("/public/help/chat", json={"message": f"Test {i}"})
            assert r.status_code == 200
        r = client.post("/public/help/chat", json={"message": "Test 11"})
        assert r.status_code == 429


class TestHelpCentreSystemInstruction:
    def test_system_instruction_safety_boundaries(self):
        from app.api.routes.public_help import SYSTEM_INSTRUCTION

        lower = SYSTEM_INSTRUCTION.lower()
        for phrase in (
            "crowdsentinel help centre assistant",
            "not a live emergency detection system",
            "not predict stampedes",
            "never invent venue status",
            "local emergency services",
        ):
            assert phrase in lower

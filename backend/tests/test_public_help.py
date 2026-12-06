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
    def __init__(self, code: int, message: str = "API error", status: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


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
    def test_chat_gemini_history_validation_and_system_instruction(self, mock_client_class):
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
        kwargs = mock_client.models.generate_content.call_args[1]
        contents = kwargs["contents"]
        config = kwargs["config"]
        assert config.system_instruction == public_help_module.SYSTEM_INSTRUCTION
        assert [c.role for c in contents] == ["user", "model", "user"]
        assert contents[0].parts[0].text == "Valid"
        assert contents[1].parts[0].text == "Also valid"
        assert contents[2].parts[0].text == "Test"

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("google.genai.Client")
    def test_first_message_skips_synthetic_welcome_message(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = "Hello! Ask away."
        mock_client.models.generate_content.return_value = mock_response

        response = client.post(
            "/public/help/chat",
            json={
                "message": "What is CrowdSentinel?",
                "conversation_history": [
                    {"role": "assistant", "content": "Welcome to the CrowdSentinel Help Centre."},
                ],
            },
        )
        assert response.status_code == 200
        contents = mock_client.models.generate_content.call_args[1]["contents"]
        assert [c.role for c in contents] == ["user"]
        assert contents[0].parts[0].text == "What is CrowdSentinel?"

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("google.genai.Client")
    def test_consecutive_same_role_and_retry_normalization(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = "Normalized reply."
        mock_client.models.generate_content.return_value = mock_response

        response = client.post(
            "/public/help/chat",
            json={
                "message": "Follow-up question",
                "conversation_history": [
                    {"role": "assistant", "content": "Ignored leading welcome"},
                    {"role": "user", "content": "First question"},
                    {"role": "user", "content": "Clarification"},
                    {"role": "assistant", "content": "First answer"},
                    {"role": "assistant", "content": "Extra detail"},
                    {"role": "user", "content": "Failed previous attempt"},
                ],
            },
        )
        assert response.status_code == 200
        contents = mock_client.models.generate_content.call_args[1]["contents"]
        assert [c.role for c in contents] == ["user", "model", "user"]
        assert "First question" in contents[0].parts[0].text
        assert "Clarification" in contents[0].parts[0].text
        assert "First answer" in contents[1].parts[0].text
        assert "Extra detail" in contents[1].parts[0].text
        assert "Failed previous attempt" in contents[2].parts[0].text
        assert "Follow-up question" in contents[2].parts[0].text

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("google.genai.Client")
    def test_empty_and_malformed_history_produces_single_user_turn(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = "OK."
        mock_client.models.generate_content.return_value = mock_response

        for bad_history in (None, [], [{}, {"role": "system", "content": "x"}, {"role": "user", "content": "   "}]):
            mock_client.models.generate_content.reset_mock()
            response = client.post(
                "/public/help/chat",
                json={"message": "Hello", "conversation_history": bad_history},
            )
            assert response.status_code == 200
            contents = mock_client.models.generate_content.call_args[1]["contents"]
            assert [c.role for c in contents] == ["user"]
            assert contents[0].parts[0].text == "Hello"

    @patch("app.api.routes.public_help.GEMINI_API_KEY", "test-key")
    @patch("app.api.routes.public_help._call_gemini", new_callable=AsyncMock)
    def test_provider_error_logging_redacts_secrets_and_truncates(self, mock_call_gemini, caplog):
        long_detail = (
            "Bad request with key=my_secret_value and AIzaSyDummySecretKey1234567890 "
            + ("x" * 250)
        )
        mock_call_gemini.side_effect = _FakeApiError(400, long_detail, status="INVALID_ARGUMENT")
        with caplog.at_level("WARNING", logger=public_help_module.logger.name):
            response = client.post("/public/help/chat", json={"message": "Private user prompt"})
        assert response.status_code == 400
        assert "AIzaSy" not in response.json()["detail"]
        log_output = "\n".join(r.getMessage() for r in caplog.records)
        assert "provider_status=INVALID_ARGUMENT" in log_output
        assert "AIzaSyDummySecretKey1234567890" not in log_output
        assert "my_secret_value" not in log_output
        assert "[REDACTED_KEY]" in log_output
        assert "key=[REDACTED]" in log_output
        assert "Private user prompt" not in log_output
        assert "..." in log_output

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

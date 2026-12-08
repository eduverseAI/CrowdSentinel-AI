"""Public Help Centre API routes (Phase 4E / Stage 7).

Provides:
- Public conversational AI chat endpoint powered by Google Gemini
- Safe input validation, rate limiting, and explicit error handling
"""

import asyncio
import logging
import os
import re
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/public/help", tags=["public help"])

# -----------------------------------------------------------
# Configuration
# -----------------------------------------------------------

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
_RAW_GEMINI_MODEL = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
GEMINI_MODEL = (
    DEFAULT_GEMINI_MODEL
    if not _RAW_GEMINI_MODEL or _RAW_GEMINI_MODEL.strip() in ("gemini-3.8-flash", "gemini-2.5-flash")
    else _RAW_GEMINI_MODEL.strip()
)

# Rate limiting: simple in-memory store (use Redis in production)
_request_counts: dict[str, list[float]] = {}
_RATE_LIMIT_WINDOW = 60  # seconds
_RATE_LIMIT_MAX = 10  # requests per window
_GEMINI_TIMEOUT_SECONDS = 25.0
_GEMINI_MAX_ATTEMPTS = 2
_GEMINI_RETRY_BACKOFF_SECONDS = 0.4


HELP_FAQS: list[dict[str, str]] = [
    {
        "question": "What is CrowdSentinel AI?",
        "answer": (
            "CrowdSentinel AI is a research and demonstration crowd-awareness platform for event venues. "
            "It combines sampled-frame video analytics, committee-reviewed public crowd status updates, "
            "environmental safety advisories, and public issue reporting."
        ),
    },
    {
        "question": "How does video analysis estimate crowd counts?",
        "answer": (
            "Video analysis uses YOLO11n object detection on frames sampled at 1 FPS to estimate observed person counts. "
            "Counts reflect visible people in sampled frames and are illustrative rather than certified total venue occupancy."
        ),
    },
    {
        "question": "Is CrowdSentinel a live emergency or stampede detection system?",
        "answer": (
            "No. CrowdSentinel is not a live emergency detection system, does not predict stampedes or panic, "
            "and does not make autonomous evacuation decisions. In any emergency, follow verified venue authorities "
            "and contact local emergency services directly."
        ),
    },
    {
        "question": "How does Public Crowd Status work?",
        "answer": (
            "Public Crowd Status displays updates that have been reviewed and approved by an authorised venue committee, "
            "rather than unverified real-time video feeds."
        ),
    },
    {
        "question": "How can visitors report a safety concern or pathway issue?",
        "answer": (
            "Visitors can submit observations anonymously through the Report an Issue page without creating an account. "
            "Committee members review verified reports and issue environmental advisories when needed."
        ),
    },
]


def _check_rate_limit(client_ip: str) -> bool:
    """Simple rate limiting by client IP."""
    now = time.time()
    if client_ip not in _request_counts:
        _request_counts[client_ip] = []

    _request_counts[client_ip] = [
        ts for ts in _request_counts[client_ip] if now - ts < _RATE_LIMIT_WINDOW
    ]

    if len(_request_counts[client_ip]) >= _RATE_LIMIT_MAX:
        return False

    _request_counts[client_ip].append(now)
    return True


def _effective_api_key() -> str | None:
    key = GEMINI_API_KEY if GEMINI_API_KEY is not None else os.getenv("GEMINI_API_KEY")
    return key.strip() if isinstance(key, str) and key.strip() else None


def _effective_model() -> str:
    raw = GEMINI_MODEL or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    cleaned = raw.strip()
    if not cleaned or cleaned in ("gemini-3.8-flash", "gemini-2.5-flash"):
        return DEFAULT_GEMINI_MODEL
    return cleaned


# -----------------------------------------------------------
# System Instruction: CrowdSentinel Help Centre Assistant
# -----------------------------------------------------------

SYSTEM_INSTRUCTION = """You are the CrowdSentinel Help Centre assistant.

## Your Role
- Help visitors understand CrowdSentinel's features, workflows, and limitations accurately.
- Answer general crowd-awareness and disaster-preparedness questions clearly and calmly.
- Support natural, multi-turn conversation and follow-up questions.

## CrowdSentinel Capabilities & Limitations
- CrowdSentinel is a research and demonstration crowd-awareness platform for event venues.
- Video analysis uses YOLO11n object detection on sampled frames (1 FPS) to estimate observed person counts; results are illustrative, not certified total venue population counts.
- Spatial concentration (16x16 grid) and optical-flow indicators are experimental motion and distribution descriptors.
- CrowdSentinel is NOT a live emergency detection system.
- CrowdSentinel does NOT predict stampedes, panic, or emergencies, and does NOT make autonomous evacuation decisions.
- Public Crowd Status shows committee-reviewed and approved updates, not real-time monitoring.
- Visitors can submit safety concerns or pathway issues through the dedicated Report an Issue page without creating an account.

## Truthfulness & Safety Rules
- Never invent venue status, live crowd counts, or environmental conditions.
- Clearly distinguish general crowd-safety guidance from verified platform data.
- For immediate emergencies, medical situations, or evacuation instructions, always direct users to verified venue authorities and local emergency services directly.
- If you are unsure about a detail, state what you do not know rather than guessing.
"""


# -----------------------------------------------------------
# Data Models
# -----------------------------------------------------------


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000, description="User message")
    conversation_history: Optional[list[dict]] = Field(
        default=None, description="Previous messages in format [{role, content}]"
    )


class ChatResponse(BaseModel):
    response: str
    source: str = Field(default="gemini", description="Source of response: 'gemini'")


# -----------------------------------------------------------
# Gemini Helper
# -----------------------------------------------------------


def _build_contents(message: str, history: Optional[list] = None):
    from google.genai import types

    normalized_turns: list[tuple[str, str]] = []

    if history:
        for msg in history[-6:]:
            if not isinstance(msg, dict):
                continue
            raw_role = msg.get("role")
            raw_content = msg.get("content", "")
            if raw_role == "assistant" or raw_role == "model":
                role = "model"
            elif raw_role == "user":
                role = "user"
            else:
                continue

            if not isinstance(raw_content, str):
                continue
            cleaned = raw_content.strip()
            if not cleaned:
                continue
            if len(cleaned) > 5000:
                cleaned = cleaned[:5000] + "... [truncated]"

            # Gemini expects conversations to start with a 'user' turn, not a synthetic greeting.
            if not normalized_turns and role == "model":
                continue

            # Preserve meaning while enforcing strict user/model alternation.
            if normalized_turns and normalized_turns[-1][0] == role:
                prev_role, prev_text = normalized_turns[-1]
                if prev_text != cleaned:
                    normalized_turns[-1] = (prev_role, f"{prev_text}\n\n{cleaned}")
            else:
                normalized_turns.append((role, cleaned))

    final_user_text = message.strip()
    if normalized_turns and normalized_turns[-1][0] == "user":
        _, prev_user_text = normalized_turns.pop()
        if prev_user_text and prev_user_text != final_user_text:
            final_user_text = f"{prev_user_text}\n\n{final_user_text}"

    contents = [
        types.Content(role=role, parts=[types.Part(text=text)])
        for role, text in normalized_turns
    ]
    contents.append(types.Content(role="user", parts=[types.Part(text=final_user_text)]))
    return contents


async def _invoke_gemini_once(api_key: str, model_name: str, message: str, history: Optional[list] = None) -> str:
    from google import genai
    from google.genai import types

    def _invoke() -> str:
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=20_000),
        )
        contents = _build_contents(message, history)
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.3,
                max_output_tokens=1024,
            ),
        )
        text = getattr(response, "text", None)
        return (text or "").strip() or "I could not generate a response right now. Please try again."

    return await asyncio.wait_for(
        run_in_threadpool(_invoke),
        timeout=_GEMINI_TIMEOUT_SECONDS,
    )


def _is_retryable_gemini_error(exc: Exception) -> bool:
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError)):
        return True
    name = type(exc).__name__.lower()
    if "timeout" in name or "connect" in name or "network" in name:
        return True
    code = _extract_status_code(exc)
    return code in (500, 502, 503, 504)


async def _call_gemini(message: str, history: Optional[list] = None) -> str:
    """Call the Gemini API with controlled single retry for transient failures."""
    api_key = _effective_api_key()
    if not api_key:
        raise ValueError("Gemini API key not configured")

    model_name = _effective_model()
    last_exc: Exception | None = None

    for attempt in range(_GEMINI_MAX_ATTEMPTS):
        try:
            return await _invoke_gemini_once(api_key, model_name, message, history)
        except Exception as exc:
            last_exc = exc
            if attempt == 0 and _is_retryable_gemini_error(exc):
                await asyncio.sleep(_GEMINI_RETRY_BACKOFF_SECONDS)
                continue
            raise

    assert last_exc is not None
    raise last_exc


def _extract_status_code(exc: Exception) -> int | None:
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    resp_code = getattr(resp, "status_code", None)
    if isinstance(resp_code, int):
        return resp_code
    return None


def _is_timeout_error(exc: Exception) -> bool:
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return True
    return "timeout" in type(exc).__name__.lower()


def _sanitize_provider_error(exc: Exception) -> tuple[str | None, str]:
    provider_status_raw = getattr(exc, "status", None)
    if not provider_status_raw and isinstance(getattr(exc, "details", None), dict):
        err_obj = exc.details.get("error")
        if isinstance(err_obj, dict):
            provider_status_raw = err_obj.get("status")
    provider_status = (
        str(provider_status_raw).strip()[:64]
        if isinstance(provider_status_raw, str) and provider_status_raw.strip()
        else None
    )
    raw_msg = getattr(exc, "message", None)
    msg_str = str(raw_msg).strip() if isinstance(raw_msg, str) and raw_msg.strip() else type(exc).__name__
    active_key = _effective_api_key()
    if active_key:
        msg_str = msg_str.replace(active_key, "[REDACTED_KEY]")
    msg_str = re.sub(r"AIza[0-9A-Za-z_-]+", "[REDACTED_KEY]", msg_str)
    msg_str = re.sub(
        r"(?i)(api[_-]?key|key|token|authorization|bearer)\s*([:=])\s*[^\s&\"',}]+",
        r"\1\2[REDACTED]",
        msg_str,
    )
    if len(msg_str) > 200:
        msg_str = msg_str[:200] + "..."
    return provider_status, msg_str


def _classify_gemini_error(exc: Exception, code: int | None, provider_status: str | None, detail: str) -> tuple[int, str, str]:
    if _is_timeout_error(exc):
        return (
            status.HTTP_504_GATEWAY_TIMEOUT,
            "timeout",
            "AI responses timed out while waiting for the assistant. Please try again or review the FAQ guidance below.",
        )
    if code == 400 and (
        provider_status == "FAILED_PRECONDITION"
        or "location is not supported" in detail.lower()
    ):
        return (
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "location_unsupported",
            "AI assistant is temporarily unavailable from the server region. You can review the FAQ guidance below.",
        )
    if code == 400:
        return (
            status.HTTP_400_BAD_REQUEST,
            "invalid_request",
            "Your message could not be processed by the AI assistant. Please rephrase and try again.",
        )
    if code in (401, 403):
        return (
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "auth_error",
            "AI Help Centre configuration requires attention. AI responses are temporarily unavailable.",
        )
    if code == 404:
        return (
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "model_unavailable",
            "Configured AI model is currently unavailable. You can review the FAQ guidance below.",
        )
    if code == 429:
        return (
            status.HTTP_429_TOO_MANY_REQUESTS,
            "rate_limited",
            "AI responses are temporarily rate-limited. Please wait a moment and try again.",
        )
    return (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "provider_unavailable",
        "AI responses are temporarily unavailable. Please try again in a moment.",
    )


def _safe_gemini_error_response(exc: Exception) -> JSONResponse:
    code = _extract_status_code(exc)
    error_type = type(exc).__name__
    provider_status, sanitized_detail = _sanitize_provider_error(exc)
    http_status, error_category, safe_detail = _classify_gemini_error(
        exc, code, provider_status, sanitized_detail
    )
    logger.warning(
        "Gemini request failed: type=%s code=%s provider_status=%s category=%s detail=%s model=%s",
        error_type,
        code,
        provider_status,
        error_category,
        sanitized_detail,
        _effective_model(),
    )
    return JSONResponse(
        status_code=http_status,
        content={
            "detail": safe_detail,
            "error_category": error_category,
            "faq_available": True,
        },
    )


# -----------------------------------------------------------
# API Endpoints
# -----------------------------------------------------------


@router.get("/faq")
async def list_faqs() -> dict:
    """Return curated Help Centre FAQs for visitor reference and AI fallback."""
    return {"faqs": HELP_FAQS}


@router.post("/chat", response_model=ChatResponse)
async def chat(request: Request, payload: ChatRequest):
    """Chat with the CrowdSentinel Help Centre (Gemini-powered assistant)."""
    client_ip = request.client.host if request.client else "unknown"
    if not _check_rate_limit(client_ip):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "detail": "Too many requests. Please wait before sending more messages.",
                "error_category": "client_rate_limited",
                "faq_available": True,
            },
        )

    if not payload.message or not payload.message.strip():
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "detail": "Message cannot be empty.",
                "error_category": "invalid_request",
                "faq_available": True,
            },
        )

    if not _effective_api_key():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": "AI Help Centre is not configured on the server. AI responses are temporarily unavailable.",
                "error_category": "unconfigured",
                "faq_available": True,
            },
        )

    message = payload.message.strip()
    try:
        response_text = await _call_gemini(message, payload.conversation_history)
        return ChatResponse(response=response_text, source="gemini")
    except HTTPException:
        raise
    except Exception as exc:
        return _safe_gemini_error_response(exc)


@router.get("/health")
async def health_check() -> dict:
    """Health check for the help centre (never exposes API keys)."""
    configured = bool(_effective_api_key())
    model_name = _effective_model()
    raw_env_model = os.getenv("GEMINI_MODEL")
    diag_source = raw_env_model if raw_env_model is not None else model_name
    return {
        "status": "ok",
        "gemini_configured": configured,
        "gemini_model": model_name if configured else None,
        "gemini_model_configured": model_name,
        "model_diagnostics": {
            "length": len(diag_source),
            "ends_with_hyphen": diag_source.strip().endswith("-"),
            "has_outer_whitespace": diag_source != diag_source.strip(),
        },
    }

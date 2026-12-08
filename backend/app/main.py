import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    communication,
    environmental,
    health,
    public_crowd_status,
    public_feedback,
    staff_invitations,
    urgent_alerts,
    video_analysis,
    volunteer_sync,
)
from app.video.config import MAX_UPLOAD_BYTES
from app.video.storage import cleanup_expired_job_directories


@asynccontextmanager
async def lifespan(_: FastAPI):
    cleanup_expired_job_directories()
    yield
    # Cleanup weather provider client on shutdown
    from app.environmental.weather import close_weather_provider
    await close_weather_provider()


app = FastAPI(
    title="CrowdSentinel API",
    description="Foundation API for the CrowdSentinel research and demonstration platform.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def limit_video_upload_content_length(request: Request, call_next):
    if request.method == "POST" and request.url.path == "/video-analyses":
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                body_size = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                )
            if body_size > MAX_UPLOAD_BYTES + 1024 * 1024:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Video uploads are limited to 100 MB."},
                )
    return await call_next(request)


LOCAL_DEV_ORIGIN_REGEX = r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"


def parse_cors_origins(raw: str | None) -> list[str]:
    """Parse and validate comma-separated CORS_ORIGINS without allowing wildcards."""
    if not raw:
        return []
    origins: list[str] = []
    seen: set[str] = set()
    for entry in raw.split(","):
        candidate = entry.strip()
        if not candidate:
            continue
        if "*" in candidate:
            raise ValueError(
                "CORS_ORIGINS cannot contain wildcard '*' entries; specify explicit origins."
            )
        parsed = urlsplit(candidate)
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError(
                f"Invalid origin in CORS_ORIGINS: expected scheme://host[:port], got {candidate!r}."
            )
        normalized = f"{parsed.scheme.lower()}://{parsed.netloc}"
        if normalized not in seen:
            seen.add(normalized)
            origins.append(normalized)
    return origins


CORS_ALLOW_ORIGINS = parse_cors_origins(os.environ.get("CORS_ORIGINS"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOW_ORIGINS,
    allow_origin_regex=LOCAL_DEV_ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router)
app.include_router(staff_invitations.router)
app.include_router(video_analysis.router)
app.include_router(volunteer_sync.router)
app.include_router(urgent_alerts.router)
app.include_router(communication.router)
app.include_router(public_crowd_status.router)
app.include_router(environmental.router)
app.include_router(public_feedback.router)


@app.get("/", tags=["foundation"])
def read_root() -> dict[str, str]:
    return {
        "name": "CrowdSentinel API",
        "version": app.version,
        "message": "Research and demonstration foundation API",
    }


@app.head("/", include_in_schema=False)
def head_root() -> Response:
    return Response(status_code=200)

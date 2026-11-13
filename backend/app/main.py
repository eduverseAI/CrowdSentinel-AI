from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import communication, demo_signup, health, video_analysis, volunteer_sync
from app.video.config import MAX_UPLOAD_BYTES
from app.video.storage import cleanup_expired_job_directories


@asynccontextmanager
async def lifespan(_: FastAPI):
    cleanup_expired_job_directories()
    yield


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


app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router)
app.include_router(demo_signup.router)
app.include_router(video_analysis.router)
app.include_router(volunteer_sync.router)
app.include_router(communication.router)


@app.get("/", tags=["foundation"])
def read_root() -> dict[str, str]:
    return {
        "name": "CrowdSentinel API",
        "version": app.version,
        "message": "Research and demonstration foundation API",
    }

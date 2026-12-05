import os
import tempfile
from pathlib import Path

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_VIDEO_DURATION_SECONDS = 60.0
MAX_VIDEO_DIMENSION = 3840
MAX_ACTIVE_JOBS_PER_USER = 2
JOB_RETENTION_SECONDS = 24 * 60 * 60
SAMPLE_INTERVAL_SECONDS = 1.0
MAX_INFERENCE_DIMENSION = 640

MODEL_URL = (
    "https://github.com/ultralytics/assets/releases/download/"
    "v8.3.0/yolo11n.onnx"
)
MODEL_SHA256 = "634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b"
MODEL_PATH = Path(
    os.environ.get(
        "VIDEO_YOLO_MODEL_PATH",
        str(Path(__file__).resolve().parents[2] / "models" / "yolo11n.onnx"),
    )
).expanduser()
STORAGE_ROOT = Path(
    os.environ.get(
        "VIDEO_ANALYSIS_STORAGE_DIR",
        str(Path(tempfile.gettempdir()) / "crowdsentinel-video-analysis"),
    )
).expanduser()

ALLOWED_EXTENSIONS = {
    ".avi",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".ogv",
    ".webm",
}

# Experimental abnormal flow analysis (opt-in)
ENABLE_ABNORMAL_FLOW = os.environ.get("ENABLE_ABNORMAL_FLOW", "").strip().lower() == "true"

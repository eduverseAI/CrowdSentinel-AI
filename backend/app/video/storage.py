import os
import re
import shutil
import time
import uuid
from pathlib import Path, PureWindowsPath
from typing import BinaryIO

from app.video.config import JOB_RETENTION_SECONDS, STORAGE_ROOT


class UploadTooLargeError(Exception):
    pass


def new_job_id() -> str:
    return str(uuid.uuid4())


def job_directory(job_id: str) -> Path:
    return STORAGE_ROOT / job_id


def create_job_directory(job_id: str) -> Path:
    STORAGE_ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    directory = job_directory(job_id)
    directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    return directory


def safe_filename(filename: str | None) -> str:
    basename = PureWindowsPath((filename or "").replace("/", "\\")).name
    basename = re.sub(r"[\x00-\x1f\x7f]", "", basename).strip(" .")
    return basename[:180] or "uploaded-video"


def copy_upload(source: BinaryIO, destination: Path, max_bytes: int) -> int:
    total = 0
    try:
        with destination.open("xb") as target:
            while chunk := source.read(1024 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLargeError
                target.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return total


def remove_job_directory(job_id: str) -> None:
    directory = job_directory(job_id)
    if directory.parent.resolve() != STORAGE_ROOT.resolve():
        return
    shutil.rmtree(directory, ignore_errors=True)


def cleanup_expired_job_directories(now: float | None = None) -> None:
    if not STORAGE_ROOT.exists():
        return
    current_time = now if now is not None else time.time()
    for directory in STORAGE_ROOT.iterdir():
        if not directory.is_dir() or directory.is_symlink():
            continue
        try:
            uuid.UUID(directory.name)
            expired = current_time - directory.stat().st_mtime > JOB_RETENTION_SECONDS
        except (ValueError, OSError):
            continue
        if expired:
            shutil.rmtree(directory, ignore_errors=True)

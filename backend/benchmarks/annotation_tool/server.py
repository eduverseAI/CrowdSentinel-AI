"""Local-only HTTP server for the CrowdSentinel Stage 4C manual annotation tool."""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

TOOL_DIR = Path(__file__).resolve().parent
BENCHMARKS_DIR = TOOL_DIR.parent
DATA_DIR = BENCHMARKS_DIR / "data"
WORKSHEET_PATH = DATA_DIR / "stage4b_annotation_worksheet.json"
PROGRESS_PATH = DATA_DIR / "stage4b_annotations_progress.json"
EXPORT_JSON_PATH = DATA_DIR / "stage4b_annotations.json"

if str(BENCHMARKS_DIR) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS_DIR))

from validate_dataset import validate_annotations_file


def load_initial_frames_payload() -> dict:
    """Load saved progress if present, otherwise load the Stage 4B worksheet."""
    source = PROGRESS_PATH if PROGRESS_PATH.is_file() else WORKSHEET_PATH
    if not source.is_file():
        return {"frames": []}
    return json.loads(source.read_text(encoding="utf-8"))


class AnnotationHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, base_dir: Path, rel_path: str) -> None:
        target = (base_dir / unquote(rel_path)).resolve()
        try:
            target.relative_to(base_dir.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/frames":
            self._send_json(HTTPStatus.OK, load_initial_frames_payload())
            return
        if path.startswith("/data/"):
            self._serve_file(DATA_DIR, path[len("/data/") :])
            return
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        self._serve_file(TOOL_DIR, rel)

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 10 * 1024 * 1024:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid payload size."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {exc}"})
            return

        if path == "/api/save":
            PROGRESS_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self._send_json(
                HTTPStatus.OK,
                {"saved_to": str(PROGRESS_PATH.relative_to(BENCHMARKS_DIR))},
            )
            return

        if path == "/api/export":
            EXPORT_JSON_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            report = validate_annotations_file(EXPORT_JSON_PATH)
            self._send_json(
                HTTPStatus.OK,
                {
                    "exported_to": str(EXPORT_JSON_PATH.relative_to(BENCHMARKS_DIR)),
                    "validation": {
                        "valid": report.valid,
                        "total_frames": report.total_frames,
                        "errors": report.errors,
                        "warnings": report.warnings,
                    },
                },
            )
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local CrowdSentinel annotation tool.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), AnnotationHandler)
    print(f"CrowdSentinel Annotation Tool running at http://{args.host}:{args.port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()

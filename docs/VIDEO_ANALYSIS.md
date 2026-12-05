# Recorded video analysis

The committee dashboard's Recorded video analysis section accepts MP4, M4V,
MOV, AVI, MKV, OGV, and WebM files up to 100 MB and 60 seconds. The API checks
the file extension and asks OpenCV to decode its metadata before it queues work.
Frames are sampled once per second, resized to at most 640 pixels on their
longest side, and run through one process-wide CPU-only detector. The annotated
MP4 is a silent 1-frame-per-second preview of those sampled frames.

## Model and license

The default model is Ultralytics YOLO11n exported to ONNX:

- Weights: [YOLO11n ONNX, Ultralytics assets release v8.3.0](https://github.com/ultralytics/assets/releases/tag/v8.3.0)
- Model source and usage: [Ultralytics YOLO11 documentation](https://docs.ultralytics.com/models/yolo11/)
- License: [AGPL-3.0](https://github.com/ultralytics/ultralytics/blob/main/LICENSE)
- SHA-256: `634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b`

The backend downloads this pinned asset on the first analysis if it is missing,
checks its SHA-256, and stores it in the ignored `backend/models/` directory.
Set `VIDEO_YOLO_MODEL_PATH` to an existing ONNX model to use a separately
obtained compatible model instead. No PyTorch package or GPU is required;
OpenCV DNN runs inference on the CPU. Review the model and software license
terms before distributing or operating a production service.

## Local API and storage

Install backend packages with `python -m pip install -r backend/requirements.txt`
and start FastAPI with `uvicorn app.main:app --reload` from `backend/`. The
frontend uses `VITE_API_URL` (default `http://127.0.0.1:8000`). The video API
validates the signed-in Supabase access token against Supabase and requires the
server-verified `app_metadata.role` to be `committee`; it uses the backend-only
`SUPABASE_SERVICE_ROLE_KEY` as the API key for that validation. Never put that
key in the frontend.

Uploads and outputs are stored outside the web root under the operating
system's temporary directory. Set `VIDEO_ANALYSIS_STORAGE_DIR` to choose a
different private location. Files are removed after 24 hours. Jobs and history
are held in process memory, so a backend restart loses the job list; use one
backend worker for this prototype. At most two analyses per user may be queued
or processing concurrently.

## Experimental frame validation

The standalone validation utility runs the same YOLO11n detector on selected
video frames without changing the production pipeline. From `backend/`, run:

```powershell
python -m app.video.validate_yolo "C:\videos\crowd.mp4" `
  --timestamp 4.25 --timestamp 12.0 `
  --output-dir "C:\videos\crowd-validation"
```

An optional ground-truth CSV must have `timestamp,ground_truth_count` columns,
with timestamps in seconds matching the selected `--timestamp` values:

```powershell
python -m app.video.validate_yolo "C:\videos\crowd.mp4" `
  --timestamp 4.25 --timestamp 12.0 `
  --ground-truth "C:\videos\counts.csv"
```

The utility selects the nearest frame index at the video's reported FPS and
includes both requested and decoded timestamps in its report. It saves
annotated JPEGs and `experimental_validation.csv` in the output directory.
When ground truth is supplied, the CSV includes per-frame absolute count error
and overall MAE across the selected frames. All output is explicitly marked
experimental and is not certified model accuracy.

## Sample clip and interpretation

The implementation was tested with a shortened local copy of
[Blender Crowd Simulation](https://commons.wikimedia.org/wiki/File:Blender_Crowd_Simulation.webm),
by Teisson Fróes, licensed [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
The animation is a synthetic crowd, not surveillance footage; the clip is
downloaded only for local testing and is not included in this repository.

Counts are person detections in sampled frames, not a population estimate,
venue density estimate, or safety decision. Confidence is the model score for
each detected box, not a validated accuracy measure. There is no facial
recognition or persistent identity tracking. Remote inference, tracking,
density estimation, and optical flow are not configured.

## Area crowd monitoring integration boundary

Video-analysis jobs are owned by the uploading committee account and are
associated with that account's trusted venue, but not with a venue area.
Completed generic results are shared with volunteers authorized for that same
venue through the existing volunteer sync response. The shared result reuses
the stored summary and sampled-frame records, including the completion time;
it does not run inference again. Per-frame mean confidence is calculated once
from the rounded box confidences in the pipeline result and is displayed
identically in both dashboards.

Generic frame counts must not be presented as volunteer-area observations or
used to calculate crowd density. The volunteer dashboard keeps the measured
area and verified, area-scoped `crowd_observations` separate. Those registered
observations require an explicit verification status and source before they
can be shown as area counts.

A future video integration should add an explicit, authorized venue/area
selection to a job and preserve that association in its stored result. Only a
reviewed frame-level result should be written as an area observation, with its
source, timestamp, and verification state. It must not infer the area merely
from the uploaded video's contents or attach an entire-video summary
automatically.

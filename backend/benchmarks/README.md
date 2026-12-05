# CrowdSentinel — Experimental Model Benchmark Suite

This directory is **strictly isolated** from the production backend (`backend/app/`) and production dependencies (`backend/requirements.txt`).

## 1. Ground-Truth Annotation Format (`annotations.json`)

Create a JSON file (e.g., `backend/benchmarks/data/annotations.json`) with the following structure:

```json
{
  "dataset_name": "crowdsentinel_eval_v1",
  "notes": "Manually annotated frames across sparse, medium, and dense/occluded scenes.",
  "frames": [
    {
      "frame_id": "sparse_gate_01",
      "image_path": "frames/sparse_gate_01.jpg",
      "scene_category": "sparse",
      "lighting": "daylight",
      "perspective": "oblique",
      "ground_truth_count": 6,
      "ground_truth_boxes": [
        [120, 85, 165, 210],
        [240, 90, 282, 215]
      ]
    },
    {
      "frame_id": "dense_plaza_01",
      "image_path": "frames/dense_plaza_01.jpg",
      "scene_category": "dense",
      "lighting": "indoor",
      "perspective": "elevated",
      "ground_truth_count": 78,
      "ground_truth_boxes": []
    }
  ]
}
```

### Field Definitions
- `frame_id`: Unique string identifier for the frame.
- `image_path`: Path to the `.jpg` / `.png` frame, relative to `annotations.json`.
- `scene_category`: One of `"sparse"` (1–10 people), `"medium"` (11–35 people), or `"dense"` (36+ people / heavy occlusion).
- `ground_truth_count`: Exact manually counted number of people in the frame (required for MAE, RMSE, and Count Bias).
- `ground_truth_boxes`: Optional list of `[x1, y1, x2, y2]` pixel bounding boxes (required only for detector Precision / Recall / F1 at `IoU >= 0.50`). Leave `[]` for dense scenes where only point/count ground truth is annotated.

## 2. Running the Benchmark

Use a separate virtual environment if testing `onnxruntime` or candidate models so `backend/.venv` remains untouched:

```powershell
backend\.venv\Scripts\python.exe backend\benchmarks\benchmark_models.py --annotations backend\benchmarks\data\annotations.json
```

If `onnxruntime` or candidate `.onnx` weights are not present, the script marks those candidates as `UNTESTED` rather than fabricating metrics.

## 3. Pilot Dataset Preparation Workflow (30–45 Genuine Frames)

1. **Privacy & Permissions:** Keep original private video footage outside the repository. Only extract the 10–15 frames per category (`sparse`, `medium`, `dense`) into `backend/benchmarks/data/frames/` (which should remain untracked/private). Avoid identifiable close-up faces where possible.
2. **Extract & Annotate Locally:**
   ```powershell
   backend\.venv\Scripts\python.exe backend\benchmarks\annotate_frames.py --video C:\path\to\private_clip.mp4 --category sparse --max-frames 15
   ```
   - **Click** to mark a person point (for dense scenes).
   - **Click & drag** to draw a `[x1, y1, x2, y2]` bounding box (for `Precision`/`Recall`/`F1` in sparse/medium scenes).
   - Press **Z** to undo, **Enter** to save to `annotations.json`, **S** to skip.

## 4. Annotation-Quality Checklist

Use these rules consistently across all 30–45 pilot frames:

1. **Partially Visible & Occluded People:** Count a person if **their head or at least ~50% of their upper torso** is clearly visible. Do **not** count reflections, posters, mannequins, or ambiguous background shadows.
2. **Dense Scenes:** Use single **point clicks** on each visible head (leave `ground_truth_boxes` as `[]`).
3. **Sparse & Medium Scenes:** Drag **tight bounding boxes** `[x1, y1, x2, y2]` around each visible person so Precision, Recall, and F1 (`IoU >= 0.50`) can be measured accurately.
4. **Representative Diversity:** Aim for **10–15 frames per category** (`sparse`: 1–10, `medium`: 11–35, `dense`: 36+), mixing available angles and lighting without duplicating near-identical consecutive frames.
5. **Privacy:** `backend/benchmarks/data/` is git-ignored; keep raw footage outside the repository and never upload extracted frames to external services.

## 5. Validate Dataset Before Benchmarking

```powershell
backend\.venv\Scripts\python.exe backend\benchmarks\validate_dataset.py --annotations backend\benchmarks\data\annotations.json
```

# CrowdSentinel — Local Manual Crowd Annotation Tool (Stage 4C)

Lightweight local HTML/CSS/Canvas tool for manually annotating head-center points and uncertain regions on the 8 Stage 4B frames.

## Launch

```powershell
backend\.venv\Scripts\python.exe backend\benchmarks\annotation_tool\server.py --port 8765
```

Then open `http://127.0.0.1:8765/` in your browser.

## Shortcuts
- `1`: Head Point tool (click to add head-center point)
- `2`: Uncertain Region tool (click & drag to mark heavily occluded region + note)
- `3`: Select / Delete point tool
- `4` or hold `Space`: Pan canvas
- `Mouse Wheel` / `+` / `-`: Zoom in/out
- `F`: Fit image to viewport
- `Ctrl+Z`: Undo last point
- `[` / `]`: Previous / Next frame

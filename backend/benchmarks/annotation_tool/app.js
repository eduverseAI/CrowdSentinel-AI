(() => {
  const STORAGE_KEY = "crowdsentinel_stage4c_annotations_v1";
  const DUPLICATE_RADIUS_PX = 8;
  const HIT_RADIUS_PX = 10;

  const state = {
    datasetMeta: {},
    frames: [],
    currentIndex: 0,
    tool: "point", // point | uncertain | delete | pan
    spacePanning: false,
    zoom: 1,
    panX: 0,
    panY: 0,
    isPanning: false,
    panStartX: 0,
    panStartY: 0,
    dragBox: null, // { x1, y1, x2, y2 } in image coords
    selectedPointIndex: null,
    images: new Map(), // frame_id -> HTMLImageElement
  };

  const el = {
    frameMeta: document.getElementById("frameMeta"),
    overallProgress: document.getElementById("overallProgress"),
    saveStatus: document.getElementById("saveStatus"),
    frameList: document.getElementById("frameList"),
    canvasContainer: document.getElementById("canvasContainer"),
    canvas: document.getElementById("annotationCanvas"),
    cursorCoords: document.getElementById("cursorCoords"),
    zoomReadout: document.getElementById("zoomReadout"),
    visibleCount: document.getElementById("visibleCount"),
    uncertainCount: document.getElementById("uncertainCount"),
    sceneCategory: document.getElementById("sceneCategory"),
    completionStatus: document.getElementById("completionStatus"),
    uncertainList: document.getElementById("uncertainList"),
    btnPrev: document.getElementById("btnPrev"),
    btnNext: document.getElementById("btnNext"),
    btnSave: document.getElementById("btnSave"),
    fileImport: document.getElementById("fileImport"),
    btnExportJson: document.getElementById("btnExportJson"),
    btnExportCsv: document.getElementById("btnExportCsv"),
    btnZoomIn: document.getElementById("btnZoomIn"),
    btnZoomOut: document.getElementById("btnZoomOut"),
    btnFit: document.getElementById("btnFit"),
    btnActualSize: document.getElementById("btnActualSize"),
    btnUndo: document.getElementById("btnUndo"),
    btnClearFrame: document.getElementById("btnClearFrame"),
    toolButtons: Array.from(document.querySelectorAll(".tool-btn")),
  };

  const ctx = el.canvas.getContext("2d");

  function normalizeImagePath(rawPath) {
    if (!rawPath) return "";
    // Convert "benchmarks/data/stage4b_frames/x.jpg" or "stage4b_frames/x.jpg" -> "stage4b_frames/x.jpg"
    return rawPath.replace(/^benchmarks\/data\//, "").replace(/^\/+/, "");
  }

  function normalizeFrame(raw) {
    const headPoints = Array.isArray(raw.head_points)
      ? raw.head_points
          .map((pt) => ({
            x: Math.round(Number(pt.x) * 100) / 100,
            y: Math.round(Number(pt.y) * 100) / 100,
          }))
          .filter((pt) => Number.isFinite(pt.x) && Number.isFinite(pt.y))
      : [];

    const uncertainRegions = Array.isArray(raw.uncertain_regions)
      ? raw.uncertain_regions.map((r) => ({
          x1: Math.round(Number(r.x1)),
          y1: Math.round(Number(r.y1)),
          x2: Math.round(Number(r.x2)),
          y2: Math.round(Number(r.y2)),
          note: typeof r.note === "string" ? r.note : "",
        }))
      : [];

    let status = raw.annotation_status;
    if (!["unannotated", "in_progress", "completed"].includes(status)) {
      status = headPoints.length > 0 || uncertainRegions.length > 0 ? "in_progress" : "unannotated";
    }

    return {
      frame_id: raw.frame_id,
      image_path: normalizeImagePath(raw.image_path),
      source_video: raw.source_video || "original.mp4",
      frame_index: raw.frame_index ?? null,
      timestamp_seconds: raw.timestamp_seconds ?? 0,
      width: Number(raw.width) || 0,
      height: Number(raw.height) || 0,
      scene_category: ["sparse", "medium", "dense"].includes(raw.scene_category)
        ? raw.scene_category
        : "dense",
      head_points: headPoints,
      uncertain_regions: uncertainRegions,
      annotation_status: status,
      yolo11n_baseline: raw.yolo11n_baseline || null,
      notes: typeof raw.notes === "string" ? raw.notes : "",
    };
  }

  function currentFrame() {
    return state.frames[state.currentIndex] || null;
  }

  function buildExportPayload() {
    return {
      dataset_name: "crowdsentinel_stage4b_manual_eval_v1",
      annotation_protocol: "head_center_points_and_uncertain_regions_v1",
      source_job_id: state.datasetMeta.source_job_id || "b92c03ec-bbd6-4014-aa13-ac0dc181f9ac",
      source_video: state.datasetMeta.source_video || "original.mp4",
      fps: state.datasetMeta.fps || 30.18,
      duration_seconds: state.datasetMeta.duration_seconds || 17.66,
      notes:
        "Manually annotated visible-person head-center counts on Stage 4B frames. " +
        "Visible-person counts do not represent total crowd population in obscured regions.",
      frames: state.frames.map((f) => ({
        frame_id: f.frame_id,
        image_path: f.image_path,
        scene_category: f.scene_category,
        width: f.width,
        height: f.height,
        ground_truth_count: f.head_points.length,
        manually_annotated_visible_person_count: f.head_points.length,
        ground_truth_boxes: [],
        source_video: f.source_video,
        frame_index: f.frame_index,
        timestamp_seconds: f.timestamp_seconds,
        head_points: f.head_points.map((p) => ({
          x: Math.max(0, Math.min(f.width - 1, Math.round(p.x * 100) / 100)),
          y: Math.max(0, Math.min(f.height - 1, Math.round(p.y * 100) / 100)),
        })),
        uncertain_regions: f.uncertain_regions.map((r) => ({
          x1: Math.max(0, Math.min(f.width, Math.round(Math.min(r.x1, r.x2)))),
          y1: Math.max(0, Math.min(f.height, Math.round(Math.min(r.y1, r.y2)))),
          x2: Math.max(0, Math.min(f.width, Math.round(Math.max(r.x1, r.x2)))),
          y2: Math.max(0, Math.min(f.height, Math.round(Math.max(r.y1, r.y2)))),
          note: r.note || "",
        })),
        annotation_status: f.annotation_status,
        yolo11n_baseline: f.yolo11n_baseline,
        notes: f.notes || "",
      })),
    };
  }

  function buildCsvSummary() {
    const header = [
      "frame_id",
      "image_path",
      "timestamp_seconds",
      "width",
      "height",
      "scene_category",
      "manually_annotated_visible_person_count",
      "uncertain_region_count",
      "annotation_status",
      "yolo11n_detected_count",
    ].join(",");
    const rows = state.frames.map((f) =>
      [
        f.frame_id,
        f.image_path,
        f.timestamp_seconds,
        f.width,
        f.height,
        f.scene_category,
        f.head_points.length,
        f.uncertain_regions.length,
        f.annotation_status,
        f.yolo11n_baseline ? f.yolo11n_baseline.detected_count : "",
      ].join(",")
    );
    return [header, ...rows].join("\n") + "\n";
  }

  function persistLocal() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(buildExportPayload()));
      el.saveStatus.textContent = `Saved locally (${new Date().toLocaleTimeString()})`;
    } catch {
      el.saveStatus.textContent = "LocalStorage unavailable";
    }
  }

  async function saveToServer() {
    persistLocal();
    try {
      const res = await fetch("/api/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildExportPayload()),
      });
      if (res.ok) {
        const data = await res.json();
        el.saveStatus.textContent = `Saved to ${data.saved_to} (${new Date().toLocaleTimeString()})`;
      }
    } catch {
      // LocalStorage save already completed
    }
  }

  function downloadText(filename, text, mime) {
    const blob = new Blob([text], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function exportJson() {
    const payload = buildExportPayload();
    const jsonText = JSON.stringify(payload, null, 2);
    persistLocal();
    try {
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: jsonText,
      });
      if (res.ok) {
        const result = await res.json();
        el.saveStatus.textContent = result.validation && result.validation.valid
          ? `Exported & validated (${result.exported_to})`
          : `Exported to ${result.exported_to}`;
      }
    } catch {
      // Download still proceeds
    }
    downloadText("stage4b_annotations.json", jsonText, "application/json");
  }

  function exportCsv() {
    downloadText("stage4b_annotations_summary.csv", buildCsvSummary(), "text/csv");
  }

  function setTool(toolName) {
    state.tool = toolName;
    el.toolButtons.forEach((b) => {
      b.classList.toggle("active", b.dataset.tool === toolName);
    });
    el.canvasContainer.classList.toggle("pan-mode", toolName === "pan" || state.spacePanning);
  }

  function resizeCanvas() {
    const rect = el.canvasContainer.getBoundingClientRect();
    el.canvas.width = Math.max(1, Math.floor(rect.width));
    el.canvas.height = Math.max(1, Math.floor(rect.height));
    draw();
  }

  function fitToViewport() {
    const frame = currentFrame();
    if (!frame || !frame.width || !frame.height) return;
    const cw = el.canvas.width;
    const ch = el.canvas.height;
    const scale = Math.min((cw - 24) / frame.width, (ch - 24) / frame.height);
    state.zoom = Math.max(0.1, scale);
    state.panX = (cw - frame.width * state.zoom) / 2;
    state.panY = (ch - frame.height * state.zoom) / 2;
    updateZoomReadout();
    draw();
  }

  function setActualSize() {
    const frame = currentFrame();
    if (!frame) return;
    state.zoom = 1;
    state.panX = (el.canvas.width - frame.width) / 2;
    state.panY = (el.canvas.height - frame.height) / 2;
    updateZoomReadout();
    draw();
  }

  function zoomAt(factor, screenX, screenY) {
    const nextZoom = Math.min(8, Math.max(0.2, state.zoom * factor));
    const imgX = (screenX - state.panX) / state.zoom;
    const imgY = (screenY - state.panY) / state.zoom;
    state.zoom = nextZoom;
    state.panX = screenX - imgX * state.zoom;
    state.panY = screenY - imgY * state.zoom;
    updateZoomReadout();
    draw();
  }

  function updateZoomReadout() {
    el.zoomReadout.textContent = `${Math.round(state.zoom * 100)}%`;
  }

  function screenToImage(clientX, clientY) {
    const rect = el.canvas.getBoundingClientRect();
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;
    return {
      sx,
      sy,
      ix: (sx - state.panX) / state.zoom,
      iy: (sy - state.panY) / state.zoom,
    };
  }

  function isInsideImage(ix, iy, frame) {
    return ix >= 0 && iy >= 0 && ix < frame.width && iy < frame.height;
  }

  function draw() {
    const cw = el.canvas.width;
    const ch = el.canvas.height;
    ctx.clearRect(0, 0, cw, ch);

    const frame = currentFrame();
    if (!frame) return;
    const img = state.images.get(frame.frame_id);

    ctx.save();
    ctx.translate(state.panX, state.panY);
    ctx.scale(state.zoom, state.zoom);

    if (img && img.complete && img.naturalWidth > 0) {
      ctx.drawImage(img, 0, 0, frame.width, frame.height);
    } else {
      ctx.fillStyle = "#1e293b";
      ctx.fillRect(0, 0, frame.width, frame.height);
    }

    // Draw uncertain regions
    frame.uncertain_regions.forEach((r, idx) => {
      const rx = Math.min(r.x1, r.x2);
      const ry = Math.min(r.y1, r.y2);
      const rw = Math.abs(r.x2 - r.x1);
      const rh = Math.abs(r.y2 - r.y1);
      ctx.save();
      ctx.fillStyle = "rgba(245, 158, 11, 0.16)";
      ctx.fillRect(rx, ry, rw, rh);
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = Math.max(1.5 / state.zoom, 0.8);
      ctx.setLineDash([6 / state.zoom, 4 / state.zoom]);
      ctx.strokeRect(rx, ry, rw, rh);
      ctx.setLineDash([]);
      ctx.fillStyle = "#f59e0b";
      ctx.font = `bold ${Math.max(10, 12 / state.zoom)}px sans-serif`;
      ctx.fillText(`U${idx + 1}`, rx + 4 / state.zoom, ry + 14 / state.zoom);
      ctx.restore();
    });

    // Draw active drag box
    if (state.dragBox) {
      const rx = Math.min(state.dragBox.x1, state.dragBox.x2);
      const ry = Math.min(state.dragBox.y1, state.dragBox.y2);
      const rw = Math.abs(state.dragBox.x2 - state.dragBox.x1);
      const rh = Math.abs(state.dragBox.y2 - state.dragBox.y1);
      ctx.save();
      ctx.strokeStyle = "#fbbf24";
      ctx.lineWidth = 2 / state.zoom;
      ctx.strokeRect(rx, ry, rw, rh);
      ctx.restore();
    }

    // Draw head points
    const radius = Math.max(3.5 / state.zoom, 2.5);
    const fontSize = Math.max(9 / state.zoom, 7);
    frame.head_points.forEach((pt, idx) => {
      const selected = idx === state.selectedPointIndex;
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = selected ? "#ef4444" : "#38bdf8";
      ctx.fill();
      ctx.lineWidth = 1.4 / state.zoom;
      ctx.strokeStyle = "#0f172a";
      ctx.stroke();

      ctx.font = `bold ${fontSize}px sans-serif`;
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 2.5 / state.zoom;
      const label = String(idx + 1);
      ctx.strokeText(label, pt.x + radius + 2 / state.zoom, pt.y + fontSize * 0.35);
      ctx.fillText(label, pt.x + radius + 2 / state.zoom, pt.y + fontSize * 0.35);
    });

    ctx.restore();
  }

  function renderFrameList() {
    el.frameList.innerHTML = "";
    let completedCount = 0;

    state.frames.forEach((f, idx) => {
      if (f.annotation_status === "completed") completedCount += 1;
      const item = document.createElement("div");
      item.className = `frame-item${idx === state.currentIndex ? " active" : ""}`;
      item.dataset.frameId = f.frame_id;

      const thumb = document.createElement("img");
      thumb.className = "frame-thumb";
      thumb.src = `/data/${f.image_path}`;
      thumb.alt = f.frame_id;

      const info = document.createElement("div");
      const title = document.createElement("div");
      title.className = "frame-item-title";
      title.textContent = f.frame_id;

      const meta = document.createElement("div");
      meta.className = "frame-item-meta";
      meta.textContent = `${f.timestamp_seconds.toFixed(2)}s | ${f.head_points.length} heads | ${f.uncertain_regions.length} unc`;

      const badge = document.createElement("span");
      badge.className = `status-badge status-${f.annotation_status}`;
      badge.textContent = f.annotation_status.replace("_", " ");

      info.appendChild(title);
      info.appendChild(meta);
      info.appendChild(badge);
      item.appendChild(thumb);
      item.appendChild(info);

      item.addEventListener("click", () => selectFrame(idx));
      el.frameList.appendChild(item);
    });

    el.overallProgress.textContent = `${completedCount} / ${state.frames.length} completed`;
  }

  function renderRightPanel() {
    const frame = currentFrame();
    if (!frame) return;

    el.frameMeta.textContent = `${frame.frame_id} | t = ${frame.timestamp_seconds.toFixed(2)}s | ${frame.width}×${frame.height}`;
    el.visibleCount.textContent = String(frame.head_points.length);
    el.uncertainCount.textContent = String(frame.uncertain_regions.length);
    el.sceneCategory.value = frame.scene_category;
    el.completionStatus.value = frame.annotation_status;

    el.uncertainList.innerHTML = "";
    if (frame.uncertain_regions.length === 0) {
      el.uncertainList.innerHTML = '<p class="muted">No uncertain regions marked on this frame.</p>';
      return;
    }

    frame.uncertain_regions.forEach((r, idx) => {
      const box = document.createElement("div");
      box.className = "uncertain-item";
      const header = document.createElement("div");
      header.className = "uncertain-item-header";
      header.innerHTML = `<span>U${idx + 1} (${r.x1},${r.y1} → ${r.x2},${r.y2})</span>`;

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-small btn-danger";
      delBtn.textContent = "Remove";
      delBtn.addEventListener("click", () => {
        frame.uncertain_regions.splice(idx, 1);
        onFrameMutated();
      });
      header.appendChild(delBtn);

      const noteInput = document.createElement("input");
      noteInput.type = "text";
      noteInput.className = "uncertain-note-input";
      noteInput.placeholder = "Reason for uncertainty...";
      noteInput.value = r.note || "";
      noteInput.addEventListener("input", (e) => {
        r.note = e.target.value;
        persistLocal();
      });

      box.appendChild(header);
      box.appendChild(noteInput);
      el.uncertainList.appendChild(box);
    });
  }

  function onFrameMutated() {
    const frame = currentFrame();
    if (frame && frame.annotation_status === "unannotated" && (frame.head_points.length > 0 || frame.uncertain_regions.length > 0)) {
      frame.annotation_status = "in_progress";
    }
    persistLocal();
    renderFrameList();
    renderRightPanel();
    draw();
  }

  function selectFrame(index) {
    if (index < 0 || index >= state.frames.length) return;
    state.currentIndex = index;
    state.selectedPointIndex = null;
    state.dragBox = null;
    const frame = currentFrame();
    if (!state.images.has(frame.frame_id)) {
      const img = new Image();
      img.onload = () => {
        fitToViewport();
      };
      img.src = `/data/${frame.image_path}`;
      state.images.set(frame.frame_id, img);
    }
    renderFrameList();
    renderRightPanel();
    fitToViewport();
  }

  function findNearestPointIndex(frame, ix, iy) {
    const threshold = HIT_RADIUS_PX / state.zoom;
    let bestIdx = -1;
    let bestDist = Infinity;
    frame.head_points.forEach((pt, idx) => {
      const d = Math.hypot(pt.x - ix, pt.y - iy);
      if (d <= threshold && d < bestDist) {
        bestDist = d;
        bestIdx = idx;
      }
    });
    return bestIdx;
  }

  function hasNearbyPoint(frame, ix, iy) {
    return frame.head_points.some(
      (pt) => Math.hypot(pt.x - ix, pt.y - iy) < DUPLICATE_RADIUS_PX
    );
  }

  function bindEvents() {
    window.addEventListener("resize", resizeCanvas);

    el.toolButtons.forEach((btn) => {
      btn.addEventListener("click", () => setTool(btn.dataset.tool));
    });

    el.btnPrev.addEventListener("click", () => selectFrame(state.currentIndex - 1));
    el.btnNext.addEventListener("click", () => selectFrame(state.currentIndex + 1));
    el.btnSave.addEventListener("click", saveToServer);
    el.btnExportJson.addEventListener("click", exportJson);
    el.btnExportCsv.addEventListener("click", exportCsv);

    el.btnZoomIn.addEventListener("click", () => zoomAt(1.25, el.canvas.width / 2, el.canvas.height / 2));
    el.btnZoomOut.addEventListener("click", () => zoomAt(0.8, el.canvas.width / 2, el.canvas.height / 2));
    el.btnFit.addEventListener("click", fitToViewport);
    el.btnActualSize.addEventListener("click", setActualSize);

    el.btnUndo.addEventListener("click", () => {
      const frame = currentFrame();
      if (!frame || frame.head_points.length === 0) return;
      frame.head_points.pop();
      state.selectedPointIndex = null;
      onFrameMutated();
    });

    el.btnClearFrame.addEventListener("click", () => {
      const frame = currentFrame();
      if (!frame) return;
      if (frame.head_points.length === 0 && frame.uncertain_regions.length === 0) return;
      if (!window.confirm(`Clear all ${frame.head_points.length} points and ${frame.uncertain_regions.length} uncertain regions on ${frame.frame_id}?`)) {
        return;
      }
      frame.head_points = [];
      frame.uncertain_regions = [];
      frame.annotation_status = "unannotated";
      state.selectedPointIndex = null;
      onFrameMutated();
    });

    el.sceneCategory.addEventListener("change", (e) => {
      const frame = currentFrame();
      if (!frame) return;
      frame.scene_category = e.target.value;
      onFrameMutated();
    });

    el.completionStatus.addEventListener("change", (e) => {
      const frame = currentFrame();
      if (!frame) return;
      frame.annotation_status = e.target.value;
      persistLocal();
      renderFrameList();
    });

    el.fileImport.addEventListener("change", async (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      try {
        const parsed = JSON.parse(await file.text());
        if (!parsed || !Array.isArray(parsed.frames)) {
          alert("Invalid annotation JSON: missing 'frames' array.");
          return;
        }
        state.datasetMeta = parsed;
        state.frames = parsed.frames.map(normalizeFrame);
        persistLocal();
        selectFrame(0);
        el.saveStatus.textContent = `Imported ${file.name}`;
      } catch (err) {
        alert(`Failed to parse JSON: ${err.message}`);
      } finally {
        e.target.value = "";
      }
    });

    el.canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      const rect = el.canvas.getBoundingClientRect();
      zoomAt(e.deltaY < 0 ? 1.15 : 0.87, e.clientX - rect.left, e.clientY - rect.top);
    }, { passive: false });

    el.canvas.addEventListener("mousedown", (e) => {
      const frame = currentFrame();
      if (!frame) return;
      const { sx, sy, ix, iy } = screenToImage(e.clientX, e.clientY);

      if (e.button === 1 || state.tool === "pan" || state.spacePanning) {
        state.isPanning = true;
        state.panStartX = sx - state.panX;
        state.panStartY = sy - state.panY;
        return;
      }

      if (e.button !== 0) return;

      if (state.tool === "point") {
        if (!isInsideImage(ix, iy, frame)) return;
        if (hasNearbyPoint(frame, ix, iy)) return;
        frame.head_points.push({
          x: Math.round(ix * 100) / 100,
          y: Math.round(iy * 100) / 100,
        });
        state.selectedPointIndex = frame.head_points.length - 1;
        onFrameMutated();
      } else if (state.tool === "delete") {
        const hitIdx = findNearestPointIndex(frame, ix, iy);
        if (hitIdx >= 0) {
          frame.head_points.splice(hitIdx, 1);
          state.selectedPointIndex = null;
          onFrameMutated();
        }
      } else if (state.tool === "uncertain") {
        if (!isInsideImage(ix, iy, frame)) return;
        state.dragBox = { x1: ix, y1: iy, x2: ix, y2: iy };
        draw();
      }
    });

    el.canvas.addEventListener("mousemove", (e) => {
      const frame = currentFrame();
      if (!frame) return;
      const { sx, sy, ix, iy } = screenToImage(e.clientX, e.clientY);
      el.cursorCoords.textContent = isInsideImage(ix, iy, frame)
        ? `x: ${Math.round(ix)}, y: ${Math.round(iy)}`
        : "x: -, y: -";

      if (state.isPanning) {
        state.panX = sx - state.panStartX;
        state.panY = sy - state.panStartY;
        draw();
      } else if (state.dragBox) {
        state.dragBox.x2 = Math.max(0, Math.min(frame.width, ix));
        state.dragBox.y2 = Math.max(0, Math.min(frame.height, iy));
        draw();
      }
    });

    window.addEventListener("mouseup", () => {
      if (state.isPanning) {
        state.isPanning = false;
      }
      if (state.dragBox) {
        const frame = currentFrame();
        const box = state.dragBox;
        state.dragBox = null;
        if (frame && Math.abs(box.x2 - box.x1) >= 6 && Math.abs(box.y2 - box.y1) >= 6) {
          const note = window.prompt("Short note explaining uncertainty (e.g. 'Far rear row heavily occluded'):", "Heavily occluded / distant heads");
          if (note !== null) {
            frame.uncertain_regions.push({
              x1: Math.round(Math.min(box.x1, box.x2)),
              y1: Math.round(Math.min(box.y1, box.y2)),
              x2: Math.round(Math.max(box.x1, box.x2)),
              y2: Math.round(Math.max(box.y1, box.y2)),
              note: note.trim(),
            });
            onFrameMutated();
            return;
          }
        }
        draw();
      }
    });

    window.addEventListener("keydown", (e) => {
      if (e.target && ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
      if (e.code === "Space") {
        e.preventDefault();
        state.spacePanning = true;
        el.canvasContainer.classList.add("pan-mode");
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        el.btnUndo.click();
      } else if (e.key === "1") {
        setTool("point");
      } else if (e.key === "2") {
        setTool("uncertain");
      } else if (e.key === "3") {
        setTool("delete");
      } else if (e.key === "4") {
        setTool("pan");
      } else if (e.key.toLowerCase() === "f") {
        fitToViewport();
      } else if (e.key === "[") {
        selectFrame(state.currentIndex - 1);
      } else if (e.key === "]") {
        selectFrame(state.currentIndex + 1);
      }
    });

    window.addEventListener("keyup", (e) => {
      if (e.code === "Space") {
        state.spacePanning = false;
        el.canvasContainer.classList.toggle("pan-mode", state.tool === "pan");
      }
    });
  }

  async function init() {
    bindEvents();
    resizeCanvas();

    let loaded = null;
    try {
      const res = await fetch("/api/frames");
      if (res.ok) loaded = await res.json();
    } catch {
      // Fallback handled below
    }

    const savedLocal = localStorage.getItem(STORAGE_KEY);
    if (savedLocal) {
      try {
        const parsedLocal = JSON.parse(savedLocal);
        if (parsedLocal && Array.isArray(parsedLocal.frames) && parsedLocal.frames.length > 0) {
          loaded = parsedLocal;
          el.saveStatus.textContent = "Restored from localStorage";
        }
      } catch {
        // Ignore corrupt localStorage
      }
    }

    if (!loaded || !Array.isArray(loaded.frames)) {
      el.frameMeta.textContent = "No frames loaded. Start server.py or import JSON.";
      return;
    }

    state.datasetMeta = loaded;
    state.frames = loaded.frames.map(normalizeFrame);
    selectFrame(0);
  }

  init();
})();

import { useEffect, useRef, useState } from "react";
import {
  CELL_SIZE_M,
  DEFAULT_SCENARIO_A,
  DEFAULT_SCENARIO_B,
  GRID_COLS,
  GRID_ROWS,
  SIMULATION_DT,
  VENUE_HEIGHT_M,
  VENUE_LAYOUTS,
  VENUE_WIDTH_M,
  createSimulation,
  stepSimulation,
  type ScenarioConfig,
  type SimulationMetrics,
  type SimulationState,
  type SimulationViewMode,
  type VenueLayoutId,
} from "../lib/crowdSimulation";
import { videoAnalysisApi } from "../lib/videoAnalysis";
import type { PublicCrowdStatusResponse } from "../types/videoAnalysis";
import "./CrowdSimulation.css";

type PlaybackSpeed = 1 | 2 | 5 | 10;

function heatmapColor(count: number): string {
  if (count <= 0) return "transparent";
  // Illustrative simulated concentration stops across a 2m x 2m (4 m²) cell
  if (count === 1) return "rgba(14, 165, 233, 0.24)";
  if (count === 2) return "rgba(52, 211, 153, 0.34)";
  if (count <= 4) return "rgba(251, 191, 36, 0.46)";
  return "rgba(251, 113, 133, 0.62)";
}

function drawSimulationCanvas(
  canvas: HTMLCanvasElement | null,
  state: SimulationState,
  viewMode: SimulationViewMode,
) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const cssWidth = canvas.clientWidth || 640;
  const cssHeight = Math.round(cssWidth * (VENUE_HEIGHT_M / VENUE_WIDTH_M));
  const targetWidth = Math.round(cssWidth * dpr);
  const targetHeight = Math.round(cssHeight * dpr);

  if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
    canvas.width = targetWidth;
    canvas.height = targetHeight;
  }

  ctx.save();
  ctx.scale(dpr, dpr);

  const scaleX = cssWidth / VENUE_WIDTH_M;
  const scaleY = cssHeight / VENUE_HEIGHT_M;

  // 1. Background
  ctx.fillStyle = "#040a18";
  ctx.fillRect(0, 0, cssWidth, cssHeight);

  // 2. Heatmap cells (when heatmap or combined view is active)
  if (viewMode === "heatmap" || viewMode === "combined") {
    for (let r = 0; r < GRID_ROWS; r++) {
      for (let c = 0; c < GRID_COLS; c++) {
        const count = state.heatmapCounts[r * GRID_COLS + c];
        if (count <= 0) continue;
        ctx.fillStyle = heatmapColor(count);
        ctx.fillRect(
          c * CELL_SIZE_M * scaleX,
          r * CELL_SIZE_M * scaleY,
          CELL_SIZE_M * scaleX,
          CELL_SIZE_M * scaleY,
        );
      }
    }
  }

  // 3. Subtle 2m x 2m spatial gridlines
  ctx.strokeStyle = "rgba(148, 197, 255, 0.08)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let c = 1; c < GRID_COLS; c++) {
    const x = c * CELL_SIZE_M * scaleX;
    ctx.moveTo(x, 0);
    ctx.lineTo(x, cssHeight);
  }
  for (let r = 1; r < GRID_ROWS; r++) {
    const y = r * CELL_SIZE_M * scaleY;
    ctx.moveTo(0, y);
    ctx.lineTo(cssWidth, y);
  }
  ctx.stroke();

  // 4. Entrance zone indicator (left edge)
  ctx.fillStyle = "rgba(56, 189, 248, 0.08)";
  ctx.fillRect(0, 0, 1.4 * scaleX, cssHeight);
  ctx.save();
  ctx.translate(11, cssHeight / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.fillStyle = "rgba(148, 197, 255, 0.55)";
  ctx.font = "600 9px 'Plus Jakarta Sans', 'Segoe UI', sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("ENTRANCE / INFLOW ZONE", 0, 0);
  ctx.restore();

  // 5. Internal pathway obstacles / barriers
  for (const obs of state.obstacles) {
    const ox = obs.x * scaleX;
    const oy = obs.y * scaleY;
    const ow = obs.w * scaleX;
    const oh = obs.h * scaleY;
    ctx.fillStyle = "rgba(30, 58, 108, 0.85)";
    ctx.strokeStyle = "rgba(125, 211, 252, 0.45)";
    ctx.lineWidth = 1.25;
    ctx.fillRect(ox, oy, ow, oh);
    ctx.strokeRect(ox, oy, ow, oh);
    if (obs.label) {
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "600 9.5px 'Plus Jakarta Sans', 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(obs.label, ox + ow / 2, oy + oh / 2);
    }
  }

  // 6. Exits on right boundary
  for (const exit of state.exits) {
    const halfH = (exit.widthMeters * 0.5) * scaleY;
    const cy = exit.y * scaleY;
    const gateW = Math.max(7, 0.45 * scaleX);
    ctx.fillStyle = "#34d399";
    ctx.fillRect(cssWidth - gateW, cy - halfH, gateW, halfH * 2);

    ctx.fillStyle = "rgba(5, 11, 26, 0.85)";
    ctx.fillRect(cssWidth - 74, cy - 9, 64, 18);
    ctx.strokeStyle = "rgba(52, 211, 153, 0.55)";
    ctx.strokeRect(cssWidth - 74, cy - 9, 64, 18);
    ctx.fillStyle = "#a7f3d0";
    ctx.font = "700 9px 'Plus Jakarta Sans', 'Segoe UI', sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(`${exit.label} · ${exit.widthMeters.toFixed(1)}m`, cssWidth - 42, cy);
  }

  // 7. Animated human representations (when movement or combined view is active)
  if (viewMode === "movement" || viewMode === "combined") {
    const radius = Math.max(2.6, Math.min(4.2, 0.28 * scaleX));
    for (let i = 0; i < state.agents.length; i++) {
      const a = state.agents[i];
      if (a.completed) continue;
      const px = a.x * scaleX;
      const py = a.y * scaleY;
      const speed = Math.hypot(a.vx, a.vy);

      // Color shifts subtly from cyan (free-flowing) to amber (slowed/queued)
      ctx.fillStyle = speed < 0.45 ? "#fbbf24" : "#e0f2fe";
      ctx.beginPath();
      ctx.arc(px, py, radius, 0, Math.PI * 2);
      ctx.fill();

      if (speed > 0.15) {
        ctx.strokeStyle = "rgba(56, 189, 248, 0.65)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(px + (a.vx / speed) * (radius + 3), py + (a.vy / speed) * (radius + 3));
        ctx.stroke();
      }
    }
  }

  // 8. Outer venue border
  ctx.strokeStyle = "rgba(148, 197, 255, 0.32)";
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, cssWidth - 2, cssHeight - 2);

  ctx.restore();
}

interface ScenarioPanelProps {
  title: string;
  config: ScenarioConfig;
  metrics: SimulationMetrics;
  canvasRef: React.RefObject<HTMLCanvasElement | null>;
  disabledControls: boolean;
  onChangeConfig: (next: ScenarioConfig) => void;
}

function ScenarioPanel({
  title,
  config,
  metrics,
  canvasRef,
  disabledControls,
  onChangeConfig,
}: ScenarioPanelProps) {
  return (
    <div className="sim-panel">
      <div className="sim-panel-head">
        <h3>{title}</h3>
        <span className="sim-panel-tag">
          {config.exitCount} {config.exitCount === 1 ? "exit" : "exits"} · {config.exitWidthMeters.toFixed(1)} m
        </span>
      </div>

      <div className="sim-controls-grid">
        <label className="sim-control">
          <div className="sim-control-top">
            <span>Simulated population</span>
            <strong>{config.population} people</strong>
          </div>
          <input
            type="range"
            min={40}
            max={450}
            step={10}
            value={config.population}
            disabled={disabledControls}
            onChange={(e) => onChangeConfig({ ...config, population: Number(e.target.value) })}
          />
        </label>

        <label className="sim-control">
          <div className="sim-control-top">
            <span>Number of exits</span>
            <strong>{config.exitCount}</strong>
          </div>
          <input
            type="range"
            min={1}
            max={5}
            step={1}
            value={config.exitCount}
            disabled={disabledControls}
            onChange={(e) => onChangeConfig({ ...config, exitCount: Number(e.target.value) })}
          />
        </label>

        <label className="sim-control">
          <div className="sim-control-top">
            <span>Exit width (assumed)</span>
            <strong>{config.exitWidthMeters.toFixed(1)} m</strong>
          </div>
          <input
            type="range"
            min={1.0}
            max={5.0}
            step={0.5}
            value={config.exitWidthMeters}
            disabled={disabledControls}
            onChange={(e) => onChangeConfig({ ...config, exitWidthMeters: Number(e.target.value) })}
          />
        </label>

        <label className="sim-control">
          <div className="sim-control-top">
            <span>Venue layout</span>
          </div>
          <select
            value={config.layout}
            disabled={disabledControls}
            onChange={(e) => onChangeConfig({ ...config, layout: e.target.value as VenueLayoutId })}
          >
            {VENUE_LAYOUTS.map((layout) => (
              <option key={layout.id} value={layout.id}>
                {layout.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="sim-canvas-wrap">
        <canvas
          ref={canvasRef}
          className="sim-canvas"
          aria-label={`${title} top-down crowd flow simulation canvas`}
        />
      </div>

      <div className="sim-metrics-grid">
        <div className="sim-metric-tile">
          <span>Simulated remaining</span>
          <strong>{metrics.remainingCount}</strong>
        </div>
        <div className="sim-metric-tile">
          <span>Simulated completed</span>
          <strong>{metrics.completedCount}</strong>
        </div>
        <div className="sim-metric-tile">
          <span>Elapsed sim time</span>
          <strong>{metrics.elapsedSeconds.toFixed(1)} s</strong>
        </div>
        <div className="sim-metric-tile">
          <span>Peak sim concentration</span>
          <strong>{metrics.peakSpatialConcentrationPct.toFixed(1)}% ({metrics.peakCellCount})</strong>
        </div>
        <div className="sim-metric-tile">
          <span>Mean sim speed</span>
          <strong>{metrics.meanSpeedMetersPerSec.toFixed(2)} m/s</strong>
        </div>
        <div className="sim-metric-tile">
          <span>Slow / queued share</span>
          <strong>{metrics.queuedSharePct.toFixed(1)}%</strong>
        </div>
      </div>
    </div>
  );
}

export default function CrowdSimulation({ venueId }: { venueId: string }) {
  const [compareMode, setCompareMode] = useState(false);
  const [viewMode, setViewMode] = useState<SimulationViewMode>("combined");
  const [speed, setSpeed] = useState<PlaybackSpeed>(2);
  const [running, setRunning] = useState(false);

  const [configA, setConfigA] = useState<ScenarioConfig>(DEFAULT_SCENARIO_A);
  const [configB, setConfigB] = useState<ScenarioConfig>(DEFAULT_SCENARIO_B);

  const simARef = useRef<SimulationState>(createSimulation(DEFAULT_SCENARIO_A, 2026));
  const simBRef = useRef<SimulationState>(createSimulation(DEFAULT_SCENARIO_B, 2026));
  const canvasARef = useRef<HTMLCanvasElement | null>(null);
  const canvasBRef = useRef<HTMLCanvasElement | null>(null);

  const [metricsA, setMetricsA] = useState<SimulationMetrics>(() => simARef.current.metrics);
  const [metricsB, setMetricsB] = useState<SimulationMetrics>(() => simBRef.current.metrics);

  // Companion Actual Crowd Status (read-only integration)
  const [crowdStatus, setCrowdStatus] = useState<PublicCrowdStatusResponse | null>(null);
  const [crowdStatusFetchedAt, setCrowdStatusFetchedAt] = useState<string | null>(null);
  const [crowdStatusError, setCrowdStatusError] = useState("");

  useEffect(() => {
    let active = true;
    videoAnalysisApi.publicCrowdStatus
      .get(venueId)
      .then((res) => {
        if (active) {
          setCrowdStatus(res);
          setCrowdStatusFetchedAt(new Date().toLocaleString());
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setCrowdStatusError(
            err instanceof Error ? err.message : "Crowd status snapshot unavailable.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [venueId]);

  function resetSimulations(nextA = configA, nextB = configB) {
    setRunning(false);
    simARef.current = createSimulation(nextA, 2026);
    simBRef.current = createSimulation(nextB, 2026);
    setMetricsA(simARef.current.metrics);
    setMetricsB(simBRef.current.metrics);
    drawSimulationCanvas(canvasARef.current, simARef.current, viewMode);
    if (compareMode) {
      drawSimulationCanvas(canvasBRef.current, simBRef.current, viewMode);
    }
  }

  // Redraw when view mode or compare mode changes while paused
  useEffect(() => {
    drawSimulationCanvas(canvasARef.current, simARef.current, viewMode);
    if (compareMode) {
      drawSimulationCanvas(canvasBRef.current, simBRef.current, viewMode);
    }
  }, [viewMode, compareMode]);

  // Animation loop
  useEffect(() => {
    if (!running) return;
    let rafId = 0;
    let lastMetricSync = performance.now();

    const tick = (now: number) => {
      const steps = speed;
      for (let s = 0; s < steps; s++) {
        stepSimulation(simARef.current, SIMULATION_DT);
        if (compareMode) {
          stepSimulation(simBRef.current, SIMULATION_DT);
        }
      }

      drawSimulationCanvas(canvasARef.current, simARef.current, viewMode);
      if (compareMode) {
        drawSimulationCanvas(canvasBRef.current, simBRef.current, viewMode);
      }

      const bothDone =
        simARef.current.metrics.remainingCount === 0 &&
        (!compareMode || simBRef.current.metrics.remainingCount === 0);

      if (bothDone || now - lastMetricSync >= 100) {
        setMetricsA({ ...simARef.current.metrics });
        if (compareMode) setMetricsB({ ...simBRef.current.metrics });
        lastMetricSync = now;
      }

      if (bothDone) {
        setRunning(false);
        return;
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [running, speed, compareMode, viewMode]);

  function handleUpdateConfigA(next: ScenarioConfig) {
    setConfigA(next);
    if (!running) {
      simARef.current = createSimulation(next, 2026);
      setMetricsA(simARef.current.metrics);
      drawSimulationCanvas(canvasARef.current, simARef.current, viewMode);
    }
  }

  function handleUpdateConfigB(next: ScenarioConfig) {
    setConfigB(next);
    if (!running) {
      simBRef.current = createSimulation(next, 2026);
      setMetricsB(simBRef.current.metrics);
      drawSimulationCanvas(canvasBRef.current, simBRef.current, viewMode);
    }
  }

  const timeDelta = metricsB.elapsedSeconds - metricsA.elapsedSeconds;
  const concentrationDelta =
    metricsB.peakSpatialConcentrationPct - metricsA.peakSpatialConcentrationPct;

  return (
    <section
      className="crowd-sim-section"
      id="simulation"
      aria-labelledby="crowd-sim-title"
    >
      <div className="crowd-sim-shell">
        <div className="crowd-sim-header">
          <div>
            <span className="section-kicker">INTERACTIVE EDUCATIONAL DEMONSTRATION</span>
            <h2 id="crowd-sim-title">Crowd Flow Simulation &amp; Scenario Comparison</h2>
            <p>
              Explore how simulated population, exit count, exit width, and pathway geometry
              influence bottleneck formation on an illustrative 40 m × 24 m venue floorplan.
            </p>
          </div>
          <div className="sim-badge-row">
            <span className="sim-mode-badge">Simulated · Not Live Tracking</span>
          </div>
        </div>

        {/* Playback, View Mode & Comparison Toolbar */}
        <div className="sim-toolbar">
          <div className="sim-btn-group" role="group" aria-label="Simulation playback">
            <button
              type="button"
              className="cs-btn-primary"
              onClick={() => setRunning((prev) => !prev)}
            >
              {running ? "Pause" : "Start simulation"}
            </button>
            <button
              type="button"
              className="sim-pill-btn"
              onClick={() => resetSimulations()}
            >
              Reset
            </button>
          </div>

          <div className="sim-btn-group" role="group" aria-label="Simulation speed">
            <span className="sim-speed-label">Speed</span>
            {([1, 2, 5, 10] as const).map((factor) => (
              <button
                key={factor}
                type="button"
                className={`sim-pill-btn ${speed === factor ? "active" : ""}`}
                onClick={() => setSpeed(factor)}
              >
                {factor}x
              </button>
            ))}
          </div>

          <div className="sim-btn-group" role="group" aria-label="Visualization mode">
            {(
              [
                { id: "combined", label: "Combined view" },
                { id: "movement", label: "Crowd movement" },
                { id: "heatmap", label: "Density heatmap" },
              ] as const
            ).map((mode) => (
              <button
                key={mode.id}
                type="button"
                className={`sim-pill-btn ${viewMode === mode.id ? "active" : ""}`}
                onClick={() => setViewMode(mode.id)}
              >
                {mode.label}
              </button>
            ))}
          </div>

          <div className="sim-btn-group">
            <button
              type="button"
              className={`sim-pill-btn ${compareMode ? "active" : ""}`}
              onClick={() => {
                setRunning(false);
                setCompareMode((prev) => !prev);
              }}
            >
              {compareMode ? "Single scenario view" : "Compare scenarios (A vs B)"}
            </button>
          </div>
        </div>

        {/* Canvases & Adjustable Controls */}
        <div className={`sim-scenarios-grid ${compareMode ? "compare-active" : ""}`}>
          <ScenarioPanel
            title={compareMode ? configA.label : "Simulated Venue Concourse"}
            config={configA}
            metrics={metricsA}
            canvasRef={canvasARef}
            disabledControls={running}
            onChangeConfig={handleUpdateConfigA}
          />
          {compareMode && (
            <ScenarioPanel
              title={configB.label}
              config={configB}
              metrics={metricsB}
              canvasRef={canvasBRef}
              disabledControls={running}
              onChangeConfig={handleUpdateConfigB}
            />
          )}
        </div>

        {/* Consistent Heatmap Legend */}
        <div className="sim-heatmap-legend">
          <div className="sim-legend-scale">
            <span>Simulated spatial concentration (illustrative):</span>
            <span>Low</span>
            <span className="sim-legend-bar" aria-hidden="true" />
            <span>High</span>
          </div>
          <span>
            Each grid cell = 2 m × 2 m · Flow assumption: 1.3 persons / m / s · Pause to edit parameters
          </span>
        </div>

        {/* Comparison Summary + Reviewed Crowd Status Integration */}
        <div className="sim-bottom-grid">
          {compareMode && (
            <div className="sim-compare-summary">
              <h3>Scenario Comparison (Calculated Metrics)</h3>
              <div className="sim-compare-rows">
                <div className="sim-compare-row">
                  <span>Elapsed simulation time (B − A)</span>
                  <strong>
                    {timeDelta === 0
                      ? "0.0 s"
                      : `${timeDelta > 0 ? "+" : ""}${timeDelta.toFixed(1)} s`}
                  </strong>
                </div>
                <div className="sim-compare-row">
                  <span>Peak simulated concentration (B − A)</span>
                  <strong>
                    {concentrationDelta === 0
                      ? "0.0%"
                      : `${concentrationDelta > 0 ? "+" : ""}${concentrationDelta.toFixed(1)}%`}
                  </strong>
                </div>
                <div className="sim-compare-row">
                  <span>Slow / queued share (A vs B)</span>
                  <strong>
                    {metricsA.queuedSharePct.toFixed(1)}% vs {metricsB.queuedSharePct.toFixed(1)}%
                  </strong>
                </div>
                <div className="sim-compare-row">
                  <span>Completed count (A vs B)</span>
                  <strong>
                    {metricsA.completedCount} vs {metricsB.completedCount}
                  </strong>
                </div>
              </div>
            </div>
          )}

          <div className="sim-status-companion">
            <h3>Reviewed Venue Crowd Status (Actual Snapshot)</h3>
            {crowdStatus ? (
              <div className="sim-compare-rows">
                <div className="sim-compare-row">
                  <span>Source</span>
                  <strong>Committee-reviewed snapshot</strong>
                </div>
                <div className="sim-compare-row">
                  <span>Snapshot fetched</span>
                  <strong>{crowdStatusFetchedAt ?? "Unavailable"}</strong>
                </div>
                <div className="sim-compare-row">
                  <span>Verified pathway width</span>
                  <strong>
                    {crowdStatus.pathway_width_m !== null
                      ? `${crowdStatus.pathway_width_m} m`
                      : "Unavailable"}
                  </strong>
                </div>
                <div className="sim-compare-row">
                  <span>Reviewed crowd count</span>
                  <strong>
                    {crowdStatus.crowd_count !== null ? crowdStatus.crowd_count : "Unavailable"}
                  </strong>
                </div>
                <div className="sim-compare-row">
                  <span>Measured density</span>
                  <strong>
                    {crowdStatus.crowd_density_per_m2 !== null
                      ? `${crowdStatus.crowd_density_per_m2.toFixed(2)} people/m²`
                      : "Unavailable"}
                  </strong>
                </div>
              </div>
            ) : (
              <p className="sim-speed-label">
                {crowdStatusError || "No reviewed venue crowd status snapshot is currently published."}
              </p>
            )}
          </div>
        </div>

        <div className="sim-disclaimer">
          <strong>Educational Simulation Notice:</strong> All movement, exit times, and spatial
          concentration heatmaps above are computer-simulated using illustrative floorplan
          dimensions (40 m × 24 m) and flow assumptions. They are NOT live camera tracking,
          actual people counts, guaranteed evacuation times, or operational emergency guidance.
        </div>
      </div>
    </section>
  );
}

import { useEffect, useMemo, useState } from "react";
import {
  buildAbnormalFlowSeries,
  buildDailyCrowdCountSeries,
  buildSpatialConcentrationBars,
  buildSpatialDensitySeries,
  filterRecordsByDateRange,
  interpretCrowdCountTrend,
  summarizeCrowdAnalytics,
  type AbnormalFlowTimePoint,
  type AnalyticsDateRangePreset,
  type DailyCrowdCountPoint,
  type SpatialConcentrationBar,
  type SpatialDensityBarPoint,
} from "../../lib/crowdAnalytics";
import {
  getAbnormalFlowStatusLabel,
  videoAnalysisApi,
} from "../../lib/videoAnalysis";
import type {
  ExperimentalAbnormalFlowResult,
  ExperimentalSpatialConcentrationResult,
  PublicCrowdStatus,
  VideoAnalysisJob,
  VideoAnalysisResult,
} from "../../types/videoAnalysis";
import { Card } from "./DashboardPrimitives";
import "./AnalyticsWorkspace.css";

interface VideoSnapshotItem {
  job: VideoAnalysisJob;
  result: VideoAnalysisResult;
}

function CrowdCountLineChart({
  series,
}: {
  series: DailyCrowdCountPoint[];
}) {
  const [hovered, setHovered] = useState<{
    point: DailyCrowdCountPoint;
    xPct: number;
    yPct: number;
  } | null>(null);

  if (series.length === 0) {
    return (
      <div className="analytics-empty-state">
        <strong>No crowd-count records in this date range</strong>
        <p>
          Create and review a Public Crowd Status record from a completed video
          analysis, or widen the date filter above to inspect earlier records.
        </p>
      </div>
    );
  }

  const width = 760;
  const height = 260;
  const padL = 48;
  const padR = 24;
  const padT = 22;
  const padB = 36;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const maxY = Math.max(10, ...series.map((d) => d.maxCount));
  const yTicks = [0, Math.round(maxY * 0.25), Math.round(maxY * 0.5), Math.round(maxY * 0.75), maxY];

  const getX = (idx: number) =>
    series.length === 1
      ? padL + innerW / 2
      : padL + (idx / (series.length - 1)) * innerW;
  const getY = (val: number) => padT + innerH - (val / maxY) * innerH;

  const maxPath = series
    .map((p, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getY(p.maxCount).toFixed(1)}`)
    .join(" ");
  const avgPath = series
    .map((p, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getY(p.avgCount).toFixed(1)}`)
    .join(" ");

  return (
    <div className="analytics-svg-wrap" onMouseLeave={() => setHovered(null)}>
      <svg
        className="analytics-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Daily recorded crowd count line graph"
      >
        {yTicks.map((tick, idx) => {
          const y = getY(tick);
          return (
            <g key={`${tick}-${idx}`}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="rgba(148, 197, 255, 0.12)"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                fill="#94a3b8"
                fontSize="10.5"
              >
                {tick}
              </text>
            </g>
          );
        })}

        {series.length > 1 && (
          <>
            <path d={maxPath} fill="none" stroke="#38bdf8" strokeWidth="2.5" strokeLinejoin="round" />
            <path
              d={avgPath}
              fill="none"
              stroke="#34d399"
              strokeWidth="2"
              strokeDasharray="5 4"
              strokeLinejoin="round"
            />
          </>
        )}

        {series.map((point, idx) => {
          const x = getX(idx);
          const yMax = getY(point.maxCount);
          const yAvg = getY(point.avgCount);
          const showLabel =
            series.length <= 10 || idx === 0 || idx === series.length - 1 || idx % Math.ceil(series.length / 8) === 0;
          return (
            <g key={point.dateKey}>
              {showLabel && (
                <text
                  x={x}
                  y={height - 10}
                  textAnchor="middle"
                  fill="#94a3b8"
                  fontSize="10.5"
                >
                  {point.label}
                </text>
              )}
              <circle
                cx={x}
                cy={yAvg}
                r={4}
                fill="#34d399"
                stroke="#050b1a"
                strokeWidth="1.5"
              />
              <circle
                cx={x}
                cy={yMax}
                r={5}
                fill="#38bdf8"
                stroke="#050b1a"
                strokeWidth="1.5"
                style={{ cursor: "pointer" }}
                onMouseEnter={() =>
                  setHovered({
                    point,
                    xPct: (x / width) * 100,
                    yPct: (yMax / height) * 100,
                  })
                }
              />
            </g>
          );
        })}
      </svg>

      {hovered && (
        <div
          className="analytics-tooltip"
          style={{
            left: `${Math.min(76, Math.max(6, hovered.xPct))}%`,
            top: `${Math.max(4, hovered.yPct - 18)}%`,
          }}
        >
          <strong>{hovered.point.dateKey}</strong>
          <div>Max recorded: {hovered.point.maxCount} people</div>
          <div>Mean recorded: {hovered.point.avgCount} people</div>
          <div>Records: {hovered.point.recordCount}</div>
        </div>
      )}
    </div>
  );
}

function SpatialDensityBarChart({
  series,
}: {
  series: SpatialDensityBarPoint[];
}) {
  const [hovered, setHovered] = useState<{
    point: SpatialDensityBarPoint;
    xPct: number;
    yPct: number;
  } | null>(null);

  if (series.length === 0) {
    return (
      <div className="analytics-empty-state">
        <strong>No calibrated physical crowd-density measurements available</strong>
        <p>
          Historical spatial-density analytics require calibrated{" "}
          <code>crowd_density_per_m2</code> records (people per square metre).
          Experimental 16×16 spatial concentration grids currently exist only in
          temporary video-analysis jobs and will become available here once
          analysis results are persistently stored.
        </p>
      </div>
    );
  }

  const width = 760;
  const height = 250;
  const padL = 54;
  const padR = 24;
  const padT = 22;
  const padB = 38;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const maxY = Math.max(1.0, ...series.map((d) => d.densityPerM2));
  const yTicks = [0, maxY * 0.25, maxY * 0.5, maxY * 0.75, maxY];
  const slotW = innerW / series.length;
  const barW = Math.min(44, Math.max(12, slotW * 0.58));

  return (
    <div className="analytics-svg-wrap" onMouseLeave={() => setHovered(null)}>
      <svg
        className="analytics-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Calibrated spatial density bar graph in people per square metre"
      >
        {yTicks.map((tick, idx) => {
          const y = padT + innerH - (tick / maxY) * innerH;
          return (
            <g key={`${tick}-${idx}`}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="rgba(148, 197, 255, 0.12)"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                fill="#94a3b8"
                fontSize="10.5"
              >
                {tick.toFixed(1)}
              </text>
            </g>
          );
        })}

        {series.map((point, idx) => {
          const cx = padL + slotW * idx + slotW / 2;
          const barH = Math.max(2, (point.densityPerM2 / maxY) * innerH);
          const x = cx - barW / 2;
          const y = padT + innerH - barH;
          return (
            <g key={point.id}>
              <rect
                x={x}
                y={y}
                width={barW}
                height={barH}
                rx={5}
                fill="#60a5fa"
                opacity={hovered?.point.id === point.id ? 1 : 0.85}
                style={{ cursor: "pointer" }}
                onMouseEnter={() =>
                  setHovered({
                    point,
                    xPct: (cx / width) * 100,
                    yPct: (y / height) * 100,
                  })
                }
              />
              <text
                x={cx}
                y={height - 12}
                textAnchor="middle"
                fill="#94a3b8"
                fontSize="10"
              >
                {point.label}
              </text>
            </g>
          );
        })}
      </svg>

      {hovered && (
        <div
          className="analytics-tooltip"
          style={{
            left: `${Math.min(72, Math.max(6, hovered.xPct))}%`,
            top: `${Math.max(4, hovered.yPct - 18)}%`,
          }}
        >
          <strong>{hovered.point.fullTimestamp}</strong>
          <div>Density: {hovered.point.densityPerM2.toFixed(2)} people/m²</div>
          <div>Recorded count: {hovered.point.crowdCount}</div>
          {hovered.point.pathwayAreaM2 !== null && (
            <div>Verified area: {hovered.point.pathwayAreaM2} m²</div>
          )}
        </div>
      )}
    </div>
  );
}

function SpatialConcentrationBarChart({
  bars,
}: {
  bars: SpatialConcentrationBar[];
}) {
  const [hovered, setHovered] = useState<{
    bar: SpatialConcentrationBar;
    xPct: number;
    yPct: number;
  } | null>(null);

  if (bars.length === 0) return null;

  const width = 760;
  const height = 240;
  const padL = 48;
  const padR = 24;
  const padT = 22;
  const padB = 36;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;
  const maxY = Math.max(10, ...bars.map((b) => b.percentage));
  const slotW = innerW / bars.length;
  const barW = Math.min(54, Math.max(20, slotW * 0.56));
  const yTicks = [0, Number((maxY * 0.5).toFixed(1)), Number(maxY.toFixed(1))];

  return (
    <div className="analytics-svg-wrap" onMouseLeave={() => setHovered(null)}>
      <svg
        className="analytics-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Relative spatial concentration distribution bar chart"
      >
        {yTicks.map((tick, idx) => {
          const y = padT + innerH - (tick / maxY) * innerH;
          return (
            <g key={`${tick}-${idx}`}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="rgba(148, 197, 255, 0.12)"
                strokeDasharray="3 3"
              />
              <text x={padL - 8} y={y + 4} textAnchor="end" fill="#94a3b8" fontSize="10.5">
                {tick}%
              </text>
            </g>
          );
        })}

        {bars.map((bar, idx) => {
          const cx = padL + slotW * idx + slotW / 2;
          const barH = Math.max(3, (bar.percentage / maxY) * innerH);
          const x = cx - barW / 2;
          const y = padT + innerH - barH;
          return (
            <g key={bar.cellKey}>
              <rect
                x={x}
                y={y}
                width={barW}
                height={barH}
                rx={5}
                fill={bar.isPeak ? "#38bdf8" : "#60a5fa"}
                opacity={hovered?.bar.cellKey === bar.cellKey ? 1 : 0.86}
                style={{ cursor: "pointer" }}
                onMouseEnter={() =>
                  setHovered({ bar, xPct: (cx / width) * 100, yPct: (y / height) * 100 })
                }
              />
              <text x={cx} y={y - 6} textAnchor="middle" fill="#cbd5e1" fontSize="10">
                {bar.percentage.toFixed(1)}%
              </text>
              <text x={cx} y={height - 12} textAnchor="middle" fill="#94a3b8" fontSize="10">
                {bar.label}
              </text>
            </g>
          );
        })}
      </svg>

      {hovered && (
        <div
          className="analytics-tooltip"
          style={{
            left: `${Math.min(72, Math.max(6, hovered.xPct))}%`,
            top: `${Math.max(4, hovered.yPct - 18)}%`,
          }}
        >
          <strong>
            Grid Cell Row {hovered.bar.row + 1}, Col {hovered.bar.col + 1}
            {hovered.bar.isPeak ? " (Peak)" : ""}
          </strong>
          <div>Relative concentration: {hovered.bar.percentage.toFixed(1)}%</div>
          <div>16×16 image-space share (not people/m²)</div>
        </div>
      )}
    </div>
  );
}

function AbnormalFlowTimeSeriesChart({
  series,
}: {
  series: AbnormalFlowTimePoint[];
}) {
  const [hovered, setHovered] = useState<{
    point: AbnormalFlowTimePoint;
    xPct: number;
    yPct: number;
  } | null>(null);

  if (series.length === 0) return null;

  const width = 760;
  const height = 240;
  const padL = 48;
  const padR = 46;
  const padT = 22;
  const padB = 36;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;
  const maxMag = Math.max(1, ...series.map((p) => p.meanMagnitude));

  const getX = (idx: number) =>
    series.length === 1 ? padL + innerW / 2 : padL + (idx / (series.length - 1)) * innerW;
  const getYMag = (val: number) => padT + innerH - (val / maxMag) * innerH;
  const getYEnt = (val: number) => padT + innerH - Math.min(1, Math.max(0, val)) * innerH;

  const magPath = series
    .map((p, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getYMag(p.meanMagnitude).toFixed(1)}`)
    .join(" ");
  const entPath = series
    .map((p, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getYEnt(p.directionalEntropy).toFixed(1)}`)
    .join(" ");

  return (
    <div className="analytics-svg-wrap" onMouseLeave={() => setHovered(null)}>
      <svg
        className="analytics-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Optical flow magnitude and directional entropy across sampled frame pairs"
      >
        {[0, 0.5, 1].map((frac, idx) => {
          const y = padT + innerH - frac * innerH;
          return (
            <g key={idx}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="rgba(148, 197, 255, 0.12)"
                strokeDasharray="3 3"
              />
              <text x={padL - 8} y={y + 4} textAnchor="end" fill="#38bdf8" fontSize="10">
                {(maxMag * frac).toFixed(2)}
              </text>
              <text x={width - padR + 8} y={y + 4} textAnchor="start" fill="#34d399" fontSize="10">
                {frac.toFixed(1)}
              </text>
            </g>
          );
        })}

        {series.length > 1 && (
          <>
            <path d={magPath} fill="none" stroke="#38bdf8" strokeWidth="2.3" strokeLinejoin="round" />
            <path
              d={entPath}
              fill="none"
              stroke="#34d399"
              strokeWidth="2"
              strokeDasharray="5 4"
              strokeLinejoin="round"
            />
          </>
        )}

        {series.map((pt, idx) => {
          const x = getX(idx);
          const yM = getYMag(pt.meanMagnitude);
          const yE = getYEnt(pt.directionalEntropy);
          const showLabel =
            series.length <= 10 || idx === 0 || idx === series.length - 1 || idx % Math.ceil(series.length / 8) === 0;
          return (
            <g key={`${pt.timestampSeconds}-${idx}`}>
              {showLabel && (
                <text x={x} y={height - 12} textAnchor="middle" fill="#94a3b8" fontSize="10">
                  {pt.label}
                </text>
              )}
              <circle cx={x} cy={yM} r={3.5} fill="#38bdf8" stroke="#071126" strokeWidth="1.2" />
              <circle cx={x} cy={yE} r={3} fill="#34d399" stroke="#071126" strokeWidth="1.2" />
              <rect
                x={x - 12}
                y={padT}
                width={24}
                height={innerH}
                fill="transparent"
                style={{ cursor: "pointer" }}
                onMouseEnter={() =>
                  setHovered({ point: pt, xPct: (x / width) * 100, yPct: (yM / height) * 100 })
                }
              />
            </g>
          );
        })}
      </svg>

      {hovered && (
        <div
          className="analytics-tooltip"
          style={{
            left: `${Math.min(72, Math.max(6, hovered.xPct))}%`,
            top: `${Math.max(4, hovered.yPct - 18)}%`,
          }}
        >
          <strong>Timestamp {hovered.point.label}</strong>
          <div>Mean magnitude: {hovered.point.meanMagnitude.toFixed(3)} px/frame</div>
          <div>Directional entropy: {hovered.point.directionalEntropy.toFixed(3)} (0–1)</div>
          {hovered.point.dominantDirectionDeg !== null && (
            <div>Dominant direction: {hovered.point.dominantDirectionDeg.toFixed(0)}°</div>
          )}
        </div>
      )}
    </div>
  );
}

export default function AnalyticsWorkspace() {
  const [records, setRecords] = useState<PublicCrowdStatus[]>([]);
  const [snapshots, setSnapshots] = useState<VideoSnapshotItem[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [datePreset, setDatePreset] = useState<AnalyticsDateRangePreset>("30d");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");

    Promise.all([
      videoAnalysisApi.publicCrowdStatus.getAll(),
      videoAnalysisApi.list().catch(() => [] as VideoAnalysisJob[]),
    ])
      .then(async ([statusRes, jobsRes]) => {
        if (!active) return;
        setRecords(statusRes);

        const completedJobs = jobsRes
          .filter((j) => j.status === "completed")
          .slice(0, 8);
        if (completedJobs.length === 0) {
          setSnapshots([]);
          return;
        }

        const settled = await Promise.allSettled(
          completedJobs.map(async (job) => ({
            job,
            result: await videoAnalysisApi.result(job.job_id),
          })),
        );
        if (!active) return;
        const loadedSnapshots = settled
          .filter((r): r is PromiseFulfilledResult<VideoSnapshotItem> => r.status === "fulfilled")
          .map((r) => r.value);
        setSnapshots(loadedSnapshots);
        if (loadedSnapshots.length > 0) {
          setSelectedJobId(loadedSnapshots[0].job.job_id);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Historical venue records could not be loaded.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const selectedSnapshot = useMemo(() => {
    if (snapshots.length === 0) return null;
    return snapshots.find((s) => s.job.job_id === selectedJobId) ?? snapshots[0];
  }, [snapshots, selectedJobId]);

  const spatialData: ExperimentalSpatialConcentrationResult | null =
    selectedSnapshot?.result.experimental_spatial_concentration ?? null;
  const spatialBars = useMemo(
    () => buildSpatialConcentrationBars(spatialData, 8),
    [spatialData],
  );
  const flowData: ExperimentalAbnormalFlowResult | null =
    selectedSnapshot?.result.experimental_abnormal_flow ?? null;
  const flowSeries = useMemo(() => buildAbnormalFlowSeries(flowData), [flowData]);

  const filteredRecords = useMemo(
    () => filterRecordsByDateRange(records, datePreset, customStart, customEnd),
    [records, datePreset, customStart, customEnd],
  );

  const summary = useMemo(
    () => summarizeCrowdAnalytics(filteredRecords),
    [filteredRecords],
  );
  const dailySeries = useMemo(
    () => buildDailyCrowdCountSeries(filteredRecords),
    [filteredRecords],
  );
  const densitySeries = useMemo(
    () => buildSpatialDensitySeries(filteredRecords),
    [filteredRecords],
  );

  const statusBreakdown = useMemo(() => {
    const counts = {
      APPROVED: 0,
      REJECTED: 0,
      PENDING_REVIEW: 0,
      NOT_ASSESSED: 0,
      WITHDRAWN: 0,
      SUPERSEDED: 0,
    };
    for (const r of filteredRecords) {
      counts[r.unusual_movement_status] = (counts[r.unusual_movement_status] ?? 0) + 1;
    }
    return counts;
  }, [filteredRecords]);

  return (
    <div className="analytics-workspace">
      {/* Date Range Filters */}
      <Card className="analytics-filter-bar">
        <div className="analytics-filter-pills" role="group" aria-label="Analytics date range">
          {(
            [
              { id: "today", label: "Today" },
              { id: "7d", label: "Last 7 Days" },
              { id: "30d", label: "Last 30 Days" },
              { id: "custom", label: "Custom" },
            ] as const
          ).map((preset) => (
            <button
              key={preset.id}
              type="button"
              className={`analytics-filter-btn ${datePreset === preset.id ? "active" : ""}`}
              onClick={() => setDatePreset(preset.id)}
            >
              {preset.label}
            </button>
          ))}
        </div>

        {datePreset === "custom" && (
          <div className="analytics-custom-dates">
            <label>
              From{" "}
              <input
                type="date"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
              />
            </label>
            <label>
              To{" "}
              <input
                type="date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
              />
            </label>
          </div>
        )}
      </Card>

      {loading && (
        <Card className="analytics-kpi-card">
          <p className="analytics-kpi-note">Loading persisted venue records…</p>
        </Card>
      )}
      {!loading && error && (
        <Card className="analytics-kpi-card">
          <p className="pcs-error" role="alert">{error}</p>
        </Card>
      )}

      {!loading && !error && (
        <>
          {/* Overview KPIs */}
          <div className="analytics-kpi-grid">
        <Card className="analytics-kpi-card">
          <span className="analytics-kpi-label">Persisted Status Records</span>
          <strong className="analytics-kpi-value">{summary.totalRecords}</strong>
          <span className="analytics-kpi-note">
            Durable <code>public_crowd_status</code> entries for this venue
          </span>
        </Card>
        <Card className="analytics-kpi-card">
          <span className="analytics-kpi-label">Mean Recorded Count</span>
          <strong className="analytics-kpi-value">
            {summary.averageMaxCount !== null ? summary.averageMaxCount : "—"}
          </strong>
          <span className="analytics-kpi-note">
            Mean of recorded crowd counts (not total venue population)
          </span>
        </Card>
        <Card className="analytics-kpi-card">
          <span className="analytics-kpi-label">Highest Recorded Count</span>
          <strong className="analytics-kpi-value">
            {summary.highestMaxCount !== null ? summary.highestMaxCount : "—"}
          </strong>
          <span className="analytics-kpi-note">
            Highest maximum recorded crowd count across selected records
          </span>
        </Card>
        <Card className="analytics-kpi-card">
          <span className="analytics-kpi-label">Calibrated Density Records</span>
          <strong className="analytics-kpi-value">{summary.calibratedDensityCount}</strong>
          <span className="analytics-kpi-note">
            {summary.earliestDate && summary.latestDate
              ? `Coverage: ${summary.earliestDate} – ${summary.latestDate}`
              : "No date coverage in range"}
          </span>
        </Card>
      </div>

      {/* 1. Crowd Counting Analytics — LINE GRAPH */}
      <Card className="analytics-chart-card">
        <div className="analytics-chart-head">
          <div>
            <h2>Crowd Counting Analytics</h2>
            <p>
              Daily maximum recorded crowd count from persisted{" "}
              <code>public_crowd_status</code> records — not actual total venue
              population.
            </p>
          </div>
          <span className="analytics-source-pill">Source: public_crowd_status</span>
        </div>

        <div className="analytics-legend">
          <span><i className="legend-swatch max" /> Maximum recorded count</span>
          <span><i className="legend-swatch avg" /> Average recorded count</span>
        </div>

        <CrowdCountLineChart series={dailySeries} />

        <div className="analytics-interpretation">
          <strong>Trend observation:</strong> {interpretCrowdCountTrend(dailySeries)}
        </div>
      </Card>

      {/* 2. Spatial Density Analytics — BAR GRAPH */}
      <Card className="analytics-chart-card">
        <div className="analytics-chart-head">
          <div>
            <h2>Spatial Density Analytics</h2>
            <p>
              {densitySeries.length > 0
                ? "Calibrated physical crowd density measurements in people per square metre (crowd_density_per_m2) for this venue."
                : "Relative 16×16 image-space spatial concentration (%) from completed video analysis — not physical people/m²."}
            </p>
          </div>
          <span className="analytics-source-pill">
            {densitySeries.length > 0
              ? "Calibrated measurements"
              : spatialBars.length > 0
                ? "Latest analysis · Relative %"
                : "No spatial data"}
          </span>
        </div>

        {snapshots.length > 0 && (
          <div className="analytics-snapshot-bar">
            <span>
              <strong>Video snapshot:</strong> {selectedSnapshot?.job.filename} (
              {selectedSnapshot ? new Date(selectedSnapshot.job.updated_at).toLocaleString() : "—"})
            </span>
            {snapshots.length > 1 && (
              <select
                className="analytics-snapshot-select"
                aria-label="Select analysed video snapshot"
                value={selectedSnapshot?.job.job_id ?? ""}
                onChange={(e) => setSelectedJobId(e.target.value)}
              >
                {snapshots.map((s) => (
                  <option key={s.job.job_id} value={s.job.job_id}>
                    {s.job.filename} ({new Date(s.job.updated_at).toLocaleString()})
                  </option>
                ))}
              </select>
            )}
          </div>
        )}

        {densitySeries.length > 0 ? (
          <>
            <div className="analytics-legend">
              <span><i className="legend-swatch bar" /> Measured crowd density (people/m²)</span>
            </div>
            <SpatialDensityBarChart series={densitySeries} />
            <div className="analytics-interpretation">
              <strong>Density observation:</strong> Showing {densitySeries.length} calibrated
              session(s) scoped strictly to this venue, ranging from{" "}
              {Math.min(...densitySeries.map((d) => d.densityPerM2)).toFixed(2)} to{" "}
              {Math.max(...densitySeries.map((d) => d.densityPerM2)).toFixed(2)} people/m².
            </div>
          </>
        ) : spatialBars.length > 0 && spatialData ? (
          <>
            <div className="analytics-legend">
              <span><i className="legend-swatch peak" /> Peak grid cell (%)</span>
              <span><i className="legend-swatch bar" /> Top active 16×16 cells (%)</span>
            </div>
            <SpatialConcentrationBarChart bars={spatialBars} />
            <div className="analytics-interpretation">
              <strong>Spatial concentration summary:</strong> Showing top {spatialBars.length} active
              grid cell(s) from <code>{selectedSnapshot?.job.filename}</code> (
              {spatialData.frames_with_detections} of {spatialData.total_frames_analyzed} sampled
              frames had detections). Peak cell:{" "}
              {spatialData.peak_cell
                ? `Row ${spatialData.peak_cell[0] + 1}, Col ${spatialData.peak_cell[1] + 1}`
                : "None"}
              . Percentages reflect relative image-space distribution, not physical crowd density.
            </div>
          </>
        ) : (
          <SpatialDensityBarChart series={[]} />
        )}
      </Card>

      {/* 3. Abnormal Flow Analysis */}
      <Card className="trend-analysis-card">
        <div className="analytics-chart-head">
          <div>
            <h2>Abnormal Flow Analysis</h2>
            <p>
              Experimental dense optical-flow descriptors from{" "}
              {selectedSnapshot ? (
                <>latest selected analysis (<code>{selectedSnapshot.job.filename}</code>)</>
              ) : (
                "completed video analyses"
              )}{" "}
              — single-video motion indicators, not a multi-day trend or safety prediction.
            </p>
          </div>
          <span className="analytics-source-pill">
            {flowData ? `Status: ${getAbnormalFlowStatusLabel(flowData.status)}` : "No video analysis"}
          </span>
        </div>

        {flowData && flowData.status === "completed" ? (
          <>
            <div className="analytics-mini-kpis">
              <div className="analytics-mini-kpi">
                <span>Mean Magnitude</span>
                <strong>
                  {flowData.mean_magnitude !== null ? `${flowData.mean_magnitude.toFixed(3)} px/frame` : "—"}
                </strong>
              </div>
              <div className="analytics-mini-kpi">
                <span>Directional Entropy</span>
                <strong>
                  {flowData.mean_directional_entropy !== null
                    ? `${flowData.mean_directional_entropy.toFixed(3)} (0–1)`
                    : "—"}
                </strong>
              </div>
              <div className="analytics-mini-kpi">
                <span>Magnitude Variation</span>
                <strong>
                  {flowData.temporal_magnitude_variation !== null
                    ? `${flowData.temporal_magnitude_variation.toFixed(3)} σ`
                    : "—"}
                </strong>
              </div>
              <div className="analytics-mini-kpi">
                <span>Entropy Variation</span>
                <strong>
                  {flowData.temporal_entropy_variation !== null
                    ? `${flowData.temporal_entropy_variation.toFixed(3)} σ`
                    : "—"}
                </strong>
              </div>
            </div>

            {flowSeries.length > 0 ? (
              <>
                <div className="analytics-legend">
                  <span><i className="legend-swatch max" /> Mean magnitude (px/frame, left axis)</span>
                  <span><i className="legend-swatch entropy" /> Directional entropy (0–1, right axis)</span>
                </div>
                <AbnormalFlowTimeSeriesChart series={flowSeries} />
                <div className="analytics-interpretation">
                  <strong>Optical-flow observation:</strong> Plotted {flowSeries.length} sampled
                  frame-pair(s) from <code>{selectedSnapshot?.job.filename}</code> (
                  {flowData.effective_pairs_per_second !== null
                    ? `${flowData.effective_pairs_per_second.toFixed(2)} pairs/sec`
                    : "rate N/A"}
                  ). Higher directional entropy (closer to 1.0) indicates multi-directional motion.
                </div>
              </>
            ) : (
              <div className="analytics-interpretation">
                <strong>Aggregate summary only:</strong> Per-pair time-series points were not
                included in this result ({flowData.pairs_analyzed ?? 0} pairs analysed).
              </div>
            )}
          </>
        ) : (
          <div className="analytics-empty-state">
            <strong>
              {flowData
                ? `Optical-flow measurements ${getAbnormalFlowStatusLabel(flowData.status).toLowerCase()}`
                : "No completed optical-flow measurements available"}
            </strong>
            <p>
              {flowData?.status === "not_requested"
                ? `Experimental optical flow was not enabled for ${selectedSnapshot?.job.filename}. Enable optical-flow analysis when uploading a video to inspect motion descriptors.`
                : flowData?.error_message ||
                  "Upload and complete a video analysis with experimental optical flow enabled to view frame-pair motion magnitude and directional entropy."}
            </p>
          </div>
        )}

        {filteredRecords.length > 0 && (
          <div className="analytics-interpretation">
            <strong>Committee-Reported Unusual Movement Status</strong>{" "}
            <span>(categorical workflow status from <code>public_crowd_status</code> — separate from experimental optical-flow analysis):</span>{" "}
            Approved (unusual movement observed): {statusBreakdown.APPROVED} · Rejected (no unusual movement):{" "}
            {statusBreakdown.REJECTED} · Pending / Not Assessed:{" "}
            {statusBreakdown.PENDING_REVIEW + statusBreakdown.NOT_ASSESSED} · Superseded / Withdrawn:{" "}
            {statusBreakdown.SUPERSEDED + statusBreakdown.WITHDRAWN}.
          </div>
        )}
      </Card>

      <div className="analytics-disclaimer">
        <strong>Scientific &amp; Analytical Integrity Notice:</strong> Historical charts above use
        only persisted <code>public_crowd_status</code> records for your assigned venue.
        Optical-flow and spatial-concentration indicators are experimental movement-pattern
        descriptors, not panic, stampede, or emergency predictions.
      </div>
        </>
      )}
    </div>
  );
}

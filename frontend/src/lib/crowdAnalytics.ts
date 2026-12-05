/* Pure analytical aggregation helpers for persisted PublicCrowdStatus records
 * and completed VideoAnalysisResult snapshots */
import type {
  ExperimentalAbnormalFlowResult,
  ExperimentalSpatialConcentrationResult,
  PublicCrowdStatus,
} from "../types/videoAnalysis";

export type AnalyticsDateRangePreset = "today" | "7d" | "30d" | "custom";

export interface SpatialConcentrationBar {
  cellKey: string;
  label: string;
  row: number;
  col: number;
  percentage: number;
  isPeak: boolean;
}

export interface AbnormalFlowTimePoint {
  timestampSeconds: number;
  label: string;
  meanMagnitude: number;
  directionalEntropy: number;
  dominantDirectionDeg: number | null;
}

export interface DailyCrowdCountPoint {
  dateKey: string; // YYYY-MM-DD
  label: string;   // e.g. Dec 03
  avgCount: number;
  maxCount: number;
  recordCount: number;
}

export interface SpatialDensityBarPoint {
  id: string;
  dateKey: string;
  label: string;
  fullTimestamp: string;
  densityPerM2: number;
  crowdCount: number;
  pathwayAreaM2: number | null;
}

export interface CrowdAnalyticsSummary {
  totalRecords: number;
  averageMaxCount: number | null;
  highestMaxCount: number | null;
  calibratedDensityCount: number;
  earliestDate: string | null;
  latestDate: string | null;
}

export function filterRecordsByDateRange(
  records: PublicCrowdStatus[],
  preset: AnalyticsDateRangePreset,
  customStart: string,
  customEnd: string,
  now: Date = new Date(),
): PublicCrowdStatus[] {
  const startOfToday = new Date(now);
  startOfToday.setHours(0, 0, 0, 0);

  let minMs = -Infinity;
  let maxMs = Infinity;

  if (preset === "today") {
    minMs = startOfToday.getTime();
    maxMs = now.getTime() + 86_400_000;
  } else if (preset === "7d") {
    minMs = startOfToday.getTime() - 6 * 86_400_000;
  } else if (preset === "30d") {
    minMs = startOfToday.getTime() - 29 * 86_400_000;
  } else if (preset === "custom") {
    if (customStart) {
      const parsedStart = new Date(`${customStart}T00:00:00`);
      if (!Number.isNaN(parsedStart.getTime())) minMs = parsedStart.getTime();
    }
    if (customEnd) {
      const parsedEnd = new Date(`${customEnd}T23:59:59.999`);
      if (!Number.isNaN(parsedEnd.getTime())) maxMs = parsedEnd.getTime();
    }
  }

  return records.filter((record) => {
    const ts = new Date(record.approved_at || record.created_at).getTime();
    if (Number.isNaN(ts)) return false;
    return ts >= minMs && ts <= maxMs;
  });
}

function formatShortDate(dateKey: string): string {
  const parsed = new Date(`${dateKey}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return dateKey;
  return parsed.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function buildDailyCrowdCountSeries(
  records: PublicCrowdStatus[],
): DailyCrowdCountPoint[] {
  const buckets = new Map<string, number[]>();

  for (const record of records) {
    const rawTs = record.approved_at || record.created_at;
    const parsed = new Date(rawTs);
    if (Number.isNaN(parsed.getTime())) continue;
    const dateKey = parsed.toISOString().slice(0, 10);
    const list = buckets.get(dateKey) ?? [];
    list.push(record.crowd_count);
    buckets.set(dateKey, list);
  }

  return Array.from(buckets.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([dateKey, counts]) => {
      const sum = counts.reduce((acc, v) => acc + v, 0);
      return {
        dateKey,
        label: formatShortDate(dateKey),
        avgCount: Number((sum / counts.length).toFixed(1)),
        maxCount: Math.max(...counts),
        recordCount: counts.length,
      };
    });
}

export function buildSpatialDensitySeries(
  records: PublicCrowdStatus[],
): SpatialDensityBarPoint[] {
  return records
    .filter(
      (record) =>
        record.crowd_density_per_m2 !== null &&
        Number.isFinite(record.crowd_density_per_m2) &&
        record.crowd_density_per_m2 >= 0,
    )
    .sort((a, b) => {
      const ta = new Date(a.approved_at || a.created_at).getTime();
      const tb = new Date(b.approved_at || b.created_at).getTime();
      return ta - tb;
    })
    .map((record) => {
      const rawTs = record.approved_at || record.created_at;
      const dateKey = rawTs.slice(0, 10);
      return {
        id: record.id,
        dateKey,
        label: formatShortDate(dateKey),
        fullTimestamp: new Date(rawTs).toLocaleString(),
        densityPerM2: Number((record.crowd_density_per_m2 as number).toFixed(2)),
        crowdCount: record.crowd_count,
        pathwayAreaM2: record.pathway_area_m2,
      };
    });
}

export function summarizeCrowdAnalytics(
  records: PublicCrowdStatus[],
): CrowdAnalyticsSummary {
  if (records.length === 0) {
    return {
      totalRecords: 0,
      averageMaxCount: null,
      highestMaxCount: null,
      calibratedDensityCount: 0,
      earliestDate: null,
      latestDate: null,
    };
  }

  const counts = records.map((r) => r.crowd_count);
  const sum = counts.reduce((acc, v) => acc + v, 0);
  const timestamps = records
    .map((r) => new Date(r.approved_at || r.created_at).getTime())
    .filter((t) => !Number.isNaN(t))
    .sort((a, b) => a - b);

  const calibratedDensityCount = records.filter(
    (r) => r.crowd_density_per_m2 !== null && Number.isFinite(r.crowd_density_per_m2),
  ).length;

  return {
    totalRecords: records.length,
    averageMaxCount: Number((sum / records.length).toFixed(1)),
    highestMaxCount: Math.max(...counts),
    calibratedDensityCount,
    earliestDate: timestamps.length > 0 ? new Date(timestamps[0]).toLocaleDateString() : null,
    latestDate: timestamps.length > 0 ? new Date(timestamps[timestamps.length - 1]).toLocaleDateString() : null,
  };
}

export function interpretCrowdCountTrend(series: DailyCrowdCountPoint[]): string {
  if (series.length === 0) {
    return "No persisted crowd status records exist in the selected date range.";
  }
  if (series.length === 1) {
    return `Across 1 available recorded date (${series[0].label}), the maximum recorded crowd count was ${series[0].maxCount} across ${series[0].recordCount} record(s).`;
  }
  const first = series[0];
  const last = series[series.length - 1];
  const diff = last.maxCount - first.maxCount;
  if (diff > 0) {
    return `Across the available recorded dates (${first.label} to ${last.label}), the maximum recorded crowd count increased by ${diff} (from ${first.maxCount} to ${last.maxCount}).`;
  }
  if (diff < 0) {
    return `Across the available recorded dates (${first.label} to ${last.label}), the maximum recorded crowd count decreased by ${Math.abs(diff)} (from ${first.maxCount} to ${last.maxCount}).`;
  }
  return `Across the available recorded dates (${first.label} to ${last.label}), the maximum recorded crowd count remained steady at ${last.maxCount}.`;
}

export function buildSpatialConcentrationBars(
  spatial: ExperimentalSpatialConcentrationResult | null | undefined,
  maxBars: number = 8,
): SpatialConcentrationBar[] {
  if (!spatial || !Array.isArray(spatial.relative_concentration)) return [];
  const peakRow = spatial.peak_cell ? spatial.peak_cell[0] : -1;
  const peakCol = spatial.peak_cell ? spatial.peak_cell[1] : -1;

  const cells: SpatialConcentrationBar[] = [];
  for (let r = 0; r < spatial.relative_concentration.length; r += 1) {
    const rowArr = spatial.relative_concentration[r];
    if (!Array.isArray(rowArr)) continue;
    for (let c = 0; c < rowArr.length; c += 1) {
      const raw = rowArr[c];
      if (typeof raw !== "number" || !Number.isFinite(raw) || raw <= 0) continue;
      cells.push({
        cellKey: `r${r}-c${c}`,
        label: `R${r + 1}·C${c + 1}`,
        row: r,
        col: c,
        percentage: Number((raw * 100).toFixed(1)),
        isPeak: r === peakRow && c === peakCol,
      });
    }
  }

  return cells
    .sort((a, b) => b.percentage - a.percentage)
    .slice(0, Math.max(1, maxBars));
}

export function buildAbnormalFlowSeries(
  flow: ExperimentalAbnormalFlowResult | null | undefined,
): AbnormalFlowTimePoint[] {
  if (!flow || flow.status !== "completed" || !Array.isArray(flow.per_pair_results)) {
    return [];
  }
  return [...flow.per_pair_results]
    .filter(
      (p) =>
        Number.isFinite(p.timestamp_seconds) &&
        Number.isFinite(p.mean_magnitude) &&
        Number.isFinite(p.directional_entropy),
    )
    .sort((a, b) => a.timestamp_seconds - b.timestamp_seconds)
    .map((p) => ({
      timestampSeconds: Number(p.timestamp_seconds.toFixed(2)),
      label: `${p.timestamp_seconds.toFixed(1)}s`,
      meanMagnitude: Number(p.mean_magnitude.toFixed(3)),
      directionalEntropy: Number(p.directional_entropy.toFixed(3)),
      dominantDirectionDeg: p.dominant_direction_deg ?? null,
    }));
}

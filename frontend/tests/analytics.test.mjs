import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import Module from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const typescript = require("typescript");
const filename = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../src/lib/crowdAnalytics.ts",
);
const source = readFileSync(filename, "utf8");
const compiled = typescript.transpileModule(source, {
  compilerOptions: {
    module: typescript.ModuleKind.CommonJS,
    target: typescript.ScriptTarget.ES2020,
  },
}).outputText;
const analyticsModule = new Module(filename);
analyticsModule.filename = filename;
analyticsModule.paths = Module._nodeModulePaths(dirname(filename));
analyticsModule._compile(compiled, filename);

const {
  buildAbnormalFlowSeries,
  buildDailyCrowdCountSeries,
  buildSpatialConcentrationBars,
  buildSpatialDensitySeries,
  filterRecordsByDateRange,
  interpretCrowdCountTrend,
  summarizeCrowdAnalytics,
} = analyticsModule.exports;

const sampleRecords = [
  {
    id: "r1",
    venue_id: "venue-a",
    video_job_id: "job-1",
    crowd_count: 100,
    crowd_density_per_m2: null,
    unusual_movement_status: "APPROVED",
    pathway_area_m2: null,
    pathway_width_m: null,
    committee_user_id: "u1",
    approved_at: "2026-12-01T10:00:00Z",
    expires_at: "2026-12-02T10:00:00Z",
    superseded_by: "r2",
    created_at: "2026-12-01T09:50:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  },
  {
    id: "r2",
    venue_id: "venue-a",
    video_job_id: "job-2",
    crowd_count: 150,
    crowd_density_per_m2: 1.5,
    unusual_movement_status: "APPROVED",
    pathway_area_m2: 100,
    pathway_width_m: 4,
    committee_user_id: "u1",
    approved_at: "2026-12-01T14:00:00Z",
    expires_at: "2026-12-02T14:00:00Z",
    superseded_by: null,
    created_at: "2026-12-01T13:50:00Z",
    updated_at: "2026-12-01T14:00:00Z",
  },
  {
    id: "r3",
    venue_id: "venue-a",
    video_job_id: "job-3",
    crowd_count: 80,
    crowd_density_per_m2: null,
    unusual_movement_status: "REJECTED",
    pathway_area_m2: null,
    pathway_width_m: null,
    committee_user_id: "u1",
    approved_at: null,
    expires_at: null,
    superseded_by: null,
    created_at: "2026-12-03T11:00:00Z",
    updated_at: "2026-12-03T11:00:00Z",
  },
];

test("filterRecordsByDateRange handles presets and custom ranges accurately", () => {
  const now = new Date("2026-12-03T15:00:00Z");
  const todayOnly = filterRecordsByDateRange(sampleRecords, "today", "", "", now);
  assert.equal(todayOnly.length, 1);
  assert.equal(todayOnly[0].id, "r3");

  const sevenDays = filterRecordsByDateRange(sampleRecords, "7d", "", "", now);
  assert.equal(sevenDays.length, 3);

  const custom = filterRecordsByDateRange(
    sampleRecords,
    "custom",
    "2026-12-01",
    "2026-12-01",
    now,
  );
  assert.equal(custom.length, 2);
});

test("buildDailyCrowdCountSeries computes daily average and maximum counts", () => {
  const series = buildDailyCrowdCountSeries(sampleRecords);
  assert.equal(series.length, 2);
  assert.equal(series[0].dateKey, "2026-12-01");
  assert.equal(series[0].avgCount, 125);
  assert.equal(series[0].maxCount, 150);
  assert.equal(series[0].recordCount, 2);
  assert.equal(series[1].dateKey, "2026-12-03");
  assert.equal(series[1].maxCount, 80);

  const note = interpretCrowdCountTrend(series);
  assert.ok(note.includes("Across the available recorded dates"));
  assert.ok(note.includes("decreased by 70"));
});

test("buildSpatialDensitySeries includes only calibrated non-null density records", () => {
  const densitySeries = buildSpatialDensitySeries(sampleRecords);
  assert.equal(densitySeries.length, 1);
  assert.equal(densitySeries[0].id, "r2");
  assert.equal(densitySeries[0].densityPerM2, 1.5);

  const emptySummary = summarizeCrowdAnalytics([]);
  assert.equal(emptySummary.totalRecords, 0);
  assert.equal(emptySummary.averageMaxCount, null);
  assert.equal(emptySummary.highestMaxCount, null);
  assert.equal(emptySummary.calibratedDensityCount, 0);
});

test("buildSpatialConcentrationBars extracts top non-zero 16x16 cells in percentages", () => {
  const grid = Array.from({ length: 16 }, () => Array(16).fill(0));
  grid[3][7] = 0.45;
  grid[10][2] = 0.35;
  grid[1][1] = 0.2;

  const bars = buildSpatialConcentrationBars(
    {
      label: "experimental_spatial_concentration",
      disclaimer: "Relative only",
      relative_concentration: grid,
      peak_cell: [3, 7],
      total_frames_analyzed: 10,
      frames_with_detections: 9,
      frames_used_for_averaging: 9,
    },
    8,
  );

  assert.equal(bars.length, 3);
  assert.equal(bars[0].label, "R4·C8");
  assert.equal(bars[0].percentage, 45);
  assert.equal(bars[0].isPeak, true);
  assert.equal(bars[1].percentage, 35);
  assert.equal(bars[2].percentage, 20);
  assert.deepEqual(buildSpatialConcentrationBars(null), []);
});

test("buildAbnormalFlowSeries builds sorted time-series only when completed", () => {
  const flowCompleted = {
    status: "completed",
    per_pair_results: [
      {
        timestamp_seconds: 2.0,
        mean_magnitude: 1.45,
        directional_entropy: 0.62,
        dominant_direction_deg: 90,
      },
      {
        timestamp_seconds: 1.0,
        mean_magnitude: 0.85,
        directional_entropy: 0.41,
        dominant_direction_deg: 45,
      },
    ],
  };
  const series = buildAbnormalFlowSeries(flowCompleted);
  assert.equal(series.length, 2);
  assert.equal(series[0].timestampSeconds, 1);
  assert.equal(series[0].meanMagnitude, 0.85);
  assert.equal(series[1].timestampSeconds, 2);
  assert.equal(series[1].directionalEntropy, 0.62);

  assert.deepEqual(buildAbnormalFlowSeries({ status: "not_requested", per_pair_results: [] }), []);
});

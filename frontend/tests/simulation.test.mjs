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
  "../src/lib/crowdSimulation.ts",
);
const source = readFileSync(filename, "utf8");
const compiled = typescript.transpileModule(source, {
  compilerOptions: {
    module: typescript.ModuleKind.CommonJS,
    target: typescript.ScriptTarget.ES2020,
  },
}).outputText;
const simModule = new Module(filename);
simModule.filename = filename;
simModule.paths = Module._nodeModulePaths(dirname(filename));
simModule._compile(compiled, filename);

const {
  GRID_COLS,
  GRID_ROWS,
  VENUE_HEIGHT_M,
  VENUE_WIDTH_M,
  clampScenarioConfig,
  createSimulation,
  stepSimulation,
} = simModule.exports;

test("createSimulation initializes deterministic population and valid heatmap grid", () => {
  const sim = createSimulation(
    {
      label: "Test",
      population: 120,
      exitCount: 2,
      exitWidthMeters: 2.0,
      layout: "open-concourse",
    },
    42,
  );

  assert.equal(sim.agents.length, 120);
  assert.equal(sim.exits.length, 2);
  assert.equal(sim.heatmapCounts.length, GRID_ROWS * GRID_COLS);
  assert.equal(sim.metrics.remainingCount, 120);
  assert.equal(sim.metrics.completedCount, 0);

  const cellSum = sim.heatmapCounts.reduce((acc, v) => acc + v, 0);
  assert.equal(cellSum, 120);

  for (const agent of sim.agents) {
    assert.ok(agent.x >= 0 && agent.x <= VENUE_WIDTH_M);
    assert.ok(agent.y >= 0 && agent.y <= VENUE_HEIGHT_M);
  }
});

test("stepSimulation conserves population and completes agents faster with wider/more exits", () => {
  const narrow = createSimulation({
    label: "Narrow",
    population: 80,
    exitCount: 1,
    exitWidthMeters: 1.0,
    layout: "open-concourse",
  });
  const wide = createSimulation({
    label: "Wide",
    population: 80,
    exitCount: 4,
    exitWidthMeters: 3.5,
    layout: "open-concourse",
  });

  for (let i = 0; i < 400; i++) {
    stepSimulation(narrow);
    stepSimulation(wide);
  }

  assert.equal(
    narrow.metrics.remainingCount + narrow.metrics.completedCount,
    80,
  );
  assert.equal(
    wide.metrics.remainingCount + wide.metrics.completedCount,
    80,
  );
  assert.ok(
    wide.metrics.completedCount >= narrow.metrics.completedCount,
    "More/wider exits should complete at least as many simulated agents",
  );
});

test("clampScenarioConfig enforces parameter bounds and obstacle layouts build safely", () => {
  const clamped = clampScenarioConfig({
    label: "Clamped",
    population: 9999,
    exitCount: 0,
    exitWidthMeters: 10,
    layout: "central-island",
  });

  assert.equal(clamped.population, 450);
  assert.equal(clamped.exitCount, 1);
  assert.equal(clamped.exitWidthMeters, 5.0);

  const sim = createSimulation(clamped);
  assert.equal(sim.obstacles.length, 1);
});

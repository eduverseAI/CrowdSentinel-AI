/* CrowdSentinel AI — Pure TypeScript 2D Crowd Flow Simulation Engine
 *
 * EDUCATIONAL & RESEARCH DEMONSTRATION ONLY:
 * Models illustrative pedestrian movement and bottleneck formation using a
 * 2D continuous-space agent model with spatial-hash repulsion and exit-width
 * throughput gating (~1.3 persons/m/s illustrative assumption).
 *
 * Does NOT represent live camera tracking, measured physical venue density,
 * guaranteed evacuation times, or emergency/stampede predictions.
 */

export type VenueLayoutId =
  | "open-concourse"
  | "channeled-corridors"
  | "central-island";

export type SimulationViewMode = "combined" | "movement" | "heatmap";

export interface ScenarioConfig {
  label: string;
  population: number;
  exitCount: number;
  exitWidthMeters: number;
  layout: VenueLayoutId;
}

export interface ObstacleRect {
  x: number;
  y: number;
  w: number;
  h: number;
  label?: string;
}

export interface ExitGate {
  id: string;
  label: string;
  y: number;
  widthMeters: number;
  cooldownSeconds: number;
}

export interface SimulatedAgent {
  id: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  desiredSpeed: number;
  targetExitIndex: number;
  completed: boolean;
}

export interface SimulationMetrics {
  simulatedPopulation: number;
  remainingCount: number;
  completedCount: number;
  elapsedSeconds: number;
  peakSpatialConcentrationPct: number;
  peakCellCount: number;
  meanSpeedMetersPerSec: number;
  queuedSharePct: number;
}

export interface SimulationState {
  config: ScenarioConfig;
  agents: SimulatedAgent[];
  exits: ExitGate[];
  obstacles: ObstacleRect[];
  heatmapCounts: number[];
  heatmapConcentration: number[];
  elapsedSeconds: number;
  completedCount: number;
  metrics: SimulationMetrics;
}

export const VENUE_WIDTH_M = 40;
export const VENUE_HEIGHT_M = 24;
export const GRID_COLS = 20;
export const GRID_ROWS = 12;
export const CELL_SIZE_M = 2;
export const SIMULATION_DT = 0.05;
export const ILLUSTRATIVE_FLOW_RATE_PER_M_S = 1.3;

export const DEFAULT_SCENARIO_A: ScenarioConfig = {
  label: "Scenario A (Baseline)",
  population: 220,
  exitCount: 1,
  exitWidthMeters: 1.5,
  layout: "open-concourse",
};

export const DEFAULT_SCENARIO_B: ScenarioConfig = {
  label: "Scenario B (Alternative)",
  population: 220,
  exitCount: 3,
  exitWidthMeters: 3.0,
  layout: "open-concourse",
};

export const VENUE_LAYOUTS: { id: VenueLayoutId; name: string; description: string }[] = [
  {
    id: "open-concourse",
    name: "Open Concourse",
    description: "Unobstructed floorplan leading directly to right-side exits.",
  },
  {
    id: "channeled-corridors",
    name: "Channeled Corridors",
    description: "Two internal guide barriers dividing flow into three lanes.",
  },
  {
    id: "central-island",
    name: "Central Plaza Island",
    description: "Central stage/pillar structure requiring split crowd pathways.",
  },
];

function mulberry32(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function clampScenarioConfig(config: ScenarioConfig): ScenarioConfig {
  return {
    ...config,
    population: Math.min(450, Math.max(40, Math.round(config.population))),
    exitCount: Math.min(5, Math.max(1, Math.round(config.exitCount))),
    exitWidthMeters: Math.min(5.0, Math.max(1.0, Math.round(config.exitWidthMeters * 2) / 2)),
  };
}

export function buildObstacles(layout: VenueLayoutId): ObstacleRect[] {
  if (layout === "channeled-corridors") {
    return [
      { x: 12, y: 7.4, w: 17, h: 1.2, label: "Guide Barrier A" },
      { x: 12, y: 15.4, w: 17, h: 1.2, label: "Guide Barrier B" },
    ];
  }
  if (layout === "central-island") {
    return [
      { x: 17, y: 7.5, w: 6, h: 9, label: "Central Island" },
    ];
  }
  return [];
}

export function buildExits(exitCount: number, exitWidthMeters: number): ExitGate[] {
  const exits: ExitGate[] = [];
  const step = VENUE_HEIGHT_M / (exitCount + 1);
  for (let i = 0; i < exitCount; i++) {
    exits.push({
      id: `exit-${i + 1}`,
      label: `Exit ${i + 1}`,
      y: step * (i + 1),
      widthMeters: exitWidthMeters,
      cooldownSeconds: 0,
    });
  }
  return exits;
}

function pointInsideAnyObstacle(x: number, y: number, obstacles: ObstacleRect[], pad = 0.6): boolean {
  return obstacles.some(
    (obs) =>
      x >= obs.x - pad &&
      x <= obs.x + obs.w + pad &&
      y >= obs.y - pad &&
      y <= obs.y + obs.h + pad,
  );
}

function computeGridAndMetrics(
  agents: SimulatedAgent[],
  population: number,
  elapsedSeconds: number,
  completedCount: number,
): {
  heatmapCounts: number[];
  heatmapConcentration: number[];
  metrics: SimulationMetrics;
} {
  const totalCells = GRID_ROWS * GRID_COLS;
  const heatmapCounts = new Array<number>(totalCells).fill(0);
  const heatmapConcentration = new Array<number>(totalCells).fill(0);

  let remainingCount = 0;
  let speedSum = 0;
  let queuedCount = 0;

  for (let i = 0; i < agents.length; i++) {
    const a = agents[i];
    if (a.completed) continue;
    remainingCount++;
    const speed = Math.hypot(a.vx, a.vy);
    speedSum += speed;
    if (speed < 0.35) queuedCount++;

    const col = Math.min(GRID_COLS - 1, Math.max(0, Math.floor(a.x / CELL_SIZE_M)));
    const row = Math.min(GRID_ROWS - 1, Math.max(0, Math.floor(a.y / CELL_SIZE_M)));
    heatmapCounts[row * GRID_COLS + col]++;
  }

  let peakCellCount = 0;
  for (let c = 0; c < totalCells; c++) {
    const count = heatmapCounts[c];
    if (count > peakCellCount) peakCellCount = count;
    heatmapConcentration[c] = population > 0 ? count / population : 0;
  }

  return {
    heatmapCounts,
    heatmapConcentration,
    metrics: {
      simulatedPopulation: population,
      remainingCount,
      completedCount,
      elapsedSeconds: Number(elapsedSeconds.toFixed(1)),
      peakSpatialConcentrationPct:
        population > 0 ? Number(((peakCellCount / population) * 100).toFixed(1)) : 0,
      peakCellCount,
      meanSpeedMetersPerSec:
        remainingCount > 0 ? Number((speedSum / remainingCount).toFixed(2)) : 0,
      queuedSharePct:
        remainingCount > 0 ? Number(((queuedCount / remainingCount) * 100).toFixed(1)) : 0,
    },
  };
}

export function createSimulation(rawConfig: ScenarioConfig, seed = 2026): SimulationState {
  const config = clampScenarioConfig(rawConfig);
  const rand = mulberry32(seed);
  const obstacles = buildObstacles(config.layout);
  const exits = buildExits(config.exitCount, config.exitWidthMeters);
  const agents: SimulatedAgent[] = [];

  for (let i = 0; i < config.population; i++) {
    let x = 2.0 + rand() * 31.0;
    let y = 1.2 + rand() * (VENUE_HEIGHT_M - 2.4);
    let attempts = 0;
    while (pointInsideAnyObstacle(x, y, obstacles, 0.7) && attempts < 24) {
      x = 2.0 + rand() * 31.0;
      y = 1.2 + rand() * (VENUE_HEIGHT_M - 2.4);
      attempts++;
    }

    // Choose nearest exit initially
    let bestExit = 0;
    let bestDist = Infinity;
    for (let e = 0; e < exits.length; e++) {
      const d = Math.hypot(VENUE_WIDTH_M - x, exits[e].y - y);
      if (d < bestDist) {
        bestDist = d;
        bestExit = e;
      }
    }

    agents.push({
      id: i,
      x,
      y,
      vx: 0,
      vy: 0,
      desiredSpeed: 1.15 + rand() * 0.35,
      targetExitIndex: bestExit,
      completed: false,
    });
  }

  const { heatmapCounts, heatmapConcentration, metrics } = computeGridAndMetrics(
    agents,
    config.population,
    0,
    0,
  );

  return {
    config,
    agents,
    exits,
    obstacles,
    heatmapCounts,
    heatmapConcentration,
    elapsedSeconds: 0,
    completedCount: 0,
    metrics,
  };
}

export function stepSimulation(state: SimulationState, dt = SIMULATION_DT): SimulationState {
  if (state.metrics.remainingCount === 0) return state;

  const { agents, exits, obstacles } = state;

  // Decrement exit gate cooldowns
  for (let e = 0; e < exits.length; e++) {
    if (exits[e].cooldownSeconds > 0) {
      exits[e].cooldownSeconds = Math.max(0, exits[e].cooldownSeconds - dt);
    }
  }

  // Build O(N) spatial hash grid for pairwise repulsion
  const cellBuckets = new Map<number, number[]>();
  for (let i = 0; i < agents.length; i++) {
    const a = agents[i];
    if (a.completed) continue;
    const col = Math.min(GRID_COLS - 1, Math.max(0, Math.floor(a.x / CELL_SIZE_M)));
    const row = Math.min(GRID_ROWS - 1, Math.max(0, Math.floor(a.y / CELL_SIZE_M)));
    const key = row * GRID_COLS + col;
    let bucket = cellBuckets.get(key);
    if (!bucket) {
      bucket = [];
      cellBuckets.set(key, bucket);
    }
    bucket.push(i);
  }

  let completedCount = state.completedCount;
  const personalRadius = 0.68;

  for (let i = 0; i < agents.length; i++) {
    const a = agents[i];
    if (a.completed) continue;

    // Pick nearest exit
    let targetExit = exits[a.targetExitIndex] ?? exits[0];
    let bestDist = Math.hypot(VENUE_WIDTH_M - a.x, targetExit.y - a.y);
    for (let e = 0; e < exits.length; e++) {
      const d = Math.hypot(VENUE_WIDTH_M - a.x, exits[e].y - a.y);
      if (d < bestDist - 0.5) {
        bestDist = d;
        targetExit = exits[e];
        a.targetExitIndex = e;
      }
    }

    // Desired direction toward exit
    const dx = VENUE_WIDTH_M - a.x;
    const dy = targetExit.y - a.y;
    const dist = Math.hypot(dx, dy) || 1;
    let fx = (dx / dist) * a.desiredSpeed;
    let fy = (dy / dist) * a.desiredSpeed;

    // Pairwise personal-space repulsion across 3x3 spatial neighborhood
    const col = Math.min(GRID_COLS - 1, Math.max(0, Math.floor(a.x / CELL_SIZE_M)));
    const row = Math.min(GRID_ROWS - 1, Math.max(0, Math.floor(a.y / CELL_SIZE_M)));

    for (let dr = -1; dr <= 1; dr++) {
      const nr = row + dr;
      if (nr < 0 || nr >= GRID_ROWS) continue;
      for (let dc = -1; dc <= 1; dc++) {
        const nc = col + dc;
        if (nc < 0 || nc >= GRID_COLS) continue;
        const bucket = cellBuckets.get(nr * GRID_COLS + nc);
        if (!bucket) continue;
        for (let b = 0; b < bucket.length; b++) {
          const j = bucket[b];
          if (i === j) continue;
          const other = agents[j];
          const ox = a.x - other.x;
          const oy = a.y - other.y;
          const dSq = ox * ox + oy * oy;
          if (dSq > 0.0001 && dSq < personalRadius * personalRadius) {
            const d = Math.sqrt(dSq);
            const push = ((personalRadius - d) / personalRadius) * 2.4;
            fx += (ox / d) * push;
            fy += (oy / d) * push;
          }
        }
      }
    }

    // Obstacle avoidance / sliding
    for (let o = 0; o < obstacles.length; o++) {
      const obs = obstacles[o];
      const closestX = Math.max(obs.x, Math.min(a.x, obs.x + obs.w));
      const closestY = Math.max(obs.y, Math.min(a.y, obs.y + obs.h));
      const ox = a.x - closestX;
      const oy = a.y - closestY;
      const distObs = Math.hypot(ox, oy);
      if (distObs < 0.75) {
        if (distObs > 0.001) {
          const push = ((0.75 - distObs) / 0.75) * 3.2;
          fx += (ox / distObs) * push;
          fy += (oy / distObs) * push;
        } else {
          fy += a.y < obs.y + obs.h / 2 ? -2.5 : 2.5;
        }
      }
    }

    // Cap speed
    const speed = Math.hypot(fx, fy);
    const maxSpeed = a.desiredSpeed * 1.15;
    if (speed > maxSpeed) {
      fx = (fx / speed) * maxSpeed;
      fy = (fy / speed) * maxSpeed;
    }

    a.vx = fx;
    a.vy = fy;
    a.x = Math.max(0.45, Math.min(VENUE_WIDTH_M - 0.15, a.x + a.vx * dt));
    a.y = Math.max(0.45, Math.min(VENUE_HEIGHT_M - 0.45, a.y + a.vy * dt));

    // Resolve accidental obstacle penetration cleanly
    for (let o = 0; o < obstacles.length; o++) {
      const obs = obstacles[o];
      const pad = 0.35;
      if (
        a.x > obs.x - pad &&
        a.x < obs.x + obs.w + pad &&
        a.y > obs.y - pad &&
        a.y < obs.y + obs.h + pad
      ) {
        const leftPen = a.x - (obs.x - pad);
        const rightPen = obs.x + obs.w + pad - a.x;
        const topPen = a.y - (obs.y - pad);
        const bottomPen = obs.y + obs.h + pad - a.y;
        const minPen = Math.min(leftPen, rightPen, topPen, bottomPen);
        if (minPen === leftPen) a.x = obs.x - pad;
        else if (minPen === rightPen) a.x = obs.x + obs.w + pad;
        else if (minPen === topPen) a.y = obs.y - pad;
        else a.y = obs.y + obs.h + pad;
      }
    }

    // Check exit completion with width-based throughput gating
    const halfExit = targetExit.widthMeters * 0.5;
    if (
      a.x >= VENUE_WIDTH_M - 0.55 &&
      Math.abs(a.y - targetExit.y) <= halfExit + 0.35 &&
      targetExit.cooldownSeconds <= 0
    ) {
      a.completed = true;
      completedCount++;
      const capacityPerSec = Math.max(0.5, targetExit.widthMeters * ILLUSTRATIVE_FLOW_RATE_PER_M_S);
      targetExit.cooldownSeconds = 1 / capacityPerSec;
    }
  }

  state.elapsedSeconds += dt;
  state.completedCount = completedCount;
  const { heatmapCounts, heatmapConcentration, metrics } = computeGridAndMetrics(
    agents,
    state.config.population,
    state.elapsedSeconds,
    completedCount,
  );
  state.heatmapCounts = heatmapCounts;
  state.heatmapConcentration = heatmapConcentration;
  state.metrics = metrics;

  return state;
}

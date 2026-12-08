import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import Module from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const typescript = require("typescript");

function loadTsModule(relativePath, mocks = {}) {
  const filename = resolve(dirname(fileURLToPath(import.meta.url)), relativePath);
  const source = readFileSync(filename, "utf8").replaceAll(
    "import.meta.env",
    "({ VITE_API_URL: 'http://127.0.0.1:8000' })",
  );
  const compiled = typescript.transpileModule(source, {
    compilerOptions: {
      module: typescript.ModuleKind.CommonJS,
      target: typescript.ScriptTarget.ES2020,
      jsx: typescript.JsxEmit.ReactJSX,
    },
  }).outputText;

  const mod = new Module(filename);
  mod.filename = filename;
  mod.paths = Module._nodeModulePaths(dirname(filename));
  const originalLoad = Module._load;
  Module._load = function patchedLoad(request, parent, isMain) {
    if (request in mocks) return mocks[request];
    return originalLoad.call(this, request, parent, isMain);
  };
  try {
    mod._compile(compiled, filename);
  } finally {
    Module._load = originalLoad;
  }
  return mod.exports;
}

const {
  canVolunteerSendUrgentAlert,
  getAlertHistory,
  getPendingUrgentAlerts,
  hasPendingUrgentAlert,
} = loadTsModule("../src/lib/urgentAlerts.ts", {
  "./volunteerSync": { apiRequest: async () => ({}) },
});

const { shouldPlayAlertBuzzer } = loadTsModule("../src/lib/alertBuzzer.ts");

const { subscribeToVenueChanges } = loadTsModule("../src/lib/volunteerSync.ts", {
  "./supabase": {
    getSupabaseClient: () => ({}),
  },
});

const sampleAlerts = [
  {
    id: "a1",
    venue_id: "demo-riverfront-stadium",
    volunteer_id: "v1",
    volunteer_name: "Asha",
    zone_id: "zone-a",
    assignment: "Gate A",
    note: "Urgent assistance",
    status: "PENDING",
    created_at: "2026-12-08T12:00:00Z",
    acknowledged_by: null,
    acknowledged_by_name: null,
    acknowledged_at: null,
    resolved_by: null,
    resolved_by_name: null,
    resolved_at: null,
  },
  {
    id: "a2",
    venue_id: "demo-riverfront-stadium",
    volunteer_id: "v2",
    volunteer_name: "Vikram",
    zone_id: "zone-b",
    assignment: "Gate B",
    note: null,
    status: "ACKNOWLEDGED",
    created_at: "2026-12-08T11:30:00Z",
    acknowledged_by: "c1",
    acknowledged_by_name: "Rohan",
    acknowledged_at: "2026-12-08T11:31:00Z",
    resolved_by: null,
    resolved_by_name: null,
    resolved_at: null,
  },
];

test("urgent alert state helpers isolate pending alerts and prevent volunteer duplicates", () => {
  assert.equal(hasPendingUrgentAlert(sampleAlerts), true);
  assert.equal(canVolunteerSendUrgentAlert(sampleAlerts), false);
  assert.equal(getPendingUrgentAlerts(sampleAlerts).length, 1);
  assert.equal(getAlertHistory(sampleAlerts).length, 1);

  const afterAck = sampleAlerts.map((item) =>
    item.id === "a1" ? { ...item, status: "ACKNOWLEDGED" } : item,
  );
  assert.equal(hasPendingUrgentAlert(afterAck), false);
  assert.equal(canVolunteerSendUrgentAlert(afterAck), true);
  assert.equal(getAlertHistory(afterAck).length, 2);
});

test("shouldPlayAlertBuzzer obeys pending status, mute toggle, and browser autoplay lock", () => {
  assert.equal(
    shouldPlayAlertBuzzer({ pendingCount: 1, muted: false, audioState: "unlocked" }),
    true,
  );
  assert.equal(
    shouldPlayAlertBuzzer({ pendingCount: 0, muted: false, audioState: "unlocked" }),
    false,
  );
  assert.equal(
    shouldPlayAlertBuzzer({ pendingCount: 1, muted: true, audioState: "unlocked" }),
    false,
  );
  assert.equal(
    shouldPlayAlertBuzzer({ pendingCount: 1, muted: false, audioState: "locked" }),
    false,
  );
  assert.equal(
    shouldPlayAlertBuzzer({ pendingCount: 1, muted: false, audioState: "unsupported" }),
    false,
  );
});

test("realtime subscription helper targets urgent_alerts table with venue filter", () => {
  const registeredTables = [];
  const fakeChannel = {
    on(_type, filter, _cb) {
      registeredTables.push(filter);
      return fakeChannel;
    },
    subscribe(cb) {
      cb("SUBSCRIBED");
      return fakeChannel;
    },
  };
  let removed = false;
  const fakeClient = {
    channel: () => fakeChannel,
    removeChannel: () => {
      removed = true;
    },
  };
  const syncMod = loadTsModule("../src/lib/volunteerSync.ts", {
    "./supabase": { getSupabaseClient: () => fakeClient },
  });

  let statusSeen = "";
  const unsubscribe = syncMod.subscribeToVenueChanges(
    "demo-riverfront-stadium",
    ["urgent_alerts"],
    () => {},
    (status) => {
      statusSeen = status;
    },
  );
  assert.equal(statusSeen, "SUBSCRIBED");
  assert.equal(registeredTables.length, 1);
  assert.equal(registeredTables[0].table, "urgent_alerts");
  assert.equal(registeredTables[0].filter, "venue_id=eq.demo-riverfront-stadium");
  unsubscribe();
  assert.equal(removed, true);
  assert.equal(typeof subscribeToVenueChanges, "function");
});

function createHookTestHarness() {
  const states = [];
  const refs = [];
  const memos = [];
  const callbacks = [];
  const effects = [];
  let stateIdx = 0;
  let refIdx = 0;
  let memoIdx = 0;
  let cbIdx = 0;
  let effectIdx = 0;

  function depsChanged(prev, next) {
    if (!prev || !next || prev.length !== next.length) return true;
    return prev.some((v, i) => !Object.is(v, next[i]));
  }

  const reactMock = {
    useState(initial) {
      const idx = stateIdx++;
      if (!(idx in states)) {
        states[idx] = typeof initial === "function" ? initial() : initial;
      }
      return [
        states[idx],
        (updater) => {
          states[idx] = typeof updater === "function" ? updater(states[idx]) : updater;
        },
      ];
    },
    useRef(initial) {
      const idx = refIdx++;
      if (!(idx in refs)) refs[idx] = { current: initial };
      return refs[idx];
    },
    useMemo(factory, deps) {
      const idx = memoIdx++;
      if (!(idx in memos) || depsChanged(memos[idx].deps, deps)) {
        memos[idx] = { value: factory(), deps };
      }
      return memos[idx].value;
    },
    useCallback(fn, deps) {
      const idx = cbIdx++;
      if (!(idx in callbacks) || depsChanged(callbacks[idx].deps, deps)) {
        callbacks[idx] = { fn, deps };
      }
      return callbacks[idx].fn;
    },
    useEffect(fn, deps) {
      const idx = effectIdx++;
      effects[idx] = { fn, deps, prevDeps: effects[idx]?.prevDeps, cleanup: effects[idx]?.cleanup };
    },
  };

  return {
    reactMock,
    render(Component, props = {}) {
      stateIdx = 0;
      refIdx = 0;
      memoIdx = 0;
      cbIdx = 0;
      effectIdx = 0;
      Component(props);
      for (const eff of effects) {
        if (eff.prevDeps === undefined || depsChanged(eff.prevDeps, eff.deps)) {
          eff.cleanup?.();
          eff.cleanup = eff.fn();
          eff.prevDeps = eff.deps;
        }
      }
    },
    unmount() {
      for (const eff of effects) {
        eff.cleanup?.();
      }
    },
  };
}

test("UrgentVolunteerAlertsPanel does not restart running buzzer when pending alert count increases", async () => {
  const originalWindow = globalThis.window;
  const originalDocument = globalThis.document;
  let scheduledRefresh = null;
  globalThis.window = {
    setTimeout: (fn) => {
      scheduledRefresh = fn;
      return 1;
    },
    clearTimeout: () => {
      scheduledRefresh = null;
    },
    setInterval: () => 1,
    clearInterval: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  globalThis.document = {
    visibilityState: "visible",
    addEventListener: () => {},
    removeEventListener: () => {},
  };

  try {
    let startCalls = 0;
    let stopCalls = 0;
    let disposeCalls = 0;
    let currentState = "idle";
    let notifyStateChange = () => {};
    let triggerRealtimeChange = () => {};
    let queuedAlerts = [];

    const flushMicrotasks = async () => {
      await Promise.resolve();
      await Promise.resolve();
    };

    const harness = createHookTestHarness();
    const { default: UrgentVolunteerAlertsPanel } = loadTsModule(
      "../src/components/dashboard/UrgentVolunteerAlertsPanel.tsx",
      {
        react: harness.reactMock,
        "react/jsx-runtime": {
          jsx: () => null,
          jsxs: () => null,
          Fragment: Symbol("Fragment"),
        },
        "../../lib/alertBuzzer": {
          shouldPlayAlertBuzzer: () => true,
          createAlertBuzzer: (onStateChange) => {
            notifyStateChange = onStateChange;
            return {
              start: async () => {
                startCalls += 1;
                if (currentState !== "unlocked") {
                  currentState = "unlocked";
                  notifyStateChange("unlocked");
                }
                return currentState;
              },
              stop: () => {
                stopCalls += 1;
              },
              unlock: async () => currentState,
              getState: () => currentState,
              dispose: () => {
                disposeCalls += 1;
              },
            };
          },
        },
        "../../lib/urgentAlerts": {
          getPendingUrgentAlerts: (list) => list.filter((a) => a.status === "PENDING"),
          getAlertHistory: (list) => list.filter((a) => a.status !== "PENDING"),
          urgentAlertsApi: {
            list: async () => ({
              venue_id: "demo-riverfront-stadium",
              venue_name: "Riverfront Stadium",
              pending_count: queuedAlerts.filter((a) => a.status === "PENDING").length,
              alerts: queuedAlerts,
            }),
            acknowledge: async () => queuedAlerts[0],
            resolve: async () => queuedAlerts[0],
          },
        },
        "../../lib/volunteerSync": {
          subscribeToVenueChanges: (_venueId, _tables, onChange) => {
            triggerRealtimeChange = onChange;
            return () => {};
          },
        },
        "./DashboardPrimitives": {
          Card: () => null,
          Icon: () => null,
        },
      },
    );

    const simulateRealtimeReload = async (nextAlerts) => {
      queuedAlerts = nextAlerts;
      triggerRealtimeChange();
      scheduledRefresh?.();
      await flushMicrotasks();
      harness.render(UrgentVolunteerAlertsPanel, {});
    };

    // 1. Mount with zero alerts
    harness.render(UrgentVolunteerAlertsPanel, {});
    await flushMicrotasks();
    harness.render(UrgentVolunteerAlertsPanel, {});
    assert.equal(startCalls, 0);

    // 2. Receive first pending alert (0 -> 1) -> starts buzzer once
    await simulateRealtimeReload([sampleAlerts[0]]);
    await flushMicrotasks();
    assert.equal(startCalls, 1);

    // Re-render after start() emitted "unlocked" state -> still must not restart
    harness.render(UrgentVolunteerAlertsPanel, {});
    assert.equal(startCalls, 1);

    // 3. Receive a second pending alert (1 -> 2) -> must NOT restart running buzzer
    await simulateRealtimeReload([
      sampleAlerts[0],
      { ...sampleAlerts[0], id: "a3", volunteer_id: "v3", volunteer_name: "Maya" },
    ]);
    assert.equal(startCalls, 1);

    // 4. All pending alerts acknowledged -> stops buzzer cleanly
    const stopsBeforeClear = stopCalls;
    await simulateRealtimeReload([{ ...sampleAlerts[0], status: "ACKNOWLEDGED" }]);
    assert.ok(stopCalls > stopsBeforeClear);

    harness.unmount();
    assert.equal(disposeCalls, 1);
  } finally {
    globalThis.window = originalWindow;
    globalThis.document = originalDocument;
  }
});

test("shouldClearUrgentSuccess preserves feedback while PENDING and clears on ACKNOWLEDGED or RESOLVED", () => {
  const urgentBarMod = loadTsModule(
    "../src/components/dashboard/VolunteerUrgentAlertBar.tsx",
    {
      "../../lib/urgentAlerts": {
        canVolunteerSendUrgentAlert: () => true,
        urgentAlertsApi: {},
      },
      "../../lib/volunteerSync": {
        subscribeToVenueChanges: () => () => {},
      },
      "./DashboardPrimitives": { Card: () => null, Icon: () => null },
    },
  );
  const { shouldClearUrgentSuccess } = loadTsModule(
    "../src/components/dashboard/VolunteerDashboard.tsx",
    {
      react: {
        useEffect: () => {},
        useMemo: (f) => f(),
        useState: (v) => [v, () => {}],
      },
      "react/jsx-runtime": {
        jsx: () => null,
        jsxs: () => null,
        Fragment: Symbol("Fragment"),
      },
      "../../data/demoDashboard": {},
      "../../lib/videoAnalysis": {},
      "../../lib/volunteerSync": {
        subscribeToVenueChanges: () => () => {},
        volunteerSyncApi: {},
      },
      "./VolunteerUrgentAlertBar": urgentBarMod,
      "./EnvironmentalAwareness": { default: () => null },
      "./DashboardLayout": { default: () => null, volunteerNav: [] },
      "./DashboardPrimitives": {},
    },
  );

  // Keeps confirmation visible right after submission while PENDING
  assert.equal(shouldClearUrgentSuccess([sampleAlerts[0]], "a1"), false);
  assert.equal(shouldClearUrgentSuccess([sampleAlerts[0]], null), false);

  // Clears confirmation once the tracked alert transitions to ACKNOWLEDGED or RESOLVED
  assert.equal(
    shouldClearUrgentSuccess([{ ...sampleAlerts[0], status: "ACKNOWLEDGED" }], "a1"),
    true,
  );
  assert.equal(
    shouldClearUrgentSuccess([{ ...sampleAlerts[0], status: "RESOLVED" }], "a1"),
    true,
  );

  // An older ACKNOWLEDGED alert does not clear feedback for a newer PENDING alert
  assert.equal(shouldClearUrgentSuccess(sampleAlerts, "a1"), false);
});

test("overview and subpage urgent-alert visibility renders exactly one volunteer control per page", () => {
  const originalWindow = globalThis.window;
  globalThis.window = {
    location: { hash: "", pathname: "/dashboard/volunteer" },
    addEventListener: () => {},
    removeEventListener: () => {},
    setInterval: () => 1,
    clearInterval: () => {},
    setTimeout: () => 1,
    clearTimeout: () => {},
  };

  try {
    const React = require("react");
    const ReactDOMServer = require("react-dom/server");
    const primitives = loadTsModule("../src/components/dashboard/DashboardPrimitives.tsx");
    const urgentLib = loadTsModule("../src/lib/urgentAlerts.ts", {
      "./volunteerSync": { apiRequest: async () => ({}) },
    });
    const urgentBar = loadTsModule("../src/components/dashboard/VolunteerUrgentAlertBar.tsx", {
      "../../lib/urgentAlerts": urgentLib,
      "../../lib/volunteerSync": { subscribeToVenueChanges: () => () => {} },
      "./DashboardPrimitives": primitives,
    });

    assert.equal(urgentBar.isVolunteerOverviewPage("/dashboard/volunteer", ""), true);
    assert.equal(urgentBar.isVolunteerOverviewPage("/dashboard/volunteer", "#assistance"), true);
    assert.equal(urgentBar.isVolunteerOverviewPage("/dashboard/volunteer", "#instructions"), false);
    assert.equal(urgentBar.isVolunteerOverviewPage("/dashboard/volunteer/shift", ""), false);
    assert.equal(urgentBar.isVolunteerOverviewPage("/dashboard/volunteer/communications", ""), false);

    let panelPropsSeen = null;
    const layoutMod = loadTsModule("../src/components/dashboard/DashboardLayout.tsx", {
      "../../lib/volunteerSync": { communicationApi: { notifications: async () => ({ unread_messages: 0 }) } },
      "../BrandMark": { default: () => null },
      "./DashboardPrimitives": primitives,
      "./UrgentVolunteerAlertsPanel": {
        default: (props) => {
          panelPropsSeen = props;
          return React.createElement("section", { className: "urgent-committee-section" });
        },
      },
      "./VolunteerUrgentAlertBar": urgentBar,
    });

    assert.equal(layoutMod.isCommitteeOverviewPage("/dashboard/committee", ""), true);
    assert.equal(layoutMod.isCommitteeOverviewPage("/dashboard/committee", "#alerts"), false);
    assert.equal(layoutMod.isCommitteeOverviewPage("/dashboard/committee/video-analysis", ""), false);

    const { default: VolunteerDashboard } = loadTsModule(
      "../src/components/dashboard/VolunteerDashboard.tsx",
      {
        "../../data/demoDashboard": {
          demoAlerts: [],
          demoEmergencyAlert: { title: "Demo", detail: "Detail" },
          demoInstructions: [],
          demoVenue: { id: "v1", gates: [], name: "Venue" },
          demoVolunteerAssignment: {
            id: "V-1",
            gate: "Gate A",
            zone: "Zone A",
            crowd: "Low",
            assignment: "Gate A",
            supervisor: "Sup",
            supervisorPhone: "000",
            shiftStart: "09:00",
            shiftEnd: "17:00",
            timeRemaining: "4h",
            scheduledBreak: "13:00",
            progressPercent: 50,
            elapsed: "4h",
          },
          demoZones: [],
        },
        "../../lib/videoAnalysis": {
          formatDetectionConfidence: () => "",
          formatFrameDetectionConfidence: () => "",
          formatVideoDuration: () => "",
        },
        "../../lib/volunteerSync": {
          subscribeToVenueChanges: () => () => {},
          volunteerSyncApi: {},
        },
        "./EnvironmentalAwareness": { default: () => null },
        "./DashboardLayout": layoutMod,
        "./DashboardPrimitives": primitives,
        "./VolunteerUrgentAlertBar": urgentBar,
      },
    );

    const countUrgentButtons = (html) => (html.match(/class="urgent-alert-btn"/g) ?? []).length;
    const person = { name: "Asha Volunteer", role: "volunteer", email: "asha@test.com" };

    // 1. Overview renders exactly 1 urgent button beside Duty Status (and no subpage bar)
    globalThis.window.location.hash = "";
    const overviewHtml = ReactDOMServer.renderToStaticMarkup(
      React.createElement(VolunteerDashboard, { person, onSignOut: () => {}, signingOut: false }),
    );
    assert.equal(countUrgentButtons(overviewHtml), 1);
    assert.equal(overviewHtml.includes("duty-status-controls"), true);
    assert.equal(overviewHtml.includes("urgent-volunteer-subpage-bar"), false);

    // 2. Volunteer subpage (/dashboard/volunteer/shift) renders persistent subpage bar with 1 button
    const shiftHtml = ReactDOMServer.renderToStaticMarkup(
      React.createElement(VolunteerDashboard, {
        person,
        onSignOut: () => {},
        signingOut: false,
        section: "shift",
      }),
    );
    assert.equal(countUrgentButtons(shiftHtml), 1);
    assert.equal(shiftHtml.includes("urgent-volunteer-subpage-bar"), true);
    assert.equal(shiftHtml.includes("duty-status-controls"), false);

    // 3. Hash section (#instructions) renders subpage bar instead of duplicate controls
    globalThis.window.location.hash = "#instructions";
    const hashShiftHtml = ReactDOMServer.renderToStaticMarkup(
      React.createElement(VolunteerDashboard, { person, onSignOut: () => {}, signingOut: false }),
    );
    assert.equal(countUrgentButtons(hashShiftHtml), 1);
    assert.equal(hashShiftHtml.includes("urgent-volunteer-subpage-bar"), true);

    // 4. Separate volunteer subpage inside DashboardLayout (e.g. Communications) renders 1 urgent button
    globalThis.window.location.hash = "";
    const commsHtml = ReactDOMServer.renderToStaticMarkup(
      React.createElement(
        layoutMod.default,
        {
          role: "volunteer",
          person,
          title: "Communication Centre",
          activeHref: "/dashboard/volunteer/communications",
          nav: layoutMod.volunteerNav,
          alerts: [],
          onSignOut: () => {},
          signingOut: false,
          onSearch: () => {},
        },
        React.createElement("div", null, "comms"),
      ),
    );
    assert.equal(countUrgentButtons(commsHtml), 1);
    assert.equal(commsHtml.includes("urgent-volunteer-subpage-bar"), true);

    // 5. Committee DashboardLayout mounts UrgentVolunteerAlertsPanel on both overview and subpages
    const committeePerson = { name: "Rohan Lead", role: "committee", email: "rohan@test.com" };
    const committeeOverviewHtml = ReactDOMServer.renderToStaticMarkup(
      React.createElement(
        layoutMod.default,
        {
          role: "committee",
          person: committeePerson,
          title: "Operations overview",
          activeHref: "/dashboard/committee",
          nav: layoutMod.committeeNav,
          alerts: [],
          onSignOut: () => {},
          signingOut: false,
          onSearch: () => {},
        },
        React.createElement("div", null, "overview"),
      ),
    );
    assert.equal((committeeOverviewHtml.match(/urgent-committee-section/g) ?? []).length, 1);
    assert.equal(panelPropsSeen?.compact, false);

    const committeeSubpageHtml = ReactDOMServer.renderToStaticMarkup(
      React.createElement(
        layoutMod.default,
        {
          role: "committee",
          person: committeePerson,
          title: "Video Analysis",
          activeHref: "/dashboard/committee/video-analysis",
          nav: layoutMod.committeeNav,
          alerts: [],
          onSignOut: () => {},
          signingOut: false,
          onSearch: () => {},
        },
        React.createElement("div", null, "video"),
      ),
    );
    assert.equal((committeeSubpageHtml.match(/urgent-committee-section/g) ?? []).length, 1);
    assert.equal(panelPropsSeen?.compact, true);
  } finally {
    globalThis.window = originalWindow;
  }
});

test("committee UrgentVolunteerAlertsPanel does not duplicate subscriptions or audio contexts across section toggles", async () => {
  const originalWindow = globalThis.window;
  const originalDocument = globalThis.document;
  globalThis.window = {
    setTimeout: () => 1,
    clearTimeout: () => {},
    setInterval: () => 1,
    clearInterval: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  globalThis.document = {
    visibilityState: "visible",
    addEventListener: () => {},
    removeEventListener: () => {},
  };

  try {
    let buzzerCreatedCount = 0;
    let realtimeSubscribeCount = 0;
    let disposeCount = 0;
    let unsubscribeCount = 0;

    const harness = createHookTestHarness();
    const { default: UrgentVolunteerAlertsPanel } = loadTsModule(
      "../src/components/dashboard/UrgentVolunteerAlertsPanel.tsx",
      {
        react: harness.reactMock,
        "react/jsx-runtime": {
          jsx: () => null,
          jsxs: () => null,
          Fragment: Symbol("Fragment"),
        },
        "../../lib/alertBuzzer": {
          shouldPlayAlertBuzzer: () => false,
          createAlertBuzzer: () => {
            buzzerCreatedCount += 1;
            return {
              start: async () => "unlocked",
              stop: () => {},
              unlock: async () => "unlocked",
              getState: () => "idle",
              dispose: () => {
                disposeCount += 1;
              },
            };
          },
        },
        "../../lib/urgentAlerts": {
          getPendingUrgentAlerts: () => [],
          getAlertHistory: () => [],
          urgentAlertsApi: {
            list: async () => ({
              venue_id: "demo-riverfront-stadium",
              venue_name: "Riverfront Stadium",
              pending_count: 0,
              alerts: [],
            }),
          },
        },
        "../../lib/volunteerSync": {
          subscribeToVenueChanges: () => {
            realtimeSubscribeCount += 1;
            return () => {
              unsubscribeCount += 1;
            };
          },
        },
        "./DashboardPrimitives": { Card: () => null, Icon: () => null },
      },
    );

    harness.render(UrgentVolunteerAlertsPanel, { compact: false });
    await Promise.resolve();
    await Promise.resolve();
    harness.render(UrgentVolunteerAlertsPanel, { compact: true });
    harness.render(UrgentVolunteerAlertsPanel, { compact: false });

    assert.equal(buzzerCreatedCount, 1);
    assert.equal(realtimeSubscribeCount, 1);

    harness.unmount();
    assert.equal(disposeCount, 1);
    assert.equal(unsubscribeCount, 1);
  } finally {
    globalThis.window = originalWindow;
    globalThis.document = originalDocument;
  }
});

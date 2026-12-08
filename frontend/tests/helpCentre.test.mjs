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
  "../src/components/HelpCentre.tsx",
);
const source = readFileSync(filename, "utf8");
const compiled = typescript.transpileModule(source, {
  compilerOptions: {
    module: typescript.ModuleKind.CommonJS,
    target: typescript.ScriptTarget.ES2020,
    jsx: typescript.JsxEmit.ReactJSX,
  },
}).outputText;

const helpModule = new Module(filename);
helpModule.filename = filename;
helpModule.paths = Module._nodeModulePaths(dirname(filename));
const originalLoad = Module._load;
Module._load = function patchedLoad(request, parent, isMain) {
  if (request.endsWith(".css")) return {};
  if (request === "../lib/videoAnalysis") {
    return { videoAnalysisApi: { publicHelp: { chat: async () => ({ response: "", source: "gemini" }) } } };
  }
  return originalLoad.call(this, request, parent, isMain);
};
try {
  helpModule._compile(compiled, filename);
} finally {
  Module._load = originalLoad;
}

const {
  buildConversationHistoryForApi,
  formatHelpChatError,
  matchHelpFaqs,
} = helpModule.exports;

test("buildConversationHistoryForApi omits initial welcome message on first user turn", () => {
  const history = buildConversationHistoryForApi([
    { role: "assistant", content: "Welcome!", isWelcome: true },
  ]);
  assert.deepEqual(history, []);
});

test("buildConversationHistoryForApi keeps completed exchanges and drops failed/unanswered retries", () => {
  const history = buildConversationHistoryForApi([
    { role: "assistant", content: "Welcome!", isWelcome: true },
    { role: "user", content: "What is CrowdSentinel?" },
    { role: "assistant", content: "A crowd-awareness platform." },
    { role: "user", content: "Failed first try", failed: true },
    { role: "user", content: "Pending retry without reply" },
  ]);
  assert.deepEqual(history, [
    { role: "user", content: "What is CrowdSentinel?" },
    { role: "assistant", content: "A crowd-awareness platform." },
  ]);
});

test("formatHelpChatError maps error categories safely without leaking internal text", () => {
  const locationErr = Object.assign(new Error("raw detail"), { category: "location_unsupported" });
  const rateLimitErr = Object.assign(new Error("raw quota"), { category: "rate_limited" });
  const authErr = Object.assign(new Error("AIzaSecret"), { category: "auth_error" });

  assert.ok(formatHelpChatError(locationErr).toLowerCase().includes("region"));
  assert.ok(formatHelpChatError(rateLimitErr).toLowerCase().includes("rate-limited"));
  assert.ok(!formatHelpChatError(authErr).includes("AIzaSecret"));
});

test("matchHelpFaqs prioritizes relevant CrowdSentinel FAQs and falls back cleanly", () => {
  const faqs = [
    { question: "What is CrowdSentinel?", answer: "A research crowd-awareness platform." },
    { question: "How does video counting work?", answer: "It uses YOLO11n at 1 FPS." },
    { question: "How to report an issue?", answer: "Use Report an Issue without an account." },
  ];

  const matched = matchHelpFaqs("How accurate is YOLO11n video counting?", faqs, 2);
  assert.equal(matched.length, 2);
  assert.equal(matched[0].question, "How does video counting work?");

  const fallback = matchHelpFaqs("completely unrelated term xyz", faqs, 2);
  assert.equal(fallback.length, 2);
  assert.equal(fallback[0].question, "What is CrowdSentinel?");
});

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

const { buildConversationHistoryForApi } = helpModule.exports;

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

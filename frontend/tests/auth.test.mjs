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
  "../src/lib/auth.ts",
);
const source = readFileSync(filename, "utf8");
const compiled = typescript.transpileModule(source, {
  compilerOptions: {
    module: typescript.ModuleKind.CommonJS,
    target: typescript.ScriptTarget.ES2020,
  },
}).outputText;
const authModule = new Module(filename);
authModule.filename = filename;
authModule.paths = Module._nodeModulePaths(dirname(filename));
authModule._compile(compiled, filename);

const { canAccessDashboard, getDashboardRole, getUserRole } = authModule.exports;

test("staff role requires trusted role and venue metadata", () => {
  assert.equal(
    getUserRole({
      app_metadata: { role: "committee", venue_id: "venue-a" },
      user_metadata: { role: "volunteer", venue_id: "venue-b" },
    }),
    "committee",
  );
  assert.equal(
    getUserRole({
      app_metadata: {},
      user_metadata: { role: "committee", venue_id: "venue-a" },
    }),
    null,
  );
  assert.equal(
    getUserRole({ app_metadata: { role: "volunteer", venue_id: "  " } }),
    null,
  );
});

test("dashboard access rejects public, unassigned, and wrong-role visitors", () => {
  assert.equal(getDashboardRole("/"), null);
  assert.equal(getDashboardRole("/help"), null);
  assert.equal(
    canAccessDashboard("/dashboard/committee", null),
    false,
  );
  assert.equal(
    canAccessDashboard("/dashboard/committee", "volunteer"),
    false,
  );
  assert.equal(
    canAccessDashboard("/dashboard/committee/team", "committee"),
    true,
  );
  assert.equal(
    canAccessDashboard("/dashboard/volunteer", "volunteer"),
    true,
  );
});

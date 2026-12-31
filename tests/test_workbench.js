#!/usr/bin/env node
/* Deterministic checks for docs/workbench.js (no network, no DOM). */
"use strict";

const assert = require("node:assert/strict");
const path = require("node:path");
const wb = require(path.join(__dirname, "..", "docs", "workbench.js"));

function copy(value) {
  return JSON.parse(JSON.stringify(value));
}

let passed = 0;
function test(name, fn) {
  fn();
  passed += 1;
  console.log("ok - " + name);
}

test("both examples pass with no errors or warnings", () => {
  for (const name of ["mcp", "llm"]) {
    const result = wb.validateScope(wb.EXAMPLES[name], "2026-12-30");
    assert.equal(result.ok, true, name);
    assert.deepEqual(result.errors, [], name);
    assert.deepEqual(result.warnings, [], name);
  }
});

test("template fails with the same 8 errors as the CLI", () => {
  const result = wb.validateScope(wb.TEMPLATE, null);
  assert.equal(result.ok, false);
  assert.deepEqual(result.errors, [
    "engagement.id may only use letters, digits, '.', '_' and '-'",
    "engagement.status is 'draft': mark it 'authorized' only after written sign-off",
    "authorization.written_scope_attached must be true (written authorization on file)",
    "authorization.authorized_on must be a YYYY-MM-DD date",
    "authorization.valid_from must be a YYYY-MM-DD date",
    "authorization.valid_until must be a YYYY-MM-DD date",
    "limits.max_requests_per_minute must be >= 1",
    "limits.max_requests_total must be >= 1",
  ]);
  assert.deepEqual(result.warnings, []);
});

test("check date catches expired, future and not-yet-started windows", () => {
  const expired = wb.validateScope(wb.EXAMPLES.mcp, "2027-02-01");
  assert.equal(expired.ok, false);
  assert.ok(expired.errors.some((m) => m.includes("has expired")));

  const future = wb.validateScope(wb.EXAMPLES.mcp, "2026-12-19");
  assert.equal(future.ok, false);
  assert.ok(future.errors.some((m) => m.includes("cannot be dated in the future")));

  const early = wb.validateScope(wb.EXAMPLES.mcp, "2026-12-21");
  assert.equal(early.ok, true);
  assert.ok(early.warnings.some((m) => m.includes("has not started yet")));
});

test("validator catches structural mistakes and production warnings", () => {
  const draft = copy(wb.EXAMPLES.mcp);
  draft.engagement.status = "draft";
  assert.ok(wb.validateScope(draft).errors.includes(
    "engagement.status is 'draft': mark it 'authorized' only after written sign-off"
  ));

  const dup = copy(wb.EXAMPLES.mcp);
  dup.targets.push(copy(dup.targets[0]));
  dup.targets[1].name = "STAGING-DOCS-MCP";
  assert.ok(wb.validateScope(dup).errors.some((m) => m.includes("is duplicated")));

  const overlap = copy(wb.EXAMPLES.mcp);
  overlap.techniques.prohibited.push("log-review");
  assert.ok(wb.validateScope(overlap).errors.some((m) => m.includes(
    "techniques appear in both allowed and prohibited: log-review"
  )));

  const prod = copy(wb.EXAMPLES.mcp);
  prod.targets[0].environment = "production";
  const prodResult = wb.validateScope(prod);
  assert.equal(prodResult.ok, true);
  assert.ok(prodResult.warnings.some((m) => m.includes("production target")));

  const outOfScope = copy(wb.EXAMPLES.mcp);
  outOfScope.targets[0].in_scope = false;
  assert.ok(wb.validateScope(outOfScope).errors.some((m) => m.includes(".in_scope must be true")));

  const boolLimit = copy(wb.EXAMPLES.mcp);
  boolLimit.limits.max_requests_total = true;
  assert.ok(wb.validateScope(boolLimit).errors.includes("limits.max_requests_total must be an integer"));

  const missing = copy(wb.EXAMPLES.mcp);
  delete missing.contacts.escalation;
  delete missing.evidence.redaction;
  missing.techniques.allowed = [];
  missing.stop_conditions.conditions = ["one only"];
  const missingResult = wb.validateScope(missing);
  assert.ok(missingResult.errors.includes("techniques.allowed must list at least one allowed technique"));
  assert.ok(missingResult.errors.includes("stop_conditions.conditions must list at least two conditions"));
  assert.ok(missingResult.errors.includes("contacts.escalation is required"));
  assert.ok(missingResult.errors.includes("evidence.redaction is required"));
});

test("renderRoe mirrors the Markdown layout and escapes pipes", () => {
  const markdown = wb.renderRoe(wb.EXAMPLES.mcp);
  assert.ok(markdown.startsWith("# Rules of Engagement: Authorized MCP server security assessment (staging)\n"));
  assert.ok(markdown.includes("## Authorization"));
  assert.ok(markdown.includes("| staging-docs-mcp | mcp_server | staging |"));
  assert.ok(markdown.includes("## Allowed techniques"));
  assert.ok(markdown.includes("## Prohibited actions"));
  assert.ok(markdown.includes("## Evidence handling"));
  assert.ok(markdown.includes("not legal advice"));
  assert.ok(markdown.endsWith("\n"));

  const piped = copy(wb.EXAMPLES.mcp);
  piped.targets[0].notes = "a | b";
  assert.ok(wb.renderRoe(piped).includes("a \\| b"));

  const empty = wb.renderRoe({});
  assert.ok(empty.includes("# Rules of Engagement: Untitled engagement"));
  assert.ok(empty.includes("| - | - | - | - | - |"));
});

test("buildChecklist matches the CLI items", () => {
  const items = wb.buildChecklist(wb.EXAMPLES.llm);
  assert.equal(items.length, 11);
  const joined = items.join("\n");
  assert.ok(joined.includes("Written authorization on file from Rae Example"));
  assert.ok(joined.includes("2027-01-16"));
  assert.ok(joined.includes("support-chat-api"));
  assert.ok(joined.includes("30/min"));
  assert.ok(joined.includes("Stop conditions briefed (5 listed)"));
  assert.ok(items.every((item) => !item.includes("\n")));
});

test("TEMPLATE and EXAMPLES are independent copies", () => {
  const a = wb.clone(wb.EXAMPLES.mcp);
  a.targets.push({ name: "extra" });
  assert.equal(wb.EXAMPLES.mcp.targets.length, 2);
  assert.equal(wb.TEMPLATE.targets.length, 1);
});

console.log(`\n${passed} workbench checks passed`);

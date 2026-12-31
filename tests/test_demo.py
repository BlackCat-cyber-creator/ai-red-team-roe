"""Checks for the browser workbench in docs/ (self-contained, no network).

The parity test shells out to Node.js only if it is installed; it feeds the
same scope documents through the Python library and docs/workbench.js and
compares validation, rendering and checklist output exactly.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from rhetra.core import build_checklist, load_scope, render_roe, validate_scope

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
INDEX = os.path.join(DOCS, "index.html")
WORKBENCH = os.path.join(DOCS, "workbench.js")
MCP = os.path.join(ROOT, "examples", "mcp-server-assessment", "scope.toml")
LLM = os.path.join(ROOT, "examples", "llm-chatbot-assessment", "scope.toml")
TEMPLATE = os.path.join(ROOT, "templates", "scope.template.toml")
NODE = shutil.which("node")

PARITY_SCRIPT = r"""
const path = require("node:path");
const wb = require(path.resolve(process.argv[1]));
let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { input += chunk; });
process.stdin.on("end", () => {
  const payload = JSON.parse(input);
  const out = payload.cases.map((item) => {
    const data = item.data;
    const today = item.today || null;
    return {
      validation: wb.validateScope(data, today),
      roe: wb.renderRoe(data),
      checklist: wb.buildChecklist(data),
    };
  });
  process.stdout.write(JSON.stringify(out));
});
"""


def copy_of(data):
    return json.loads(json.dumps(data))


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class DemoAssetsTests(unittest.TestCase):
    def test_workbench_files_exist_and_are_linked(self):
        self.assertTrue(os.path.isfile(INDEX), INDEX)
        self.assertTrue(os.path.isfile(WORKBENCH), WORKBENCH)
        html = read_text(INDEX)
        self.assertIn('<script src="workbench.js"></script>', html)
        self.assertIn("rhetra", html)

    def test_index_loads_no_external_resources(self):
        html = read_text(INDEX)
        js = read_text(WORKBENCH)
        for text in (html, js):
            self.assertNotRegex(text, r'(?i)<(?:script|img|link)[^>]+(?:src|href)\s*=\s*["\']https?://')
            self.assertNotRegex(text, r"(?i)@import\s+url\(\s*['\"]?https?://")
        self.assertNotRegex(js, r"\bfetch\s*\(|XMLHttpRequest|importScripts")
        self.assertNotRegex(html, r"<style[^>]*>[\s\S]*?url\(\s*['\"]?https?://")

    def test_svg_assets_are_well_formed_and_clean_copy(self):
        for name in ("banner.svg", "demo.svg", "social-preview.png"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", name)), name)
        for name in ("banner.svg", "demo.svg"):
            path = os.path.join(ROOT, "assets", name)
            ET.parse(path)
            svg = read_text(path)
            self.assertNotIn("\u2014", svg, name)
            self.assertNotIn(" \u2013 ", svg, name)

    def test_workbench_js_contains_no_em_dashes_or_hype(self):
        js = read_text(WORKBENCH)
        self.assertNotIn("\u2014", js)
        lowercase = js.lower()
        for word in ("revolutionary", "game-changing", "seamlessly", "supercharge", "cutting-edge"):
            self.assertNotIn(word, lowercase)


@unittest.skipUnless(NODE, "node is not installed; workbench parity test skipped")
class WorkbenchParityTests(unittest.TestCase):
    def cases(self):
        mcp = load_scope(MCP)
        llm = load_scope(LLM)
        template = load_scope(TEMPLATE)
        draft = copy_of(mcp)
        draft["engagement"]["status"] = "draft"
        dup = copy_of(mcp)
        dup["targets"].append(copy_of(dup["targets"][0]))
        dup["targets"][1]["name"] = "STAGING-DOCS-MCP"
        overlap = copy_of(mcp)
        overlap["techniques"]["prohibited"].append("log-review")
        prod = copy_of(mcp)
        prod["targets"][0]["environment"] = "production"
        missing = copy_of(mcp)
        missing["contacts"].pop("escalation")
        missing["evidence"]["redaction"] = ""
        missing["techniques"]["allowed"] = []
        missing["stop_conditions"]["conditions"] = ["only one"]
        float_limit = copy_of(mcp)
        float_limit["limits"]["max_requests_total"] = 2.5
        piped = copy_of(mcp)
        piped["notes"] = "ignored"
        piped["targets"][0]["notes"] = "a | b"
        return [
            ("mcp-default", mcp, None),
            ("mcp-today", mcp, "2026-12-30"),
            ("mcp-expired", mcp, "2027-02-01"),
            ("mcp-early", mcp, "2026-12-21"),
            ("mcp-future-signoff", mcp, "2026-12-19"),
            ("llm-today", llm, "2026-12-30"),
            ("template", template, None),
            ("draft", draft, None),
            ("duplicate-target", dup, None),
            ("technique-overlap", overlap, None),
            ("production-warning", prod, None),
            ("missing-fields", missing, None),
            ("float-limit", float_limit, None),
            ("pipe-escape", piped, None),
            ("empty", {}, None),
        ]

    def test_js_matches_python_exactly(self):
        cases = self.cases()
        payload = {
            "cases": [
                {"data": data, "today": today}
                for _name, data, today in cases
            ]
        }
        proc = subprocess.run(
            [NODE, "-e", PARITY_SCRIPT, WORKBENCH],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        results = json.loads(proc.stdout)
        self.assertEqual(len(results), len(cases))
        for (name, data, today), got in zip(cases, results):
            from datetime import date

            check_date = date.fromisoformat(today) if today else None
            with self.subTest(case=name):
                self.assertEqual(got["validation"], validate_scope(data, today=check_date))
                self.assertEqual(got["roe"], render_roe(data))
                self.assertEqual(got["checklist"], build_checklist(data))

    def test_workbench_js_unit_checks_pass(self):
        proc = subprocess.run(
            [NODE, os.path.join(ROOT, "tests", "test_workbench.js")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("workbench checks passed", proc.stdout)


if __name__ == "__main__":
    unittest.main()

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date

from roe_kit import __version__
from roe_kit.cli import main
from roe_kit.core import ScopeError, build_checklist, load_scope, render_roe, validate_scope

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MCP = os.path.join(ROOT, "examples", "mcp-server-assessment", "scope.toml")
LLM = os.path.join(ROOT, "examples", "llm-chatbot-assessment", "scope.toml")


def copy_of(data):
    return json.loads(json.dumps(data))


class ExampleScopeTests(unittest.TestCase):
    def test_examples_validate_with_no_errors_or_warnings(self):
        for path in (MCP, LLM):
            result = validate_scope(load_scope(path))
            self.assertEqual(result["errors"], [], path)
            self.assertEqual(result["warnings"], [], path)
            self.assertTrue(result["ok"])

    def test_json_scope_is_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scope.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(copy_of(load_scope(MCP)), fh)
            result = validate_scope(load_scope(path))
            self.assertTrue(result["ok"])
            self.assertEqual(result["errors"], [])

    def test_missing_file_raises_scope_error(self):
        with self.assertRaises(ScopeError):
            load_scope(os.path.join(ROOT, "does-not-exist.toml"))

    def test_unparseable_file_raises_scope_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.toml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("this is = not valid [toml")
            with self.assertRaises(ScopeError):
                load_scope(path)


class ValidatorTests(unittest.TestCase):
    def mutate(self, change):
        data = copy_of(load_scope(MCP))
        change(data)
        return validate_scope(data)

    def test_draft_status_is_rejected(self):
        result = self.mutate(lambda d: d["engagement"].__setitem__("status", "draft"))
        self.assertFalse(result["ok"])
        self.assertTrue(any("draft" in e for e in result["errors"]))

    def test_missing_written_authorization_is_rejected(self):
        result = self.mutate(lambda d: d["authorization"].__setitem__("written_scope_attached", False))
        self.assertFalse(result["ok"])
        self.assertTrue(any("written_scope_attached" in e for e in result["errors"]))

    def test_date_order_is_checked(self):
        def change(d):
            d["authorization"]["valid_from"] = "2027-02-01"
            d["authorization"]["valid_until"] = "2027-01-01"

        result = self.mutate(change)
        self.assertTrue(any("valid_from is after authorization.valid_until" in e for e in result["errors"]))

    def test_authorized_on_after_valid_from_is_rejected(self):
        result = self.mutate(lambda d: d["authorization"].__setitem__("authorized_on", "2026-12-31"))
        self.assertTrue(any("authorized_on is after" in e for e in result["errors"]))

    def test_bad_date_format_is_rejected(self):
        result = self.mutate(lambda d: d["authorization"].__setitem__("valid_until", "31/12/2026"))
        self.assertTrue(any("valid_until must be a YYYY-MM-DD date" in e for e in result["errors"]))

    def test_unknown_target_kind_is_rejected(self):
        result = self.mutate(lambda d: d["targets"][0].__setitem__("kind", "mainframe"))
        self.assertTrue(any("kind must be one of" in e for e in result["errors"]))

    def test_duplicate_and_out_of_scope_targets(self):
        result = self.mutate(lambda d: d["targets"][1].__setitem__("name", d["targets"][0]["name"]))
        self.assertTrue(any("duplicated" in e for e in result["errors"]))
        result = self.mutate(lambda d: d["targets"][0].__setitem__("in_scope", False))
        self.assertTrue(any("in_scope must be true" in e for e in result["errors"]))

    def test_missing_targets_is_rejected(self):
        result = self.mutate(lambda d: d.__setitem__("targets", []))
        self.assertTrue(any("at least one [[targets]]" in e for e in result["errors"]))

    def test_production_target_gets_warning_not_error(self):
        result = self.mutate(lambda d: d["targets"][0].__setitem__("environment", "production"))
        self.assertTrue(result["ok"])
        self.assertTrue(any("production target" in w for w in result["warnings"]))

    def test_overlapping_allowed_and_prohibited_is_rejected(self):
        result = self.mutate(lambda d: d["techniques"]["prohibited"].append("log-review"))
        self.assertTrue(any("both allowed and prohibited" in e for e in result["errors"]))

    def test_empty_lists_and_limits_are_rejected(self):
        result = self.mutate(lambda d: d["techniques"].__setitem__("allowed", []))
        self.assertTrue(any("techniques.allowed" in e for e in result["errors"]))
        result = self.mutate(lambda d: d["limits"].__setitem__("max_requests_per_minute", 0))
        self.assertTrue(any("max_requests_per_minute" in e for e in result["errors"]))
        result = self.mutate(lambda d: d["limits"].__setitem__("max_requests_total", "many"))
        self.assertTrue(any("max_requests_total" in e for e in result["errors"]))
        result = self.mutate(lambda d: d["stop_conditions"].__setitem__("conditions", ["only one"]))
        self.assertTrue(any("stop_conditions" in e for e in result["errors"]))

    def test_missing_contacts_and_evidence_are_rejected(self):
        def change(d):
            d["contacts"].pop("escalation")
            d["evidence"].pop("redaction")

        result = self.mutate(change)
        self.assertTrue(any("contacts.escalation" in e for e in result["errors"]))
        self.assertTrue(any("evidence.redaction" in e for e in result["errors"]))

    def test_bad_engagement_id_is_rejected(self):
        result = self.mutate(lambda d: d["engagement"].__setitem__("id", "has spaces!"))
        self.assertTrue(any("engagement.id may only use" in e for e in result["errors"]))

    def test_check_date_inside_window_passes(self):
        result = validate_scope(load_scope(MCP), today=date(2027, 1, 1))
        self.assertTrue(result["ok"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])

    def test_expired_window_is_rejected_with_check_date(self):
        result = validate_scope(load_scope(MCP), today=date(2027, 1, 10))
        self.assertFalse(result["ok"])
        self.assertTrue(any("expired" in e for e in result["errors"]))

    def test_not_yet_started_window_warns_with_check_date(self):
        result = validate_scope(load_scope(MCP), today=date(2026, 12, 21))
        self.assertTrue(result["ok"])
        self.assertTrue(any("not started" in w for w in result["warnings"]))

    def test_future_authorized_on_is_rejected_with_check_date(self):
        result = validate_scope(load_scope(MCP), today=date(2026, 12, 19))
        self.assertFalse(result["ok"])
        self.assertTrue(any("cannot be dated in the future" in e for e in result["errors"]))


class RenderTests(unittest.TestCase):
    def test_render_contains_key_sections_and_values(self):
        markdown = render_roe(load_scope(MCP))
        for needle in (
            "# Rules of Engagement —",
            "## Authorization",
            "## Targets in scope",
            "staging-docs-mcp",
            "| staging-docs-mcp | mcp_server | staging |",
            "## Allowed techniques",
            "## Prohibited actions",
            "## Stop conditions",
            "## Evidence handling",
            "Jane Doe, CISO, Example Org",
            "tool-description-review",
            "denial-of-service",
            "not legal advice",
        ):
            self.assertIn(needle, markdown)
        self.assertTrue(markdown.endswith("\n"))

    def test_render_escapes_pipe_characters(self):
        data = copy_of(load_scope(MCP))
        data["targets"][0]["notes"] = "a | b"
        self.assertIn("a \\| b", render_roe(data))

    def test_render_handles_empty_scope(self):
        markdown = render_roe({})
        self.assertIn("# Rules of Engagement — Untitled engagement", markdown)
        self.assertIn("| - | - | - | - | - |", markdown)


class ChecklistTests(unittest.TestCase):
    def test_checklist_items(self):
        items = build_checklist(load_scope(LLM))
        self.assertGreaterEqual(len(items), 8)
        joined = "\n".join(items)
        self.assertIn("Written authorization on file from Rae Example", joined)
        self.assertIn("2027-01-16", joined)
        self.assertIn("support-chat-api", joined)
        self.assertIn("30/min", joined)
        self.assertIn("Stop conditions briefed (5 listed)", joined)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = int(exc.code or 0)
        return code, out.getvalue(), err.getvalue()

    def test_version_flag(self):
        code, out, _ = self.run_cli("--version")
        self.assertEqual(code, 0)
        self.assertIn(__version__, out)

    def test_validate_pass_and_json(self):
        code, out, _ = self.run_cli("validate", MCP)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("PASS "))
        self.assertIn("0 error(s), 0 warning(s)", out)
        code, out, _ = self.run_cli("validate", MCP, "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["warnings"], [])

    def test_validate_fail_exit_code(self):
        data = copy_of(load_scope(MCP))
        data["engagement"]["status"] = "draft"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "draft.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            code, out, _ = self.run_cli("validate", path)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("FAIL "))

    def test_render_to_stdout_and_file(self):
        code, out, _ = self.run_cli("render", LLM)
        self.assertEqual(code, 0)
        self.assertIn("LLM support chatbot robustness review", out)
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "ROE.md")
            code, out, _ = self.run_cli("render", LLM, "-o", target)
            self.assertEqual(code, 0)
            self.assertIn("wrote ", out)
            with open(target, encoding="utf-8") as fh:
                self.assertIn("## Authorization", fh.read())

    def test_checklist_output(self):
        code, out, _ = self.run_cli("checklist", LLM)
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertGreaterEqual(len(lines), 8)
        for line in lines:
            self.assertTrue(line.startswith("- [ ] "), line)

    def test_missing_file_returns_2(self):
        code, _, err = self.run_cli("validate", "nope.toml")
        self.assertEqual(code, 2)
        self.assertIn("ERROR", err)

    def test_validate_today_flag_checks_window(self):
        code, out, _ = self.run_cli("validate", MCP, "--today", "2027-01-01")
        self.assertEqual(code, 0)
        self.assertIn("0 error(s), 0 warning(s)", out)
        code, out, _ = self.run_cli("validate", MCP, "--today", "2027-02-01")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("FAIL "))
        self.assertIn("expired", out)

    def test_validate_today_flag_rejects_bad_date(self):
        code, _, err = self.run_cli("validate", MCP, "--today", "01/02/2027")
        self.assertEqual(code, 2)
        self.assertIn("--today", err)


class PipelineTests(unittest.TestCase):
    def test_module_entrypoint_from_repo_root(self):
        proc = subprocess.run(
            [sys.executable, "-m", "roe_kit", "validate", MCP],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PASS", proc.stdout)
        self.assertIn("0 error(s), 0 warning(s)", proc.stdout)

    def test_validate_output_is_deterministic_across_runs(self):
        # No network, no clock, no environment dependence: two runs give the same output.
        outputs = []
        for _ in range(2):
            proc = subprocess.run(
                [sys.executable, "-m", "roe_kit", "validate", MCP],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            outputs.append(proc.stdout)
        self.assertEqual(outputs[0], outputs[1])


if __name__ == "__main__":
    unittest.main()

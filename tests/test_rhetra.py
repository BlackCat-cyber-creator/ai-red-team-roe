import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date

from rhetra import __version__
from rhetra.cli import main
from rhetra.core import ScopeError, build_checklist, diff_scope, load_scope, render_diff, render_roe, validate_scope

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
            "# Rules of Engagement:",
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
        self.assertIn("# Rules of Engagement: Untitled engagement", markdown)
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


class DiffTests(unittest.TestCase):
    def test_identical_scopes_have_no_changes(self):
        data = load_scope(MCP)
        result = diff_scope(copy_of(data), copy_of(data))
        self.assertFalse(result["changed"])
        self.assertEqual(result["fields"], [])
        self.assertEqual(result["targets"], {"added": [], "removed": [], "changed": []})
        self.assertEqual(result["lists"], {})
        self.assertIn("No changes", render_diff(result))

    def test_scalar_field_changes_are_reported(self):
        old = load_scope(MCP)
        new = copy_of(old)
        new["authorization"]["valid_until"] = "2027-02-01"
        new["limits"]["max_requests_total"] = 750
        result = diff_scope(old, new)
        self.assertTrue(result["changed"])
        by_key = {(c["section"], c["field"]): c for c in result["fields"]}
        self.assertEqual(by_key[("authorization", "valid_until")]["old"], "2027-01-09")
        self.assertEqual(by_key[("authorization", "valid_until")]["new"], "2027-02-01")
        self.assertEqual(by_key[("limits", "max_requests_total")]["old"], 500)
        self.assertEqual(by_key[("limits", "max_requests_total")]["new"], 750)

    def test_targets_added_removed_and_changed(self):
        old = load_scope(MCP)
        new = copy_of(old)
        removed = new["targets"].pop(0)["name"]
        added = copy_of(new["targets"][0])
        added["name"] = "staging-billing-mcp"
        new["targets"].append(added)
        new["targets"][0]["notes"] = "Scope narrowed to documentation reads only."
        result = diff_scope(old, new)
        self.assertEqual(result["targets"]["added"], ["staging-billing-mcp"])
        self.assertEqual(result["targets"]["removed"], [removed])
        changed = {t["name"]: t["fields"] for t in result["targets"]["changed"]}
        renamed = new["targets"][0]["name"]
        self.assertIn(renamed, changed)
        self.assertIn("notes", changed[renamed])
        self.assertEqual(
            changed[renamed]["notes"]["new"], "Scope narrowed to documentation reads only."
        )

    def test_technique_and_stop_condition_list_changes(self):
        old = load_scope(MCP)
        new = copy_of(old)
        allowed = new["techniques"]["allowed"]
        removed = allowed.pop(0)
        allowed.append("tool-argument-fuzzing")
        new["techniques"]["prohibited"].append("data-retention")
        new["stop_conditions"]["conditions"].append("Any unexpected data mutation")
        result = diff_scope(old, new)
        self.assertEqual(result["lists"]["techniques.allowed"]["added"], ["tool-argument-fuzzing"])
        self.assertEqual(result["lists"]["techniques.allowed"]["removed"], [removed])
        self.assertEqual(result["lists"]["techniques.prohibited"]["added"], ["data-retention"])
        self.assertEqual(result["lists"]["techniques.prohibited"]["removed"], [])
        self.assertEqual(
            result["lists"]["stop_conditions.conditions"]["added"], ["Any unexpected data mutation"]
        )

    def test_boolean_and_absent_values_render_readably(self):
        old = load_scope(MCP)
        new = copy_of(old)
        new["authorization"].pop("emergency_contact")
        new["limits"]["stop_on_production_impact"] = False
        result = diff_scope(old, new)
        rendered = render_diff(result, "old.toml", "new.toml")
        self.assertIn("authorization.emergency_contact:", rendered)
        self.assertIn("-> (absent)", rendered)
        self.assertIn("limits.stop_on_production_impact: true -> false", rendered)

    def test_diff_is_order_deterministic(self):
        old = load_scope(MCP)
        new = copy_of(old)
        new["engagement"]["title"] = "Renamed"
        new["limits"]["max_requests_per_minute"] = 30
        first = render_diff(diff_scope(old, new), "a.toml", "b.toml")
        second = render_diff(diff_scope(old, new), "a.toml", "b.toml")
        self.assertEqual(first, second)
        self.assertIn("engagement.title:", first)
        self.assertIn("limits.max_requests_per_minute: 60 -> 30", first)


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

    def test_diff_text_json_and_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            amended_path = os.path.join(tmp, "amended.json")
            data = copy_of(load_scope(MCP))
            data["authorization"]["valid_until"] = "2027-02-01"
            with open(amended_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)

            code, out, _ = self.run_cli("diff", MCP, amended_path)
            self.assertEqual(code, 0)
            self.assertIn("Scope diff:", out)
            self.assertIn("authorization.valid_until: 2027-01-09 -> 2027-02-01", out)

            code, out, _ = self.run_cli("diff", MCP, amended_path, "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertTrue(payload["changed"])
            self.assertEqual(
                payload["fields"][0],
                {
                    "section": "authorization",
                    "field": "valid_until",
                    "old": "2027-01-09",
                    "new": "2027-02-01",
                },
            )

            code, _, _ = self.run_cli("diff", MCP, amended_path, "--exit-code")
            self.assertEqual(code, 1)

    def test_diff_identical_files_exit_code_zero(self):
        code, out, _ = self.run_cli("diff", MCP, MCP, "--exit-code")
        self.assertEqual(code, 0)
        self.assertIn("No changes", out)

    def test_diff_missing_file_returns_2(self):
        code, _, err = self.run_cli("diff", "nope.toml", MCP)
        self.assertEqual(code, 2)
        self.assertIn("ERROR", err)


class PipelineTests(unittest.TestCase):
    def test_module_entrypoint_from_repo_root(self):
        proc = subprocess.run(
            [sys.executable, "-m", "rhetra", "validate", MCP],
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
                [sys.executable, "-m", "rhetra", "validate", MCP],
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

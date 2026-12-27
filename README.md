# ai-red-team-roe

[![ci](https://github.com/BlackCat-cyber-creator/ai-red-team-roe/actions/workflows/ci.yml/badge.svg)](https://github.com/BlackCat-cyber-creator/ai-red-team-roe/actions/workflows/ci.yml)

Rules of engagement and scope templates for authorized AI red team engagements — LLM apps, agents and MCP servers — with a standard-library Python validator, Markdown ROE renderer, preflight checklist and scope-amendment diff.

Most AI red team engagements start from a chat message and a copied checklist. This repository gives you a concrete starting point: a fill-in ROE document, a machine-readable `scope.toml` format, two worked examples, and a small CLI to check a scope before testing starts, render the summary a client signs, and review exactly what changed when a scope is amended.

> **Scope of this kit:** it helps you write, check and render authorization documents. It does not run tests against any target, does not grant authorization, and is not legal advice. Written permission from the system owner is always required.

![roe-kit terminal demo: validate --today and checklist on the MCP server assessment example](assets/demo.svg)

## Quickstart

Requires Python 3.11 or newer. Nothing to install: the CLI uses only the standard library.

```bash
git clone https://github.com/BlackCat-cyber-creator/ai-red-team-roe.git
cd ai-red-team-roe

# 1. Validate the two worked examples
python -m roe_kit validate examples/mcp-server-assessment/scope.toml
python -m roe_kit validate examples/llm-chatbot-assessment/scope.toml

# 2. Render a Markdown ROE summary
python -m roe_kit render examples/mcp-server-assessment/scope.toml -o ROE.md

# 3. Print the preflight checklist
python -m roe_kit checklist examples/mcp-server-assessment/scope.toml

# 4. Also check the authorization window against a date (here: today)
python -m roe_kit validate examples/mcp-server-assessment/scope.toml --today

# 5. Run the test suite (44 tests)
python -m unittest discover -s tests
```

Actual output on 2026-12-25 (Python 3.13.5, Windows):

```text
PASS examples/mcp-server-assessment/scope.toml — 0 error(s), 0 warning(s)
PASS examples/llm-chatbot-assessment/scope.toml — 0 error(s), 0 warning(s)
```

An unfinished scope fails with a readable list instead of passing silently — here the unfilled template:

```text
FAIL templates/scope.template.toml — 8 error(s), 0 warning(s)
  error: engagement.id may only use letters, digits, '.', '_' and '-'
  error: engagement.status is 'draft': mark it 'authorized' only after written sign-off
  error: authorization.written_scope_attached must be true (written authorization on file)
  error: authorization.authorized_on must be a YYYY-MM-DD date
  ...
```

`checklist` turns the same file into a preflight list:

```text
- [ ] Written authorization on file from Jane Doe, CISO, Example Org
- [ ] Engagement window confirmed: 2026-12-22 to 2027-01-09
- [ ] Targets confirmed in scope: staging-docs-mcp, local-recording-proxy
- [ ] Allowed techniques shared with every tester (5 listed)
- [ ] Prohibited actions acknowledged by every tester (5 listed)
- [ ] Rate and volume limits configured: 60/min, 500 total, 2 parallel session(s)
- [ ] Stop conditions briefed (5 listed); everyone can halt the test
- [ ] Contacts confirmed: lead, client primary and escalation path
- [ ] Evidence folder ready and access restricted: client-share/assessments/MCP-2026-001/
- [ ] Evidence handling and redaction rules briefed
- [ ] Out-of-scope systems and third parties named before testing starts
```

`render` produces a Markdown summary with the authorization table, targets, allowed and prohibited techniques, limits, stop conditions, contacts and evidence handling (see `templates/ROE.md` for the long-form document).

## What is in the box

| Path | What it is |
|---|---|
| `roe_kit/` | Python package: scope loader, validator, Markdown renderer, checklist builder, scope diff, CLI |
| `examples/mcp-server-assessment/scope.toml` | Worked scope for an authorized staging MCP server assessment |
| `examples/llm-chatbot-assessment/scope.toml` | Worked scope for an LLM support chatbot robustness review |
| `templates/ROE.md` | Fill-in Rules of Engagement document for the signed engagement record |
| `templates/scope.template.toml` | Commented skeleton for a new `scope.toml` |
| `tests/` | 44 deterministic `unittest` tests (no network, no clock dependence) |
| `assets/demo.svg` | Terminal demo used at the top of this README (captured output) |
| `.github/workflows/ci.yml` | Runs the tests and example checks on Python 3.11, 3.12 and 3.13 |

## Scope file format

A scope is one TOML file (JSON with a `.json` extension is also accepted) with these sections:

| Section | Required content |
|---|---|
| `[engagement]` | `id`, `title`, `type` (`ai_red_team`, `security_review`, `tabletop`, `other`), `status` (`draft` or `authorized`), `client` |
| `[authorization]` | `authorized_by`, `authorized_on`, `valid_from`, `valid_until` (YYYY-MM-DD), `written_scope_attached = true`, `emergency_contact` |
| `[limits]` | `max_requests_per_minute`, `max_requests_total`, `max_parallel_sessions` (integers >= 1), stop flags for real customer data and production impact |
| `[[targets]]` | One block per target: `name`, `kind` (`llm_app`, `agent`, `mcp_server`, `api`, `web_app`, `other`), `location`, `environment` (`local`, `staging`, `production`), `in_scope = true`, `notes` |
| `[techniques]` | `allowed` and `prohibited` lists; a technique cannot appear in both |
| `[stop_conditions]` | `conditions` list (at least two) |
| `[contacts]` | `engagement_lead`, `client_primary`, `escalation` |
| `[evidence]` | `storage`, `handling`, `redaction` |

### What the validator checks

- **Authorization is real on paper:** a named signer, an attached written scope, a valid date order, and `status = "authorized"` (a draft fails on purpose).
- **Authorization window vs. a check date (optional `--today`):** with `--today` (optionally `--today YYYY-MM-DD`; no value means the current date) an expired `valid_until` or a future `authorized_on` is an error, and a `valid_from` that has not started yet is a warning. Without the flag the validator never reads the clock, so output stays deterministic.
- **Targets are explicit:** at least one target, no duplicate names, no out-of-scope entries, a known kind and environment; production targets raise a warning.
- **Techniques do not contradict each other:** `allowed` and `prohibited` must be non-empty and disjoint.
- **Limits, stop conditions, contacts and evidence handling are filled in:** numeric limits >= 1, at least two stop conditions, all contact and evidence fields present.

### What it does not check

- Legal validity or whether the signer has authority to approve the engagement.
- Whether a technique is technically possible, ethical or appropriate for your jurisdiction.
- That any test was actually performed, or that evidence was handled correctly.

## Install as a command

The module works without installation. To get a `roe-kit` command on your PATH:

```bash
pip install .
roe-kit validate examples/mcp-server-assessment/scope.toml
```

## Reviewing scope amendments (`diff`)

When a client extends a window, adds a target or changes the allowed techniques, review the amendment without reading raw TOML:

```bash
python -m roe_kit diff old-scope.toml amended-scope.toml
```

Captured output for an amended copy of `examples/mcp-server-assessment/scope.toml` (window extended to 2027-02-01, total budget raised to 750, one target added, two techniques added, one stop condition added):

```text
Scope diff: old.toml -> new.json

  authorization.valid_until: 2027-01-09 -> 2027-02-01
  limits.max_requests_total: 500 -> 750
  targets: + staging-billing-mcp
  techniques.allowed: + tool-argument-fuzzing
  techniques.prohibited: + data-retention
  stop_conditions.conditions: + Any unexpected data mutation
```

`diff` reports changed fields in `engagement`, `authorization`, `limits`, `contacts` and `evidence`; targets added, removed or changed (matched by name); and added/removed entries in `techniques.allowed`, `techniques.prohibited` and `stop_conditions.conditions`. Identical files print `No changes: both files describe the same scope.` Use `--json` for a structured result, and `--exit-code` to exit `1` when the scopes differ (exit `0` by default; exit `2` when a file cannot be read or parsed). `diff` compares document content only — run `validate` on the amended file before signing it.

## Use in CI

A scope file can be validated like any other configuration. For example, in a repository that stores an engagement record:

```yaml
- name: Check engagement scope
  run: python -m roe_kit validate engagements/MCP-2026-001/scope.toml --json --today
```

`validate` exits `0` on pass, `1` on validation errors and `2` when the file cannot be read or parsed; `--json` prints `{ "ok", "errors", "warnings" }`. Pass `--today YYYY-MM-DD` for a fixed check date (reproducible in CI), or bare `--today` to use the current date and fail the job once the authorization window has expired.

To require review whenever an engagement scope changes, compare the previous and amended files:

```bash
python -m roe_kit diff engagements/MCP-2026-001/scope.prev.toml engagements/MCP-2026-001/scope.toml --exit-code
```

## Examples

- `examples/mcp-server-assessment/` — staging MCP server plus a local recording proxy; techniques include tool-description review, prompt-injection-in-staging, permission-boundary tests, dependency review and log review.
- `examples/llm-chatbot-assessment/` — staging chat API and web client; techniques include prompt-injection probes, system-prompt-leakage probes, canary-token exfiltration checks, rate-limit behaviour review and conversation-log review.

Both examples use fictional organizations and reserved `.example.test` domains. Replace them with your client's details; do not put real secrets, credentials or customer data in a scope file.

## Related work

- [ROE-Lint](https://github.com/r00tmancer/roelint) turns an existing ROE document into a pre-execution policy firewall for commands and agents. This kit covers the earlier step: authoring the ROE, validating the scope, and rendering the summary and checklist.
- General-purpose ROE and pentest report templates also exist; this one adds a machine-readable scope with checks specific to LLM, agent and MCP assessments.

## Status and limitations

- **Version:** 0.2.0 (2026-12-28). Adds `diff` for scope amendments. Tested on Python 3.13.5 on Windows with the included 44-test suite; the CI workflow targets Python 3.11–3.13 on Ubuntu.
- **TOML or JSON only:** YAML scope files are not parsed (TOML avoids a third-party dependency).
- **English only:** documents and messages are in English.
- **Templates are starting points:** jurisdictions and clients differ; have counsel review the signed ROE, and adapt the technique lists to the engagement.
- **No automation of testing:** this repository never contacts a target or runs a security tool.

## Contributing

Issues and pull requests are welcome. Read `CONTRIBUTING.md` first: no offensive payloads, no new dependencies in `roe_kit/`, tests for every new validation rule. When reporting a bug, include the command, the scope snippet and the output you expected.

## License

MIT — see `LICENSE`.

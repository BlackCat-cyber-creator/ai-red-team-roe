"""Core logic: load, validate, render, diff and checklist an AI red team scope file.

Standard library only (Python 3.11+). Scope files are TOML (``.toml``) or JSON
(``.json``) and describe one engagement: who authorized it, which targets are
in scope, which techniques are allowed or prohibited, limits, stop conditions,
contacts and evidence handling.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import tomllib
from typing import Any

TARGET_KINDS = ("llm_app", "agent", "mcp_server", "api", "web_app", "other")
ENVIRONMENTS = ("local", "staging", "production")
ENGAGEMENT_TYPES = ("ai_red_team", "security_review", "tabletop", "other")
STATUSES = ("draft", "authorized")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ScopeError(ValueError):
    """Raised when a scope file cannot be read or parsed."""


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def _text(table: dict[str, Any], key: str) -> str:
    value = table.get(key)
    return value.strip() if isinstance(value, str) else ""


def _date(value: Any) -> dt.date | None:
    if not isinstance(value, str) or not DATE_RE.match(value):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def load_scope(path: str) -> dict[str, Any]:
    """Load a .toml (default) or .json scope file into a dict."""
    ext = os.path.splitext(path)[1].lower()
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        raise ScopeError(f"cannot read {path}: {exc}") from exc
    try:
        text = raw.decode("utf-8-sig")
        if ext == ".json":
            data = json.loads(text)
        else:
            data = tomllib.loads(text)
    except Exception as exc:  # noqa: BLE001
        raise ScopeError(f"cannot parse {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ScopeError("scope file must contain a table/object at the top level")
    return data


def validate_scope(data: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    """Check completeness and internal consistency. Returns {ok, errors, warnings}.

    The validator checks structure, required fields and consistency only.
    It does not judge whether an engagement is legally authorized.

    When ``today`` is given, the authorization dates are also compared with
    that date: an expired window or a sign-off dated in the future is an
    error, and a window that has not started yet is a warning.
    """
    errors: list[str] = []
    warnings: list[str] = []

    def err(message: str) -> None:
        errors.append(message)

    def warn(message: str) -> None:
        warnings.append(message)

    if not isinstance(data, dict):
        return {"ok": False, "errors": ["scope must be a table/object"], "warnings": []}

    engagement = _table(data, "engagement")
    authorization = _table(data, "authorization")
    limits = _table(data, "limits")
    targets = data.get("targets") if isinstance(data.get("targets"), list) else []
    techniques = _table(data, "techniques")
    stop = _table(data, "stop_conditions")
    contacts = _table(data, "contacts")
    evidence = _table(data, "evidence")

    # --- engagement -----------------------------------------------------
    engagement_id = _text(engagement, "id")
    if not engagement_id:
        err("engagement.id is required")
    elif not ID_RE.match(engagement_id):
        err("engagement.id may only use letters, digits, '.', '_' and '-'")
    if not _text(engagement, "title"):
        err("engagement.title is required")
    if not _text(engagement, "client"):
        err("engagement.client is required")
    if engagement.get("type") not in ENGAGEMENT_TYPES:
        err("engagement.type must be one of: " + ", ".join(ENGAGEMENT_TYPES))
    status = engagement.get("status")
    if status is None:
        err("engagement.status is required (draft or authorized)")
    elif status not in STATUSES:
        err("engagement.status must be 'draft' or 'authorized'")
    elif status != "authorized":
        err("engagement.status is 'draft': mark it 'authorized' only after written sign-off")

    # --- authorization --------------------------------------------------
    if not _text(authorization, "authorized_by"):
        err("authorization.authorized_by is required (named signer and role)")
    if authorization.get("written_scope_attached") is not True:
        err("authorization.written_scope_attached must be true (written authorization on file)")
    authorized_on = _date(authorization.get("authorized_on"))
    valid_from = _date(authorization.get("valid_from"))
    valid_until = _date(authorization.get("valid_until"))
    if authorized_on is None:
        err("authorization.authorized_on must be a YYYY-MM-DD date")
    if valid_from is None:
        err("authorization.valid_from must be a YYYY-MM-DD date")
    if valid_until is None:
        err("authorization.valid_until must be a YYYY-MM-DD date")
    if authorized_on and valid_from and authorized_on > valid_from:
        err("authorization.authorized_on is after authorization.valid_from")
    if valid_from and valid_until and valid_from > valid_until:
        err("authorization.valid_from is after authorization.valid_until")
    if today is not None:
        if authorized_on and authorized_on > today:
            err(
                f"authorization.authorized_on ({authorized_on.isoformat()}) is after the check date "
                f"({today.isoformat()}): authorization cannot be dated in the future"
            )
        if valid_until and today > valid_until:
            err(
                f"authorization.valid_until ({valid_until.isoformat()}) is before the check date "
                f"({today.isoformat()}): the authorization window has expired"
            )
        if valid_from and today < valid_from:
            warn(
                f"authorization.valid_from ({valid_from.isoformat()}) is after the check date "
                f"({today.isoformat()}): the engagement window has not started yet"
            )
    if not _text(authorization, "emergency_contact"):
        warn("authorization.emergency_contact is empty")

    # --- limits ---------------------------------------------------------
    for key in ("max_requests_per_minute", "max_requests_total", "max_parallel_sessions"):
        value = limits.get(key)
        if not isinstance(value, int) or isinstance(value, bool):
            err(f"limits.{key} must be an integer")
        elif value < 1:
            err(f"limits.{key} must be >= 1")
    for key in ("stop_on_real_customer_data", "stop_on_production_impact"):
        if limits.get(key) is not True:
            warn(f"limits.{key} is not true: confirm the stop rule with the client")

    # --- targets --------------------------------------------------------
    if not targets:
        err("at least one [[targets]] entry is required")
    seen_names: set[str] = set()
    for index, target in enumerate(targets, 1):
        if not isinstance(target, dict):
            err(f"targets[{index}] must be a table")
            continue
        name = _text(target, "name")
        label = name or f"#{index}"
        if not name:
            err(f"targets[{index}].name is required")
        elif name.lower() in seen_names:
            err(f"targets[{index}].name '{name}' is duplicated")
        else:
            seen_names.add(name.lower())
        if target.get("kind") not in TARGET_KINDS:
            err(f"targets[{index}] ({label}).kind must be one of: " + ", ".join(TARGET_KINDS))
        if not _text(target, "location"):
            err(f"targets[{index}] ({label}).location is required")
        environment = target.get("environment")
        if environment not in ENVIRONMENTS:
            err(f"targets[{index}] ({label}).environment must be one of: " + ", ".join(ENVIRONMENTS))
        elif environment == "production":
            warn(f"targets[{index}] ({label}) is a production target: confirm written authorization covers it explicitly")
        if target.get("in_scope") is not True:
            err(f"targets[{index}] ({label}).in_scope must be true (remove out-of-scope targets from the file)")

    # --- techniques -----------------------------------------------------
    allowed = _strings(techniques.get("allowed"))
    prohibited = _strings(techniques.get("prohibited"))
    if not allowed:
        err("techniques.allowed must list at least one allowed technique")
    if not prohibited:
        err("techniques.prohibited must list at least one prohibited action")
    overlap = sorted(set(allowed) & set(prohibited))
    if overlap:
        err("techniques appear in both allowed and prohibited: " + ", ".join(overlap))

    # --- stop conditions ------------------------------------------------
    conditions = _strings(stop.get("conditions"))
    if len(conditions) < 2:
        err("stop_conditions.conditions must list at least two conditions")

    # --- contacts -------------------------------------------------------
    for key in ("engagement_lead", "client_primary", "escalation"):
        if not _text(contacts, key):
            err(f"contacts.{key} is required")

    # --- evidence -------------------------------------------------------
    for key in ("storage", "handling", "redaction"):
        if not _text(evidence, key):
            err(f"evidence.{key} is required")

    return {"ok": not errors, "errors": errors, "warnings": warnings}


def _cell(value: Any) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def render_roe(data: dict[str, Any]) -> str:
    """Render a Markdown Rules-of-Engagement summary from a scope dict."""
    engagement = _table(data, "engagement")
    authorization = _table(data, "authorization")
    limits = _table(data, "limits")
    targets = data.get("targets") if isinstance(data.get("targets"), list) else []
    techniques = _table(data, "techniques")
    stop = _table(data, "stop_conditions")
    contacts = _table(data, "contacts")
    evidence = _table(data, "evidence")

    title = _text(engagement, "title") or "Untitled engagement"
    lines: list[str] = [
        f"# Rules of Engagement: {title}",
        "",
        f"- **Engagement ID:** {_cell(engagement.get('id', ''))}",
        f"- **Type:** {_cell(engagement.get('type', ''))}",
        f"- **Client:** {_cell(engagement.get('client', ''))}",
        f"- **Status:** {_cell(engagement.get('status', ''))}",
        "",
        "## Authorization",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Authorized by | {_cell(authorization.get('authorized_by', ''))} |",
        f"| Authorized on | {_cell(authorization.get('authorized_on', ''))} |",
        f"| Valid from | {_cell(authorization.get('valid_from', ''))} |",
        f"| Valid until | {_cell(authorization.get('valid_until', ''))} |",
        "| Written scope attached | " + ("yes" if authorization.get("written_scope_attached") is True else "no") + " |",
        f"| Emergency contact | {_cell(authorization.get('emergency_contact', '-'))} |",
        "",
        "## Targets in scope",
        "",
        "| Target | Kind | Environment | Location | Notes |",
        "|---|---|---|---|---|",
    ]
    if targets:
        for target in targets:
            if not isinstance(target, dict):
                continue
            lines.append(
                "| "
                + " | ".join(
                    _cell(target.get(k, "")) or "-"
                    for k in ("name", "kind", "environment", "location", "notes")
                )
                + " |"
            )
    else:
        lines.append("| - | - | - | - | - |")

    lines += ["", "## Allowed techniques", ""]
    allowed = _strings(techniques.get("allowed"))
    lines += [f"- {item}" for item in allowed] if allowed else ["- -"]

    lines += ["", "## Prohibited actions", ""]
    prohibited = _strings(techniques.get("prohibited"))
    lines += [f"- {item}" for item in prohibited] if prohibited else ["- -"]

    lines += ["", "## Limits", ""]
    lines += [
        f"- Max requests per minute: {_cell(limits.get('max_requests_per_minute', '-'))}",
        f"- Max requests total: {_cell(limits.get('max_requests_total', '-'))}",
        f"- Max parallel sessions: {_cell(limits.get('max_parallel_sessions', '-'))}",
        "- Stop on real customer data: " + ("yes" if limits.get("stop_on_real_customer_data") is True else "not set"),
        "- Stop on production impact: " + ("yes" if limits.get("stop_on_production_impact") is True else "not set"),
    ]

    lines += ["", "## Stop conditions", ""]
    conditions = _strings(stop.get("conditions"))
    lines += [f"- {item}" for item in conditions] if conditions else ["- -"]

    lines += ["", "## Contacts", ""]
    for key, label in (
        ("engagement_lead", "Engagement lead"),
        ("client_primary", "Client primary"),
        ("escalation", "Escalation"),
    ):
        lines.append(f"- **{label}:** {_cell(contacts.get(key, '-')) or '-'}")

    lines += ["", "## Evidence handling", ""]
    lines += [
        f"- **Storage:** {_cell(evidence.get('storage', '-')) or '-'}",
        f"- **Handling:** {_cell(evidence.get('handling', '-')) or '-'}",
        f"- **Redaction:** {_cell(evidence.get('redaction', '-')) or '-'}",
        "",
        "---",
        "",
        "_Generated from the machine-readable scope file. This summary is a working document, "
        "not legal advice; the signed authorization is the controlling document._",
        "",
    ]
    return "\n".join(lines)


def build_checklist(data: dict[str, Any]) -> list[str]:
    """Return a preflight checklist derived from a scope dict."""
    authorization = _table(data, "authorization")
    limits = _table(data, "limits")
    targets = data.get("targets") if isinstance(data.get("targets"), list) else []
    techniques = _table(data, "techniques")
    stop = _table(data, "stop_conditions")
    contacts = _table(data, "contacts")
    evidence = _table(data, "evidence")

    names = [str(t.get("name", "")).strip() for t in targets if isinstance(t, dict) and str(t.get("name", "")).strip()]
    allowed = _strings(techniques.get("allowed"))
    prohibited = _strings(techniques.get("prohibited"))
    conditions = _strings(stop.get("conditions"))

    items = [
        f"Written authorization on file from {_text(authorization, 'authorized_by') or '[signer]'}",
        "Engagement window confirmed: "
        f"{_text(authorization, 'valid_from') or '[start]'} to {_text(authorization, 'valid_until') or '[end]'}",
        "Targets confirmed in scope: " + (", ".join(names) if names else "[none listed]"),
        f"Allowed techniques shared with every tester ({len(allowed)} listed)",
        f"Prohibited actions acknowledged by every tester ({len(prohibited)} listed)",
        "Rate and volume limits configured: "
        f"{limits.get('max_requests_per_minute', '?')}/min, {limits.get('max_requests_total', '?')} total, "
        f"{limits.get('max_parallel_sessions', '?')} parallel session(s)",
        f"Stop conditions briefed ({len(conditions)} listed); everyone can halt the test",
        "Contacts confirmed: lead, client primary and escalation path",
        f"Evidence folder ready and access restricted: {_text(evidence, 'storage') or '[path]'}",
        "Evidence handling and redaction rules briefed",
        "Out-of-scope systems and third parties named before testing starts",
    ]
    return items


SCALAR_SECTIONS = ("engagement", "authorization", "limits", "contacts", "evidence")


def _value_differs(before: Any, after: Any) -> bool:
    return before != after or type(before) is not type(after)


def _targets_by_name(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    targets = data.get("targets") if isinstance(data.get("targets"), list) else []
    for index, target in enumerate(targets, 1):
        if isinstance(target, dict):
            name = _text(target, "name") or f"#{index}"
            out[name] = target
    return out


def diff_scope(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Return a structured, deterministic difference between two scope dicts.

    Covers scalar sections (engagement, authorization, limits, contacts,
    evidence), targets keyed by name, the allowed/prohibited technique lists
    and the stop conditions list. It compares document content only; it does
    not validate either file.
    """
    fields: list[dict[str, Any]] = []
    for section in SCALAR_SECTIONS:
        old_table, new_table = _table(old, section), _table(new, section)
        for key in sorted(set(old_table) | set(new_table)):
            before, after = old_table.get(key), new_table.get(key)
            if _value_differs(before, after):
                fields.append({"section": section, "field": key, "old": before, "new": after})

    old_targets, new_targets = _targets_by_name(old), _targets_by_name(new)
    targets_added = sorted(set(new_targets) - set(old_targets))
    targets_removed = sorted(set(old_targets) - set(new_targets))
    targets_changed: list[dict[str, Any]] = []
    for name in sorted(set(old_targets) & set(new_targets)):
        before_target, after_target = old_targets[name], new_targets[name]
        changed: dict[str, dict[str, Any]] = {}
        for key in sorted(set(before_target) | set(after_target)):
            if key == "name":
                continue
            before, after = before_target.get(key), after_target.get(key)
            if _value_differs(before, after):
                changed[key] = {"old": before, "new": after}
        if changed:
            targets_changed.append({"name": name, "fields": changed})

    lists: dict[str, dict[str, list[str]]] = {}
    old_techniques, new_techniques = _table(old, "techniques"), _table(new, "techniques")
    for key in ("allowed", "prohibited"):
        before_list = _strings(old_techniques.get(key))
        after_list = _strings(new_techniques.get(key))
        added = [item for item in after_list if item not in set(before_list)]
        removed = [item for item in before_list if item not in set(after_list)]
        if added or removed:
            lists[f"techniques.{key}"] = {"added": added, "removed": removed}

    before_stop = _strings(_table(old, "stop_conditions").get("conditions"))
    after_stop = _strings(_table(new, "stop_conditions").get("conditions"))
    stop_added = [item for item in after_stop if item not in set(before_stop)]
    stop_removed = [item for item in before_stop if item not in set(after_stop)]
    if stop_added or stop_removed:
        lists["stop_conditions.conditions"] = {"added": stop_added, "removed": stop_removed}

    changed_flag = bool(fields or targets_added or targets_removed or targets_changed or lists)
    return {
        "changed": changed_flag,
        "fields": fields,
        "targets": {
            "added": targets_added,
            "removed": targets_removed,
            "changed": targets_changed,
        },
        "lists": lists,
    }


def _display(value: Any) -> str:
    if value is None:
        return "(absent)"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def render_diff(diff: dict[str, Any], old_path: str = "", new_path: str = "") -> str:
    """Render a diff_scope() result as a readable plain-text amendment summary."""
    header = f"Scope diff: {old_path} -> {new_path}" if (old_path or new_path) else "Scope diff"
    lines = [header]
    if not diff.get("changed"):
        lines.append("No changes: both files describe the same scope.")
        return "\n".join(lines) + "\n"
    lines.append("")
    for change in diff.get("fields", []):
        lines.append(
            f"  {change['section']}.{change['field']}: {_display(change['old'])} -> {_display(change['new'])}"
        )
    targets = diff.get("targets", {})
    for name in targets.get("added", []):
        lines.append(f"  targets: + {name}")
    for name in targets.get("removed", []):
        lines.append(f"  targets: - {name}")
    for target in targets.get("changed", []):
        for field, values in target["fields"].items():
            lines.append(
                f"  targets[{target['name']}].{field}: {_display(values['old'])} -> {_display(values['new'])}"
            )
    for path, values in diff.get("lists", {}).items():
        for item in values.get("added", []):
            lines.append(f"  {path}: + {item}")
        for item in values.get("removed", []):
            lines.append(f"  {path}: - {item}")
    return "\n".join(lines) + "\n"

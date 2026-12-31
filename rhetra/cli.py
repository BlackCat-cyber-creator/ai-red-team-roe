"""Command line interface: rhetra validate | render | checklist | diff."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Sequence

from . import __version__
from .core import (
    DATE_RE,
    ScopeError,
    build_checklist,
    diff_scope,
    load_scope,
    render_diff,
    render_roe,
    validate_scope,
)


def _load(path: str):
    try:
        return load_scope(path)
    except ScopeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rhetra",
        description="Validate, render and checklist AI red team scopes of engagement.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="check a scope file for completeness and consistency")
    p_validate.add_argument("path")
    p_validate.add_argument("--json", action="store_true", help="print the result as JSON")
    p_validate.add_argument(
        "--today",
        nargs="?",
        const=dt.date.today().isoformat(),
        default=None,
        metavar="YYYY-MM-DD",
        help="also check the authorization window against this date (default when given without a value: today)",
    )

    p_render = sub.add_parser("render", help="render a Markdown ROE summary from a scope file")
    p_render.add_argument("path")
    p_render.add_argument("-o", "--output", default="", help="write to a file instead of stdout")

    p_checklist = sub.add_parser("checklist", help="print a preflight checklist for a scope file")
    p_checklist.add_argument("path")

    p_diff = sub.add_parser("diff", help="show what changed between two scope files (amendment review)")
    p_diff.add_argument("old", help="earlier scope file")
    p_diff.add_argument("new", help="amended scope file")
    p_diff.add_argument("--json", action="store_true", help="print the differences as JSON")
    p_diff.add_argument(
        "--exit-code",
        action="store_true",
        help="exit 1 when the scope files differ (for CI checks); default is exit 0",
    )

    args = parser.parse_args(argv)

    if args.command == "diff":
        old_data = _load(args.old)
        if old_data is None:
            return 2
        new_data = _load(args.new)
        if new_data is None:
            return 2
        result = diff_scope(old_data, new_data)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            sys.stdout.write(render_diff(result, args.old, args.new))
        return 1 if args.exit_code and result["changed"] else 0

    data = _load(args.path)
    if data is None:
        return 2

    if args.command == "validate":
        check_date: dt.date | None = None
        if args.today is not None:
            raw_today = args.today.strip()
            if not DATE_RE.match(raw_today):
                print("ERROR: --today must be a YYYY-MM-DD date", file=sys.stderr)
                return 2
            try:
                check_date = dt.date.fromisoformat(raw_today)
            except ValueError:
                print("ERROR: --today must be a YYYY-MM-DD date", file=sys.stderr)
                return 2
        result = validate_scope(data, today=check_date)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            status = "PASS" if result["ok"] else "FAIL"
            print(
                f"{status} {args.path}: {len(result['errors'])} error(s), "
                f"{len(result['warnings'])} warning(s)"
            )
            for message in result["errors"]:
                print(f"  error: {message}")
            for message in result["warnings"]:
                print(f"  warning: {message}")
        return 0 if result["ok"] else 1

    if args.command == "render":
        text = render_roe(data)
        if args.output:
            with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            print(f"wrote {args.output}")
        else:
            sys.stdout.write(text)
        return 0

    if args.command == "checklist":
        for item in build_checklist(data):
            print(f"- [ ] {item}")
        return 0

    return 2

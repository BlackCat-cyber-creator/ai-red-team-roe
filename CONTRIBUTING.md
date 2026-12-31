# Contributing

Thanks for considering a contribution. This project is small on purpose: a scope
format, a validator, a renderer and a checklist, in the Python standard library.

## Ground rules

1. **No offensive content.** This project covers authorization, scope and
   reporting for *authorized* testing. Do not add attack payloads, exploit code
   or instructions for testing systems without written permission.
2. **No new dependencies** in the core library (`rhetra/`); Python 3.11+ with
   the standard library only.
3. **Tests first.** Run `python -m unittest discover -s tests -v` before and
   after your change; add or update tests for new validation rules.
4. **Keep it deterministic.** Tests must not use the network, real credentials
   or the current clock.

## Suggesting new validation rules

Open an issue describing the real engagement mistake the rule would prevent.
Rules that are organization-specific belong in your own scope template, not in
the validator. Rules must produce clear error or warning messages.

## Pull requests

- Keep each pull request focused on one change.
- Describe what you ran (`python -m unittest discover -s tests -v`,
  `python -m rhetra validate examples/mcp-server-assessment/scope.toml`).
- By contributing you agree your contribution is licensed under the MIT
  License in `LICENSE`.

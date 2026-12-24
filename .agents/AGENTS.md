# Global Agent Instructions

## House rules

The house rules live in the `house-rules` skill,
part of the `house-baseline` plugin from the `ryanspletzer/agent-plugins` marketplace.
They cover Markdown style, the git workflow (branches, commits, pull requests, merging, signing),
GitHub Actions hardening, scripted work, Python packaging with uv, and PowerShell module management.

Load that skill and follow it before writing or editing code, Markdown,
commits, branches, or pull requests, including brand-new files.
If the skill is not available in this session, say so before going further.

Repo setup rules and per-language tooling rules are in the same plugin,
in the `repo-baseline` and `code-baseline` skills.

## Working principles

This holds in every session, whether or not the skill has loaded:

- Prefer deterministic, scripted work over ad hoc or manual steps.
  When a task is repeatable or has a checkable result,
  write or extend a script rather than doing it by hand or by judgment.
  The `house-rules` skill says how.

## Hard limits

These hold in every session, whether or not the skill has loaded:

- Never bypass commit signing or hooks (`--no-gpg-sign`, `--no-verify`).
- Never merge a pull request or push to a default branch unless asked.
- Never bypass the three-day dependency cool-down.

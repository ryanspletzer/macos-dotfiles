---
name: code-baseline
description: >-
  House rules per language: Python, TypeScript, shell, PowerShell, C#, YAML.
  Use when starting a project, adding tooling or CI checks, or writing scripts in one of them.
---

# Code Baseline

The baseline covers code in repos Ryan owns.
In forks and clones of other people's repos, follow that project's tooling instead.
Read only the reference file for the language in hand.

## References

| Language | Read |
| -------- | ---- |
| Python | `references/python.md` |
| TypeScript and JavaScript | `references/typescript.md` |
| Bash, sh, zsh, fish | `references/shell.md` |
| PowerShell | `references/powershell.md` |
| C# | `references/csharp.md` |
| YAML | `references/yaml.md` |

Lua and Ruby have no house rules; follow the file's existing style.

## Every language

- **One command per job.**
  Each repo names one lint, one format, one type-check, and one test command in its `AGENTS.md`.
  Where the repo has a `Makefile`, `make check` runs all of them.
  CI runs the same commands, never a different invocation of the same tool.
- **Lockfiles are committed** and CI installs from them without updating
  (`uv sync --locked`, `bun install --frozen-lockfile`).
- **Versions are ranges, not exact pins.**
  The lockfile fixes what is installed; Dependabot and the lock-refresh skills move it.
- **New releases wait three days.**
  Bun, npm, and pnpm get the cool-down from global config in the home repo
  (`~/.bunfig.toml`, `~/.npmrc`, `~/.config/pnpm/config.yaml`).
  uv gets it per project, so the lockfile resolves the same way locally and in CI;
  a user-level `exclude-newer` would invalidate the lockfile of every project that does not set it.
  Outside a project (`uvx`, `uv tool install`, `uv run --with`, `uv pip install`),
  pass `--exclude-newer "3 days"` on the command line.
  NuGet gets it per machine: `minPublishAgeHours="72"` on the nuget.org source in the user-level `NuGet.Config`.
  Dependabot gets it per repo: `cooldown: default-days: 3` on every `updates` entry.
  Never bypass it to pick up a release sooner;
  if a fix is urgent, say so and let Ryan decide.
- **Audit dependencies in CI** where the ecosystem has a tool for it (`pip-audit` for Python).

## Adopting the baseline in an existing repo

Change tooling in its own pull request, separate from behaviour changes.
When a formatter is introduced or swapped, commit the reformat on its own
so the diff that changes configuration stays readable.

## Exceptions

A repo opts out the same way as in `repo-baseline`:
a bullet under `## House-rule exceptions` in its `AGENTS.md`, with the rule, the reason, and the date.

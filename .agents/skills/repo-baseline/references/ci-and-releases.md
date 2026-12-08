# CI and releases

## CI layout (gated tier)

- The main workflow is `.github/workflows/ci.yml`,
  triggered on `pull_request` and on `push` to `main`.
- It ends with one aggregate job named `CI Summary` that needs every other job
  and fails unless each one succeeded or was skipped.
  The ruleset requires only that check, so adding or renaming jobs never touches the ruleset.
- Existing repos that list individual checks in the ruleset may keep doing so until they are next reworked.

Minimum jobs:

- Lint Markdown with markdownlint-cli2.
- Lint workflows with actionlint.
- The language's formatter, linter, and tests.

## Workflow hardening

The always-on rules (SHA pins, read-only top-level permissions, `persist-credentials: false`)
are in `~/.agents/AGENTS.md`.
In addition:

- Grant extra permissions per job, never at the top level.
- Do not use `pull_request_target` unless the job never checks out or runs pull request code.
- Pass untrusted values (titles, branch names, bodies) through `env:`, never inline in `run:`.
- Pin tool versions that CI installs (`UV_VERSION`, `UV_EXCLUDE_NEWER`), and key caches on those pins.
- A workflow command that resolves packages fresh (`uvx`, `npx`, `bunx`, an unfrozen install)
  carries the dependency cool-down itself; the runner has none of the machine config.
  The gates are listed in `references/cooldown.md` in the `code-baseline` skill.

## Toolchain defaults

| Language | Tools |
| -------- | ----- |
| Python | uv for everything, never bare `python3`; `uv run pytest`; ruff or black, and mypy, as the repo already uses |
| PowerShell | PSScriptAnalyzer and Pester, installed with `Install-PSResource` |
| Shell | shellcheck |
| Markdown | markdownlint-cli2 |
| Workflows | actionlint |

## Dependabot

- Weekly schedule.
- Every `updates` entry sets `cooldown:` with `default-days: 3`.
  Dependabot does not always honor it, so the merge skill below re-checks release age;
  see `references/cooldown.md` in the `code-baseline` skill.
- GitHub Actions updates are grouped into one pull request, with commit prefix `ci`.
- Language ecosystems use commit prefix `chore`, which yields `chore(deps): ...`.
- An `ignore` entry carries a comment saying why and when to remove it.
- Dependabot pull requests are merged through the `merge-dependabot-prs` skill.

## Pin and lock cadence

Weekly, alongside the Dependabot run:

| What | Skill |
| ---- | ----- |
| Report outdated pins | `check-pinned-tools` |
| Bump uv pins in workflows | `update-uv-pins` |
| Report stale lockfiles | `check-stale-locks` |
| Report missing cool-downs | `check-cooldowns` |
| Refresh `uv.lock` files | `refresh-uv-locks` |

## Versioning and releases

These apply only to repos that publish something (a package, an extension, a plugin).

- Semantic Versioning.
- Tags are `vMAJOR.MINOR.PATCH`, annotated and signed, created on `main` only.
- `CHANGELOG.md` follows Keep a Changelog and is updated in the release pull request.
- Conventional Commit types decide the bump:
  `fix` is a patch, `feat` is a minor, and a breaking change is a major.
- Publishing runs from a tag-triggered `release.yml`, never from a laptop.

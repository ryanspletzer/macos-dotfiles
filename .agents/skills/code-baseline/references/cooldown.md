# Dependency cool-down

A new release is not installed until it is three days old.
Most malicious releases are found and pulled within that window.
Never bypass it to pick up a release sooner;
if a fix is urgent, say so and let Ryan decide.

Each tool keeps the setting in a different place and a different unit.

## On the machine

| Tool | Where | Setting |
| ---- | ----- | ------- |
| npm | `~/.npmrc` | `min-release-age=3` (days) |
| pnpm | `~/.config/pnpm/config.yaml` | `minimumReleaseAge: 4320` (minutes) |
| Bun | `~/.bunfig.toml` | `[install]` `minimumReleaseAge = 259200` (seconds) |
| NuGet | `~/.nuget/NuGet/NuGet.Config` | `minPublishAgeHours="72"` on the nuget.org source |
| uv | none | see below |

- The npm, pnpm, and Bun files are tracked in the home repo.
- The NuGet file is not tracked, because NuGet also writes feed credentials into it.
  `dev-machine-setup` sets the attribute with
  `dotnet nuget update source nuget.org --min-publish-age-hours 72`,
  which needs .NET SDK 11.0.100 or later.
- uv has no machine-level setting on purpose.
  A user-level `exclude-newer` (`~/.config/uv/uv.toml` or `UV_EXCLUDE_NEWER` in the shell)
  also applies to every project that lacks its own,
  fails `uv lock --check` there, and rewrites that project's `uv.lock`.

## In a project

| Tool | Where | Setting |
| ---- | ----- | ------- |
| uv | `pyproject.toml` | `[tool.uv]` `exclude-newer = "3 days"` |
| uv, standalone script | PEP 723 block | `[tool.uv]` `exclude-newer = "3 days"` |
| Dependabot | `.github/dependabot.yml` | `cooldown:` `default-days: 3` on every `updates` entry |

Every project with a `uv.lock` sets `exclude-newer`,
so the lockfile resolves the same way locally and in CI.

Outside a project nothing applies the cool-down to uv.
Pass `--exclude-newer "3 days"` to `uvx`, `uv tool install`, `uv run --with`, and `uv pip install`.
The `check-uv-cooldown.py` hook blocks those commands without it.

## In CI

A runner has none of the machine settings above.

- **Installing from a lockfile needs nothing.**
  `uv sync --locked`, `bun install --frozen-lockfile`, and `npm ci` install exactly what was locked.
- **Anything that resolves fresh carries its own cool-down.**

| Command in a workflow | Gate |
| --------------------- | ---- |
| `uvx`, `uv tool install` | `--exclude-newer "3 days"`, or a pinned `UV_EXCLUDE_NEWER` date in the workflow `env` |
| `uv run --with`, `uv pip install` | the project's `exclude-newer`, or the flag |
| `npx <package>`, `npm install` | a repo-root `.npmrc` with `min-release-age=3` |
| `npm install -g` | `--min-release-age=3` on the command; npm skips the repo `.npmrc` in global mode |
| unfrozen `bun install`, `bun add`, `bunx <package>` | a repo-root `bunfig.toml` with `minimumReleaseAge = 259200` |
| `pnpm dlx`, `pnpm add` | `minimumReleaseAge: 4320` in `pnpm-workspace.yaml` |

- `npx` or `bunx` of a package pinned in the repo's lockfile runs the locked local install,
  so it needs no gate.
- A version pin such as `npx markdownlint-cli2@0.24.2` fixes that package only;
  its dependencies still resolve fresh.
- npm reads `min-release-age` from version 11.10; an older npm on the runner ignores it.

## Dependabot is not relied on alone

Dependabot's `cooldown` is a request, not a guarantee.
A check of merged Dependabot pull requests on 2026-12-08 found GitHub Actions updates
proposed less than three days after release, in grouped and single pull requests alike.

- Keep `cooldown` explicit on every entry anyway.
- Merge Dependabot pull requests through the `merge-dependabot-prs` skill.
  Its `COOLING_DOWN` verdict re-checks the release date at merge time and holds anything too new.
  A merge made in the GitHub UI skips that check.

## Auditing

```bash
uv run --script ~/.agents/skills/check-cooldowns/scripts/check_cooldowns.py
```

The `check-cooldowns` skill reports where the cool-down is missing or too short,
on this machine and across local clones of Ryan's repos.

---
name: check-cooldowns
description: >-
  Report where the three-day dependency cool-down is missing or too short:
  machine config (npm, pnpm, Bun, NuGet), and Dependabot, uv, and workflow commands across local repo clones.
  Use when asked to check or audit dependency cool-downs.
---

# Check Cool-downs

This skill is fully scripted, deterministic, read-only, and offline.
The model must not inspect the config files itself.
Instead, run the script below and report its output.
The script never edits files; fixing a finding is a separate, per-repo pull request.

The rule it checks is in `references/cooldown.md` of the `code-baseline` skill.

## Steps

Run the script and report the findings and summary to the user:

```bash
uv run --script ~/.agents/skills/check-cooldowns/scripts/check_cooldowns.py
```

## What it checks

On the machine:

- `npm`: `min-release-age` in `~/.npmrc`.
- `bun`: `minimumReleaseAge` in `~/.bunfig.toml`.
- `pnpm`: `minimumReleaseAge` in `~/.config/pnpm/config.yaml`.
- `nuget`: `minPublishAgeHours` on the nuget.org source in `~/.nuget/NuGet/NuGet.Config`,
  when that file exists.
- `uv-user-level`: that no user-level `exclude-newer` is set,
  because one would invalidate the lockfile of every project that lacks its own.

In the home repo (`~`) and every git repo under `~/git` whose `origin` remote belongs to the owner,
using tracked files only:

- `dependabot`: every `updates` entry in `.github/dependabot.yml` sets `cooldown` `default-days`.
- `uv-project`: every project with a `uv.lock` sets `exclude-newer`.
- `workflow`: commands in `.github/workflows/` that resolve packages fresh
  (`uvx`, `npx`, `bunx`, `pnpm dlx`, unfrozen installs) have a gate in effect.

## Options

- `--git-root PATH`: root directory containing repo clones.
  Defaults to `~/git`.
- `--repo NAME`: limit to a repo by directory name (`home` selects the home repo).
  Repeatable, and overrides the owner filter.
- `--no-home`: skip the home repo.
- `--no-machine`: skip the machine checks.
- `--owner NAME`: GitHub owner whose repos are scanned.
  Defaults to `ryanspletzer`.
- `--all-repos`: scan every repo regardless of origin owner.
- `--days N`: required cool-down in days.
  Defaults to 3.
- `--all`: include OK findings in the human-readable report.
- `--json`: emit machine-readable JSON instead.

## Verdicts

- `FORBIDDEN`: a user-level uv `exclude-newer` is set.
- `MISSING`: the setting is absent.
- `WEAK`: the setting is shorter than the required days.
- `UNGATED`: a workflow command resolves packages fresh with no cool-down in effect.
- `UNKNOWN`: a file could not be read or a value could not be parsed.
- `OK`: the cool-down is in effect.

## Limits

- Workflow commands are matched line by line with a heuristic;
  a command built from variables or run inside a called script is not seen.
- Only local clones are scanned.
  The `repo-baseline` drift check covers Dependabot `cooldown` for every repo on GitHub.
- It does not check whether Dependabot honored the cool-down;
  the `merge-dependabot-prs` skill does that at merge time.

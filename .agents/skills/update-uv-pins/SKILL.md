---
name: update-uv-pins
description: >-
  Bump UV_VERSION and astral-sh/setup-uv pins in GitHub Actions workflows,
  and the uv image tag in Dockerfiles, across local repos, one PR per affected repo.
  Use when asked to update or bump uv pins.
---

# Update uv Pins

The entire flow is scripted and deterministic — do not edit workflow YAML or Dockerfiles,
resolve versions, or drive git yourself.
Just run the script and report its output.

## Steps

1. Run the script:

   ```sh
   uv run --script ~/.agents/skills/update-uv-pins/scripts/update_uv_pins.py
   ```

2. Report the result to the user:
   the per-repo pin changes it printed and the PR URLs,
   or "already up to date" if nothing needed changing.

That's it. The script handles everything:
resolving the latest uv release and the latest setup-uv release
(tag plus dereferenced commit SHA) via `gh api`,
discovering the repos under `~/git` whose `origin` belongs to the owner
(`ryanspletzer` by default; clones of other people's repos are skipped),
plus the home repo `~` (reported as `home`),
whose workflows reference
`astral-sh/setup-uv` or `UV_VERSION`,
or whose tracked Dockerfiles pull `ghcr.io/astral-sh/uv:X.Y.Z`,
rewriting the pins line-by-line so comments and formatting are preserved
(`UV_VERSION: "X"` env vars,
`version: "X"` inputs inside setup-uv `with:` blocks only,
`setup-uv@<sha> # vX` action pins,
and the uv image tag in Dockerfiles, except images pinned by digest),
then per changed repo: branching off the default branch,
committing with a conventional-commit message, pushing,
and opening a PR via `gh`.
Repos already at the latest versions are skipped,
as are repos whose pinned files have uncommitted changes
(reported so the user can resolve them).

Pass `--dry-run` to print the would-be changes without touching git,
and `--no-home` to skip the home repo.
`--owner NAME` changes the owner,
`--all-repos` drops the owner filter,
and `--repo NAME` (repeatable; `home` selects the home repo) limits the run
and overrides the owner filter.

---
name: repo-baseline
description: >-
  House baseline for Ryan's GitHub repos: settings, rulesets, standard files, CI, releases.
  Use when creating a repo, changing its settings or protection, or auditing drift.
---

# Repo Baseline

The baseline covers repos Ryan owns that are neither forks nor archived.
Branch, commit, pull request, and merge conventions live in `~/.agents/AGENTS.md`, not here.
Read only the reference file the task needs.

## Tiers

| Tier | Applies to | Gets |
| ---- | ---------- | ---- |
| Gated | Public repos, and any repo with workflows | Everything below |
| Light | Private repos without workflows | Repo settings and standard files only; direct pushes to `main` are allowed |

A light repo becomes gated the moment it goes public or gains a workflow.
A private gated repo skips the ruleset while the account is on GitHub Free,
which offers no rulesets on private repos; everything else in the gated tier still applies.

## References

| Task | Read |
| ---- | ---- |
| Repo settings, ruleset, security features, metadata, labels | `references/github-settings.md` |
| Which files every repo carries, and the templates for them | `references/standard-files.md` |
| CI job layout, Dependabot, pin cadence, versioning, releases | `references/ci-and-releases.md` |

Templates live in `assets/`.

## Auditing drift

The check is scripted, deterministic, and read-only.
Run it and report its output; do not query GitHub yourself.

```bash
uv run --script ~/.agents/skills/repo-baseline/scripts/check_repo_baseline.py
```

Pass `--repo NAME` (repeatable) to limit the scope,
and `--since-days N` to change the activity window (default 365).
Lines marked `note:` are not drift:
they cover recorded exceptions, the private-repo ruleset carve-out, and empty repos.

## Applying the baseline

Applying settings or rulesets changes a live repo, so it is scripted.
Never compose or run `gh api` mutations yourself.

1. Run the script without `--apply`, for one repo at a time.
   It prints the exact `gh api` commands it would run, plus notes.
2. Show Ryan the printed commands and get his confirmation.
3. Re-run the same command with `--apply`.

```bash
uv run --script ~/.agents/skills/repo-baseline/scripts/apply_repo_baseline.py --repo NAME
```

Pass `--pull-requests collaborators-only` for a closed or issues-only repo,
or `--pull-requests all` for an open one.
Omit it to leave the pull request creation policy alone.
Pass `--check CONTEXT` (repeatable) to set the new ruleset's required status checks
when the repo has no `CI Summary` job.
The script never changes an existing `protect-main`; it notes the difference for a manual fix.
On `FAILED`, relay the error verbatim and do not retry by hand.
Afterwards, confirm with the checker command the script prints.

## Forks

The baseline does not apply to forks.
`origin` is the fork and `upstream` is the parent; sync with `syncremote`.
Follow the upstream project's branch, commit, and merge conventions.

## Exceptions

A repo opts out of a rule by listing it under a `## House-rule exceptions` heading in its `AGENTS.md`,
with the rule, the reason, and the date.
An exception that is not written there is drift.
Name the excepted file or setting in backticks, exactly as the checker prints it
(for example `.editorconfig`):
the checker matches findings against the backticked terms in that section
and reports matches as notes instead of drift.

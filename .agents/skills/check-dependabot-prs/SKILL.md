---
name: check-dependabot-prs
description: >-
  Query all github.com/ryanspletzer repos for open Dependabot PRs and
  deterministically analyze each for mergeability (merge conflicts, CI check
  status, review requirements, behind-base, release age of bumped GitHub
  Actions). Use when asked to check,
  analyze, or triage open Dependabot PRs.
---

# Check Dependabot PRs

This skill is fully scripted, deterministic, and read-only.
The model must not query GitHub itself.
Instead, run the script below and report its output.
The script never merges anything — it only inspects and reports.

## Steps

Run the script and report the results table and summary to the user:

```bash
uv run --script ~/.agents/skills/check-dependabot-prs/scripts/check_dependabot_prs.py
```

## Options

The script accepts the following flags:

- `--owner` — GitHub owner/org to search.
  Defaults to `ryanspletzer`.
- `--repo OWNER/NAME` — limit results to a specific repo.
  Repeatable to include several repos.
- `--cooldown-days N` — minimum age in days of the GitHub Actions versions
  a PR bumps.
  Defaults to `3`; `0` disables the gate.
- `--json` — emit machine-readable JSON instead of the human-readable
  report.

## Verdicts

Each pull request is assigned exactly one verdict:

- `READY` — no conflicts, checks green (or none), no outstanding review
  requirement, and (for GitHub Actions PRs) every bumped version is at
  least `--cooldown-days` old.
- `COOLING_DOWN` — would otherwise be `READY`, but a GitHub Actions PR bumps
  a version released less than `--cooldown-days` ago,
  or its release age could not be established.
  Each blocker is listed with its release and eligible dates.
- `NEEDS_APPROVAL` — mergeable and green but branch protection requires a
  review.
- `CHANGES_REQUESTED` — a reviewer requested changes.
- `CHECKS_PENDING` — CI is still running.
- `CHECKS_FAILING` — one or more checks failed (failing check names are
  listed).
- `BEHIND_BASE` — branch protection requires the branch to be up to date
  with base.
- `CONFLICTS` — merge conflicts with base.
- `DRAFT` — the PR is a draft.
- `UNKNOWN` — GitHub had not finished computing mergeability after
  retries.

## Cool-down gate

Dependabot's own cooldown has been observed to leak,
so the script enforces release age itself.
The gate applies only to PRs whose branch starts with
`dependabot/github_actions/`;
PRs of other ecosystems are classified as before.
Release dates are looked up only for PRs that would otherwise be `READY`.
The effective date is the later of the release publication date
and the tagged commit's committer date.
The gate fails closed:
a PR whose body yields no parsable updates,
or any bumped version whose date cannot be found,
is `COOLING_DOWN`.
The JSON report carries a `cooling_down` list per PR.

## Note

This skill requires an authenticated `gh` CLI.
Verify with `gh auth status` if the script reports authentication errors.

## Merging

To merge the `READY` PRs, use the `merge-dependabot-prs` skill,
which reuses this skill's verdicts and picks each repo's allowed
merge method.

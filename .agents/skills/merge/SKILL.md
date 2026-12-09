---
name: merge
description: >-
  Merge a GitHub pull request once it is ready: the current branch's PR by
  default, or the PR number, URL, or branch given as an argument. Checks
  readiness, merges with the method the repo's rules call for, verifies the
  merge, and syncs the local clone. With --auto, queues GitHub auto-merge
  instead of waiting. Use only when the user explicitly asks to merge a
  pull request.
argument-hint: "[--auto] [--method M] [--dry-run] [--keep-branch] [pr-number | pr-url | branch ...]"
---

# Merge a pull request

This skill is fully scripted and deterministic.
The model must not run `gh pr merge` or drive git itself.
Instead, run the script below and report its output.

Companion to `/commit-commands:commit`, `/commit-commands:commit-push-pr`,
and the built-in `/ship`:
those get a change into a pull request, this lands it.

Merging is outward-facing and hard to undo.
Run this skill only on an explicit request to merge,
and merge only the pull requests the user named.
Never expand a request into "all open PRs" or add a PR the user did not name.

## Steps

1. Run the script and report its output:

   ```bash
   uv run --script ~/.agents/skills/merge/scripts/merge_pr.py [--auto] [target ...]
   ```

   `target` is a PR number, URL, or branch;
   omit it to merge the current branch's PR.
   Several targets are merged one at a time, in the order given,
   and a real run stops at the first that is `BLOCKED` or `FAILED`.
   Pass `--auto` only when the user did, or asked for auto-merge in so many words.
   Run the script with `--help` for the other options.

2. In someone else's repo, check the project's documented merge convention
   (`CONTRIBUTING.md`, recent merged PRs) first
   and pass it as `--method {merge,squash,rebase}`.
   In Ryan's own repos the script always uses a merge commit.

3. Relay the outcome:

   - `MERGED` — merged and verified on GitHub.
     Report the method, the short SHA, and the local-clone lines.
   - `QUEUED` — auto-merge is set but the PR is not yet merged.
     Say so plainly, say what GitHub is still waiting on,
     and say the local branch was left in place.
   - `WOULD_MERGE` / `WOULD_QUEUE` — dry run; shows the exact `gh` command.
   - `BLOCKED` — a precondition stopped the run before any merge attempt.
     Report every listed reason and stop.
     Do not fix them unasked, do not update the branch,
     and do not change repo settings.
   - `FAILED` — `gh pr merge` was attempted and did not land, or `gh` errored.
     Relay the error text verbatim.
     Do not retry by hand or with another method.
   - `NOT_ATTEMPTED` — an earlier PR in the same run stopped it.
     Say which PRs were left untouched.

Exit codes: `1` if any PR is `FAILED`; otherwise `2` if any is `BLOCKED` or `NOT_ATTEMPTED`; otherwise `0`.

## Guarantees

The script never passes `--admin`, never retries with a different method,
never squashes or rebase-merges in a repo Ryan owns,
and never queues auto-merge unless `--auto` was passed.
It never changes a repo's "Allow auto-merge" setting
and never force-pushes, rebases, or resets a branch.
Local sync uses `git switch`, `git pull --ff-only`, and `git branch -d` only;
it never stashes or discards uncommitted changes.

## Note

This skill requires an authenticated `gh` CLI with permission to merge.
Verify with `gh auth status` if the script reports authentication errors.

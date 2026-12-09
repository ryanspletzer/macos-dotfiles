---
name: merge
description: >-
  Merge a GitHub pull request once it is ready: the current branch's PR by
  default, or the PR number, URL, or branch given as an argument. Checks
  readiness, merges with the method the repo's rules call for, verifies the
  merge, and syncs the local clone. With --auto, queues GitHub auto-merge
  instead of waiting. Use only when the user explicitly asks to merge a
  pull request.
argument-hint: "[--auto] [pr-number | pr-url | branch]"
---

# Merge a pull request

Companion to `/commit-commands:commit`, `/commit-commands:commit-push-pr`,
and the built-in `/ship`:
those get a change into a pull request, this lands it.

Merging is outward-facing and hard to undo.
Run this skill only on an explicit request to merge,
and merge exactly one pull request per invocation.

## Modes

- **Default:** wait for running checks, then merge in this session.
- **`--auto`:** hand the wait to GitHub.
  The PR is queued for auto-merge and GitHub merges it
  once its required checks and reviews pass, with no session left open.
  Use this mode only when `--auto` was passed
  or the user asked for auto-merge in so many words.

The steps below apply to both modes;
each one says where `--auto` differs.

## Steps

1. **Resolve the pull request.**
   Use the argument when one was given; otherwise use the current branch.

   ```bash
   gh pr view [<arg>] --json number,title,url,state,isDraft,mergeable,mergeStateStatus,reviewDecision,baseRefName,headRefName,headRepositoryOwner
   ```

   Stop and report if there is no pull request,
   or if the current branch is the default branch and no argument was given.

2. **Check readiness.**
   Stop and report the reason, without merging, when any of these hold:

   - `state` is not `OPEN`;
   - `isDraft` is `true`;
   - `mergeable` is `CONFLICTING`;
   - `reviewDecision` is `CHANGES_REQUESTED` or `REVIEW_REQUIRED`;
   - a check has failed.

   Read the checks with `gh pr checks <number>`.
   If checks are still running, wait for them with
   `gh pr checks <number> --watch --fail-fast`, then re-evaluate.
   If the branch is merely behind its base (`mergeStateStatus` is `BEHIND`)
   and the repo requires it to be current,
   report that rather than updating the branch unasked.

   With `--auto`, running checks and `REVIEW_REQUIRED` are what
   GitHub will wait on, so neither is a reason to stop and there is
   nothing to watch.
   Every other condition above still stops the run.
   Also confirm the repo permits auto-merge:

   ```bash
   gh api 'repos/{owner}/{repo}' --jq '.allow_auto_merge'
   ```

   Run it from a clone of the PR's repo so `gh` fills in the placeholders,
   or spell out the owner and name.
   If the result is `false`, stop and report it.
   Do not change the repo setting, and do not fall back to the default mode.

3. **Pick the merge method.**

   - In a repo Ryan owns: always a merge commit (`--merge`),
     never squash or rebase.
   - In anyone else's repo: follow that project's convention.
     Ask GitHub what is allowed and prefer a merge commit when it is:

     ```bash
     gh repo view --json mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed
     ```

     If the project documents a preferred method
     (`CONTRIBUTING.md`, recent merged PRs), use that one.

4. **Merge.**

   ```bash
   gh pr merge <number> --merge --delete-branch
   ```

   Swap `--merge` for the method chosen in step 3.
   Drop `--delete-branch` when the head branch lives in a fork
   that is not Ryan's, or when the branch is a long-lived one
   (for example a release branch).

   With `--auto`, add the flag and keep the same method:

   ```bash
   gh pr merge <number> --auto --merge --delete-branch
   ```

   When every requirement is already met,
   GitHub merges at once instead of queueing.

5. **Verify.**

   ```bash
   gh pr view <number> --json state,mergedAt,mergeCommit,autoMergeRequest
   ```

   The merge counts only when `state` is `MERGED`.
   Anything else is a failure: relay the error text verbatim.

   With `--auto`, a `state` of `OPEN` with a non-null `autoMergeRequest`
   is also a success: the PR is queued.
   Say plainly that it is queued and not yet merged.

6. **Sync the local clone.**
   Only when the PR is actually `MERGED`
   and the working directory is a clone of its repo.
   A PR that is only queued leaves the local clone untouched:

   ```bash
   git switch <baseRefName>
   git pull --ff-only
   git branch -d <headRefName>
   git fetch --prune
   ```

   Skip any command that `gh pr merge --delete-branch` already made moot.
   Use `git branch -d`, never `-D`:
   if it refuses, leave the branch and say so.
   Leave uncommitted changes in the working tree alone —
   do not stash, reset, or discard them;
   if they block the switch, stop and report.

7. **Report** the PR title and URL, the merge method,
   the short merge commit SHA, and the state of the local clone.
   For a queued PR, report what GitHub is still waiting on
   and that the local branch was left in place.

## Never

- Never pass `--admin` or otherwise bypass rulesets, required checks,
  or required reviews.
- Never retry a failed merge with a different method to get it through.
- Never squash or rebase-merge in a repo Ryan owns.
- Never queue auto-merge unless `--auto` was passed or the user asked for it,
  and never turn on a repo's "Allow auto-merge" setting to make it work.
- Never force-push, rebase, or reset a branch to make a PR mergeable.
  If the branch must be re-synced and the user asks for that,
  merge the base branch into it.

## Note

This skill needs an authenticated `gh` CLI with permission to merge.
Check with `gh auth status` if `gh` reports authentication errors.

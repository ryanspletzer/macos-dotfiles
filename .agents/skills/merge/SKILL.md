---
name: merge
description: >-
  Merge a GitHub pull request once it is ready: the current branch's PR by
  default, or the PR number, URL, or branch given as an argument. Checks
  readiness, merges with the method the repo's rules call for, verifies the
  merge, and syncs the local clone. Use only when the user explicitly asks
  to merge a pull request.
argument-hint: "[pr-number | pr-url | branch]"
---

# Merge a pull request

Companion to `/commit-commands:commit` and `/commit-commands:commit-push-pr`:
those get a change into a pull request, this lands it.

Merging is outward-facing and hard to undo.
Run this skill only on an explicit request to merge,
and merge exactly one pull request per invocation.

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

5. **Verify.**

   ```bash
   gh pr view <number> --json state,mergedAt,mergeCommit
   ```

   The merge counts only when `state` is `MERGED`.
   Anything else is a failure: relay the error text verbatim.

6. **Sync the local clone.**
   Only when the working directory is a clone of the PR's repo:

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

## Never

- Never pass `--admin` or otherwise bypass rulesets, required checks,
  or required reviews.
- Never retry a failed merge with a different method to get it through.
- Never squash or rebase-merge in a repo Ryan owns.
- Never enable auto-merge (`--auto`) unless the user asks for it.
- Never force-push, rebase, or reset a branch to make a PR mergeable.
  If the branch must be re-synced and the user asks for that,
  merge the base branch into it.

## Note

This skill needs an authenticated `gh` CLI with permission to merge.
Check with `gh auth status` if `gh` reports authentication errors.

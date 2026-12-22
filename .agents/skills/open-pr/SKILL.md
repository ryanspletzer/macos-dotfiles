---
name: open-pr
description: >-
  Commit named files with uncommitted changes on a new or current branch, push,
  and open a GitHub pull request.
  Use only when the user explicitly asks to commit and open a pull request.
argument-hint: "[--draft] [--branch NAME] file ..."
---

# Open a pull request

This skill is scripted and deterministic.
The model must not drive git or run `gh pr create` itself.
It writes the commit message and pull request body, names the files,
and runs the script below.

Companion to the `merge` skill:
this gets a change into a pull request, that lands it.
Review is separate (`/code-review`).

## Steps

1. Write two files in a scratch or temp directory, outside the work tree:

   - The commit message: subject, blank line, body, following the house rules,
     and ending with any attribution lines the session requires.
     The subject is also the pull request title.
   - The pull request body in Markdown: what changed, why, and how it was verified,
     ending with any attribution line the session requires.

2. Name every file to commit explicitly.
   Nothing else is staged.

3. Run without `--apply` and read the plan:

   ```bash
   uv run --script ~/.agents/skills/open-pr/scripts/open_pr.py \
     --branch TYPE/kebab-slug --message-file MSG --pr-body-file BODY FILE ...
   ```

   Pass `--branch` on the default branch and omit it on any other.
   Pass `--draft` only while the work is incomplete or when the user asks.
   Run the script with `--help` for the other options.

4. If the plan is what the user asked for, run the same command with `--apply`.
   A commit-signing prompt may appear; the user has to answer it.

5. Relay the outcome, with its notes:

   - `OPENED`: a new pull request is open.
     Give the URL.
   - `UPDATED`: the commit was pushed to the branch's existing pull request.
     Give the URL.
   - `WOULD_OPEN` / `WOULD_UPDATE`: dry run; shows the exact `git` and `gh` commands.
   - `BLOCKED`: a precondition failed and nothing was changed.
     Report every listed reason and stop.
   - `FAILED`: a `git` or `gh` command failed after changes began.
     Relay the error text verbatim and what was left behind.
     Do not retry by hand.

Exit codes: `0` for success or a dry run, `2` for `BLOCKED`, `1` for `FAILED`.

## Guarantees

The script never passes `--no-verify` or `--no-gpg-sign`, never force-pushes,
never stashes or discards changes, and never moves the default branch.

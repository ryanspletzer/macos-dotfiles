# GitHub settings

## Naming and metadata

- Repo names are lower-case kebab-case.
- The default branch is `main`.
- Every public repo has a description and at least one topic.
- New repos start private and go public deliberately.

## Repo settings (both tiers)

The values are in `assets/repo-settings.json`.

- Merge commits only: squash and rebase merging are off.
- Head branches are deleted on merge.
- Auto-merge is off.
  With zero required approvals, the explicit merge is the only human decision point;
  auto-merge would replace it with whatever is on the branch when the required check goes green.
  A queued Dependabot pull request would also skip the three-day cool-down
  that `merge-dependabot-prs` enforces at merge time.
  CI here runs in about a minute, so waiting costs little.
  Revisit per repo, as a recorded exception, if its required checks grow past roughly ten minutes.
- Issues are on; wiki, projects, and discussions are off.
- Web commit sign-off is not required.

Apply with:

```bash
gh api -X PATCH "repos/OWNER/REPO" --input ~/.agents/skills/repo-baseline/assets/repo-settings.json
```

## Pull request access (closed and issues-only repos)

The contribution classes are defined in `standard-files.md`.
Closed and issues-only repos restrict pull request creation to collaborators.
Set it with `apply_repo_baseline.py --pull-requests collaborators-only`
(the `pull_request_creation_policy` field in the REST API).
It is never changed unless that option is passed.
Never disable pull requests outright; Ryan's own changes go through them.
There is no matching setting for issues,
which is why closed repos carry the auto-close workflow.

## Ruleset (gated tier)

One ruleset named `protect-main`, defined in `assets/protect-main.ruleset.json`.

- Targets the default branch, with no bypass actors (the rules bind Ryan too).
- Blocks branch deletion and force pushes.
- Requires signed commits.
- Requires a pull request with zero approvals and merge commits as the only merge method.
- Requires status checks, without requiring the branch to be up to date.

The template requires a single check named `CI Summary`;
replace the list with the repo's real check names when the repo has no aggregate job
(see `ci-and-releases.md`).
Use rulesets, never classic branch protection.
Private repos are carved out while the account is on GitHub Free:
the API answers 403 for rulesets there, so the repo keeps the rest of the gated tier without one.
Add `protect-main` as soon as the repo goes public or the plan changes.
Fold any older second ruleset (for example one named `main`) into `protect-main`.

Create with:

```bash
gh api -X POST "repos/OWNER/REPO/rulesets" --input ~/.agents/skills/repo-baseline/assets/protect-main.ruleset.json
```

Repo-specific additions are fine on top of the baseline,
such as CodeQL code scanning or Copilot review rules.

## Security features

Public repos, with values in `assets/repo-security-public.json`:

- Secret scanning and push protection are on.
- Dependabot alerts and Dependabot security updates are on.
- Private vulnerability reporting is on.

Gated repos, public or private:

- The default `GITHUB_TOKEN` permission is read-only.
- Actions cannot create or approve pull requests.
- Secrets live in repo or environment secrets, never in the tree;
  a history secret scan in CI is encouraged where the repo holds config.

```bash
gh api -X PATCH "repos/OWNER/REPO" --input ~/.agents/skills/repo-baseline/assets/repo-security-public.json
gh api -X PUT "repos/OWNER/REPO/vulnerability-alerts"
gh api -X PUT "repos/OWNER/REPO/private-vulnerability-reporting"
gh api -X PUT "repos/OWNER/REPO/actions/permissions/workflow" \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=false
```

## Labels

Keep GitHub's default labels.
Add only `dependencies` and one label per Dependabot ecosystem (for example `github_actions`).
Do not invent a wider taxonomy until a repo has enough issues to need one.

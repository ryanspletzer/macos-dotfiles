# Standard files

Templates are in `assets/`; copy them, then adapt to the repo.

## Every repo

| File | Notes |
| ---- | ----- |
| `README.md` | What the repo is and how to use it |
| `AGENTS.md` | Agent instructions; never add a `CLAUDE.md` |
| `.gitignore` | |
| `.editorconfig` | From `assets/editorconfig` |
| `.gitattributes` | From `assets/gitattributes`; LF everywhere |
| `.markdownlint.yaml` | From `assets/markdownlint.yaml`; YAML, `line_length: 120` |
| `.vscode/extensions.json` | Base extensions plus what the project needs |

## Gated tier adds

| File | Notes |
| ---- | ----- |
| `.github/dependabot.yml` | From `assets/dependabot.yml`; always covers `github-actions` |
| `.github/workflows/ci.yml` | See `ci-and-releases.md` |

## Public repos add

| File | Notes |
| ---- | ----- |
| `LICENSE` | Unlicense by default; MIT for a published package or extension |
| `SECURITY.md` | From `assets/SECURITY.md` |

## Contribution policy (public repos)

Every public repo falls into one of three classes.

| Class | Meaning | Gets |
| ----- | ------- | ---- |
| Open | Outside issues and pull requests are welcome | Nothing extra; may carry `CONTRIBUTING.md` |
| Issues only | Bug reports are welcome, pull requests are not | Pull request creation restricted to collaborators |
| Closed | Public for reference only | The restriction above, plus `.github/workflows/close-outside-contributions.yml` |

- Copy the workflow from `assets/close-outside-contributions.yml` without changes.
  It comments on, closes, and locks any issue
  whose author is not the owner, a collaborator, or a bot.
  Outside pull requests never reach it; the repo setting blocks them.
- Issues stay enabled in every class, so Ryan can still file his own.
- The pull request restriction is a repo setting; see `github-settings.md`.
- A closed or issues-only repo says so in its `README.md` and carries no `CONTRIBUTING.md`.
- A repo that is no longer maintained is archived instead.

## Account-wide defaults

Default community health files live once in `ryanspletzer/.github`.
GitHub applies them to every public repo in the account that lacks its own file of that kind.

- Issue templates come from that repo; do not add `.github/ISSUE_TEMPLATE/` to a repo.
  The exception is a repo whose outside users need project-specific questions.
  Its own folder replaces every default, so it restates whatever it still wants.
- `SECURITY.md` stays in each public repo as well; the checker looks for the file itself.
- Change the defaults in `ryanspletzer/.github`, never by copying them into a repo.

## Only when there is a reason

- `CONTRIBUTING.md`: only when the repo invites outside contributions.
- `CHANGELOG.md`: only when the repo publishes releases.
- `.devcontainer/devcontainer.json`: only when the repo has a real toolchain worth pinning.
  Place it with the `devcontainer` skill's scaffold, never by hand;
  every other repo runs in a container through that skill's launcher with nothing committed.
- `CODEOWNERS` and a pull request template: not used; Ryan is the sole owner,
  and the pull request body rules live in `~/.agents/AGENTS.md`.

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

## Only when there is a reason

- `CONTRIBUTING.md`: only when the repo invites outside contributions.
- `CHANGELOG.md`: only when the repo publishes releases.
- `CODEOWNERS` and a pull request template: not used; Ryan is the sole owner,
  and the pull request body rules live in `~/.agents/AGENTS.md`.

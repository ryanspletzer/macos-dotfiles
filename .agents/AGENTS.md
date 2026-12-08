# Global Agent Instructions

## Markdown

When creating or editing any Markdown — including brand-new files —
the output must pass markdownlint-cli2 (fix issues automatically, never ask)
and use semantic line breaks (one sentence per line).

## Git workflow

These house rules apply to repos Ryan owns.
In forks and clones of other people's repos, follow that project's conventions instead.

- **Branches:** `<type>/<kebab-slug>`, cut from the default branch,
  where `<type>` is a Conventional Commit type (`feat`, never `feature`).
  Scripted recurring branches append a `-YYYYMMDD-HHMMSS` stamp.
- **Commits:** Conventional Commits, `<type>(<optional scope>): <subject>`.
  The subject is imperative, lower case, has no trailing period, and is at most 72 characters.
  Types: `feat`, `fix`, `docs`, `chore`, `ci`, `test`, `refactor`, `perf`, `style`, `build`, `revert`.
  The body says why, wrapped at 72.
  Mark breaking changes with `!` and a `BREAKING CHANGE:` footer.
- **Pull requests:** the title is a Conventional Commit subject;
  the body says what changed, why, and how it was verified.
  Open as draft only while work is incomplete.
- **Merging:** merge commits only, never squash or rebase-merge.
  When re-syncing a branch with its base branch, merge the base rather than rebasing.
  Never merge a pull request or push to a default branch unless asked.
- **Signing:** commits and tags are GPG-signed;
  never bypass signing or hooks (`--no-gpg-sign`, `--no-verify`).
- **GitHub Actions:** pin every action to a full commit SHA with a trailing version comment,
  set top-level `permissions: contents: read`,
  and set `persist-credentials: false` on checkout.
- **Repo setup:** when creating a repo, or changing repo settings, rulesets, standard files,
  CI layout, or releases, follow the `repo-baseline` skill.

## Code

Language and tooling house rules (Python, TypeScript, shell, PowerShell, C#, YAML)
live in the `code-baseline` skill;
follow it when starting a project, adding tooling or CI checks, or writing scripts.
Two rules apply everywhere:
run a repo's lint, format, and test commands as its `AGENTS.md` names them,
and never bypass the three-day dependency cool-down.

## Python packaging

Never use bare `pip install` or `pip3 install` —
the system Python is externally managed (PEP 668) and Homebrew-owned.
Use `uv pip install` (inside a venv),
`uv add` (for project dependencies),
or `uv tool install` / `uvx` (for standalone CLI tools) instead.
Never use `pipx` —
use `uvx` (replaces `pipx run`) or `uv tool install` (replaces `pipx install`).
Never create virtual environments with `python -m venv` or `virtualenv` —
use `uv venv`.
Run pytest via `uv run pytest`, never bare `pytest`.
Outside a project nothing applies the dependency cool-down,
so pass `--exclude-newer "3 days"` to `uvx`, `uv tool install`, `uv run --with`, and `uv pip install`.
Never invoke `python` or `python3` directly —
run scripts with `uv run` (`uv run --script <file>` for standalone scripts,
which carry PEP 723 inline metadata and a `uv run --script` shebang).
The one exception is the enforcement hooks in `~/.agents/hooks`,
which stay on `python3` because they run on every tool call
and must keep working when uv does not.

## PowerShell module management

Always use the modern PSResourceGet cmdlets
instead of the legacy PowerShellGet ones:
`Get-PSResource` (not `Get-InstalledModule`),
`Find-PSResource` (not `Find-Module`),
`Install-PSResource` (not `Install-Module`),
`Update-PSResource` (not `Update-Module`),
`Uninstall-PSResource` (not `Uninstall-Module`),
and `Publish-PSResource` (not `Publish-Module`).
Plain `Get-Module` is acceptable only for inspecting modules
already imported into the current session.

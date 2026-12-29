# macos-dotfiles

[![Checks](https://github.com/ryanspletzer/macos-dotfiles/actions/workflows/checks.yml/badge.svg)](https://github.com/ryanspletzer/macos-dotfiles/actions/workflows/checks.yml)

Source-controlled home folder (`~`) for macOS.
The repository root is the home directory itself, so there is no separate checkout location.

## Gitignore strategy

`.gitignore` ignores everything (`/*`) and then selectively un-ignores the files and directories to track,
re-ignoring machine-specific contents where needed:

```text
/*                    # Ignore everything by default
!/.bashrc             # Un-ignore a specific file
!/.config             # Un-ignore a directory
/.config/*            # Re-ignore its contents
!/.config/fish        # Un-ignore a subdirectory
```

To track a new file, add an un-ignore line to `.gitignore` in the matching position.

## What is tracked

- Shell configuration for bash, zsh, fish, and PowerShell, kept in sync by hand.
- Git, tmux, editor, and terminal configuration under `.config/` and the home folder root.
- Agent CLI wiring (Claude Code, Codex, Cursor, Copilot, Antigravity) in `.claude/`, `.codex/`, `.cursor/`,
  `.copilot/`, and `.gemini/`.
- Shared agent instructions, enforcement hooks, and skills in `.agents/`.
- Verification checks in `.checks/`, run through the `Makefile`.

## Adopting on a new machine

1. In the home folder, run `git init`, add this repository as `origin`, and fetch it.
2. Check out the default branch over the existing files, reviewing any conflicts first.
3. Copy `.codex/config.example.toml` to `.codex/config.toml`, which is not tracked.
4. Copy `.gitconfig.local.example` to `.gitconfig.local` and fill in local identity settings.

## Verification

```sh
make check    # lint, tests, shell drift report, secrets scan, workflow audit, and spelling
make lint     # ruff check and format check on tracked Python files
make test     # pytest suites: .checks and agent hook tests
make drift    # alias and env-var drift report across bash, zsh, and fish
make secrets  # betterleaks scan of git history (skipped if not installed)
make audit    # zizmor audit of the workflows and dependabot.yml
make spell    # typos over every tracked file
```

## Agents

See `AGENTS.md` for repository notes aimed at coding agents.

## Contributing

This repository is public for reference only.
Outside issues are closed automatically,
and pull request creation is limited to collaborators.
Feel free to fork it.

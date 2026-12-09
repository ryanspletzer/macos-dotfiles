# Git Configuration

| File | Purpose |
| ---- | ------- |
| `.gitconfig` | Main config: GPG signing, push defaults, LFS, credential helper; includes `~/.gitconfig.local` |
| `.gitconfig.local.example` | Template for the gitignored per-machine `~/.gitconfig.local` (identity + host creds) |
| `.gitattributes` | LFS patterns, line ending rules |
| `.gnupg/gpg.conf` | GPG preferences (`no-tty` for non-interactive signing) |

Key settings:

- GPG commit signing enabled (`signingKey = 787AEF0BAE232359`)
- `push.autoSetupRemote = true` (auto-track remote branches)
- Git Credential Manager for auth
- Git LFS enabled

## Codex config.toml (untracked)

`~/.codex/config.toml` mixes portable user settings
(`model`, `[tui] status_line`) with machine state Codex writes itself
(absolute-path `[projects]` trust entries, `[hooks.state]` hashes,
notice/nux counters, `[desktop]`, `[marketplaces]`, `[plugins]`),
and Codex offers no way to separate them.
The live file is therefore **not tracked**.
The portable settings are kept in `.codex/config.example.toml`.

**New machine setup** — `cp ~/.codex/config.example.toml ~/.codex/config.toml`;
Codex fills in trust entries and other state as you use it.

**Changing a portable setting (statusline items, model)** —
edit the live file (or `/statusline` in the Codex TUI),
then mirror the change into `config.example.toml` and commit that.

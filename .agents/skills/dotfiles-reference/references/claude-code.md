# Claude Code

`.claude/settings.json`:

- **Plugins enabled**: security-guidance, powershell-style, pr-flow, house-baseline, dep-hygiene,
  bash-language-server, typescript-language-server, security-hygiene, vscode-langservers
- **Status line**: oh-my-posh integration (`oh-my-posh claude`)
- **Audio notifications**: Morse.aiff on stop, Ping.aiff on notification
- **Topic rules**: none in `.claude/rules/`;
  Markdown style, git workflow, and VS Code extension rules live in the `house-baseline` plugin's skills

Instruction files:

- `~/.claude/CLAUDE.md` is the user-scope shim:
  `@~/.agents/AGENTS.md` import plus the Claude-only Model delegation rule.
  Claude Code has no user-scope `AGENTS.md` and never reads `.agents/`
  on its own, so the shim is the only path to the global core.
- No `CLAUDE.md` at the `~` root or in `~/git` (guarded by
  `.checks/test_agent_wiring.py::test_no_root_claude_md`).
  Any `CLAUDE.md` in the working directory or above it
  silently disables native `AGENTS.md` loading.
- **Confirming the native read**: an `AGENTS.md` read directly is not
  listed in `/memory` or `/context`;
  look for `no CLAUDE.md found; AGENTS.md loaded: /Users/rspletzer/AGENTS.md`
  at session start, or ask Claude what its project instructions say.
  A `CLAUDE.md` that imports `AGENTS.md` never loads it twice.
- **When the native read is unavailable** (Bedrock/Vertex/Foundry,
  telemetry disabled, the first session after an install or upgrade,
  `disableAllHooks`), the `~/.claude/CLAUDE.md` import still carries
  `~/.agents/AGENTS.md`, so only the home-repo notes are missed.
- **Fallback setting** (user scope only; `pluginConfigs` is ignored in
  project and local settings): if a `CLAUDE.md` on the path ever has to
  coexist with `AGENTS.md`, set `agents-md@builtin` →
  `instructionFiles: "claude-md-and-agents-md"` in `.claude/settings.json`
  (tracked, so it is portable) or under **Project instructions** in `/config`.

## Plugin Portability

Marketplaces and plugins are tracked in a portable manifest for cross-machine
setup.
The manifest strips machine-specific paths from Claude's internal JSON files,
keeping only the identifiers needed to restore the configuration.

| File | Purpose |
| ---- | ------- |
| `.claude/plugin-manifest.json` | Portable manifest (git-tracked) |
| `.claude/scripts/claude-plugins-export.sh` | Export config to manifest |
| `.claude/scripts/claude-plugins-restore.sh` | Restore config from manifest |

**Workflow**:

1. After adding/removing marketplaces or plugins, run the export script
2. Commit the updated manifest
3. On a new machine, pull dotfiles and run the restore script

Both scripts require `jq`.
The restore script is idempotent — it skips already-installed items.
Marketplace entries can be GitHub repo shorthand (`owner/name`) or full git
URLs (`https://...`).

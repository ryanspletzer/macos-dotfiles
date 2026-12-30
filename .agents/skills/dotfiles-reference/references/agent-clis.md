# AI Agent CLIs

Five agent CLIs share one set of conventions and enforcement assets:
Claude Code, OpenAI Codex CLI, Cursor CLI, GitHub Copilot CLI,
and Google Antigravity CLI (`agy`).

## Shared assets

- `.agents/AGENTS.md` - tool-neutral instruction core:
  a pointer to the `house-rules` skill, which holds the rules themselves
  (markdown, git workflow, Python packaging, PowerShell),
  plus three hard limits that stay always-on;
  every CLI loads it globally via symlink, import, or hook
- `AGENTS.md` (home root) - home-repo project notes only;
  Claude Code (2.1.277+) reads it natively when the working directory is `~`
  and via parent walk-up in sessions under `~` (for example `~/git/*`)
- `git/AGENTS.md` - notes for the `~/git` parent directory;
  no `CLAUDE.md` exists at `~` or `~/git` (guarded by tests),
  so every repo's own `AGENTS.md` loads natively
- `.agents/hooks/` - shared PreToolUse enforcement scripts
  (Claude/Codex hook schema; identical payloads).
  The five `check-*.py` scripts and `_utils.py` are not tracked here:
  `plugins/house-baseline/hooks/` in `agent-plugins` is their only source,
  and the `sync-agent-plugins` skill copies them into this directory.
  Change a hook there, then run that skill; on a new machine, run it before the first session.
  Claude Code loads them from the plugin; Codex, Cursor, and Antigravity run the copies:
  - `_utils.py` - Shared utility module with `strip_quoted_content()`;
    strips heredocs, quoted strings, and comments so enforcement hooks
    only match actual command tokens (not keywords in commit messages,
    echo strings, etc.)
  - `check-uv-pytest.py` - Enforces `uv run pytest` instead of bare `pytest`
  - `check-uv-venv.py` - Enforces `uv venv` instead of `python -m venv`
    or `virtualenv`
  - `check-pip-install.py` - Blocks bare `pip install`;
    use `uv pip install`, `uv add`, or `uv tool install` instead
  - `check-pipx.py` - Blocks `pipx`;
    use `uvx` (for `pipx run`) or `uv tool install` (for `pipx install`)
  - `check-uv-cooldown.py` - Blocks `uvx`, `uv tool install`/`run`/`upgrade`,
    `uv run --with`, and `uv pip install` without `--exclude-newer "3 days"`
    (the cool-down does not apply outside a project)
  - `adapters/cursor-shell-gate.py` -
    bridges the shared scripts to Cursor's hook dialect;
    it runs every `check-*.py` beside it, so a hook the plugin adds needs no edit here
  - `adapters/cursor-session-context.py` - injects `~/.agents/AGENTS.md` into
    Cursor sessions as context (sessionStart hook)
  - `adapters/antigravity-shell-gate.py` - bridges the shared scripts to
    Antigravity's hook dialect
    (`toolCall.args.CommandLine` in, `{"decision": ...}` out),
    and runs every `check-*.py` the same way
- `.agents/skills/` - shared skills, tracked wholesale
  (add a skill dir and it is versioned; no `.gitignore` edit needed).
  `.claude/skills/` and `.codex/skills/` carry one symlink per skill
  because those tools keep their own extras beside them;
  `.cursor/skills` and `.gemini/config/skills` are single symlinks
  to the whole `.agents/skills/` tree.
  Copilot reads `~/.agents/skills/` natively.
  `.checks/test_agent_wiring.py` asserts every skill is linked.
  One of them, `sync-agent-plugins`, installs and refreshes the marketplace plugins below
  in every installed CLI (dry run first)
- Skills that are not specific to this machine ship as plugins from the
  `ryanspletzer/agent-plugins` marketplace instead
  (`pr-flow` with `open-pr` and `merge`,
  `house-baseline` with `house-rules`, `repo-baseline`, and `code-baseline`,
  `dep-hygiene` with the cool-down, pin, lock, and Dependabot skills,
  `security-hygiene` with the code scanning alert check,
  and `powershell-style`),
  so cloud sessions and the other CLIs can install them too.
  Claude Code and Copilot CLI enable them in their tracked settings;
  Codex (`codex plugin add`) and Antigravity (`agy plugin install <url>`)
  keep the install in untracked machine state;
  Cursor reads Claude Code's plugin cache.
  A `claude-box` container installs nothing:
  it mounts Claude Code's installed copies read-only and loads them through `CLAUDE_CODE_PLUGIN_DIRS`
  (see the `devcontainer` skill)

## Per-tool wiring

| Tool | Instructions | Hooks | Sounds |
| ---- | ------------ | ----- | ------ |
| Claude Code | `.claude/CLAUDE.md` imports `@~/.agents/AGENTS.md` | `house-baseline` plugin | Morse / Ping |
| Codex CLI | `.codex/AGENTS.md` → `~/.agents/AGENTS.md` | `.codex/hooks.json` → `.agents/hooks/` | Glass / Tink |
| Cursor CLI | sessionStart hook injects global core (see note) | `.cursor/hooks.json` → adapters | Submarine / Pop |
| Copilot CLI | `copilot-instructions.md` → `~/.agents/AGENTS.md` | none (instruction-only) | n/a |
| Antigravity CLI | `.gemini/GEMINI.md` → `~/.agents/AGENTS.md` | `.gemini/config/hooks.json` → adapter | Hero / Basso |

Cursor note: disk-based `~/.cursor/rules/` loading is bugged
(confirmed by Cursor staff, 2026-04) and account User Rules are not
source-controllable, so `adapters/cursor-session-context.py` injects
`~/.agents/AGENTS.md` as session context via the sessionStart hook instead —
fully git-tracked and identical across accounts/machines.
If Cursor fixes disk-based user rules, that can replace the hook.
Sounds are stop / attention (Cursor's attention sound plays on deny).
Approvals: the CLI runs in Auto-review mode,
where a server classifier auto-runs safe tool calls and prompts for the rest.
That is `"approvalMode": "auto-review"` in `~/.cursor/cli-config.json`
(machine state, untracked — re-set it on a new machine,
or start with `cursor-agent --auto-review`).
The shell-gate hook only denies; it never approves a command.

Cursor's `.cursor/.gitignore` is Cursor-managed;
user additions live below the managed block
(un-ignore `hooks.json`, re-ignore session state).
Codex requires one-time interactive hook trust (`/hooks` in the TUI)
after any hook definition change.

Antigravity note: the `agy` CLI reuses the Gemini CLI's `~/.gemini/`
directory rather than creating `~/.antigravity/`.
Global rules load from `~/.gemini/GEMINI.md`
(symlinked to `~/.agents/AGENTS.md`);
`agy` also parses workspace-root `AGENTS.md`, `.agents/rules/`,
and `.agents/skills/` natively,
so this repo's shared assets work unmodified inside the home workspace.
`~/.gemini/config/skills` is a symlink to `~/.agents/skills/`
and hooks live in `~/.gemini/config/hooks.json`
(hook commands run relative to that directory,
hence the `../../.agents/...` path).
Hook payloads use Antigravity's own schema,
bridged by `adapters/antigravity-shell-gate.py`;
sounds are stop (Hero) / deny (Basso).
Statusline: `~/.gemini/config/statusline.sh` renders via
`oh-my-posh claude` with the `antigravity-statusline.yaml` theme —
agy pipes a Claude Code-compatible payload, like Cursor.
It is wired through the `statuslineCommand` key in
`~/.gemini/antigravity-cli/settings.json`
(machine state, untracked — re-set it on a new machine,
or run `/statusline ~/.gemini/config/statusline.sh` in agy).
Schema quirk (verified against `agy` 1.1.1 logs):
tool events (`PreToolUse`/`PostToolUse`) take `{matcher, hooks: [...]}`
groups,
but lifecycle events (`Stop`, `PreInvocation`, `PostInvocation`)
take hook objects directly —
wrapping them in a group makes the whole file fail validation,
disabling every hook in it
(check `~/.gemini/antigravity-cli/log/cli-*.log` for
`Failed to parse hooks file`).
In headless `--print` mode agy auto-denies permission prompts;
deny decisions from the hook are honored in all modes.
Machine state the old Gemini CLI wrote to `~/.gemini/`
(oauth creds, history, settings) stays untracked
via the `.gitignore` un-ignore block.

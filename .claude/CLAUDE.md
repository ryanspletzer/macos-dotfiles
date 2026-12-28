# Claude Code–Specific Rules

@~/.agents/AGENTS.md

<!-- User-scope Claude Code file. Claude Code has no user-scope
     AGENTS.md, so this file stays as a thin shim.
     The tool-neutral global core lives in ~/.agents/AGENTS.md (imported
     above); Claude Code never reads .agents/ on its own, so the import
     is the only path in. ~/AGENTS.md holds home-repo notes only and is
     read natively (2.1.277+) when the working directory is ~, or through
     the parent-directory walk-up in sessions under ~ such as ~/git/*.
     Never add a CLAUDE.md at the ~ root or in ~/git: it would silently
     disable native AGENTS.md loading for every session beneath it.
     Topic rules live in ~/.claude/rules/: vscode-extensions.md.
     The global core is a pointer to the house-rules skill (house-baseline
     plugin) plus three always-on hard limits; it tells the agent to load
     the skill before writing or editing anything, brand-new files included.
     Markdown conventions live in that skill, not in a path-scoped rule,
     so they reach every agent CLI rather than Claude Code alone.
     PreToolUse hooks in ~/.agents/hooks/ (wired via settings.json)
     enforce the Python packaging rules. -->

## Model delegation

When a piece of a coding task is worth handing to a subagent,
run it on a cheaper model than the main loop:
`sonnet` for substantive implementation, `haiku` for trivial or mechanical edits.
Make small or tightly coupled changes directly.
Keep design, review, auditing, and synthesis in the main loop.
Rationale and cost context live in `~/.claude/cost-optimization.md`.

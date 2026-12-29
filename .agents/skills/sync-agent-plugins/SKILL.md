---
name: sync-agent-plugins
description: >-
  Install and refresh the house plugins from the ryanspletzer/agent-plugins marketplace
  in every installed agent CLI (Claude Code, Copilot CLI, Codex, Cursor, Antigravity).
  Also copies the plugins' enforcement hooks to `~/.agents/hooks` for the CLIs that load none from a plugin.
  Use when asked to sync, update, or refresh the agent plugins or enforcement hooks across the CLIs,
  after a plugin change merges, or when setting up a new machine.
---

# Sync Agent Plugins

This skill is scripted and deterministic.
Do not run the CLIs' plugin commands yourself; run the script and relay its report.

## Steps

1. Run the dry run and read the plan:

   ```bash
   uv run --script ~/.agents/skills/sync-agent-plugins/scripts/sync_agent_plugins.py
   ```

2. If the plan is what the user asked for, run the same command with `--apply`.

3. Relay the outcome and the line for each tool and plugin:

   - `IN_SYNC`: every installed CLI already has every plugin at the marketplace's current state.
   - `WOULD_CHANGE`: dry run; each `WOULD_INSTALL` or `WOULD_REFRESH` line shows the commands it would run.
   - `CHANGED`: at least one plugin was `INSTALLED` or `REFRESHED`, and none failed.
     Running sessions keep the old copy until they restart.
   - `FAILED`: a line says which command failed, or that the copy still differs afterwards.
     Relay it verbatim and do not retry by hand.
   - `BLOCKED`: the marketplace could not be cloned or read; nothing was changed.

Exit codes: `0` for in sync, a dry run, or changed; `2` for `BLOCKED`; `1` for `FAILED`.

## How it decides

The script shallow-clones the marketplace, reads the plugin list from `.claude-plugin/marketplace.json`,
and compares each CLI's installed copy with the marketplace's files, byte for byte.
No copy is `MISSING`; different files are `STALE`.
After `--apply` it compares again, so a command that succeeded without changing the copy is reported as `FAILED`.
A CLI that is not on `PATH` is `SKIPPED`.

| CLI | Copy it compares | Install or refresh |
| --- | ---------------- | ------------------ |
| Claude Code | `installPath` in `installed_plugins.json` | `marketplace update`, then `plugin install` or `update` |
| Copilot CLI | `~/.copilot/installed-plugins/<marketplace>/<plugin>` | `marketplace update`, then `plugin install` |
| Codex | `~/.codex/plugins/cache/<marketplace>/<plugin>/<version>` | `marketplace upgrade`, then `plugin add` |
| Cursor | newest commit in `~/.cursor/plugins/marketplaces` | `marketplace remove`, then `marketplace add` |
| Antigravity | `~/.gemini/config/plugins/<plugin>` | `agy plugin install <repo-url>/tree/<ref>/plugins/<plugin>` |

## Enforcement hooks

Codex, Cursor, and Antigravity do not load a plugin's hooks;
their hook configs run the scripts in `~/.agents/hooks`.
Those scripts are not tracked in the home repo.
The same run copies the Python files directly in each plugin's `hooks/` directory there,
and reports them under the tool name `hooks`.
A script there that no plugin ships any more is removed;
the `adapters/` and `tests/` subdirectories belong to the home repo and are left alone.
On a new machine the directory has no hook scripts until this skill has run with `--apply`.

## Options

Run the script with `--help` to see every option.

- `--tool NAME`: limit to one CLI (`claude`, `copilot`, `codex`, `cursor`, `antigravity`)
  or to the enforcement hooks (`hooks`). Repeatable.
- `--ref NAME`: branch or tag to sync to. Defaults to `main`.
- `--source PATH`: compare against a local checkout instead of cloning.
  The CLIs still fetch from GitHub, so an unpushed change shows as `FAILED` after `--apply`.
- `--json`: emit machine-readable JSON instead.

## Limits

- It installs and refreshes; it never uninstalls a plugin the marketplace dropped.
  A dropped hook script is the exception: it is removed from `~/.agents/hooks`.
- A new plugin installed in Claude Code or Copilot CLI adds an `enabledPlugins` entry to their tracked settings files;
  commit that, regenerate `.claude/plugin-manifest.json`, and update the plugin list in `dotfiles-reference`.
- Cursor has no per-plugin command, so one stale plugin re-indexes the whole marketplace.
- Codex and Antigravity may need a one-time interactive trust or sign-in on a new machine before their commands work.

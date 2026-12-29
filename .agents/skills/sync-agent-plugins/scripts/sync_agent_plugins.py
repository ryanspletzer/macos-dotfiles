#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Bring every agent CLI's copy of the house plugins to the marketplace's current state.

Reads the plugin list from the marketplace (a fresh shallow clone of the
repo, or ``--source`` for a local checkout) and, for each installed CLI
(Claude Code, Copilot CLI, Codex, Cursor, Antigravity), compares the copy
that CLI loads with the marketplace's files, byte for byte. A plugin with
no copy is MISSING and one whose files differ is STALE; nothing is inferred
from version strings, because the tools record them differently.

Without ``--apply`` it is a dry run that prints the commands it would run.
With ``--apply`` it runs each tool's own plugin commands, then compares
again, so a refresh that changed nothing is reported as FAILED. A CLI that
is not on PATH is skipped. The comparison is pure; only ``sh`` runs
commands. Exactly one outcome is reported: IN_SYNC, WOULD_CHANGE, CHANGED,
BLOCKED, or FAILED, with one line per tool and plugin.

Codex, Cursor, and Antigravity do not load a plugin's enforcement hooks,
so their hook configs run the scripts from ``~/.agents/hooks``. The same
run copies each plugin's ``hooks/*.py`` there, reported under the tool
name ``hooks``, so the marketplace stays the only source of those files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

EXIT_CODES = {"IN_SYNC": 0, "WOULD_CHANGE": 0, "CHANGED": 0, "BLOCKED": 2, "FAILED": 1}
DEFAULT_REPO = "ryanspletzer/agent-plugins"
DEFAULT_REF = "main"
CATALOG = ".claude-plugin/marketplace.json"
# Files the tools or a Python run leave beside a plugin's own files.
IGNORED_NAMES = {"__pycache__", ".DS_Store", ".git", ".in_use", ".ruff_cache"}
COMMAND_TIMEOUT = 180
# Where the CLIs that load no plugin hooks run the enforcement hooks from.
HOOKS_TOOL = "hooks"
HOOKS_DIR = ".agents/hooks"


class Blocked(Exception):
    """The marketplace cannot be read; the message says why."""


@dataclass(frozen=True)
class Market:
    """The marketplace being synced to: its files on disk and where they came from."""

    root: Path
    name: str
    repo: str
    ref: str
    commit: str
    plugins: dict[str, Path]

    @property
    def url(self) -> str:
        return f"https://github.com/{self.repo}"


@dataclass(frozen=True)
class Tool:
    """One agent CLI: where its plugin copies live and which commands change them.

    ``locate`` returns the directory the CLI loads a plugin from, or None.
    ``registered`` says whether the CLI knows the marketplace.
    ``prepare`` returns the commands to run once before any plugin command.
    ``change`` returns the commands that install or refresh one plugin.
    ``whole`` marks a CLI with no per-plugin command: ``prepare`` does everything.
    """

    name: str
    binary: str
    locate: Callable[[Path, Market, str], Path | None]
    registered: Callable[[Path, Market], bool]
    prepare: Callable[[Market, bool], list[list[str]]]
    change: Callable[[Market, str, str], list[list[str]]]
    whole: bool = False


# --- Comparison (pure) -------------------------------------------------------


def digest(root: Path) -> dict[str, str]:
    """Map each file under ``root`` to its SHA-256, skipping the ignored names."""
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if IGNORED_NAMES.intersection(relative.parts) or not path.is_file():
            continue
        files[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def state(source: Path, installed: Path | None) -> str:
    """MISSING, STALE, or IN_SYNC for one installed copy against the marketplace's files."""
    if installed is None or not installed.is_dir():
        return "MISSING"
    return "IN_SYNC" if digest(installed) == digest(source) else "STALE"


def outcome_of(rows: list[dict[str, str]]) -> str:
    """Fold the per-tool, per-plugin outcomes into the run's single outcome."""
    outcomes = {row["outcome"] for row in rows}
    if "FAILED" in outcomes:
        return "FAILED"
    if outcomes & {"WOULD_INSTALL", "WOULD_REFRESH"}:
        return "WOULD_CHANGE"
    if outcomes & {"INSTALLED", "REFRESHED"}:
        return "CHANGED"
    return "IN_SYNC"


# --- Where each CLI keeps its copies -------------------------------------------


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def claude_locate(home: Path, market: Market, plugin: str) -> Path | None:
    installed = read_json(home / ".claude/plugins/installed_plugins.json").get("plugins", {})
    for entry in installed.get(f"{plugin}@{market.name}", []):
        if entry.get("scope") == "user" and entry.get("installPath"):
            return Path(entry["installPath"])
    return None


def claude_registered(home: Path, market: Market) -> bool:
    return market.name in read_json(home / ".claude/plugins/known_marketplaces.json")


def copilot_locate(home: Path, market: Market, plugin: str) -> Path | None:
    return home / ".copilot/installed-plugins" / market.name / plugin


def copilot_registered(home: Path, market: Market) -> bool:
    settings = read_json(home / ".copilot/settings.json")
    return market.name in settings.get("extraKnownMarketplaces", {})


def codex_locate(home: Path, market: Market, plugin: str) -> Path | None:
    versions = home / ".codex/plugins/cache" / market.name / plugin
    children = [p for p in versions.iterdir() if p.is_dir()] if versions.is_dir() else []
    return max(children, key=lambda p: p.stat().st_mtime, default=None)


def codex_registered(home: Path, market: Market) -> bool:
    try:
        config = tomllib.loads((home / ".codex/config.toml").read_text())
    except (OSError, ValueError):
        return False
    return market.name in config.get("marketplaces", {})


def cursor_snapshots(home: Path, market: Market) -> list[Path]:
    """Cursor's indexed commits of the marketplace repo, newest first."""
    repo = home / ".cursor/plugins/marketplaces/github.com" / market.repo
    snapshots = [p for p in repo.iterdir() if p.is_dir()] if repo.is_dir() else []
    return sorted(snapshots, key=lambda p: p.stat().st_mtime, reverse=True)


def cursor_locate(home: Path, market: Market, plugin: str) -> Path | None:
    snapshots = cursor_snapshots(home, market)
    return snapshots[0] / "plugins" / plugin if snapshots else None


def cursor_registered(home: Path, market: Market) -> bool:
    return bool(cursor_snapshots(home, market))


def antigravity_locate(home: Path, market: Market, plugin: str) -> Path | None:
    return home / ".gemini/config/plugins" / plugin


# --- Which commands change them ------------------------------------------------


def claude_prepare(market: Market, registered: bool) -> list[list[str]]:
    if registered:
        return [["claude", "plugin", "marketplace", "update", market.name]]
    return [["claude", "plugin", "marketplace", "add", market.repo]]


def claude_change(market: Market, plugin: str, found: str) -> list[list[str]]:
    selector = f"{plugin}@{market.name}"
    if found == "MISSING":
        return [["claude", "plugin", "install", selector, "--scope", "user"]]
    return [["claude", "plugin", "update", selector, "--scope", "user"]]


def copilot_prepare(market: Market, registered: bool) -> list[list[str]]:
    if registered:
        return [["copilot", "plugin", "marketplace", "update", market.name]]
    return [["copilot", "plugin", "marketplace", "add", market.repo]]


def copilot_change(market: Market, plugin: str, found: str) -> list[list[str]]:
    # Install, not update: update re-fetches from the source the copy was first
    # installed from, which keeps a plugin that moved repos on its old one.
    return [["copilot", "plugin", "install", f"{plugin}@{market.name}"]]


def codex_prepare(market: Market, registered: bool) -> list[list[str]]:
    if registered:
        return [["codex", "plugin", "marketplace", "upgrade", market.name]]
    return [["codex", "plugin", "marketplace", "add", f"{market.url}.git"]]


def codex_change(market: Market, plugin: str, found: str) -> list[list[str]]:
    return [["codex", "plugin", "add", f"{plugin}@{market.name}"]]


def cursor_prepare(market: Market, registered: bool) -> list[list[str]]:
    # 'marketplace update' keeps the commit Cursor first indexed, so drop and re-add.
    # cursor-dequarantine is the house helper that clears the quarantine flag
    # Homebrew puts back on each upgrade; without it macOS blocks the binary.
    commands = [["cursor-dequarantine"]] if shutil.which("cursor-dequarantine") else []
    if registered:
        commands.append(["cursor-agent", "plugin", "marketplace", "remove", market.url])
    add = ["cursor-agent", "plugin", "marketplace", "add", market.url, "--git-ref", market.ref]
    return [*commands, add]


def antigravity_change(market: Market, plugin: str, found: str) -> list[list[str]]:
    # agy copies the plugin, so installing again is also how a copy is refreshed.
    return [["agy", "plugin", "install", f"{market.url}/tree/{market.ref}/plugins/{plugin}"]]


def nothing(*_args: object) -> list[list[str]]:
    return []


TOOLS = (
    Tool("claude", "claude", claude_locate, claude_registered, claude_prepare, claude_change),
    Tool("copilot", "copilot", copilot_locate, copilot_registered, copilot_prepare, copilot_change),
    Tool("codex", "codex", codex_locate, codex_registered, codex_prepare, codex_change),
    Tool("cursor", "cursor-agent", cursor_locate, cursor_registered, cursor_prepare, nothing, True),
    Tool("antigravity", "agy", antigravity_locate, lambda *_: True, nothing, antigravity_change),
)


# --- Side effects ----------------------------------------------------------------


def sh(command: list[str]) -> tuple[bool, str]:
    """Run one command with no terminal to prompt on; return success and its last line."""
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=COMMAND_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    lines = (done.stderr.strip() or done.stdout.strip()).splitlines()
    return done.returncode == 0, lines[-1] if lines else ""


def load_market(root: Path, repo: str, ref: str) -> Market:
    """Read the catalog under ``root``; Blocked when it is missing or malformed."""
    try:
        catalog = json.loads((root / CATALOG).read_text())
        name = catalog["name"]
        plugins = {
            entry["name"]: (root / entry["source"]).resolve() for entry in catalog["plugins"]
        }
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Blocked(f"cannot read {CATALOG} in {root}: {error}") from error
    absent = [plugin for plugin, path in plugins.items() if not path.is_dir()]
    if absent or not plugins:
        raise Blocked(f"{CATALOG} lists plugins with no directory: {', '.join(absent) or 'none'}")
    ok, commit = sh(["git", "-C", str(root), "rev-parse", "HEAD"])
    return Market(root, name, repo, ref, commit if ok else "unknown", plugins)


def fetch_market(repo: str, ref: str, into: Path) -> Market:
    """Shallow-clone the marketplace at ``ref`` and read it."""
    url = f"https://github.com/{repo}.git"
    ok, message = sh(["git", "clone", "--quiet", "--depth", "1", "--branch", ref, url, str(into)])
    if not ok:
        raise Blocked(f"cannot clone {url} at {ref}: {message}")
    return load_market(into, repo, ref)


def sync_tool(tool: Tool, market: Market, home: Path, apply: bool) -> list[dict[str, str]]:
    """Plan, and with ``apply`` carry out, one CLI's installs and refreshes."""

    def found() -> dict[str, str]:
        return {
            plugin: state(source, tool.locate(home, market, plugin))
            for plugin, source in market.plugins.items()
        }

    def row(plugin: str, outcome: str, note: str = "") -> dict[str, str]:
        return {"tool": tool.name, "plugin": plugin, "outcome": outcome, "note": note}

    if shutil.which(tool.binary) is None:
        return [
            row(plugin, "SKIPPED", f"{tool.binary} is not installed") for plugin in market.plugins
        ]

    before = found()
    pending = [plugin for plugin, was in before.items() if was != "IN_SYNC"]
    if not pending:
        return [row(plugin, "IN_SYNC") for plugin in market.plugins]

    prepare = tool.prepare(market, tool.registered(home, market))
    changes = {plugin: tool.change(market, plugin, before[plugin]) for plugin in pending}
    verb = {"MISSING": "INSTALL", "STALE": "REFRESH"}

    if not apply:
        shared = "; ".join(" ".join(command) for command in prepare)
        rows = []
        for plugin, was in before.items():
            if was == "IN_SYNC":
                rows.append(row(plugin, "IN_SYNC"))
                continue
            own = "; ".join(" ".join(command) for command in changes[plugin])
            note = "; ".join(part for part in (shared, own) if part)
            rows.append(row(plugin, f"WOULD_{verb[was]}", f"would run: {note}"))
        return rows

    errors = dict.fromkeys(pending, "")
    for command in prepare:
        ok, message = sh(command)
        if not ok:
            errors = dict.fromkeys(pending, f"{' '.join(command)}: {message}")
            break
    else:
        for plugin in pending:
            for command in changes[plugin]:
                ok, message = sh(command)
                if not ok:
                    errors[plugin] = f"{' '.join(command)}: {message}"
                    break

    after = found()
    rows = []
    for plugin, was in before.items():
        if was == "IN_SYNC":
            rows.append(row(plugin, "IN_SYNC"))
        elif after[plugin] == "IN_SYNC":
            rows.append(row(plugin, {"MISSING": "INSTALLED", "STALE": "REFRESHED"}[was]))
        else:
            reason = errors[plugin] or "the commands succeeded but the copy still differs"
            rows.append(row(plugin, "FAILED", f"still {after[plugin]}: {reason}"))
    return rows


def hook_files(plugin_root: Path) -> dict[str, Path]:
    """The hook scripts a plugin ships: the Python files directly in its ``hooks`` directory."""
    return {path.name: path for path in sorted((plugin_root / "hooks").glob("*.py"))}


def hooks_state(wanted: dict[str, Path], target: Path, extra: list[str]) -> str:
    """MISSING, STALE, or IN_SYNC for one plugin's hook scripts in the shared hooks directory."""
    if not any((target / name).is_file() for name in wanted):
        return "MISSING"
    same = all(
        (target / name).is_file() and (target / name).read_bytes() == source.read_bytes()
        for name, source in wanted.items()
    )
    return "IN_SYNC" if same and not extra else "STALE"


def sync_hooks(market: Market, home: Path, apply: bool) -> list[dict[str, str]]:
    """Plan, and with ``apply`` carry out, the copy of every plugin's hook scripts.

    The scripts directly in the shared hooks directory are the marketplace's
    alone: one that no plugin ships any more is removed. Its subdirectories
    are left as they are.
    """
    target = home / HOOKS_DIR
    wanted = {plugin: hook_files(root) for plugin, root in market.plugins.items()}
    wanted = {plugin: files for plugin, files in wanted.items() if files}
    shipped = {name for files in wanted.values() for name in files}

    def extra() -> list[str]:
        return sorted(path.name for path in target.glob("*.py") if path.name not in shipped)

    def found() -> dict[str, str]:
        return {plugin: hooks_state(files, target, extra()) for plugin, files in wanted.items()}

    def row(plugin: str, outcome: str, note: str = "") -> dict[str, str]:
        return {"tool": HOOKS_TOOL, "plugin": plugin, "outcome": outcome, "note": note}

    before = found()
    if not apply:
        removal = f"; would remove: {', '.join(extra())}" if extra() else ""
        verb = {"MISSING": "INSTALL", "STALE": "REFRESH"}
        return [
            row(plugin, "IN_SYNC")
            if was == "IN_SYNC"
            else row(
                plugin,
                f"WOULD_{verb[was]}",
                f"would copy: {', '.join(wanted[plugin])} to ~/{HOOKS_DIR}{removal}",
            )
            for plugin, was in before.items()
        ]

    errors = dict.fromkeys(wanted, "")
    for plugin, files in wanted.items():
        if before[plugin] == "IN_SYNC":
            continue
        try:
            target.mkdir(parents=True, exist_ok=True)
            for name, source in files.items():
                # Replace in one step: a CLI may run the hook at any moment.
                partial = target / f".{name}.partial"
                shutil.copyfile(source, partial)
                os.replace(partial, target / name)
            for name in extra():
                (target / name).unlink()
        except OSError as error:
            errors[plugin] = str(error)

    after = found()
    rows = []
    for plugin, was in before.items():
        if was == "IN_SYNC":
            rows.append(row(plugin, "IN_SYNC"))
        elif after[plugin] == "IN_SYNC":
            rows.append(row(plugin, {"MISSING": "INSTALLED", "STALE": "REFRESHED"}[was]))
        else:
            reason = errors[plugin] or "the copy still differs"
            rows.append(row(plugin, "FAILED", f"still {after[plugin]}: {reason}"))
    return rows


def run(args: argparse.Namespace) -> dict:
    """Sync every selected tool; return the report as a dict."""
    result: dict = {"outcome": "BLOCKED", "marketplace": None, "commit": None, "results": []}
    result["error"] = None
    home = Path(args.home).expanduser()
    with tempfile.TemporaryDirectory(prefix="sync-agent-plugins-") as scratch:
        try:
            if args.source:
                market = load_market(Path(args.source).expanduser().resolve(), args.repo, args.ref)
            else:
                market = fetch_market(args.repo, args.ref, Path(scratch) / "marketplace")
        except Blocked as error:
            result["error"] = str(error)
            return result
        result["marketplace"] = market.name
        result["commit"] = market.commit
        for tool in TOOLS:
            if args.tool and tool.name not in args.tool:
                continue
            result["results"].extend(sync_tool(tool, market, home, args.apply))
        if not args.tool or HOOKS_TOOL in args.tool:
            result["results"].extend(sync_hooks(market, home, args.apply))
    result["outcome"] = outcome_of(result["results"])
    return result


def render(result: dict) -> str:
    """Human-readable report: the outcome, then one line per tool and plugin."""
    lines = [result["outcome"]]
    if result["error"]:
        return "\n".join([*lines, f"  {result['error']}"])
    lines.append(f"  marketplace: {result['marketplace']} at {result['commit'][:12]}")
    for row in result["results"]:
        note = f"  ({row['note']})" if row["note"] else ""
        lines.append(f"  {row['tool']:<12}{row['plugin']:<18}{row['outcome']}{note}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install and refresh the house plugins in every installed agent CLI.",
        epilog="Exit codes: 0 in sync, dry run, or changed; 2 BLOCKED; 1 FAILED.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Run the install and refresh commands (default: dry run).",
    )
    parser.add_argument(
        "--tool",
        action="append",
        choices=[*(tool.name for tool in TOOLS), HOOKS_TOOL],
        help=(
            "Limit to one CLI, or to the shared enforcement hooks. Repeatable. "
            "Default: every CLI that is installed, and the hooks."
        ),
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"GitHub owner/name of the marketplace (default: {DEFAULT_REPO}).",
    )
    parser.add_argument(
        "--ref",
        default=DEFAULT_REF,
        help=f"Branch or tag to sync to (default: {DEFAULT_REF}).",
    )
    parser.add_argument(
        "--source",
        metavar="PATH",
        help="Compare against this local checkout instead of cloning; the CLIs still fetch --repo.",
    )
    parser.add_argument(
        "--home",
        default="~",
        metavar="PATH",
        help="Home folder holding the CLIs' config directories (default: ~).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit one JSON object instead of a human-readable report.",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Entry point: print the report and exit with the outcome's code."""
    args = parse_args()
    result = run(args)
    print(json.dumps(result, indent=2) if args.json else render(result))
    sys.exit(EXIT_CODES[result["outcome"]])


if __name__ == "__main__":
    main()

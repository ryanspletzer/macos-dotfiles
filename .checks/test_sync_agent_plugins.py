"""Tests for the sync-agent-plugins skill's script.

Loads ~/.agents/skills/sync-agent-plugins/scripts/sync_agent_plugins.py by path
and drives it against a fake marketplace checkout and a fake home folder in
tmp_path. The CLIs are never run: ``sh`` and ``shutil.which`` are replaced, and
the fake ``sh`` copies files the way a successful install would.
"""

import importlib.util
import json
import shutil
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType
from typing import Any, TypedDict

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/sync-agent-plugins/scripts/sync_agent_plugins.py"
PLUGINS = ("alpha", "beta")
SHA = "c0ffee" * 6 + "c0ff"


class CliState(TypedDict):
    """What the fake CLIs have installed, were asked to run, and do about it."""

    installed: set[str]
    calls: list[list[str]]
    effect: Callable[[list[str]], bool]


@pytest.fixture(scope="module")
def sp() -> ModuleType:
    spec = importlib.util.spec_from_file_location("sync_agent_plugins", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolves annotations through sys.modules
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "marketplace"
    entries = []
    for name in PLUGINS:
        skill = root / "plugins" / name / "skills" / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"# {name}\n")
        entries.append({"name": name, "source": f"./plugins/{name}"})
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin/marketplace.json").write_text(
        json.dumps({"name": "house", "plugins": entries})
    )
    return root


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def copy_dir(home: Path, tool: str, name: str) -> Path:
    """Where each fake CLI keeps its copy of a plugin."""
    return {
        "claude": home / ".claude/plugins/cache/house" / name / "abc123",
        "copilot": home / ".copilot/installed-plugins/house" / name,
        "codex": home / ".codex/plugins/cache/house" / name / "local",
        "cursor": home / ".cursor/plugins/marketplaces/github.com/o/r" / SHA / "plugins" / name,
        "antigravity": home / ".gemini/config/plugins" / name,
    }[tool]


def place(home: Path, source: Path, tool: str, name: str, text: str | None = None) -> None:
    """Put a copy of a plugin where the tool keeps it; ``text`` makes it stale."""
    target = copy_dir(home, tool, name)
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source / "plugins" / name, target)
    if text is not None:
        (target / "skills" / name / "SKILL.md").write_text(text)
    if tool == "claude":
        index = home / ".claude/plugins/installed_plugins.json"
        data = json.loads(index.read_text()) if index.exists() else {"plugins": {}}
        data["plugins"][f"{name}@house"] = [{"scope": "user", "installPath": str(target)}]
        index.write_text(json.dumps(data))


def place_all(home: Path, source: Path, tools: Iterable[str]) -> None:
    for tool in tools:
        for name in PLUGINS:
            place(home, source, tool, name)


@pytest.fixture
def cli(sp: ModuleType, monkeypatch: pytest.MonkeyPatch, home: Path, source: Path) -> CliState:
    """Fake the CLIs: record commands, and let chosen ones behave like an install."""
    state: CliState = {
        "installed": {"claude", "copilot", "codex", "cursor-agent", "agy"},
        "calls": [],
        "effect": lambda command: True,
    }

    def which(binary: str) -> str | None:
        return f"/bin/{binary}" if binary in state["installed"] else None

    def sh(command: list[str]) -> tuple[bool, str]:
        if command[0] == "git":
            return True, SHA
        state["calls"].append(command)
        return (True, "") if state["effect"](command) else (False, "boom")

    monkeypatch.setattr(sp.shutil, "which", which)
    monkeypatch.setattr(sp, "sh", sh)
    return state


def go(sp: ModuleType, home: Path, source: Path, *extra: str) -> dict[str, Any]:
    args = sp.parse_args(["--source", str(source), "--home", str(home), "--repo", "o/r", *extra])
    return sp.run(args)


def by(result: dict[str, Any], tool: str) -> dict[str, dict[str, str]]:
    return {row["plugin"]: row for row in result["results"] if row["tool"] == tool}


ALL = ("claude", "copilot", "codex", "cursor", "antigravity")


def test_everything_in_sync_runs_nothing(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ALL)
    result = go(sp, home, source, "--apply")
    assert result["outcome"] == "IN_SYNC"
    assert result["marketplace"] == "house"
    assert result["commit"] == SHA
    assert {row["outcome"] for row in result["results"]} == {"IN_SYNC"}
    assert len(result["results"]) == len(ALL) * len(PLUGINS)
    assert cli["calls"] == []


def test_tool_leftovers_do_not_make_a_copy_stale(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ALL)
    (copy_dir(home, "claude", "alpha") / ".in_use").write_text("")
    cache = copy_dir(home, "codex", "alpha") / "skills/alpha/__pycache__"
    cache.mkdir()
    (cache / "x.pyc").write_bytes(b"\0")
    assert go(sp, home, source)["outcome"] == "IN_SYNC"


def test_uninstalled_cli_is_skipped(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ("claude",))
    cli["installed"] = {"claude"}
    result = go(sp, home, source, "--apply")
    assert result["outcome"] == "IN_SYNC"
    assert {row["outcome"] for row in by(result, "codex").values()} == {"SKIPPED"}
    assert cli["calls"] == []


def test_dry_run_plans_install_and_refresh_without_running(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ALL)
    place(home, source, "copilot", "alpha", text="old\n")
    shutil.rmtree(copy_dir(home, "antigravity", "beta"))
    result = go(sp, home, source)
    assert result["outcome"] == "WOULD_CHANGE"
    copilot = by(result, "copilot")
    assert copilot["alpha"]["outcome"] == "WOULD_REFRESH"
    assert "copilot plugin install alpha@house" in copilot["alpha"]["note"]
    assert copilot["beta"]["outcome"] == "IN_SYNC"
    agy = by(result, "antigravity")["beta"]
    assert agy["outcome"] == "WOULD_INSTALL"
    assert "agy plugin install https://github.com/o/r/tree/main/plugins/beta" in agy["note"]
    assert cli["calls"] == []


def test_apply_refreshes_stale_and_installs_missing(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ALL)
    place(home, source, "codex", "alpha", text="old\n")
    shutil.rmtree(copy_dir(home, "codex", "beta").parent)

    def effect(command: list[str]) -> bool:
        if command[:3] == ["codex", "plugin", "add"]:
            place(home, source, "codex", command[3].split("@")[0])
        return True

    cli["effect"] = effect
    result = go(sp, home, source, "--apply", "--tool", "codex")
    assert result["outcome"] == "CHANGED"
    codex = by(result, "codex")
    assert codex["alpha"]["outcome"] == "REFRESHED"
    assert codex["beta"]["outcome"] == "INSTALLED"
    assert [row["tool"] for row in result["results"]] == ["codex", "codex"]
    # The marketplace is not in config.toml here, so it is added before the plugins.
    assert cli["calls"] == [
        ["codex", "plugin", "marketplace", "add", "https://github.com/o/r.git"],
        ["codex", "plugin", "add", "alpha@house"],
        ["codex", "plugin", "add", "beta@house"],
    ]


def test_known_marketplace_is_updated_and_claude_installs_or_updates(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place(home, source, "claude", "alpha", text="old\n")
    (home / ".claude/plugins/known_marketplaces.json").write_text(json.dumps({"house": {}}))
    cli["installed"] = {"claude"}
    result = go(sp, home, source, "--apply")
    assert cli["calls"] == [
        ["claude", "plugin", "marketplace", "update", "house"],
        ["claude", "plugin", "update", "alpha@house", "--scope", "user"],
        ["claude", "plugin", "install", "beta@house", "--scope", "user"],
    ]
    # The fake commands changed nothing, so the second comparison catches it.
    assert result["outcome"] == "FAILED"
    claude = by(result, "claude")
    assert claude["alpha"]["note"].startswith("still STALE: the commands succeeded")
    assert claude["beta"]["note"].startswith("still MISSING")


def test_failed_command_is_reported_and_other_plugins_continue(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ("copilot",))
    for name in PLUGINS:
        place(home, source, "copilot", name, text="old\n")
    cli["installed"] = {"copilot"}

    def effect(command: list[str]) -> bool:
        if command[-1] == "alpha@house":
            return False
        if command[-1] == "beta@house":
            place(home, source, "copilot", "beta")
        return True

    cli["effect"] = effect
    result = go(sp, home, source, "--apply")
    assert result["outcome"] == "FAILED"
    copilot = by(result, "copilot")
    assert copilot["alpha"]["outcome"] == "FAILED"
    assert "copilot plugin install alpha@house: boom" in copilot["alpha"]["note"]
    assert copilot["beta"]["outcome"] == "REFRESHED"


def test_failed_prepare_stops_the_tool(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place(home, source, "copilot", "alpha", text="old\n")
    cli["installed"] = {"copilot"}
    cli["effect"] = lambda command: False
    result = go(sp, home, source, "--apply")
    assert len(cli["calls"]) == 1
    assert {row["outcome"] for row in by(result, "copilot").values()} == {"FAILED"}


def test_cursor_removes_then_readds_the_marketplace_once(
    sp: ModuleType, cli: CliState, home: Path, source: Path
) -> None:
    place_all(home, source, ("cursor",))
    place(home, source, "cursor", "alpha", text="old\n")
    cli["installed"] = {"cursor-agent", "cursor-dequarantine"}

    def effect(command: list[str]) -> bool:
        if "add" in command:
            place(home, source, "cursor", "alpha")
        return True

    cli["effect"] = effect
    result = go(sp, home, source, "--apply")
    assert cli["calls"] == [
        ["cursor-dequarantine"],
        ["cursor-agent", "plugin", "marketplace", "remove", "https://github.com/o/r"],
        [
            "cursor-agent",
            "plugin",
            "marketplace",
            "add",
            "https://github.com/o/r",
            "--git-ref",
            "main",
        ],
    ]
    assert by(result, "cursor")["alpha"]["outcome"] == "REFRESHED"
    assert result["outcome"] == "CHANGED"


def test_blocked_when_the_catalog_is_missing_or_lists_no_directory(
    sp: ModuleType, cli: CliState, home: Path, source: Path, tmp_path: Path
) -> None:
    assert go(sp, home, tmp_path / "nope")["outcome"] == "BLOCKED"
    shutil.rmtree(source / "plugins/beta")
    result = go(sp, home, source)
    assert result["outcome"] == "BLOCKED"
    assert "beta" in result["error"]
    assert result["results"] == []


# --- The shared enforcement hooks ------------------------------------------------


@pytest.fixture
def hooked(source: Path) -> Path:
    """The marketplace, with plugin alpha shipping two hook scripts and a config."""
    hooks = source / "plugins/alpha/hooks"
    hooks.mkdir()
    (hooks / "_utils.py").write_text("UTILS = 1\n")
    (hooks / "check-x.py").write_text("CHECK = 1\n")
    (hooks / "claude-code.json").write_text("{}")
    return source


def place_hooks(home: Path, source: Path) -> Path:
    """Copy alpha's hook scripts where the other CLIs run them from; return the directory."""
    target = home / ".agents/hooks"
    target.mkdir(parents=True, exist_ok=True)
    for path in (source / "plugins/alpha/hooks").glob("*.py"):
        shutil.copyfile(path, target / path.name)
    return target


def test_hooks_in_sync(sp: ModuleType, cli: CliState, home: Path, hooked: Path) -> None:
    place_all(home, hooked, ALL)
    place_hooks(home, hooked)
    result = go(sp, home, hooked, "--apply")
    assert result["outcome"] == "IN_SYNC"
    # only a plugin that ships hook scripts gets a line
    assert set(by(result, "hooks")) == {"alpha"}
    assert by(result, "hooks")["alpha"]["outcome"] == "IN_SYNC"


def test_hooks_dry_run_plans_the_copy_and_changes_nothing(
    sp: ModuleType, cli: CliState, home: Path, hooked: Path
) -> None:
    result = go(sp, home, hooked, "--tool", "hooks")
    assert result["outcome"] == "WOULD_CHANGE"
    row = by(result, "hooks")["alpha"]
    assert row["outcome"] == "WOULD_INSTALL"
    assert row["note"] == "would copy: _utils.py, check-x.py to ~/.agents/hooks"
    assert not (home / ".agents/hooks").exists()
    assert [r["tool"] for r in result["results"]] == ["hooks"]


def test_hooks_apply_installs_only_the_scripts(
    sp: ModuleType, cli: CliState, home: Path, hooked: Path
) -> None:
    result = go(sp, home, hooked, "--tool", "hooks", "--apply")
    assert result["outcome"] == "CHANGED"
    assert by(result, "hooks")["alpha"]["outcome"] == "INSTALLED"
    target = home / ".agents/hooks"
    assert sorted(path.name for path in target.iterdir()) == ["_utils.py", "check-x.py"]
    assert (target / "check-x.py").read_text() == "CHECK = 1\n"
    assert cli["calls"] == []


def test_hooks_apply_refreshes_stale_removes_dropped_and_keeps_subdirectories(
    sp: ModuleType, cli: CliState, home: Path, hooked: Path
) -> None:
    target = place_hooks(home, hooked)
    (target / "check-x.py").write_text("OLD = 1\n")
    (target / "check-dropped.py").write_text("GONE = 1\n")
    (target / "adapters").mkdir()
    (target / "adapters/gate.py").write_text("OURS = 1\n")

    plan = by(go(sp, home, hooked, "--tool", "hooks"), "hooks")["alpha"]
    assert plan["outcome"] == "WOULD_REFRESH"
    assert plan["note"].endswith("; would remove: check-dropped.py")
    assert (target / "check-dropped.py").exists()

    result = go(sp, home, hooked, "--tool", "hooks", "--apply")
    assert by(result, "hooks")["alpha"]["outcome"] == "REFRESHED"
    assert (target / "check-x.py").read_text() == "CHECK = 1\n"
    assert not (target / "check-dropped.py").exists()
    assert (target / "adapters/gate.py").read_text() == "OURS = 1\n"
    assert go(sp, home, hooked, "--tool", "hooks")["outcome"] == "IN_SYNC"


def test_hooks_copy_failure_is_reported(
    sp: ModuleType, cli: CliState, home: Path, hooked: Path
) -> None:
    (home / ".agents").mkdir()
    (home / ".agents/hooks").write_text("a file where the directory belongs")
    result = go(sp, home, hooked, "--tool", "hooks", "--apply")
    assert result["outcome"] == "FAILED"
    assert by(result, "hooks")["alpha"]["note"].startswith("still MISSING: ")


def test_limiting_to_a_cli_leaves_the_hooks_alone(
    sp: ModuleType, cli: CliState, home: Path, hooked: Path
) -> None:
    place_all(home, hooked, ("claude",))
    result = go(sp, home, hooked, "--tool", "claude", "--apply")
    assert by(result, "hooks") == {}
    assert not (home / ".agents/hooks").exists()


def test_outcome_precedence_and_exit_codes(sp: ModuleType) -> None:
    def rows(*outcomes: str) -> list[dict[str, str]]:
        return [{"outcome": outcome} for outcome in outcomes]

    assert sp.outcome_of(rows("IN_SYNC", "SKIPPED")) == "IN_SYNC"
    assert sp.outcome_of(rows("IN_SYNC", "WOULD_INSTALL")) == "WOULD_CHANGE"
    assert sp.outcome_of(rows("REFRESHED", "IN_SYNC")) == "CHANGED"
    assert sp.outcome_of(rows("INSTALLED", "FAILED")) == "FAILED"
    assert sp.EXIT_CODES["BLOCKED"] == 2
    assert sp.EXIT_CODES["FAILED"] == 1


def test_json_output_shape_and_render(
    sp: ModuleType,
    cli: CliState,
    home: Path,
    source: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    place_all(home, source, ALL)
    argv = ["x", "--source", str(source), "--home", str(home), "--repo", "o/r", "--json"]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exit_info:
        sp.main()
    assert exit_info.value.code == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"outcome", "marketplace", "commit", "results", "error"}
    assert set(data["results"][0]) == {"tool", "plugin", "outcome", "note"}
    text = sp.render(data)
    assert text.splitlines()[0] == "IN_SYNC"
    assert "house at c0ffeec0ffee" in text

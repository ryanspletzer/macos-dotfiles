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
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/sync-agent-plugins/scripts/sync_agent_plugins.py"
PLUGINS = ("alpha", "beta")
SHA = "c0ffee" * 6 + "c0ff"


@pytest.fixture(scope="module")
def sp():
    spec = importlib.util.spec_from_file_location("sync_agent_plugins", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolves annotations through sys.modules
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def source(tmp_path):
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
def home(tmp_path):
    path = tmp_path / "home"
    path.mkdir()
    return path


def copy_dir(home, tool, name):
    """Where each fake CLI keeps its copy of a plugin."""
    return {
        "claude": home / ".claude/plugins/cache/house" / name / "abc123",
        "copilot": home / ".copilot/installed-plugins/house" / name,
        "codex": home / ".codex/plugins/cache/house" / name / "local",
        "cursor": home / ".cursor/plugins/marketplaces/github.com/o/r" / SHA / "plugins" / name,
        "antigravity": home / ".gemini/config/plugins" / name,
    }[tool]


def place(home, source, tool, name, text=None):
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


def place_all(home, source, tools):
    for tool in tools:
        for name in PLUGINS:
            place(home, source, tool, name)


@pytest.fixture
def cli(sp, monkeypatch, home, source):
    """Fake the CLIs: record commands, and let chosen ones behave like an install."""
    state = {"installed": {"claude", "copilot", "codex", "cursor-agent", "agy"}, "calls": []}
    state["effect"] = lambda command: True

    def which(binary):
        return f"/bin/{binary}" if binary in state["installed"] else None

    def sh(command):
        if command[0] == "git":
            return True, SHA
        state["calls"].append(command)
        return (True, "") if state["effect"](command) else (False, "boom")

    monkeypatch.setattr(sp.shutil, "which", which)
    monkeypatch.setattr(sp, "sh", sh)
    return state


def go(sp, home, source, *extra):
    args = sp.parse_args(["--source", str(source), "--home", str(home), "--repo", "o/r", *extra])
    return sp.run(args)


def by(result, tool):
    return {row["plugin"]: row for row in result["results"] if row["tool"] == tool}


ALL = ("claude", "copilot", "codex", "cursor", "antigravity")


def test_everything_in_sync_runs_nothing(sp, cli, home, source):
    place_all(home, source, ALL)
    result = go(sp, home, source, "--apply")
    assert result["outcome"] == "IN_SYNC"
    assert result["marketplace"] == "house"
    assert result["commit"] == SHA
    assert {row["outcome"] for row in result["results"]} == {"IN_SYNC"}
    assert len(result["results"]) == len(ALL) * len(PLUGINS)
    assert cli["calls"] == []


def test_tool_leftovers_do_not_make_a_copy_stale(sp, cli, home, source):
    place_all(home, source, ALL)
    (copy_dir(home, "claude", "alpha") / ".in_use").write_text("")
    cache = copy_dir(home, "codex", "alpha") / "skills/alpha/__pycache__"
    cache.mkdir()
    (cache / "x.pyc").write_bytes(b"\0")
    assert go(sp, home, source)["outcome"] == "IN_SYNC"


def test_uninstalled_cli_is_skipped(sp, cli, home, source):
    place_all(home, source, ("claude",))
    cli["installed"] = {"claude"}
    result = go(sp, home, source, "--apply")
    assert result["outcome"] == "IN_SYNC"
    assert {row["outcome"] for row in by(result, "codex").values()} == {"SKIPPED"}
    assert cli["calls"] == []


def test_dry_run_plans_install_and_refresh_without_running(sp, cli, home, source):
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


def test_apply_refreshes_stale_and_installs_missing(sp, cli, home, source):
    place_all(home, source, ALL)
    place(home, source, "codex", "alpha", text="old\n")
    shutil.rmtree(copy_dir(home, "codex", "beta").parent)

    def effect(command):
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


def test_known_marketplace_is_updated_and_claude_installs_or_updates(sp, cli, home, source):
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


def test_failed_command_is_reported_and_other_plugins_continue(sp, cli, home, source):
    place_all(home, source, ("copilot",))
    for name in PLUGINS:
        place(home, source, "copilot", name, text="old\n")
    cli["installed"] = {"copilot"}

    def effect(command):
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


def test_failed_prepare_stops_the_tool(sp, cli, home, source):
    place(home, source, "copilot", "alpha", text="old\n")
    cli["installed"] = {"copilot"}
    cli["effect"] = lambda command: False
    result = go(sp, home, source, "--apply")
    assert len(cli["calls"]) == 1
    assert {row["outcome"] for row in by(result, "copilot").values()} == {"FAILED"}


def test_cursor_removes_then_readds_the_marketplace_once(sp, cli, home, source):
    place_all(home, source, ("cursor",))
    place(home, source, "cursor", "alpha", text="old\n")
    cli["installed"] = {"cursor-agent", "cursor-dequarantine"}

    def effect(command):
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


def test_blocked_when_the_catalog_is_missing_or_lists_no_directory(sp, cli, home, source, tmp_path):
    assert go(sp, home, tmp_path / "nope")["outcome"] == "BLOCKED"
    shutil.rmtree(source / "plugins/beta")
    result = go(sp, home, source)
    assert result["outcome"] == "BLOCKED"
    assert "beta" in result["error"]
    assert result["results"] == []


def test_outcome_precedence_and_exit_codes(sp):
    def rows(*outcomes):
        return [{"outcome": outcome} for outcome in outcomes]

    assert sp.outcome_of(rows("IN_SYNC", "SKIPPED")) == "IN_SYNC"
    assert sp.outcome_of(rows("IN_SYNC", "WOULD_INSTALL")) == "WOULD_CHANGE"
    assert sp.outcome_of(rows("REFRESHED", "IN_SYNC")) == "CHANGED"
    assert sp.outcome_of(rows("INSTALLED", "FAILED")) == "FAILED"
    assert sp.EXIT_CODES["BLOCKED"] == 2
    assert sp.EXIT_CODES["FAILED"] == 1


def test_json_output_shape_and_render(sp, cli, home, source, capsys, monkeypatch):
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

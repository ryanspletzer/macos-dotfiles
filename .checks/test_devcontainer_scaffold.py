"""Tests for the devcontainer skill's scripts.

Loads ~/.agents/skills/devcontainer/scripts/scaffold_devcontainer.py by path and
exercises devcontainer.json creation, the extensions.json edit, and the dry-run
and apply cycle inside tmp_path. Runs render-settings against a fake home to
check which plugin directories the container is told to load, and checks that
claude-box mounts the directory those paths point into. No network, no docker.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / ".agents/skills/devcontainer/scripts"
SCRIPT = SCRIPTS / "scaffold_devcontainer.py"
BOX_PLUGINS = "/opt/claude-box/plugins"
RC = "ms-vscode-remote.remote-containers"


@pytest.fixture(scope="module")
def sc() -> ModuleType:
    spec = importlib.util.spec_from_file_location("scaffold_devcontainer", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolves annotations through sys.modules
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "demo-repo"
    (root / ".git").mkdir(parents=True)
    return root


def write_extensions(root: Path, text: str) -> None:
    (root / ".vscode").mkdir(exist_ok=True)
    (root / ".vscode/extensions.json").write_text(text)


def go(sc: ModuleType, path: Path, apply: bool = False) -> dict[str, Any]:
    args = sc.parse_args(["--path", str(path), *(["--apply"] if apply else [])])
    return sc.run(args)


def snapshot(path: Path) -> dict[str, str]:
    return {str(p.relative_to(path)): p.read_text() for p in path.rglob("*") if p.is_file()}


def test_blocked_without_git_or_directory(sc: ModuleType, tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert go(sc, plain)["outcome"] == "BLOCKED"
    assert go(sc, tmp_path / "nope")["outcome"] == "BLOCKED"


def test_fresh_repo_creates_named_config_without_customizations(sc: ModuleType, repo: Path) -> None:
    result = go(sc, repo, apply=True)
    assert result["outcome"] == "CHANGED"
    config = json.loads((repo / ".devcontainer/devcontainer.json").read_text())
    assert config["name"] == "demo-repo"
    assert "customizations" not in config
    assert "image" in config
    assert not (repo / ".vscode").exists()
    assert any(".vscode/extensions.json" in n for n in result["notes"])


def test_extensions_merged_deduped_and_remote_containers_split(sc: ModuleType, repo: Path) -> None:
    write_extensions(
        repo,
        json.dumps({"recommendations": ["a.one", RC, "A.One", "b.two"], "unwanted": ["x.y"]}),
    )
    go(sc, repo, apply=True)
    text = (repo / ".devcontainer/devcontainer.json").read_text()
    assert text.endswith("}\n")
    config = json.loads(text)
    assert config["customizations"]["vscode"]["extensions"] == ["a.one", "b.two"]
    assert list(config)[-1] == "customizations"
    edited = json.loads((repo / ".vscode/extensions.json").read_text())
    assert edited["recommendations"] == ["a.one", RC, "A.One", "b.two"]
    assert edited["unwanted"] == ["x.y"]


def test_remote_containers_appended_when_missing(sc: ModuleType, repo: Path) -> None:
    write_extensions(repo, json.dumps({"recommendations": ["a.one"], "unwanted": ["x.y"]}))
    result = go(sc, repo, apply=True)
    edit = next(a for a in result["actions"] if a["path"] == ".vscode/extensions.json")
    assert edit["kind"] == "edit"
    edited = json.loads((repo / ".vscode/extensions.json").read_text())
    assert edited == {"recommendations": ["a.one", RC], "unwanted": ["x.y"]}
    assert (repo / ".vscode/extensions.json").read_text().endswith("}\n")


def test_remote_containers_check_is_case_insensitive(sc: ModuleType, repo: Path) -> None:
    write_extensions(repo, json.dumps({"recommendations": [RC.upper()]}))
    result = go(sc, repo)
    assert [a["path"] for a in result["actions"]] == [".devcontainer/devcontainer.json"]


def test_jsonc_extensions_left_alone_with_note(sc: ModuleType, repo: Path) -> None:
    jsonc = '{\n  // comment\n  "recommendations": ["a.one"]\n}\n'
    write_extensions(repo, jsonc)
    result = go(sc, repo, apply=True)
    assert (repo / ".vscode/extensions.json").read_text() == jsonc
    config = json.loads((repo / ".devcontainer/devcontainer.json").read_text())
    assert "customizations" not in config
    assert any("not strict JSON" in n for n in result["notes"])
    assert all(a["path"] != ".vscode/extensions.json" for a in result["actions"])


@pytest.mark.parametrize("name", [".devcontainer/devcontainer.json", ".devcontainer.json"])
def test_existing_config_left_byte_for_byte(sc: ModuleType, repo: Path, name: str) -> None:
    target = repo / name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(b'{"image": "x"}  \n')
    write_extensions(repo, json.dumps({"recommendations": [RC]}))
    before = snapshot(repo)
    result = go(sc, repo, apply=True)
    assert result["outcome"] == "IN_SYNC"
    assert result["actions"] == []
    assert any("left alone" in n for n in result["notes"])
    assert snapshot(repo) == before


def test_existing_config_still_gets_remote_containers(sc: ModuleType, repo: Path) -> None:
    (repo / ".devcontainer.json").write_text("{}\n")
    write_extensions(repo, json.dumps({"recommendations": ["a.one"]}))
    result = go(sc, repo, apply=True)
    assert result["outcome"] == "CHANGED"
    assert [a["path"] for a in result["actions"]] == [".vscode/extensions.json"]
    assert (repo / ".devcontainer.json").read_text() == "{}\n"


def test_dry_run_writes_nothing(sc: ModuleType, repo: Path) -> None:
    write_extensions(repo, json.dumps({"recommendations": ["a.one"]}))
    before = snapshot(repo)
    result = go(sc, repo)
    assert result["outcome"] == "WOULD_CHANGE"
    assert snapshot(repo) == before


def test_apply_twice_changed_then_in_sync(sc: ModuleType, repo: Path) -> None:
    write_extensions(repo, json.dumps({"recommendations": ["a.one"]}))
    assert go(sc, repo, apply=True)["outcome"] == "CHANGED"
    assert go(sc, repo, apply=True)["outcome"] == "IN_SYNC"


def test_exit_codes(sc: ModuleType) -> None:
    assert sc.EXIT_CODES["BLOCKED"] == 2
    assert sc.EXIT_CODES["FAILED"] == 1


def test_json_output_shape(
    sc: ModuleType, repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["scaffold_devcontainer.py", "--path", str(repo), "--json"])
    with pytest.raises(SystemExit) as exit_info:
        sc.main()
    assert exit_info.value.code == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"outcome", "path", "actions", "notes", "error"}
    assert data["outcome"] == "WOULD_CHANGE"
    assert data["actions"][0]["path"] == ".devcontainer/devcontainer.json"
    assert data["actions"][0]["kind"] == "create"
    assert set(data["actions"][0]) == {"path", "kind", "diff"}


def test_next_steps_printed_only_when_something_changes(sc: ModuleType, repo: Path) -> None:
    changed = sc.render(go(sc, repo), apply=False)
    assert "scripts/claude-box" in changed
    (repo / ".devcontainer.json").write_text("{}\n")
    assert "Next steps" not in sc.render(go(sc, repo), apply=False)


# --- render-settings and the plugin mount ------------------------------------


def render(
    home: Path,
    settings: Mapping[str, object],
    installed: Mapping[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """Run render-settings with HOME set to a fake home; return the rendered settings."""
    (home / ".claude/plugins").mkdir(parents=True, exist_ok=True)
    (home / ".claude/settings.json").write_text(json.dumps(settings))
    if installed is not None:
        (home / ".claude/plugins/installed_plugins.json").write_text(
            json.dumps({"version": 2, "plugins": installed})
        )
    subprocess.run(
        [str(SCRIPTS / "render-settings")], check=True, env={**os.environ, "HOME": str(home)}
    )
    return json.loads((home / ".cache/claude-box/settings.json").read_text())


def install(
    home: Path, marketplace: str, name: str, version: str, scope: str = "user"
) -> list[dict[str, str]]:
    path = home / ".claude/plugins/cache" / marketplace / name / version
    return [{"scope": scope, "installPath": str(path), "version": version}]


needs_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="jq not installed")


@needs_jq
def test_render_settings_names_enabled_house_plugins_only(tmp_path: Path) -> None:
    settings = {
        "env": {"DISABLE_AUTOUPDATER": "1"},
        "enabledPlugins": {
            "pr-flow@ryanspletzer": True,
            "house-baseline@ryanspletzer": True,
            "dep-hygiene@ryanspletzer": False,
            "missing@ryanspletzer": True,
            "elsewhere@ryanspletzer": True,
            "security-guidance@claude-plugins-official": True,
        },
        "extraKnownMarketplaces": {"ryanspletzer": {"source": {"source": "github", "repo": "x/y"}}},
        "statusLine": {"type": "command", "command": "oh-my-posh"},
    }
    installed = {
        "pr-flow@ryanspletzer": install(tmp_path, "ryanspletzer", "pr-flow", "aaa111"),
        "house-baseline@ryanspletzer": install(
            tmp_path, "ryanspletzer", "house-baseline", "bbb222"
        ),
        "dep-hygiene@ryanspletzer": install(tmp_path, "ryanspletzer", "dep-hygiene", "ccc333"),
        "elsewhere@ryanspletzer": [
            {"scope": "user", "installPath": "/somewhere/else", "version": "1"}
        ],
        "security-guidance@claude-plugins-official": install(
            tmp_path, "claude-plugins-official", "security-guidance", "ddd444"
        ),
    }
    rendered = render(tmp_path, settings, installed)
    assert rendered["env"] == {
        "DISABLE_AUTOUPDATER": "1",
        "CLAUDE_CODE_PLUGIN_DIRS": ":".join(
            [f"{BOX_PLUGINS}/pr-flow/aaa111", f"{BOX_PLUGINS}/house-baseline/bbb222"]
        ),
    }
    assert "enabledPlugins" not in rendered
    assert "extraKnownMarketplaces" not in rendered
    assert "statusLine" not in rendered


@needs_jq
def test_render_settings_without_plugins_sets_no_plugin_dirs(tmp_path: Path) -> None:
    rendered = render(
        tmp_path, {"env": {"A": "b"}, "enabledPlugins": {"pr-flow@ryanspletzer": True}}
    )
    assert rendered["env"] == {"A": "b"}
    assert not render(tmp_path, {"theme": "dark"}, installed={}).get("env")


def test_claude_box_mounts_what_render_settings_points_into() -> None:
    def constants(name: str) -> dict[str, str]:
        text = (SCRIPTS / name).read_text()
        pattern = r'^readonly (HOST_PLUGINS|BOX_PLUGINS)="([^"]+)"'
        return dict(re.findall(pattern, text, re.MULTILINE))

    box = constants("claude-box")
    assert box == {
        "HOST_PLUGINS": "$HOME/.claude/plugins/cache/ryanspletzer",
        "BOX_PLUGINS": BOX_PLUGINS,
    }
    rendered = constants("render-settings")
    assert rendered["BOX_PLUGINS"] == BOX_PLUGINS
    assert rendered["HOST_PLUGINS"] == "$HOME/.claude/plugins/cache/$MARKETPLACE"
    text = (SCRIPTS / "claude-box").read_text()
    assert "source=\\($plugins_src),target=\\($plugins_dst),type=bind,readonly" in text

"""Tests for the devcontainer skill's launcher scripts.

Runs render-settings against a fake home to check which plugin directories the
container is told to load, and checks that claude-box mounts the directory
those paths point into. Also checks the launcher's fallback config against the
template the house-baseline plugin scaffolds from, when the marketplace is
cloned beside this repo. No network, no docker.
"""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / ".agents/skills/devcontainer"
SCRIPTS = SKILL / "scripts"
BOX_PLUGINS = "/opt/claude-box/plugins"
# The template `repo-baseline` scaffolds a committed config from; the launcher's
# fallback is a copy of it, so both start a session in the same container.
MARKETPLACE_TEMPLATE = (
    REPO / "git/agent-plugins/plugins/house-baseline/skills/repo-baseline/assets/devcontainer.json"
)


def test_the_fallback_config_matches_the_marketplace_template() -> None:
    if not MARKETPLACE_TEMPLATE.is_file():
        pytest.skip("agent-plugins is not cloned under ~/git")
    fallback = (SKILL / "assets/devcontainer.json").read_text(encoding="utf-8")
    assert fallback == MARKETPLACE_TEMPLATE.read_text(encoding="utf-8")


def test_the_scaffold_lives_in_the_marketplace_only() -> None:
    assert not (SCRIPTS / "scaffold_devcontainer.py").exists()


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

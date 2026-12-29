"""Drift tests for the dotfiles-reference skill.

The skill's reference files list things that also live in config:
hook scripts, enabled plugins, recommended extensions, PowerShell
functions, tmux plugins. These tests assert each list matches the
tracked source of truth, so a config change that skips the reference
fails here. Only git-tracked files are read, so the tests also pass on
a fresh clone in CI.

Not covered, and why:

- LazyVim extras: they live in `lazyvim.json`, which is gitignored
- shared shell aliases: not detectable reliably across four dialects
"""

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

SKILL = REPO / ".agents/skills/dotfiles-reference"
REFS = SKILL / "references"


def ref_text(name: str) -> str:
    return (REFS / name).read_text()


def bullet(text: str, label: str) -> str:
    """Return the text of the bullet that starts with `- **label**`."""
    match = re.search(
        rf"^- \*\*{re.escape(label)}\*\*(.*?)(?=^- |^\S|\Z)",
        text,
        re.DOTALL | re.MULTILINE,
    )
    assert match, f"no bullet starting with **{label}**"
    return " ".join(match.group(1).split())


def test_index_links_every_reference_file() -> None:
    index = (SKILL / "SKILL.md").read_text()
    linked = set(re.findall(r"`(references/[\w./-]+\.md)`", index))
    on_disk = {f"references/{p.name}" for p in REFS.glob("*.md")}
    assert linked, "SKILL.md links no reference files"
    assert linked == on_disk, (
        f"unlinked: {sorted(on_disk - linked)}; missing: {sorted(linked - on_disk)}"
    )


def test_hook_inventory_matches_hooks_dir() -> None:
    text = ref_text("agent-clis.md")
    start = text.index("- `.agents/hooks/`")
    end = text.index("- `.agents/skills/`")
    named = set(re.findall(r"`((?:adapters/)?[\w-]+\.py)`", text[start:end]))
    hooks = REPO / ".agents/hooks"
    on_disk = {p.name for p in hooks.glob("*.py")}
    on_disk |= {f"adapters/{p.name}" for p in (hooks / "adapters").glob("*.py")}
    assert named == on_disk, (
        f"undocumented: {sorted(on_disk - named)}; nonexistent: {sorted(named - on_disk)}"
    )


def test_enabled_plugins_match_settings() -> None:
    settings = json.loads((REPO / ".claude/settings.json").read_text())
    enabled = {key.split("@")[0] for key, on in settings["enabledPlugins"].items() if on}
    listed = {
        name.strip()
        for name in bullet(ref_text("claude-code.md"), "Plugins enabled").lstrip(":").split(",")
    }
    assert listed == enabled, (
        f"unlisted: {sorted(enabled - listed)}; stale: {sorted(listed - enabled)}"
    )


def test_extension_count_matches_recommendations() -> None:
    recommendations = json.loads((REPO / ".vscode/extensions.json").read_text())["recommendations"]
    match = re.search(r"Recommendations for the (\d+) extensions", ref_text("editors.md"))
    assert match, "editors.md has no 'Recommendations for the N extensions' sentence"
    assert int(match.group(1)) == len(recommendations)


def test_powershell_functions_exist() -> None:
    module = (REPO / ".config/powershell/Modules/Profile/1.0.0/Profile.psm1").read_text()
    defined = set(re.findall(r"^function (?:global:)?([\w-]+)", module, re.MULTILINE))
    listed = set(re.findall(r"`([A-Z][a-z]+-\w+)`", ref_text("powershell.md")))
    assert listed, "powershell.md lists no functions"
    assert listed <= defined, f"not in Profile.psm1: {sorted(listed - defined)}"


def test_tmux_plugins_match_tmux_conf() -> None:
    conf = (REPO / ".tmux.conf").read_text()
    declared = {
        name
        for name in re.findall(r"^set -g @plugin '[^/']+/([^']+)'", conf, re.MULTILINE)
        if name != "tpm"
    }
    listed = set(re.findall(r"`([\w.-]+)`", bullet(ref_text("editors.md"), "Plugins")))
    assert listed == declared, (
        f"unlisted: {sorted(declared - listed)}; stale: {sorted(listed - declared)}"
    )

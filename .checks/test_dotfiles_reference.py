"""Drift tests for the dotfiles-reference skill.

The skill's reference files explain what the config files do not say
themselves, and name a few things that live elsewhere in the repo:
the hook adapters and some PowerShell functions. These tests assert
those names exist, and that the index links every reference file.
Only git-tracked files are read, so the tests also pass on a fresh
clone in CI.

Lists that only copied a config file (enabled plugins, tmux plugins,
the extension count, LazyVim extras) were removed from the references,
so nothing checks them: the config file is the one place they live.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

SKILL = REPO / ".agents/skills/dotfiles-reference"
REFS = SKILL / "references"


def ref_text(name: str) -> str:
    return (REFS / name).read_text()


def test_index_links_every_reference_file() -> None:
    index = (SKILL / "SKILL.md").read_text()
    linked = set(re.findall(r"`(references/[\w./-]+\.md)`", index))
    on_disk = {f"references/{p.name}" for p in REFS.glob("*.md")}
    assert linked, "SKILL.md links no reference files"
    assert linked == on_disk, (
        f"unlinked: {sorted(on_disk - linked)}; missing: {sorted(linked - on_disk)}"
    )


def test_hook_adapters_match_adapters_dir() -> None:
    named = set(re.findall(r"`adapters/([\w-]+\.py)`", ref_text("agent-clis.md")))
    on_disk = {p.name for p in (REPO / ".agents/hooks/adapters").glob("*.py")}
    assert named == on_disk, (
        f"undocumented: {sorted(on_disk - named)}; nonexistent: {sorted(named - on_disk)}"
    )


def test_powershell_functions_exist() -> None:
    module = (REPO / ".config/powershell/Modules/Profile/1.0.0/Profile.psm1").read_text()
    defined = set(re.findall(r"^function (?:global:)?([\w-]+)", module, re.MULTILINE))
    listed = set(re.findall(r"`([A-Z][a-z]+-\w+)`", ref_text("powershell.md")))
    assert listed, "powershell.md lists no functions"
    assert listed <= defined, f"not in Profile.psm1: {sorted(listed - defined)}"

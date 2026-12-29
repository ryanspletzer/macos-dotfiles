"""Cross-tool agent-CLI wiring consistency.

~/.agents/AGENTS.md is the tool-neutral instruction core, ~/AGENTS.md
holds home-repo notes only, ~/.agents holds the shared enforcement hooks
and skills, and .claude/.codex/.cursor/.copilot/.gemini wire them per
tool. These tests assert the wiring points at files that
exist and that the tools stay in sync where they are meant to:

- every ~/.agents/hooks/*.py referenced by a tool's hook config exists
- Claude Code wires none of them: it loads the enforcement hooks from the
  house-baseline plugin, and wiring them here too would run each one twice
- the enforcement hooks in ~/.agents/hooks, which Codex, Cursor, and
  Antigravity run, are byte-for-byte copies of the plugin's
- every shared skill in ~/.agents/skills has a SKILL.md and a per-skill
  symlink in the Claude and Codex skill dirs that resolves to it
- the Cursor and Antigravity skill dirs are whole-directory symlinks to
  ~/.agents/skills (those tools keep no tool-managed extras there)
- @~/path references in tracked instruction files resolve
- the per-tool global instruction symlinks resolve to ~/.agents/AGENTS.md
- no CLAUDE.md sits at the repo root or in ~/git, so Claude Code
  (2.1.277+) reads AGENTS.md natively in ~ and every session beneath it
"""

import json
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

HOOK_CONFIGS = [
    ".codex/hooks.json",
    ".cursor/hooks.json",
]

SHARED_SKILLS = ".agents/skills"

# Claude Code and Codex keep tool-managed extras beside the shared skills
# (Claude: synced; Codex: .system), so they get one symlink
# per skill. Cursor and Antigravity hold nothing else, so their skills
# dir is a single symlink to the shared tree.
PER_SKILL_LINK_DIRS = [".claude/skills", ".codex/skills"]
WHOLE_DIR_LINKS = [".cursor/skills", ".gemini/config/skills"]


def shared_skills() -> list[str]:
    return sorted(p.name for p in (REPO / SHARED_SKILLS).iterdir() if p.is_dir())


# Claude/Codex reference shared hooks as ~/.agents/...; Cursor's
# hooks.json uses ../.agents/... relative to its ~/.cursor location.
# Both resolve to .agents/... under the repo root.
HOOK_REF = re.compile(r"(?:~|\.\.)/(\.agents/hooks/[\w./-]+\.py)")


def tracked(pattern: str) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "--", pattern],
        capture_output=True,
        text=True,
        timeout=10,
    )
    return proc.stdout.splitlines()


def hook_refs(config: str) -> set[str]:
    return set(HOOK_REF.findall((REPO / config).read_text()))


@pytest.mark.parametrize("config", HOOK_CONFIGS)
def test_referenced_hook_scripts_exist(config: str) -> None:
    refs = hook_refs(config)
    assert refs, f"no ~/.agents/hooks references found in {config}"
    missing = sorted(ref for ref in refs if not (REPO / ref).is_file())
    assert missing == [], f"{config} references missing scripts: {missing}"


def test_claude_wires_no_shared_hooks() -> None:
    assert hook_refs(".claude/settings.json") == set()


PLUGIN_HOOKS = ["_utils.py", *sorted(p.name for p in (REPO / ".agents/hooks").glob("check-*.py"))]


def installed_plugin_hooks() -> Path | None:
    """The hooks directory of the house-baseline plugin Claude Code has installed."""
    record = Path.home() / ".claude/plugins/installed_plugins.json"
    try:
        installs = json.loads(record.read_text())["plugins"]["house-baseline@ryanspletzer"]
    except (OSError, ValueError, KeyError):
        return None
    for install in installs:
        hooks = Path(install.get("installPath", "")) / "hooks"
        if hooks.is_dir():
            return hooks
    return None


@pytest.mark.parametrize("name", PLUGIN_HOOKS)
def test_enforcement_hook_matches_the_plugin_copy(name: str) -> None:
    plugin_hooks = installed_plugin_hooks()
    if plugin_hooks is None:
        pytest.skip("house-baseline plugin with hooks is not installed here")
    ours = (REPO / ".agents/hooks" / name).read_bytes()
    assert ours == (plugin_hooks / name).read_bytes(), (
        f"{name} differs from the house-baseline plugin; change it in agent-plugins, then copy it"
    )


def test_codex_wires_every_enforcement_hook() -> None:
    wired = {Path(ref).name for ref in hook_refs(".codex/hooks.json")}
    assert wired == set(PLUGIN_HOOKS) - {"_utils.py"}


@pytest.mark.parametrize("skill", shared_skills())
def test_shared_skill_has_skill_md(skill: str) -> None:
    assert (REPO / SHARED_SKILLS / skill / "SKILL.md").is_file()


@pytest.mark.parametrize("link_dir", PER_SKILL_LINK_DIRS)
@pytest.mark.parametrize("skill", shared_skills())
def test_skill_symlink_resolves_to_canonical(link_dir: str, skill: str) -> None:
    path = REPO / link_dir / skill
    assert path.is_symlink(), f"{link_dir}/{skill} is not a symlink"
    assert path.resolve() == (REPO / SHARED_SKILLS / skill).resolve()
    assert (path / "SKILL.md").is_file()


@pytest.mark.parametrize("link", WHOLE_DIR_LINKS)
def test_skills_dir_symlink_resolves_to_shared_tree(link: str) -> None:
    path = REPO / link
    assert path.is_symlink(), f"{link} is not a symlink"
    assert path.resolve() == (REPO / SHARED_SKILLS).resolve()
    assert sorted(p.name for p in path.iterdir() if p.is_dir()) == shared_skills()


def test_at_references_resolve() -> None:
    # ~ is this repo's root, so resolve against REPO rather than the
    # running user's home -- in CI the checkout is not the home dir
    broken = []
    for md in tracked("*.md"):
        text = (REPO / md).read_text()
        for ref in re.findall(r"@~/([\w./-]+)", text):
            if not (REPO / ref).exists():
                broken.append(f"{md} -> @~/{ref}")
    assert broken == []


INSTRUCTION_SYMLINKS = [
    ".codex/AGENTS.md",
    ".gemini/GEMINI.md",
    ".copilot/copilot-instructions.md",
]


@pytest.mark.parametrize("link", INSTRUCTION_SYMLINKS)
def test_instruction_symlink_resolves_to_global_core(link: str) -> None:
    path = REPO / link
    assert path.is_symlink(), f"{link} is not a symlink"
    assert path.resolve() == (REPO / ".agents/AGENTS.md").resolve()


@pytest.mark.parametrize(
    "name",
    ["CLAUDE.md", "CLAUDE.local.md", "git/CLAUDE.md", "git/CLAUDE.local.md"],
)
def test_no_root_claude_md(name: str) -> None:
    # Claude Code reads AGENTS.md only when no CLAUDE.md variant exists in
    # the working directory or above it; one at the ~ or ~/git level would
    # silently disable native AGENTS.md loading for every session beneath
    # it. ~/.claude/CLAUDE.md (user scope)
    # is exempt from that check and is expected to stay.
    assert not (REPO / name).exists(), f"{name} blocks native AGENTS.md loading"

"""The shell-gate adapters run every enforcement hook beside them.

The adapters used to name the hooks they run, so a hook the plugin added
reached Claude Code and Codex but not Cursor or Antigravity. Each adapter
now runs every check-*.py in the directory above it. These tests copy an
adapter into a scratch hooks directory, so they hold whatever hooks are
synced on this machine.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from _harness import HOOKS_DIR

DENYING_HOOK = 'import sys\n\nprint("blocked by {name}", file=sys.stderr)\nsys.exit(2)\n'
ALLOWING_HOOK = "import sys\n\nsys.exit(0)\n"

# adapter, a payload carrying one shell command, the key that holds the deny decision
ADAPTERS = [
    ("cursor-shell-gate.py", {"command": "ls"}, "permission"),
    (
        "antigravity-shell-gate.py",
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}},
        "decision",
    ),
]


def run_adapter(
    tmp_path: Path, adapter: str, payload: dict[str, object], hooks: dict[str, str]
) -> dict[str, str]:
    """Run a copy of the adapter with only the given hook scripts beside it."""
    adapters = tmp_path / "adapters"
    adapters.mkdir()
    shutil.copy(HOOKS_DIR / "adapters" / adapter, adapters / adapter)
    for name, source in hooks.items():
        (tmp_path / name).write_text(source)
    proc = subprocess.run(
        [sys.executable, str(adapters / adapter)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        env={"PATH": ""},  # no afplay, so a deny stays silent
        check=False,
    )
    assert proc.returncode == 0
    return json.loads(proc.stdout)


@pytest.mark.parametrize("adapter,payload,key", ADAPTERS)
def test_adapter_runs_a_hook_it_was_never_told_about(
    tmp_path: Path, adapter: str, payload: dict[str, object], key: str
) -> None:
    hooks = {"check-brand-new.py": DENYING_HOOK.format(name="check-brand-new")}
    out = run_adapter(tmp_path, adapter, payload, hooks)
    assert out[key] == "deny"
    assert "blocked by check-brand-new" in json.dumps(out)


@pytest.mark.parametrize("adapter,payload,key", ADAPTERS)
def test_adapter_runs_only_check_scripts(
    tmp_path: Path, adapter: str, payload: dict[str, object], key: str
) -> None:
    hooks = {
        "_utils.py": DENYING_HOOK.format(name="_utils"),
        "helper.py": DENYING_HOOK.format(name="helper"),
        "check-notes.txt": "not a script",
        "check-fine.py": ALLOWING_HOOK,
    }
    assert run_adapter(tmp_path, adapter, payload, hooks) == {}


@pytest.mark.parametrize("adapter,payload,key", ADAPTERS)
def test_adapter_defers_when_no_hooks_are_synced(
    tmp_path: Path, adapter: str, payload: dict[str, object], key: str
) -> None:
    assert run_adapter(tmp_path, adapter, payload, {}) == {}

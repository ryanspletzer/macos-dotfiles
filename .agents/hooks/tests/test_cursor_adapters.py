"""Tests for the Cursor CLI adapters in adapters/.

The adapters bridge Cursor's hook dialect to the shared Claude/Codex
schema scripts, so these tests exercise the translation in both
directions: Cursor-shaped stdin in, Cursor-shaped decisions out.

The shell gate plays a deny sound via afplay; tests pass an empty
PATH so the lookup fails silently (the adapter catches it) while the
inner hook subprocesses still run via the absolute sys.executable.
"""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from _harness import run_hook

GATE = "adapters/cursor-shell-gate.py"
CONTEXT = "adapters/cursor-session-context.py"

MUTED = {"PATH": ""}


def output(proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    assert proc.returncode == 0
    return json.loads(proc.stdout)


# --- cursor-shell-gate: beforeShellExecution -------------------------------

DENIED = [
    ("pip install requests", "uv pip install"),
    ("pipx run black .", "uvx"),
    ("python -m venv .venv", "uv venv"),
    ("timeout 30 pytest -x", "uv run pytest"),
    ("uvx ruff check .", "--exclude-newer"),
    # a blocker fires on the chain even though approve-variants would
    # also reject it; deny wins over defer
    ("pip install requests && git status", "uv pip install"),
]

ALLOWED = [
    "git status",
    "ls -la && pwd",
    "command -v shellcheck",
]

DEFERRED = [
    "rm -rf /tmp/x",
    "sudo ls",
    "echo $(whoami)",
]


@pytest.mark.parametrize("command,hint", DENIED)
def test_gate_denies_blocked_commands(command: str, hint: str) -> None:
    out = output(run_hook(GATE, {"command": command}, env=MUTED))
    assert out["permission"] == "deny"
    assert hint in out["user_message"]
    assert hint in out["agent_message"]


@pytest.mark.parametrize("command", ALLOWED)
def test_gate_allows_safe_commands(command: str) -> None:
    out = output(run_hook(GATE, {"command": command}, env=MUTED))
    assert out["permission"] == "allow"
    assert out["agent_message"]


@pytest.mark.parametrize("command", DEFERRED)
def test_gate_defers_everything_else(command: str) -> None:
    out = output(run_hook(GATE, {"command": command}, env=MUTED))
    assert out == {}


def test_gate_defers_on_empty_command() -> None:
    assert output(run_hook(GATE, {"command": ""}, env=MUTED)) == {}


def test_gate_defers_on_malformed_json() -> None:
    assert output(run_hook(GATE, "not json", env=MUTED)) == {}


# --- cursor-session-context: sessionStart -----------------------------------


def test_context_injects_agents_md(tmp_path: Path) -> None:
    (tmp_path / ".agents").mkdir()
    (tmp_path / ".agents" / "AGENTS.md").write_text("# Test Instructions\n\nBe excellent.\n")
    out = output(run_hook(CONTEXT, {}, env={"HOME": str(tmp_path)}))
    assert out["additional_context"] == "# Test Instructions\n\nBe excellent."


def test_context_empty_when_agents_md_missing(tmp_path: Path) -> None:
    out = output(run_hook(CONTEXT, {}, env={"HOME": str(tmp_path)}))
    assert out == {}

#!/usr/bin/env python3
"""Cursor CLI beforeShellExecution adapter for the shared enforcement hooks.

Bridges Cursor's hook dialect to the Claude/Codex-schema scripts in
~/.agents/hooks/: runs the uv/pip blockers against the incoming shell command.

Stdin (Cursor beforeShellExecution): {"command": "...", ...}
Stdout: {"permission": "deny", ...} when a blocker fires,
        {} to defer to Cursor's normal permission flow.

Registered in ~/.cursor/hooks.json (user hooks run from ~/.cursor/):

    {"beforeShellExecution": [
        {"command": "python3 ../.agents/hooks/adapters/cursor-shell-gate.py"}
    ]}
"""

import json
import os
import subprocess
import sys

HOOKS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Every enforcement hook beside this directory, so one the plugin adds runs here
# without an edit. sync-agent-plugins copies them in from the house-baseline plugin.
BLOCKERS = sorted(n for n in os.listdir(HOOKS_DIR) if n.startswith("check-") and n.endswith(".py"))
DENY_SOUND = "/System/Library/Sounds/Pop.aiff"

try:
    data = json.load(sys.stdin)
except Exception:
    print("{}")
    sys.exit(0)

cmd = data.get("command", "")
if not cmd:
    print("{}")
    sys.exit(0)

payload = json.dumps(
    {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": cmd},
        "cwd": data.get("cwd"),
    }
)


def run_hook(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, os.path.join(HOOKS_DIR, script)],
        input=payload,
        capture_output=True,
        text=True,
    )


for name in BLOCKERS:
    proc = run_hook(name)
    if proc.returncode == 2:
        msg = proc.stderr.strip()
        try:
            subprocess.Popen(
                ["afplay", "-v", "0.35", DENY_SOUND],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        print(json.dumps({"permission": "deny", "user_message": msg, "agent_message": msg}))
        sys.exit(0)

print("{}")

#!/usr/bin/env python3
"""Antigravity CLI PreToolUse adapter for the shared enforcement hooks.

Bridges Antigravity's hook dialect to the Claude/Codex-schema scripts in
~/.agents/hooks/: runs the uv/pip blockers against the incoming shell command.

Stdin (Antigravity PreToolUse):
    {"toolCall": {"name": "run_command",
                  "args": {"CommandLine": "...", "Cwd": "..."}}, ...}
Stdout: {"decision": "deny", "reason": "..."} when a blocker fires,
        {} to defer to Antigravity's normal permission flow.

Registered in ~/.gemini/config/hooks.json (hooks run from the directory
containing hooks.json, i.e. ~/.gemini/config/):

    {"uv-pip-enforcement": {"PreToolUse": [
        {"matcher": "run_command", "hooks": [{"type": "command",
         "command": "python3 ../../.agents/hooks/adapters/antigravity-shell-gate.py"}]}
    ]}}
"""

import json
import os
import subprocess
import sys
from pathlib import Path

# normpath(absolute()) is abspath: it folds the ".." in the registered command
# without resolving symlinks.
HOOKS_DIR = Path(os.path.normpath(Path(__file__).absolute())).parent.parent
# Every enforcement hook beside this directory, so one the plugin adds runs here
# without an edit. sync-agent-plugins copies them in from the house-baseline plugin.
BLOCKERS = sorted(
    p.name for p in HOOKS_DIR.iterdir() if p.name.startswith("check-") and p.name.endswith(".py")
)
DENY_SOUND = "/System/Library/Sounds/Basso.aiff"

try:
    data = json.load(sys.stdin)
except Exception:
    print("{}")
    sys.exit(0)

tool_call = data.get("toolCall", {})
if tool_call.get("name") != "run_command":
    print("{}")
    sys.exit(0)

cmd = tool_call.get("args", {}).get("CommandLine", "")
if not cmd:
    print("{}")
    sys.exit(0)

payload = json.dumps(
    {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": cmd},
        "cwd": tool_call.get("args", {}).get("Cwd"),
    }
)


def run_hook(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOKS_DIR / script)],
        input=payload,
        capture_output=True,
        text=True,
        check=False,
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
        print(json.dumps({"decision": "deny", "reason": msg}))
        sys.exit(0)

print("{}")

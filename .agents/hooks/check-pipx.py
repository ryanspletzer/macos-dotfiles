#!/usr/bin/env python3
"""Enforce using 'uvx' / 'uv tool install' instead of 'pipx'."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _utils import program, simple_commands, strip_quoted_content

HINTS = {
    "run": "Use 'uvx' instead of 'pipx run'",
    "install": "Use 'uv tool install' instead of 'pipx install'",
}

data = json.load(sys.stdin)
if data.get("tool_name") != "Bash":
    sys.exit(0)

command = strip_quoted_content(data.get("tool_input", {}).get("command", ""))

for tokens in simple_commands(command):
    # a bare `pipx`, as in `command -v pipx`, runs nothing
    if program(tokens) == "pipx" and len(tokens) > 1:
        print(HINTS.get(tokens[1], "Use 'uvx' or 'uv tool' instead of 'pipx'"), file=sys.stderr)
        sys.exit(2)

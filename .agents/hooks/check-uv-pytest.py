#!/usr/bin/env python3
"""Enforce using 'uv run pytest' instead of bare 'pytest'."""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _utils import strip_quoted_content

# (?<![\w./-]) so filenames like check-uv-pytest.py or paths ending in
# /pytest don't count as invoking the bare pytest command
PYTEST = re.compile(r"(?<![\w./-])pytest\b")

# One simple command per segment, so an exemption covers only its own command
SEGMENT = re.compile(r"&&|\|\||[;|\n]")

# uv commands that take pytest as a package name rather than running it,
# such as 'uv add --dev pytest'; leading VAR=value assignments are allowed
PACKAGE_COMMAND = re.compile(r"\s*(?:\w+=\S*\s+)*uv\s+(?:add|remove|pip|lock|sync|tree|export)\b")


def invokes_bare_pytest(cmd: str) -> bool:
    if "uv run" in cmd:
        return False
    return any(
        PYTEST.search(segment) and not PACKAGE_COMMAND.match(segment)
        for segment in SEGMENT.split(cmd)
    )


data = json.load(sys.stdin)
cmd = data.get("tool_input", {}).get("command", "")

if invokes_bare_pytest(strip_quoted_content(cmd)):
    print("Use 'uv run pytest' instead of bare 'pytest'", file=sys.stderr)
    sys.exit(2)

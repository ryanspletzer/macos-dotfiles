#!/usr/bin/env python3
"""Enforce using 'uv pip install' / 'uv add' or 'uv tool install' instead of bare 'pip install'."""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _utils import program, simple_commands, strip_quoted_content, under_uv_run

PIP = re.compile(r"pip3?(?:\.\d+)?")
PYTHON = re.compile(r"python3?(?:\.\d+)?")
RUNNER = re.compile(f"{PIP.pattern}|{PYTHON.pattern}")


def installs_with_pip(tokens: list[str]) -> bool:
    """Whether a simple command runs pip install, directly or as python -m pip."""
    tokens = under_uv_run(tokens, RUNNER)
    if not tokens:
        return False
    name, rest = program(tokens), tokens[1:]
    if PYTHON.fullmatch(name):
        if "-m" not in rest:
            return False
        rest = rest[rest.index("-m") + 1 :]
        if not rest or rest[0] != "pip":
            return False
        rest = rest[1:]
    elif not PIP.fullmatch(name):
        return False
    return "install" in rest


data = json.load(sys.stdin)
if data.get("tool_name") != "Bash":
    sys.exit(0)

command = strip_quoted_content(data.get("tool_input", {}).get("command", ""))

if any(installs_with_pip(tokens) for tokens in simple_commands(command)):
    print(
        "Use 'uv pip install' (in a venv), 'uv add' (for project deps), "
        "or 'uv tool install' (for CLI tools) instead of bare 'pip install'",
        file=sys.stderr,
    )
    sys.exit(2)

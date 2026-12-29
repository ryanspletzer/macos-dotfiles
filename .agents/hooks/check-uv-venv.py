#!/usr/bin/env python3
"""Enforce using 'uv venv' instead of 'python -m venv' or 'virtualenv'."""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _utils import program, simple_commands, strip_quoted_content, under_uv_run

PYTHON = re.compile(r"python3?(?:\.\d+)?")
RUNNER = re.compile(f"{PYTHON.pattern}|virtualenv")


def creates_venv(tokens: list[str]) -> bool:
    """Whether a simple command runs python -m venv or virtualenv."""
    tokens = under_uv_run(tokens, RUNNER)
    if not tokens:
        return False
    name, rest = program(tokens), tokens[1:]
    if name == "virtualenv":
        # a bare `virtualenv`, as in `command -v virtualenv`, creates nothing
        return bool(rest)
    if PYTHON.fullmatch(name) and "-m" in rest:
        module = rest[rest.index("-m") + 1 :]
        return module[:1] == ["venv"]
    return False


data = json.load(sys.stdin)
if data.get("tool_name") != "Bash":
    sys.exit(0)

command = strip_quoted_content(data.get("tool_input", {}).get("command", ""))

if any(creates_venv(tokens) for tokens in simple_commands(command)):
    print("Use 'uv venv' instead of 'python -m venv' or 'virtualenv'", file=sys.stderr)
    sys.exit(2)

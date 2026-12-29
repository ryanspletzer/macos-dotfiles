#!/usr/bin/env python3
"""Enforce using 'uv run pytest' instead of bare 'pytest'."""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _utils import simple_commands, strip_quoted_content

PYTHON = re.compile(r"python3?(?:\.\d+)?")


def runs_bare_pytest(tokens: list[str]) -> bool:
    """Whether a simple command runs pytest from PATH, directly or as python -m pytest.

    A path such as .venv/bin/pytest names an environment, so it is not bare;
    neither is anything under `uv run`, whose program is uv.
    """
    name, rest = tokens[0], tokens[1:]
    if name == "pytest":
        return True
    if PYTHON.fullmatch(name) and "-m" in rest:
        return rest[rest.index("-m") + 1 :][:1] == ["pytest"]
    return False


data = json.load(sys.stdin)
command = strip_quoted_content(data.get("tool_input", {}).get("command", ""))

if any(runs_bare_pytest(tokens) for tokens in simple_commands(command)):
    print("Use 'uv run pytest' instead of bare 'pytest'", file=sys.stderr)
    sys.exit(2)

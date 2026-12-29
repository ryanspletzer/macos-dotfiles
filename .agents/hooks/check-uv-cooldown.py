#!/usr/bin/env python3
"""Require --exclude-newer "3 days" on uv invocations outside a project.

Outside a project nothing applies the dependency cool-down, so uvx,
uv tool install/run/upgrade, uv run --with, and uv pip install must be
given the flag explicitly. The last two read project config, so they
pass when the project already sets exclude-newer.
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import NoReturn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _utils import strip_quoted_content

data = json.load(sys.stdin)
if data.get("tool_name") != "Bash":
    sys.exit(0)
cmd = data.get("tool_input", {}).get("command", "")
cmd = strip_quoted_content(cmd)

# quoted values are stripped, so only the flag name is detectable
if "--exclude-newer" in cmd or "UV_EXCLUDE_NEWER=" in cmd:
    sys.exit(0)

HELP = {"--version", "-V", "--help", "-h"}
WRAPPERS = {"sudo", "command", "env", "exec", "nohup", "time"}


def command_tokens(segment: str) -> list[str]:
    """Tokens of a segment after env assignments and wrapper commands."""
    tokens = segment.split()
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if re.match(r"[A-Za-z_]\w*=", tok) or tok in WRAPPERS:
            i += 1
        elif tok == "timeout":
            i += 1
            while i < len(tokens) and (tokens[i].startswith("-") or re.match(r"\d", tokens[i])):
                i += 1
        else:
            break
    return tokens[i:]


def project_sets_cooldown(start: object) -> bool:
    """Walk up from start looking for pyproject.toml/uv.toml with exclude-newer."""
    if not isinstance(start, str) or not start:
        return False
    try:
        path = os.path.abspath(start)
        while True:
            for name in ("pyproject.toml", "uv.toml"):
                try:
                    with open(os.path.join(path, name), encoding="utf-8") as f:
                        if "exclude-newer" in f.read():
                            return True
                except (OSError, ValueError):
                    pass
            parent = os.path.dirname(path)
            if parent == path:
                return False
            path = parent
    except Exception:
        return False


def block(family: str) -> NoReturn:
    print(
        f'Pass --exclude-newer "3 days" to {family} '
        "(dependency cool-down; see ~/.agents/AGENTS.md)",
        file=sys.stderr,
    )
    sys.exit(2)


project_checked = None
for segment in re.split(r"[;&|()\n]+", cmd):
    toks = command_tokens(segment)
    if not toks:
        continue
    helping = any(t in HELP for t in toks)
    if toks[0] == "uvx":
        if len(toks) > 1 and not helping:
            block("uvx")
    elif toks[0] == "uv" and len(toks) > 1:
        sub = toks[1:3]
        if sub[0] == "tool" and len(sub) > 1 and sub[1] in {"install", "run", "upgrade"}:
            if not helping:
                block(f"uv tool {sub[1]}")
            continue
        elif sub[0] == "run" and any(t == "-w" or t.startswith("--with") for t in toks):
            family = "uv run --with"
        elif sub[0] == "pip" and len(sub) > 1 and sub[1] == "install":
            family = "uv pip install"
        else:
            continue
        if "--no-project" in toks:
            block(family)
        if project_checked is None:
            project_checked = project_sets_cooldown(data.get("cwd"))
        if not project_checked:
            block(family)

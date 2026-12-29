"""Shared utilities for agent-CLI PreToolUse enforcement hooks."""

import re


def strip_quoted_content(command: str) -> str:
    """Strip content that shouldn't be matched as actual command tokens.

    Removes (in order):
    1. Heredocs — <<EOF...EOF, <<'EOF'...EOF, <<-"EOF"...EOF
    2. Single-quoted strings — '...'
    3. Double-quoted strings — "..." (respects escaped quotes)
    4. Comments — # ... to end of line

    Returns the command with quoted/heredoc/comment content replaced by
    empty strings, so only real command tokens remain for keyword matching.
    """
    # 1. Heredocs: <<[-]?['"]?WORD['"]? ... WORD
    #    The delimiter line itself is consumed; everything between is removed.
    result = re.sub(
        r'<<-?\s*[\'"]?(\w+)[\'"]?.*?\n.*?\n\1\b',
        "",
        command,
        flags=re.DOTALL,
    )

    # 2. Single-quoted strings (no escape sequences in POSIX shells)
    result = re.sub(r"'[^']*'", "", result)

    # 3. Double-quoted strings (skip escaped quotes inside)
    result = re.sub(r'"(?:[^"\\]|\\.)*"', "", result)

    # 4. Shell comments: # to end of line
    #    Avoid stripping inside ${ } or #! shebangs at column 0
    result = re.sub(r"(?<![$!])\s#.*$", "", result, flags=re.MULTILINE)

    return result


# Words that can precede the program in a simple command: wrapper commands
# and the shell keywords that open a clause.
WRAPPERS = {
    "sudo", "command", "env", "exec", "nohup", "time", "nice",
    "do", "then", "else", "elif", "if", "while", "until", "!",
}  # fmt: skip


def command_tokens(segment: str) -> list[str]:
    """Tokens of one simple command, starting at the program it runs.

    Drops leading VAR=value assignments, wrapper commands with their
    flags, and `timeout` with its duration, so `FOO=1 sudo -H pip install x`
    yields `["pip", "install", "x"]`.
    """
    tokens = segment.split()
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if re.match(r"[A-Za-z_]\w*=", tok):
            i += 1
        elif tok in WRAPPERS:
            # `command -v name` looks a program up; it runs nothing
            if tok == "command" and tokens[i + 1 : i + 2] in (["-v"], ["-V"]):
                return []
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
        elif tok == "timeout":
            i += 1
            while i < len(tokens) and (tokens[i].startswith("-") or re.match(r"\d", tokens[i])):
                i += 1
        else:
            break
    return tokens[i:]


def simple_commands(command: str) -> list[list[str]]:
    """Token lists for each simple command in a quote-stripped command line.

    Enforcement hooks match on the program a command runs, not on a word
    that merely appears among its arguments, so `grep pipx docs/` and
    `cat check-pipx.py` never look like running pipx.
    """
    segments = (command_tokens(s) for s in re.split(r"[;&|()\n]+", command))
    return [tokens for tokens in segments if tokens]


def program(tokens: list[str]) -> str:
    """The program name of a simple command, without its directory."""
    return tokens[0].rsplit("/", 1)[-1]


def under_uv_run(tokens: list[str], name: re.Pattern[str]) -> list[str]:
    """The command `uv run` launches, when its program matches name.

    `uv run --with x python -m venv .venv` yields `["python", "-m", ...]`.
    Returns tokens unchanged when the command is not `uv run`, and an
    empty list when no later token names a matching program.
    """
    if tokens[:2] != ["uv", "run"]:
        return tokens
    for i in range(2, len(tokens)):
        if name.fullmatch(program(tokens[i:])):
            return tokens[i:]
    return []

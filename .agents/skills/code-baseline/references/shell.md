# Shell

## Scripts

- Start with `#!/usr/bin/env bash` and `set -euo pipefail`.
- Use POSIX `sh` (`#!/bin/sh` with `set -eu`) only for a bootstrap script
  that must run before bash is guaranteed to exist, and say so in a comment.
- Must pass shellcheck.
  A justified disable goes in the repo's `.shellcheckrc` or an inline directive, with a comment giving the reason.
- Quote every expansion, use `[[ ]]` for tests and `$(...)` for substitution, and declare function variables `local`.
- Send errors to stderr and exit non-zero on failure.
- Never parse JSON or YAML with `grep` or `sed`; use `jq` or `yq`.

## When not to use shell

Write a Python script (run through uv) instead once a script needs data structures, real argument parsing,
or more than about 100 lines.

## Interactive configs

- `.bashrc`, `.zshrc`, `config.fish`, and their kin are sourced, not executed:
  no `set -e`, no `exit`.
- Fish config stays in fish syntax; do not wrap bash in it.
- In the home repo the same alias or variable is defined once per shell and kept in sync by hand;
  `make drift` reports differences.

## CI

Run `shellcheck` over every tracked `*.sh` and `*.bash` file.

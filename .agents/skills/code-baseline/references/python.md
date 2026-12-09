# Python

Packaging and invocation rules (uv only, no bare `python`) live in `~/.agents/AGENTS.md`.

## Project setup

- Manage every project with uv: `pyproject.toml`, a committed `uv.lock`, and a committed `.python-version`.
- Set `requires-python` to a floor the project is tested on.
  New projects start at the newest stable minor minus one.
  Standalone scripts carry PEP 723 metadata with `requires-python = ">=3.11"`.
- Set the dependency cool-down in `pyproject.toml`:

  ```toml
  [tool.uv]
  exclude-newer = "3 days"
  ```

- Outside a project nothing sets the cool-down, so pass it on the command line:
  `uvx --exclude-newer "3 days" <tool>`, and the same flag on `uv tool install`,
  `uv run --with <package>`, and `uv pip install`.
  A standalone script with dependencies carries it in its PEP 723 metadata:

  ```python
  # /// script
  # requires-python = ">=3.11"
  # dependencies = ["httpx"]
  #
  # [tool.uv]
  # exclude-newer = "3 days"
  # ///
  ```

- Do not set `exclude-newer` at user level (`~/.config/uv/uv.toml` or `UV_EXCLUDE_NEWER`).
  It would also apply to every project that lacks its own setting,
  fail `uv lock --check` there, and rewrite that project's `uv.lock`.

- A repo with several Python projects keeps one `pyproject.toml` and lock per project
  and shares one `ruff.toml` at the repo root.

## Lint and format

- Ruff does both: `uv run ruff check .` and `uv run ruff format --check .`.
- Do not add black, isort, or flake8; where they exist, replace them with ruff.
- Start from `assets/ruff.toml`: line length 100, and the rule sets
  `E`, `W`, `F`, `I`, `B`, `UP`, `S`, `SIM`, `C4`, `RUF`.
- Set `target-version` to the `requires-python` floor.
  `scripts/scaffold.py` places both this and the cool-down above.
- Silence a rule with a per-file ignore or a `# noqa: CODE` that carries a reason, never a bare `# noqa`.

## Types

- Packages and services are type-checked with mypy: `uv run mypy <package>`.
- New projects set `strict = true`; an existing project may tighten gradually.
- Standalone scripts need type hints on function signatures but no mypy run.
- Pass pydantic `Field` defaults by keyword (`default=`), so mypy sees them.

## Tests

- pytest, run as `uv run pytest`, with tests in `tests/` beside the package.
- Mark slow suites (`integration`, `e2e`) and keep the default run fast.
- Services report coverage (`--cov`); there is no fixed threshold.

## CI

Run ruff check, ruff format check, mypy (where required), pytest, and `pip-audit`, each as its own job
feeding the `CI Summary` job described in `repo-baseline`.

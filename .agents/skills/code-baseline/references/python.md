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

- A repo with several Python projects keeps one `pyproject.toml` and lock per project
  and shares one `ruff.toml` at the repo root.

## Lint and format

- Ruff does both: `uv run ruff check .` and `uv run ruff format --check .`.
- Do not add black, isort, or flake8; where they exist, replace them with ruff.
- Start from `assets/ruff.toml`: line length 100, and the rule sets
  `E`, `W`, `F`, `I`, `B`, `UP`, `S`, `SIM`, `C4`, `RUF`.
- Set `target-version` to the `requires-python` floor.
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

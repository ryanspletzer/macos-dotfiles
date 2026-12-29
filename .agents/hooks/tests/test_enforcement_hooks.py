"""Exit-code contract for the uv/pip/pipx/venv enforcement hooks.

Exit 2 + a stderr hint blocks the tool call; exit 0 lets it through.
"""

from pathlib import Path

import pytest
from _harness import bash, run_hook

BLOCKED = [
    ("check-pip-install.py", "pip install requests", "uv pip install"),
    ("check-pip-install.py", "pip3 install requests", "uv pip install"),
    ("check-pip-install.py", "pip3.12 install requests", "uv pip install"),
    ("check-pip-install.py", "cd x && pip install requests", "uv pip install"),
    ("check-pip-install.py", ".venv/bin/pip install requests", "uv pip install"),
    ("check-pip-install.py", "sudo -H pip install requests", "uv pip install"),
    ("check-pip-install.py", "python -m pip install requests", "uv pip install"),
    ("check-pip-install.py", "uv run pip install requests", "uv pip install"),
    ("check-pip-install.py", "for p in a b; do pip install $p; done", "uv pip install"),
    ("check-pipx.py", "pipx run black .", "uvx"),
    ("check-pipx.py", "FOO=1 pipx run black .", "uvx"),
    ("check-pipx.py", "cd x && pipx install poetry", "uv tool install"),
    ("check-pipx.py", "pipx install poetry", "uv tool install"),
    ("check-pipx.py", "pipx list", "pipx"),
    ("check-uv-venv.py", "python -m venv .venv", "uv venv"),
    ("check-uv-venv.py", "python3 -m venv .venv", "uv venv"),
    ("check-uv-venv.py", "python3.12 -m venv env", "uv venv"),
    ("check-uv-venv.py", "virtualenv env", "uv venv"),
    ("check-uv-venv.py", "cd x && python3 -m venv .venv", "uv venv"),
    ("check-uv-venv.py", "/usr/bin/python3 -m venv .venv", "uv venv"),
    ("check-uv-venv.py", "uv run python -m venv .venv", "uv venv"),
    ("check-uv-pytest.py", "pytest tests/", "uv run pytest"),
    ("check-uv-pytest.py", "timeout 30 pytest -x", "uv run pytest"),
    ("check-uv-pytest.py", "python -m pytest", "uv run pytest"),
    ("check-uv-pytest.py", "python3 -m pytest -q", "uv run pytest"),
    ("check-uv-pytest.py", "pytest", "uv run pytest"),
    ("check-uv-pytest.py", "cd x && pytest -q", "uv run pytest"),
    ("check-uv-pytest.py", "FOO=1 pytest", "uv run pytest"),
    ("check-uv-pytest.py", "for d in a b; do pytest $d; done", "uv run pytest"),
    # the package-command exemption covers only its own command
    ("check-uv-pytest.py", "uv add --dev pytest && pytest", "uv run pytest"),
    ("check-uv-cooldown.py", "uvx ruff check .", "uvx"),
    ("check-uv-cooldown.py", "uv run --no-project -w pytest pytest", "uv run --with"),
    ("check-uv-cooldown.py", "uv tool install ruff", "uv tool install"),
    ("check-uv-cooldown.py", "uv tool run ruff", "uv tool run"),
    ("check-uv-cooldown.py", "uv tool upgrade ruff", "uv tool upgrade"),
    ("check-uv-cooldown.py", "uv run --no-project --with pytest pytest", "uv run --with"),
    ("check-uv-cooldown.py", "uv run --with rich script.py", "uv run --with"),
    ("check-uv-cooldown.py", "uv pip install requests", "uv pip install"),
    ("check-uv-cooldown.py", "cd x && uvx ruff", "uvx"),
    ("check-uv-cooldown.py", "FOO=1 uvx ruff", "uvx"),
    ("check-uv-cooldown.py", "uvx ruff", '--exclude-newer "3 days"'),
]

ALLOWED = [
    ("check-pip-install.py", "uv pip install requests"),
    ("check-pip-install.py", "uv add requests"),
    ("check-pip-install.py", "echo 'pip install requests'"),
    ("check-pip-install.py", "ls -la"),
    ("check-pip-install.py", "grep pip install notes.txt"),
    ("check-pip-install.py", "pip list"),
    ("check-pip-install.py", "python -m pip list"),
    ("check-pipx.py", "uvx black ."),
    ("check-pipx.py", "for f in check-pip-install check-pipx check-uv-venv; do echo $f; done"),
    ("check-pipx.py", "grep -rn pipx docs/"),
    ("check-pipx.py", "which pipx && echo installed"),
    ("check-pipx.py", "brew info pipx | head"),
    ("check-pipx.py", "command -v pipx"),
    ("check-pipx.py", "uv tool install ruff"),
    ("check-pipx.py", "cat check-pipx.py"),
    ("check-uv-venv.py", "uv venv"),
    ("check-uv-venv.py", "brew info virtualenv"),
    ("check-uv-venv.py", "grep -rn virtualenv docs/"),
    ("check-uv-venv.py", "command -v virtualenv"),
    ("check-uv-venv.py", "echo python -m venv"),
    ("check-uv-venv.py", "python -m json.tool x.json"),
    ("check-uv-pytest.py", "uv run pytest tests/ -q"),
    ("check-uv-pytest.py", "uv run python -m pytest"),
    ("check-uv-pytest.py", "uv run --with pytest pytest tests"),
    ("check-uv-pytest.py", ".venv/bin/pytest -q"),
    ("check-uv-pytest.py", "for c in pip pipx pytest; do command -v $c; done"),
    ("check-uv-pytest.py", "command -v pytest"),
    ("check-uv-pytest.py", "which pytest"),
    ("check-uv-pytest.py", "grep -rn pytest docs/"),
    # regression: mentioning the hook's own filename must not block
    ("check-uv-pytest.py", "cat ~/.agents/hooks/check-uv-pytest.py"),
    ("check-uv-pytest.py", "echo 'pytest is great'"),
    # regression: pytest as a package name is not an invocation
    ("check-uv-pytest.py", "uv add --dev ruff mypy pytest"),
    ("check-uv-pytest.py", "cd x && UV_NO_PROGRESS=1 uv add --dev pytest"),
    ("check-uv-pytest.py", "uv remove pytest"),
    ("check-uv-pytest.py", "uv lock --upgrade-package pytest"),
    ("check-uv-cooldown.py", 'uvx --exclude-newer "3 days" ruff check .'),
    ("check-uv-cooldown.py", 'uv tool install --exclude-newer "3 days" ruff'),
    ("check-uv-cooldown.py", 'uv tool run --exclude-newer "3 days" ruff'),
    ("check-uv-cooldown.py", 'uv tool upgrade --exclude-newer "3 days" ruff'),
    ("check-uv-cooldown.py", 'uv run --no-project --with pytest --exclude-newer "3 days" pytest'),
    ("check-uv-cooldown.py", 'uv run --with rich --exclude-newer "3 days" script.py'),
    ("check-uv-cooldown.py", 'uv pip install --exclude-newer "3 days" requests'),
    ("check-uv-cooldown.py", 'cd x && uvx --exclude-newer "3 days" ruff'),
    ("check-uv-cooldown.py", 'FOO=1 uvx --exclude-newer "3 days" ruff'),
    ("check-uv-cooldown.py", 'UV_EXCLUDE_NEWER="3 days" uvx ruff'),
    ("check-uv-cooldown.py", "uvx --version"),
    ("check-uv-cooldown.py", "uvx --help"),
    ("check-uv-cooldown.py", "uvx -h"),
    ("check-uv-cooldown.py", "uv tool install --help"),
    ("check-uv-cooldown.py", "uv run pytest"),
    ("check-uv-cooldown.py", "uv run --script x.py"),
    ("check-uv-cooldown.py", "uv sync"),
    ("check-uv-cooldown.py", "uv add requests"),
    ("check-uv-cooldown.py", "uv lock"),
    ("check-uv-cooldown.py", "echo 'uvx ruff'"),
    # regression: mentioning the hook's own filename must not block
    ("check-uv-cooldown.py", "cat ~/.agents/hooks/check-uv-cooldown.py"),
    ("check-uv-cooldown.py", "git grep uvx"),
    ("check-uv-cooldown.py", "make test"),
]

HOOKS = sorted({hook for hook, *_ in BLOCKED})


@pytest.mark.parametrize("hook,command,hint", BLOCKED)
def test_blocks_with_hint(hook: str, command: str, hint: str) -> None:
    proc = run_hook(hook, bash(command))
    assert proc.returncode == 2
    assert hint in proc.stderr


@pytest.mark.parametrize("hook,command", ALLOWED)
def test_allows(hook: str, command: str) -> None:
    proc = run_hook(hook, bash(command))
    assert proc.returncode == 0
    assert proc.stderr == ""


@pytest.mark.parametrize("hook", HOOKS)
def test_ignores_non_bash_tools(hook: str) -> None:
    payload = {"tool_name": "Read", "tool_input": {"file_path": "/x"}}
    proc = run_hook(hook, payload)
    assert proc.returncode == 0


PROJECT_GATED = [
    "uv pip install requests",
    "uv run --with rich x.py",
    "uv run --with-requirements r.txt x.py",
]


def _project(tmp_path: Path, text: str) -> Path:
    (tmp_path / "pyproject.toml").write_text(text)
    sub = tmp_path / "pkg" / "src"
    sub.mkdir(parents=True)
    return sub


@pytest.mark.parametrize("command", PROJECT_GATED)
@pytest.mark.parametrize("nested", [False, True])
def test_cooldown_allows_when_project_sets_it(tmp_path: Path, command: str, nested: bool) -> None:
    sub = _project(tmp_path, '[tool.uv]\nexclude-newer = "3 days"\n')
    proc = run_hook("check-uv-cooldown.py", bash(command, sub if nested else tmp_path))
    assert proc.returncode == 0
    assert proc.stderr == ""


@pytest.mark.parametrize("command", PROJECT_GATED)
def test_cooldown_blocks_when_project_lacks_it(tmp_path: Path, command: str) -> None:
    sub = _project(tmp_path, '[project]\nname = "x"\n')
    proc = run_hook("check-uv-cooldown.py", bash(command, sub))
    assert proc.returncode == 2
    assert '--exclude-newer "3 days"' in proc.stderr


def test_cooldown_no_project_blocks_even_with_project_config(tmp_path: Path) -> None:
    _project(tmp_path, '[tool.uv]\nexclude-newer = "3 days"\n')
    proc = run_hook(
        "check-uv-cooldown.py",
        bash("uv run --no-project --with rich x.py", tmp_path),
    )
    assert proc.returncode == 2


def test_cooldown_always_gated_ignores_project_config(tmp_path: Path) -> None:
    _project(tmp_path, '[tool.uv]\nexclude-newer = "3 days"\n')
    proc = run_hook("check-uv-cooldown.py", bash("uvx ruff", tmp_path))
    assert proc.returncode == 2

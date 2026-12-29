"""Tests for the editor coverage report (editor_coverage_report.py).

Each test builds a throwaway Neovim, Emacs, and Zed config plus an
extensions.json, so the result does not depend on the live configs.
"""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent / "editor_coverage_report.py"
spec = importlib.util.spec_from_file_location("editor_coverage_report", SCRIPT)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

NVIM_LAZY = """
require("lazy").setup({ spec = {
  { import = "lazyvim.plugins.extras.lang.python" },
  -- { import = "lazyvim.plugins.extras.lang.toml" },
} })
"""

EMACS_INIT = """
(use-package eglot
  :hook ((python-ts-mode . eglot-ensure)
         (toml-ts-mode   . eglot-ensure)))
;; (editorconfig-mode 1)
"""

ZED_SETTINGS = """
// Zed settings
{
  "auto_install_extensions": {
    "toml": true,
    // "git-firefly": true,
    "xml": false
  }
}
"""


@pytest.fixture
def editors(tmp_path: Path) -> list[str]:
    nvim = tmp_path / "nvim"
    (nvim / "lua/config").mkdir(parents=True)
    (nvim / "lua/config/lazy.lua").write_text(NVIM_LAZY)
    emacs = tmp_path / "init.el"
    emacs.write_text(EMACS_INIT)
    zed = tmp_path / "settings.json"
    zed.write_text(ZED_SETTINGS)
    return ["--nvim-dir", str(nvim), "--emacs-init", str(emacs), "--zed-settings", str(zed)]


def extensions_json(tmp_path: Path, body: str) -> Path:
    repo = tmp_path / "repo"
    (repo / ".vscode").mkdir(parents=True)
    (repo / ".vscode/extensions.json").write_text(body)
    return repo


def run(capsys: pytest.CaptureFixture[str], args: list[str]) -> tuple[int, str]:
    code = report.main(args)
    return code, capsys.readouterr().out


def test_covered(tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    repo = extensions_json(tmp_path, json.dumps({"recommendations": ["ms-python.python"]}))
    code, out = run(capsys, [*editors, str(repo)])
    assert code == 0
    assert out.rstrip().endswith("COVERED")


def test_missing_ignores_commented_out_config(
    tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    body = json.dumps(
        {"recommendations": ["tamasfe.even-better-toml", "EditorConfig.EditorConfig"]}
    )
    code, out = run(capsys, [*editors, str(extensions_json(tmp_path, body))])
    assert code == 2
    assert "gap: neovim lacks LazyVim extra lang.toml" in out
    assert "gap: emacs lacks editorconfig-mode enabled" in out
    assert out.rstrip().endswith("GAPS (2)")


def test_zed_extension_must_be_switched_on(
    tmp_path: Path,
    editors: list[str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for editor in ("neovim", "emacs"):
        for ext in ("codezombiech.gitignore", "redhat.vscode-xml"):
            monkeypatch.setitem(report.INTENTIONAL, (editor, ext), "not under test")
    body = json.dumps({"recommendations": ["codezombiech.gitignore", "redhat.vscode-xml"]})
    code, out = run(capsys, [*editors, str(extensions_json(tmp_path, body))])
    assert code == 2
    assert "gap: zed lacks the git-firefly extension" in out
    assert "gap: zed lacks the xml extension" in out
    assert out.rstrip().endswith("GAPS (2)")


def test_table_has_a_column_per_editor(
    tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    repo = extensions_json(tmp_path, json.dumps({"recommendations": ["ms-python.python"]}))
    _, out = run(capsys, [*editors, str(repo)])
    lines = out.splitlines()
    assert lines[1].split() == ["extension", "neovim", "emacs", "zed"]
    assert lines[2].split() == ["ms-python.python", "covered", "covered", "covered"]


def test_unmapped_extension_is_a_gap(
    tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    body = json.dumps({"recommendations": ["nobody.unknown-extension"]})
    code, out = run(capsys, [*editors, str(extensions_json(tmp_path, body))])
    assert code == 2
    assert "unmapped: nobody.unknown-extension" in out
    assert out.rstrip().endswith("GAPS (1)")


def test_vscode_only_extension_is_not_a_gap(
    tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    body = json.dumps({"recommendations": ["ms-vscode-remote.remote-containers"]})
    code, out = run(capsys, [*editors, str(extensions_json(tmp_path, body))])
    assert code == 0
    assert "not needed" in out


def test_intentional_gap_is_reported_but_not_counted(
    tmp_path: Path,
    editors: list[str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        report.INTENTIONAL, ("neovim", "tamasfe.even-better-toml"), "no TOML work in Neovim"
    )
    body = json.dumps({"recommendations": ["tamasfe.even-better-toml"]})
    code, out = run(capsys, [*editors, str(extensions_json(tmp_path, body))])
    assert code == 0
    assert "intentional: neovim tamasfe.even-better-toml: no TOML work in Neovim" in out


def test_reads_json_with_comments_and_trailing_commas(
    tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    body = '{\n  // base set\n  "recommendations": [\n    "ms-python.python", /* lang */\n  ],\n}\n'
    code, _ = run(capsys, [*editors, str(extensions_json(tmp_path, body))])
    assert code == 0


def test_directory_without_extensions_json(
    tmp_path: Path, editors: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(capsys, [*editors, str(tmp_path)])
    assert code == 0
    assert "no extensions.json here" in out


def test_every_rule_pattern_compiles() -> None:
    import re

    for rules in report.RULES.values():
        assert len(rules) == len(report.EDITORS)
        for rule in rules:
            assert rule.kind in ("config", "builtin", "none")
            if rule.kind == "config":
                re.compile(rule.pattern)

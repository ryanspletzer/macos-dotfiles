#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Report whether Neovim, Emacs, and Zed cover a repo's VS Code extension list.

A repo's .vscode/extensions.json already says which tooling the project
needs. This script maps each recommended extension to its counterpart in
the Neovim (LazyVim), Emacs, and Zed configs and reports, per editor:

  covered     the counterpart is configured (or built in)
  MISSING     a counterpart exists but the config does not enable it
  not needed  the extension has no meaning outside VS Code

An extension the table below does not know is reported as unmapped, so
the table gets extended instead of the gap going unnoticed.

Outcome: COVERED (exit 0) or GAPS (exit 2: something is missing or
unmapped). The script only reads files; it changes nothing.

A gap can be deliberate. Record it in INTENTIONAL below, with the
reason, and it is reported as "intentional" instead of MISSING.

Run: uv run --script .checks/editor_coverage_report.py [PATH ...]
PATH is an extensions.json file or a repo directory (default: the
current directory).
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HOME = Path.home()
DEFAULT_NVIM_DIR = HOME / ".config/nvim"
DEFAULT_EMACS_INIT = HOME / ".config/emacs/init.el"
DEFAULT_ZED_SETTINGS = HOME / ".config/zed/settings.json"

EDITORS = ("neovim", "emacs", "zed")

# (editor, extension id) -> why the gap is deliberate.
COPILOT_UNUSED = "Copilot is not used in Neovim or Emacs (decided 2026-12-24)"
INTENTIONAL: dict[tuple[str, str], str] = {
    ("neovim", "github.copilot"): COPILOT_UNUSED,
    ("emacs", "github.copilot"): COPILOT_UNUSED,
    ("neovim", "github.copilot-chat"): COPILOT_UNUSED,
    ("emacs", "github.copilot-chat"): COPILOT_UNUSED,
}


@dataclass(frozen=True)
class Rule:
    """How one editor covers one extension.

    kind is "config" (pattern must match the editor's config text),
    "builtin" (covered with no config), or "none" (no counterpart needed).
    """

    kind: str
    detail: str
    pattern: str = ""


def config(pattern: str, detail: str) -> Rule:
    return Rule("config", detail, pattern)


def builtin(detail: str) -> Rule:
    return Rule("builtin", detail)


def none(detail: str) -> Rule:
    return Rule("none", detail)


def extra(name: str) -> Rule:
    return config(r"lazyvim\.plugins\.extras\." + re.escape(name) + r"\b", f"LazyVim extra {name}")


def eglot(mode: str) -> Rule:
    return config(r"\(" + re.escape(mode) + r"\s+\.\s+eglot-ensure\)", f"eglot hook on {mode}")


def zed_ext(name: str, detail: str = "") -> Rule:
    """A Zed extension switched on in auto_install_extensions."""
    return config(r'"' + re.escape(name) + r'"\s*:\s*true\b', detail or f"the {name} extension")


VSCODE_ONLY = none("VS Code feature with no editor counterpart")
PREVIEW = none("preview renderer; previews stay in VS Code or the browser")

ZED_TESTS = none("tests run from the terminal or a task")

# extension id (lower case) -> (neovim rule, emacs rule, zed rule)
RULES: dict[str, tuple[Rule, Rule, Rule]] = {
    # --- always-recommended base set -------------------------------------
    "usernamehw.errorlens": (
        builtin("LazyVim shows diagnostics as virtual text"),
        config(r"flymake-show-diagnostics-at-end-of-line", "flymake end-of-line diagnostics"),
        config(r'"inline"\s*:\s*\{\s*"enabled"\s*:\s*true\b', "inline diagnostics"),
    ),
    "eamodio.gitlens": (
        builtin("gitsigns blame and lazygit ship with LazyVim"),
        config(r"use-package (magit|blamer)\b", "magit or blamer"),
        builtin("inline blame and the git panel are built in"),
    ),
    "streetsidesoftware.code-spell-checker": (
        builtin("LazyVim turns on 'spell' for prose filetypes"),
        config(r"\b(jinx|flyspell)\b", "jinx or flyspell"),
        config(r'"(typos|codebook)"\s*:\s*true\b', "the typos or codebook extension"),
    ),
    "oderwat.indent-rainbow": (
        builtin("snacks.nvim indent guides ship with LazyVim"),
        config(r"use-package indent-bars\b", "indent-bars"),
        config(r'"coloring"\s*:\s*"indent_aware"', "indent-aware indent guides"),
    ),
    "editorconfig.editorconfig": (
        builtin("Neovim reads .editorconfig natively"),
        config(r"\(editorconfig-mode\b", "editorconfig-mode enabled"),
        builtin("Zed reads .editorconfig natively"),
    ),
    "anthropic.claude-code": (
        config(r"claudecode", "claudecode.nvim"),
        config(r"claude-code", "a Claude Code package"),
        builtin("Claude Code runs in the agent panel as an external agent"),
    ),
    "github.copilot": (
        extra("ai.copilot"),
        config(r"use-package copilot\b", "copilot.el"),
        config(r'"provider"\s*:\s*"copilot"', "Copilot as the edit prediction provider"),
    ),
    "github.copilot-chat": (
        extra("ai.copilot-chat"),
        config(r"use-package copilot-chat\b", "copilot-chat.el"),
        config(r'"copilot_chat"', "Copilot Chat as an agent model provider"),
    ),
    # --- git ---------------------------------------------------------------
    "mhutchie.git-graph": (
        builtin("lazygit log ships with LazyVim"),
        config(r"use-package magit\b", "magit log"),
        builtin("the git panel and commit history are built in"),
    ),
    "codezombiech.gitignore": (
        builtin("Neovim detects and highlights gitignore files"),
        config(r"\b(git-modes|gitignore-mode)\b", "git-modes"),
        zed_ext("git-firefly"),
    ),
    # --- markdown ----------------------------------------------------------
    "davidanson.vscode-markdownlint": (
        extra("lang.markdown"),
        config(r"use-package flymake-markdownlint\b", "flymake-markdownlint"),
        zed_ext("markdownlint"),
    ),
    "yzhang.markdown-all-in-one": (
        extra("lang.markdown"),
        config(r"use-package markdown-mode\b", "markdown-mode"),
        builtin("Markdown support is built in"),
    ),
    "takumii.markdowntable": (
        config(r"table-mode|markdown-table", "a Markdown table plugin"),
        config(r"use-package markdown-mode\b", "markdown-mode table editing"),
        none("no table editor in Zed; Prettier formats tables"),
    ),
    "bierner.markdown-mermaid": (PREVIEW, PREVIEW, PREVIEW),
    "marp-team.marp-vscode": (PREVIEW, PREVIEW, PREVIEW),
    # --- languages -----------------------------------------------------------
    "redhat.vscode-yaml": (
        extra("lang.yaml"),
        eglot("yaml-ts-mode"),
        builtin("yaml-language-server is built in"),
    ),
    "github.vscode-github-actions": (
        extra("lang.yaml"),
        config(r":schemaStore", "yaml-language-server SchemaStore"),
        builtin("yaml-language-server uses SchemaStore by default"),
    ),
    "redhat.ansible": (
        extra("lang.ansible"),
        config(r"\bansible\b", "an Ansible package or server"),
        zed_ext("ansible"),
    ),
    "ms-python.python": (
        extra("lang.python"),
        eglot("python-ts-mode"),
        builtin("Python support is built in"),
    ),
    "ms-python.vscode-pylance": (
        extra("lang.python"),
        eglot("python-ts-mode"),
        builtin("a Python language server is built in"),
    ),
    "charliermarsh.ruff": (
        extra("lang.python"),
        config(r"\bruff\b", "ruff formatter or server"),
        builtin("ruff ships with Zed's Python support"),
    ),
    "astral-sh.ty": (
        config(r'lazyvim_python_lsp\s*=\s*"ty"', "ty as the LazyVim Python server"),
        config(r'\(python-ts-mode\s+"ty"\s+"server"\)', "ty as the eglot Python server"),
        config(r'"language_servers"\s*:\s*\[\s*"ty"', "ty as the Python language server"),
    ),
    "ms-python.debugpy": (
        extra("dap.core"),
        config(r"use-package (dape|dap-mode)\b", "dape or dap-mode"),
        builtin("the debugger ships with debugpy support"),
    ),
    "ms-toolsai.jupyter": (
        config(r"molten|jupytext", "a Jupyter plugin"),
        config(r"use-package (ein|jupyter)\b", "ein or emacs-jupyter"),
        builtin("the REPL runs Jupyter kernels"),
    ),
    "ms-dotnettools.csharp": (extra("lang.dotnet"), eglot("csharp-ts-mode"), zed_ext("csharp")),
    "ms-dotnettools.csdevkit": (extra("lang.dotnet"), eglot("csharp-ts-mode"), zed_ext("csharp")),
    "ms-dotnettools.vscode-dotnet-runtime": (VSCODE_ONLY, VSCODE_ONLY, VSCODE_ONLY),
    "ms-vscode.powershell": (
        config(r"powershell_es", "PowerShell Editor Services"),
        eglot("powershell-mode"),
        zed_ext("powershell"),
    ),
    "timonwong.shellcheck": (
        config(r"shellcheck", "shellcheck through bash-language-server"),
        eglot("bash-ts-mode"),
        zed_ext("basher", "the basher extension (bash-language-server runs shellcheck)"),
    ),
    "tamasfe.even-better-toml": (extra("lang.toml"), eglot("toml-ts-mode"), zed_ext("toml")),
    "shopify.ruby-lsp": (extra("lang.ruby"), eglot("ruby-ts-mode"), zed_ext("ruby")),
    "sissel.shopify-liquid": (
        config(r"liquid", "a Liquid plugin or server"),
        config(r"liquid", "a Liquid mode or server"),
        zed_ext("liquid"),
    ),
    "redhat.vscode-xml": (
        config(r"lemminx", "the lemminx server"),
        config(r"lemminx|\(nxml-mode\s+\.\s+eglot-ensure\)", "an XML server"),
        zed_ext("xml"),
    ),
    "ms-azuretools.vscode-docker": (
        extra("lang.docker"),
        eglot("dockerfile-ts-mode"),
        zed_ext("dockerfile"),
    ),
    "mikestead.dotenv": (
        builtin("Neovim highlights .env files as shell"),
        config(r"dotenv-mode|\\\\\.env", "dotenv-mode or an auto-mode entry"),
        zed_ext("env"),
    ),
    # --- formatting and linting ---------------------------------------------
    "esbenp.prettier-vscode": (
        extra("formatting.prettier"),
        config(r"use-package apheleia\b", "apheleia (runs prettier)"),
        builtin("Prettier is the built-in formatter"),
    ),
    "sibiraj-s.vscode-scss-formatter": (
        extra("formatting.prettier"),
        config(r"scss-mode\s+\.\s+prettier", "prettier for SCSS in apheleia"),
        builtin("Prettier is the built-in formatter"),
    ),
    "dbaeumer.vscode-eslint": (
        extra("linting.eslint"),
        config(r"eslint", "an ESLint checker or server"),
        builtin("the ESLint server is built in"),
    ),
    # --- workbench -----------------------------------------------------------
    "vscode-icons-team.vscode-icons": (
        builtin("mini.icons ships with LazyVim"),
        config(r"use-package nerd-icons\b", "nerd-icons"),
        config(r'"icon_theme"', "an icon theme"),
    ),
    "gruntfuggly.todo-tree": (
        builtin("todo-comments.nvim ships with LazyVim"),
        config(r"\b(hl-todo|consult-todo)\b", "hl-todo"),
        zed_ext("comment", "the comment extension (highlights TODO comments)"),
    ),
    "hbenl.vscode-test-explorer": (
        extra("test.core"),
        none("tests run from the terminal or M-x compile"),
        ZED_TESTS,
    ),
    "ms-playwright.playwright": (
        extra("test.core"),
        none("tests run from the terminal or M-x compile"),
        ZED_TESTS,
    ),
    "ms-vscode.test-adapter-converter": (VSCODE_ONLY, VSCODE_ONLY, VSCODE_ONLY),
    "ms-vscode.vscode-js-profile-flame": (VSCODE_ONLY, VSCODE_ONLY, VSCODE_ONLY),
    "ms-vscode-remote.remote-containers": (VSCODE_ONLY, VSCODE_ONLY, VSCODE_ONLY),
}

# Older or alternate ids for the same extension.
ALIASES = {"claudeai.claude-code": "anthropic.claude-code"}

COMMENT_PREFIX = {"neovim": "--", "emacs": ";", "zed": "//"}


@dataclass(frozen=True)
class Finding:
    extension: str
    editor: str
    status: str  # covered | missing | intentional | not needed | unmapped
    detail: str


def strip_comment_lines(text: str, prefix: str) -> str:
    """Drop whole-line comments so commented-out config does not count."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(prefix))


def load_configs(nvim_dir: Path, emacs_init: Path, zed_settings: Path) -> dict[str, str]:
    nvim_files = sorted((nvim_dir / "lua").rglob("*.lua")) if nvim_dir.is_dir() else []
    nvim_text = "\n".join(path.read_text(encoding="utf-8") for path in nvim_files)
    emacs_text = emacs_init.read_text(encoding="utf-8") if emacs_init.is_file() else ""
    zed_text = zed_settings.read_text(encoding="utf-8") if zed_settings.is_file() else ""
    return {
        "neovim": strip_comment_lines(nvim_text, COMMENT_PREFIX["neovim"]),
        "emacs": strip_comment_lines(emacs_text, COMMENT_PREFIX["emacs"]),
        "zed": strip_comment_lines(zed_text, COMMENT_PREFIX["zed"]),
    }


def read_recommendations(path: Path) -> list[str]:
    """Read the recommendations of an extensions.json (JSON with comments)."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(^|\s)//[^\n]*", r"\1", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r",(\s*[\]}])", r"\1", text)
    data = json.loads(text)
    seen: dict[str, None] = {}
    for item in data.get("recommendations", []):
        seen.setdefault(str(item).lower())
    return list(seen)


def evaluate(extension: str, configs: dict[str, str]) -> list[Finding]:
    rules = RULES.get(ALIASES.get(extension, extension))
    if rules is None:
        return [Finding(extension, editor, "unmapped", "not in RULES") for editor in EDITORS]
    findings = []
    for editor, rule in zip(EDITORS, rules, strict=True):
        if rule.kind == "none":
            status = "not needed"
        elif rule.kind == "builtin" or re.search(rule.pattern, configs[editor]):
            status = "covered"
        elif (editor, extension) in INTENTIONAL:
            findings.append(
                Finding(extension, editor, "intentional", INTENTIONAL[(editor, extension)])
            )
            continue
        else:
            status = "missing"
        findings.append(Finding(extension, editor, status, rule.detail))
    return findings


def resolve(target: Path) -> Path:
    return target / ".vscode/extensions.json" if target.is_dir() else target


def row(label: str, cells: tuple[str, ...] | list[str], width: int) -> str:
    """One table line: the label, then one status column per editor."""
    return f"  {label:<{width}}  " + "  ".join(f"{cell:<11}" for cell in cells).rstrip()


def report(path: Path, configs: dict[str, str]) -> int:
    """Print one file's report; return how many gaps it has."""
    print(f"{path}")
    if not path.is_file():
        print("  no extensions.json here")
        return 0
    extensions = read_recommendations(path)
    findings = [finding for ext in extensions for finding in evaluate(ext, configs)]
    by_key = {(f.extension, f.editor): f for f in findings}
    width = max((len(ext) for ext in extensions), default=9)
    print(row("extension", EDITORS, width))
    for ext in extensions:
        cells = [by_key[(ext, editor)].status for editor in EDITORS]
        shown = [cell.upper() if cell in ("missing", "unmapped") else cell for cell in cells]
        print(row(ext, shown, width))
    gaps = [f for f in findings if f.status in ("missing", "unmapped")]
    for finding in gaps:
        if finding.status == "missing":
            print(f"  gap: {finding.editor} lacks {finding.detail} ({finding.extension})")
    unmapped = sorted({f.extension for f in gaps if f.status == "unmapped"})
    for ext in unmapped:
        print(f"  unmapped: {ext} (add it to RULES)")
    for finding in findings:
        if finding.status == "intentional":
            print(f"  intentional: {finding.editor} {finding.extension}: {finding.detail}")
    return len([f for f in gaps if f.status == "missing"]) + len(unmapped)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path.cwd()],
        help="extensions.json files or repo directories (default: current directory)",
    )
    parser.add_argument("--nvim-dir", type=Path, default=DEFAULT_NVIM_DIR)
    parser.add_argument("--emacs-init", type=Path, default=DEFAULT_EMACS_INIT)
    parser.add_argument("--zed-settings", type=Path, default=DEFAULT_ZED_SETTINGS)
    args = parser.parse_args(argv)

    configs = load_configs(args.nvim_dir, args.emacs_init, args.zed_settings)
    gaps = 0
    for target in args.paths:
        gaps += report(resolve(target), configs)
        print()
    if gaps:
        print(f"GAPS ({gaps})")
        return 2
    print("COVERED")
    return 0


if __name__ == "__main__":
    sys.exit(main())

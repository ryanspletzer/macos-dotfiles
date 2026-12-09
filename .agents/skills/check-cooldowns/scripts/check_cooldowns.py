#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Report where the dependency release cool-down is missing or too short.

New dependency releases should wait a few days (default 3) before being
installed. Each package manager is configured in a different place; this
script checks the machine-level configs (npm, bun, pnpm, nuget, uv) and, for
every local repo clone, Dependabot cooldowns, uv project `exclude-newer`
settings, and GitHub Actions workflow commands that resolve packages fresh.
It is deterministic, read-only and offline: it never edits files and its only
subprocesses are `git remote get-url origin` and `git ls-files`.

Usage:
  check_cooldowns.py [--git-root PATH] [--repo NAME ...] [--no-home]
                     [--no-machine] [--owner NAME] [--all-repos]
                     [--days N] [--all] [--json]

  --git-root    Root directory containing repo clones (default: ~/git).
  --repo        Limit the scan to this repo (by directory name; "home"
                selects the home repo). Repeatable, and overrides the
                owner filter.
  --no-home     Skip scanning the home-folder repo.
  --no-machine  Skip the machine-level checks.
  --owner       Only scan repos whose origin remote belongs to this
                GitHub owner (default: ryanspletzer).
  --all-repos   Scan every repo regardless of origin owner.
  --days        Required cool-down in days (default: 3).
  --all         Include OK findings in the human report (JSON always
                includes everything).
  --json        Emit the full findings list as a JSON array.

Verdicts: FORBIDDEN, MISSING, WEAK, UNGATED, UNKNOWN, OK.
The exit code is 0 whenever the scan ran, and 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

VERDICT_ORDER = ["FORBIDDEN", "MISSING", "WEAK", "UNGATED", "UNKNOWN", "OK"]

Finding = dict[str, Any]


def finding(
    scope: str,
    check: str,
    verdict: str,
    file: str,
    detail: str,
    line: int | None = None,
) -> Finding:
    """Build a finding dict."""
    return {
        "scope": scope,
        "check": check,
        "verdict": verdict,
        "file": file,
        "line": line,
        "detail": detail,
    }


def _read(path: Path) -> str | None:
    """Return the file's text, or None when it cannot be read."""
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return None


# --- Machine checks -------------------------------------------------------------


def _numeric_check(
    check: str,
    shown: str,
    key: str,
    value: str | int | float | None,
    required: int,
    unit: str,
    line: int | None = None,
) -> Finding:
    """Compare a numeric setting against the required minimum."""
    if value is None:
        return finding("machine", check, "MISSING", shown, f"{key} is not set", line)
    if isinstance(value, bool):
        return finding("machine", check, "UNKNOWN", shown, f"{key} is not a number", line)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return finding(
            "machine", check, "UNKNOWN", shown, f"{key} has unreadable value {value!r}", line
        )
    if number < required:
        return finding(
            "machine",
            check,
            "WEAK",
            shown,
            f"{key}={value} {unit}, needs >= {required}",
            line,
        )
    return finding("machine", check, "OK", shown, f"{key}={value} {unit}", line)


def check_npm(home: Path, days: int) -> list[Finding]:
    """`~/.npmrc` must set min-release-age (days)."""
    shown = "~/.npmrc"
    text = _read(home / ".npmrc")
    if text is None:
        return [finding("machine", "npm", "MISSING", shown, "file is missing or unreadable")]
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = re.match(r"^\s*min-release-age\s*=\s*(\S+)", line)
        if m:
            return [
                _numeric_check("npm", shown, "min-release-age", m.group(1), days, "days", lineno)
            ]
    return [finding("machine", "npm", "MISSING", shown, "min-release-age is not set")]


def check_bun(home: Path, days: int) -> list[Finding]:
    """`~/.bunfig.toml` must set [install] minimumReleaseAge (seconds)."""
    shown = "~/.bunfig.toml"
    text = _read(home / ".bunfig.toml")
    if text is None:
        return [finding("machine", "bun", "MISSING", shown, "file is missing or unreadable")]
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return [finding("machine", "bun", "UNKNOWN", shown, f"TOML parse error: {exc}")]
    install = data.get("install")
    value = install.get("minimumReleaseAge") if isinstance(install, dict) else None
    return [_numeric_check("bun", shown, "minimumReleaseAge", value, days * 86400, "seconds")]


def check_pnpm(home: Path, days: int) -> list[Finding]:
    """`~/.config/pnpm/config.yaml` must set minimumReleaseAge (minutes)."""
    shown = "~/.config/pnpm/config.yaml"
    text = _read(home / ".config" / "pnpm" / "config.yaml")
    if text is None:
        return [finding("machine", "pnpm", "MISSING", shown, "file is missing or unreadable")]
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = re.match(r"^minimumReleaseAge:\s*[\"']?([^\s\"'#]+)", line)
        if m:
            return [
                _numeric_check(
                    "pnpm", shown, "minimumReleaseAge", m.group(1), days * 1440, "minutes", lineno
                )
            ]
    return [finding("machine", "pnpm", "MISSING", shown, "minimumReleaseAge is not set")]


def check_nuget(home: Path, days: int) -> list[Finding]:
    """The nuget.org source must set minPublishAgeHours; silent if not applicable."""
    shown = "~/.nuget/NuGet/NuGet.Config"
    path = home / ".nuget" / "NuGet" / "NuGet.Config"
    if not path.is_file():
        return []
    text = _read(path)
    if text is None:
        return [finding("machine", "nuget", "UNKNOWN", shown, "file is unreadable")]
    try:
        root = ET.fromstring(text)  # noqa: S314 - parses the user's own NuGet.Config, not untrusted input
    except ET.ParseError as exc:
        return [finding("machine", "nuget", "UNKNOWN", shown, f"XML parse error: {exc}")]
    source = None
    for sources in root.iter("packageSources"):
        for add in sources.findall("add"):
            if add.get("key", "").lower() == "nuget.org":
                source = add
    if source is None:
        return []
    value = source.get("minPublishAgeHours")
    return [_numeric_check("nuget", shown, "minPublishAgeHours", value, days * 24, "hours")]


def check_uv_user_level(home: Path, environ: Mapping[str, str]) -> list[Finding]:
    """A user-level uv exclude-newer is forbidden (breaks other projects' locks)."""
    shown = "~/.config/uv/uv.toml"
    detail = "user-level exclude-newer invalidates the lockfile of projects that do not set it"
    found: list[Finding] = []
    path = home / ".config" / "uv" / "uv.toml"
    if path.is_file():
        text = _read(path)
        if text is None:
            found.append(
                finding("machine", "uv-user-level", "UNKNOWN", shown, "file is unreadable")
            )
        else:
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                found.append(
                    finding(
                        "machine", "uv-user-level", "UNKNOWN", shown, f"TOML parse error: {exc}"
                    )
                )
            else:
                if "exclude-newer" in data:
                    found.append(finding("machine", "uv-user-level", "FORBIDDEN", shown, detail))
    if "UV_EXCLUDE_NEWER" in environ:
        found.append(
            finding("machine", "uv-user-level", "FORBIDDEN", "env:UV_EXCLUDE_NEWER", detail)
        )
    if not found:
        found.append(
            finding("machine", "uv-user-level", "OK", shown, "no user-level exclude-newer")
        )
    return found


def machine_findings(home: Path, days: int, environ: Mapping[str, str]) -> list[Finding]:
    """Run every machine-level check."""
    out: list[Finding] = []
    out.extend(check_npm(home, days))
    out.extend(check_bun(home, days))
    out.extend(check_pnpm(home, days))
    out.extend(check_nuget(home, days))
    out.extend(check_uv_user_level(home, environ))
    return out


# --- Repo check: dependabot -------------------------------------------------------

ECOSYSTEM_RE = re.compile(r"^\s*-\s*package-ecosystem:\s*[\"']?([^\"'\s#]+)")
DIRECTORY_RE = re.compile(r"^\s*directory:\s*[\"']?([^\"'\s#]+)")
COOLDOWN_RE = re.compile(r"^(\s*)cooldown:\s*(?:#.*)?$")
DEFAULT_DAYS_RE = re.compile(r"^\s*default-days:\s*[\"']?(\d+)[\"']?\s*(?:#.*)?$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def check_dependabot(
    repo_path: Path, tracked: list[str], days: int, label: str = "repo"
) -> list[Finding]:
    """One finding per Dependabot update entry."""
    out: list[Finding] = []
    for rel in sorted(tracked):
        if rel not in (".github/dependabot.yml", ".github/dependabot.yaml"):
            continue
        text = _read(repo_path / rel)
        if text is None:
            out.append(finding(label, "dependabot", "UNKNOWN", rel, "file is unreadable"))
            continue
        lines = text.splitlines()
        starts = [i for i, ln in enumerate(lines) if ECOSYSTEM_RE.match(ln)]
        for n, start in enumerate(starts):
            end = starts[n + 1] if n + 1 < len(starts) else len(lines)
            ecosystem = ECOSYSTEM_RE.match(lines[start]).group(1)  # type: ignore[union-attr]
            directory = None
            cooldown_idx = None
            for i in range(start, end):
                dm = DIRECTORY_RE.match(lines[i])
                if dm and directory is None:
                    directory = dm.group(1)
                if cooldown_idx is None and COOLDOWN_RE.match(lines[i]):
                    cooldown_idx = i
            where = f"{ecosystem} (directory {directory})" if directory else ecosystem
            if cooldown_idx is None:
                out.append(
                    finding(
                        label,
                        "dependabot",
                        "MISSING",
                        rel,
                        f"{where}: no cooldown block",
                        start + 1,
                    )
                )
                continue
            base = _indent(lines[cooldown_idx])
            value = None
            value_line = None
            for i in range(cooldown_idx + 1, end):
                ln = lines[i]
                if not ln.strip() or ln.lstrip().startswith("#"):
                    continue
                if _indent(ln) <= base:
                    break
                dd = DEFAULT_DAYS_RE.match(ln)
                if dd:
                    value, value_line = int(dd.group(1)), i + 1
                    break
            if value is None:
                out.append(
                    finding(
                        label,
                        "dependabot",
                        "UNKNOWN",
                        rel,
                        f"{where}: cooldown has no readable default-days",
                        cooldown_idx + 1,
                    )
                )
            elif value < days:
                out.append(
                    finding(
                        label,
                        "dependabot",
                        "WEAK",
                        rel,
                        f"{where}: default-days {value}, needs >= {days}",
                        value_line,
                    )
                )
            else:
                out.append(
                    finding(
                        label, "dependabot", "OK", rel, f"{where}: default-days {value}", value_line
                    )
                )
    return out


# --- Repo check: uv projects ------------------------------------------------------


def _exclude_newer(path: Path, is_pyproject: bool) -> tuple[str, str]:
    """Return (state, value): state is "set", "absent" or "error"."""
    text = _read(path)
    if text is None:
        return ("absent", "") if not path.exists() else ("error", "unreadable")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return "error", f"TOML parse error: {exc}"
    if is_pyproject:
        tool = data.get("tool")
        uv = tool.get("uv") if isinstance(tool, dict) else None
        section: Any = uv if isinstance(uv, dict) else {}
    else:
        section = data
    if "exclude-newer" in section:
        return "set", str(section["exclude-newer"])
    return "absent", ""


def check_uv_project(repo_path: Path, tracked: list[str], label: str = "repo") -> list[Finding]:
    """Each tracked uv.lock needs exclude-newer in its sibling pyproject/uv.toml."""
    out: list[Finding] = []
    for rel in sorted(tracked):
        if Path(rel).name != "uv.lock":
            continue
        parent = Path(rel).parent
        pyproject_rel = (parent / "pyproject.toml").as_posix()
        uvtoml_rel = (parent / "uv.toml").as_posix()
        results = [
            (pyproject_rel, _exclude_newer(repo_path / pyproject_rel, True)),
            (uvtoml_rel, _exclude_newer(repo_path / uvtoml_rel, False)),
        ]
        hit = next(((f, v) for f, (s, v) in results if s == "set"), None)
        err = next(((f, v) for f, (s, v) in results if s == "error"), None)
        if hit:
            out.append(finding(label, "uv-project", "OK", hit[0], f"exclude-newer = {hit[1]}"))
        elif err:
            out.append(finding(label, "uv-project", "UNKNOWN", err[0], err[1]))
        else:
            out.append(
                finding(
                    label,
                    "uv-project",
                    "MISSING",
                    pyproject_rel,
                    "no exclude-newer in sibling pyproject.toml or uv.toml",
                )
            )
    return out


def repo_sets_exclude_newer(repo_path: Path, tracked: list[str]) -> bool:
    """True if any tracked pyproject.toml/uv.toml sets exclude-newer."""
    for rel in tracked:
        name = Path(rel).name
        if name in ("pyproject.toml", "uv.toml"):
            state, _ = _exclude_newer(repo_path / rel, name == "pyproject.toml")
            if state == "set":
                return True
    return False


# --- Repo check: workflows --------------------------------------------------------

WORKFLOW_RE = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
SEGMENT_SPLIT_RE = re.compile(r"&&|\|\||;|\||\$\(|`")
ENV_ASSIGN_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+")
NON_COMMAND_RE = re.compile(r"^\s*(?:-\s+)?(?:name|uses):")
UV_WITH_RE = re.compile(r"(?:^|\s)(?:--with|-w)(?=[\s=]|$)")
NPM_GLOBAL_RE = re.compile(r"(?:^|\s)(?:-g|--global)(?=\s|$)")
PNPM_ADD_RE = re.compile(r"^pnpm\s+(?:dlx|add|update|up|upgrade)(?=\s|$)")


def _command_text(line: str) -> str | None:
    """Return the command text of a workflow line, or None if it is not a command.

    Heuristic (deliberately simple and conservative): a line is a candidate
    only if it is not a comment and not a `name:`/`uses:` key. We drop a
    leading `- `, `run:` and quote, then split what is left at command
    separators (`&&`, `||`, `;`, `|`, `$(`, backtick). A tool only counts when
    it sits at the start of a segment (after optional `VAR=value` prefixes), so
    URLs and prose mentioning `uvx` or `bunx` do not match.
    """
    if line.lstrip().startswith("#") or NON_COMMAND_RE.match(line):
        return None
    text = line.strip()
    text = re.sub(r"^-\s+", "", text)
    text = re.sub(r"^run:\s*", "", text)
    text = text.lstrip("\"'").strip()
    return text or None


def _segments(text: str) -> list[str]:
    out = []
    for seg in SEGMENT_SPLIT_RE.split(text):
        seg = ENV_ASSIGN_RE.sub("", seg.strip())
        if seg:
            out.append(seg)
    return out


def _package_name(segment: str) -> str | None:
    """First non-flag token after the command, with a trailing @version stripped."""
    tokens = segment.split()
    start = 2 if tokens and tokens[0] == "bun" else 1
    for tok in tokens[start:]:
        if tok.startswith("-"):
            continue
        tok = tok.strip("\"'")
        if tok.startswith("@"):
            at = tok.find("@", 1)
            return tok if at == -1 else tok[:at]
        return tok.split("@", 1)[0]
    return None


def _classify(segment: str) -> tuple[str, str] | None:
    """Return (family, kind) for a segment that resolves packages fresh."""
    if re.match(r"^uvx\s+\S", segment):
        return "uv", "tool"
    if re.match(r"^uv\s+tool\s+(?:install|run|upgrade)(?=\s|$)", segment):
        return "uv", "tool"
    if re.match(r"^uv\s+pip\s+install(?=\s|$)", segment):
        return "uv", "project"
    if re.match(r"^uv\s+run(?=\s|$)", segment) and UV_WITH_RE.search(segment):
        return "uv", "project"
    if re.match(r"^npx\s+\S", segment):
        return "npm", "exec"
    if re.match(r"^npm\s+(?:install|i|exec|update)(?=\s|$)", segment):
        return "npm", "install"
    if re.match(r"^bunx\s+\S", segment) or re.match(r"^bun\s+x\s+\S", segment):
        return "bun", "exec"
    if re.match(r"^bun\s+(?:add|update)(?=\s|$)", segment):
        return "bun", "install"
    if re.match(r"^bun\s+install(?=\s|$)", segment) and "--frozen-lockfile" not in segment:
        return "bun", "install"
    if PNPM_ADD_RE.match(segment):
        return "pnpm", "install"
    if re.match(r"^pnpm\s+(?:install|i)(?=\s|$)", segment) and "--frozen-lockfile" not in segment:
        return "pnpm", "install"
    return None


def _root_package_deps(repo_path: Path, tracked: list[str]) -> set[str]:
    names: set[str] = set()
    text = _read(repo_path / "package.json") if "package.json" in tracked else None
    try:
        data = json.loads(text) if text is not None else None
    except ValueError:
        data = None
    if isinstance(data, dict):
        for key in ("dependencies", "devDependencies"):
            section = data.get(key)
            if isinstance(section, dict):
                names.update(section)
    return names | _locked_names(repo_path, tracked)


BUN_LOCK_NAME_RE = re.compile(r'^\s+"((?:@[^"/\s]+/)?[^"@/\s]+)":\s*\[', re.MULTILINE)
NPM_LOCK_NAME_RE = re.compile(r'"node_modules/((?:@[^"/]+/)?[^"/]+)":')


def _locked_names(repo_path: Path, tracked: list[str]) -> set[str]:
    """Package names pinned in a tracked root lockfile.

    A package that a dependency pulls in (`playwright` via `@playwright/test`)
    is installed from the lockfile too, so `bunx`/`npx` runs that copy
    instead of resolving a fresh one.
    """
    names: set[str] = set()
    for lock, pattern in (
        ("bun.lock", BUN_LOCK_NAME_RE),
        ("package-lock.json", NPM_LOCK_NAME_RE),
    ):
        if lock in tracked:
            names.update(pattern.findall(_read(repo_path / lock) or ""))
    return names


def _bunfig_gated(repo_path: Path, tracked: list[str], days: int) -> bool:
    if "bunfig.toml" not in tracked:
        return False
    text = _read(repo_path / "bunfig.toml")
    if text is None:
        return False
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return False
    install = data.get("install")
    value = install.get("minimumReleaseAge") if isinstance(install, dict) else None
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= days * 86400


def _npmrc_gated(repo_path: Path, tracked: list[str]) -> bool:
    if ".npmrc" not in tracked:
        return False
    text = _read(repo_path / ".npmrc") or ""
    return any(re.match(r"^\s*min-release-age\s*=", ln) for ln in text.splitlines())


def _pnpm_gated(repo_path: Path, tracked: list[str]) -> bool:
    if "pnpm-workspace.yaml" not in tracked:
        return False
    text = _read(repo_path / "pnpm-workspace.yaml") or ""
    return any(re.match(r"^\s*minimumReleaseAge:", ln) for ln in text.splitlines())


def check_workflows(
    repo_path: Path,
    tracked: list[str],
    days: int,
    label: str = "repo",
    uv_gated: bool | None = None,
) -> list[Finding]:
    """One finding per workflow line that resolves packages fresh."""
    if uv_gated is None:
        uv_gated = repo_sets_exclude_newer(repo_path, tracked)
    deps = _root_package_deps(repo_path, tracked)
    npmrc_ok = _npmrc_gated(repo_path, tracked)
    bunfig_ok = _bunfig_gated(repo_path, tracked, days)
    pnpm_ok = _pnpm_gated(repo_path, tracked)

    out: list[Finding] = []
    for rel in sorted(tracked):
        if not WORKFLOW_RE.match(rel):
            continue
        text = _read(repo_path / rel)
        if text is None:
            continue
        file_uv_env = "UV_EXCLUDE_NEWER" in text
        file_npm_env = "npm_config_min_release_age" in text.lower()
        for lineno, line in enumerate(text.splitlines(), start=1):
            cmd = _command_text(line)
            if cmd is None:
                continue
            results: list[tuple[bool, str]] = []
            for seg in _segments(cmd):
                kind = _classify(seg)
                if kind is None:
                    continue
                family, sub = kind
                gate: str | None = None
                if family == "uv":
                    if "--exclude-newer" in line:
                        gate = "--exclude-newer on the line"
                    elif file_uv_env:
                        gate = "UV_EXCLUDE_NEWER in the workflow"
                    elif sub == "project" and "--no-project" not in line and uv_gated:
                        gate = "project exclude-newer applies"
                elif family == "npm":
                    pkg = _package_name(seg) if sub == "exec" else None
                    if pkg and pkg in deps:
                        gate = "runs the locked local install"
                    elif "--min-release-age" in line:
                        gate = "--min-release-age on the line"
                    elif file_npm_env:
                        gate = "NPM_CONFIG_MIN_RELEASE_AGE in the workflow"
                    elif npmrc_ok and not NPM_GLOBAL_RE.search(seg):
                        # npm does not read the project .npmrc in global mode
                        gate = "repo .npmrc sets min-release-age"
                elif family == "bun":
                    pkg = _package_name(seg) if sub == "exec" else None
                    if pkg and pkg in deps:
                        gate = "runs the locked local install"
                    elif bunfig_ok:
                        gate = "repo bunfig.toml sets minimumReleaseAge"
                elif family == "pnpm" and pnpm_ok:
                    gate = "repo pnpm-workspace.yaml sets minimumReleaseAge"
                results.append((gate is not None, gate or ""))
            if not results:
                continue
            shown = cmd[:100]
            bad = next((r for r in results if not r[0]), None)
            if bad is not None:
                out.append(finding(label, "workflow", "UNGATED", rel, shown, lineno))
            else:
                out.append(
                    finding(label, "workflow", "OK", rel, f"{results[0][1]}: {shown}", lineno)
                )
    return out


# --- Repo discovery ---------------------------------------------------------------

GITHUB_REMOTE_OWNER_RE = re.compile(r"^(?:https://github\.com/|git@github\.com:)([^/\s]+)/")


def origin_owner(repo_path: Path) -> str | None:
    """Return the GitHub owner of the repo's origin remote, or None."""
    result = subprocess.run(
        ["git", "-C", str(repo_path), "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    m = GITHUB_REMOTE_OWNER_RE.match(result.stdout.strip())
    return m.group(1) if m else None


def discover_repos(
    git_root: Path,
    include_home: bool,
    repo_filter: set[str] | None,
    owner: str | None,
) -> list[tuple[str, Path]]:
    """Return sorted (label, path) pairs for repos to scan.

    `label` is the directory name (or "home" for the home repo) and doubles
    as the value matched against --repo. When `owner` is set and no explicit
    --repo filter is given, repos under the git root whose origin remote
    belongs to a different GitHub owner (clones of other people's repos)
    are skipped; the home repo is always the user's own.
    """
    repos: list[tuple[str, Path]] = []

    if git_root.is_dir():
        for entry in sorted(git_root.iterdir()):
            if not entry.is_dir():
                continue
            if not (entry / ".git").exists():
                continue
            if (
                owner is not None
                and repo_filter is None
                and (origin_owner(entry) or "").lower() != owner.lower()
            ):
                continue
            repos.append((entry.name, entry))

    if include_home:
        repos.append(("home", Path.home()))

    if repo_filter is not None:
        repos = [(name, path) for name, path in repos if name in repo_filter]

    repos.sort(key=lambda pair: pair[0])
    return repos


def tracked_files(repo_path: Path) -> list[str] | None:
    """Return the repo's tracked files via `git ls-files`, or None on failure."""
    result = subprocess.run(
        ["git", "-C", str(repo_path), "ls-files", "-z"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return sorted(p for p in result.stdout.split("\0") if p)


def scan_repo(label: str, repo_path: Path, days: int) -> list[Finding]:
    """Run every repo check against one repo."""
    tracked = tracked_files(repo_path)
    if tracked is None:
        return [finding(label, "scan", "UNKNOWN", ".", "git ls-files failed")]
    out: list[Finding] = []
    out.extend(check_dependabot(repo_path, tracked, days, label))
    out.extend(check_uv_project(repo_path, tracked, label))
    out.extend(
        check_workflows(
            repo_path, tracked, days, label, repo_sets_exclude_newer(repo_path, tracked)
        )
    )
    return out


# --- Report -----------------------------------------------------------------------


def scope_key(scope: str) -> tuple[int, str]:
    """Machine first, then the home repo, then other repos by name."""
    if scope == "machine":
        return (0, "")
    if scope == "home":
        return (1, "")
    return (2, scope)


def sort_findings(findings: list[Finding]) -> list[Finding]:
    """Deterministic ordering: scope, file, line, check."""
    return sorted(
        findings,
        key=lambda f: (scope_key(f["scope"]), f["file"], f["line"] or 0, f["check"]),
    )


def print_human_report(findings: list[Finding], show_all: bool, repos_scanned: int) -> None:
    """Print the grouped human report: machine section, then per-repo sections."""
    ordered = sort_findings(findings)
    scopes = sorted({f["scope"] for f in ordered}, key=scope_key)
    for scope in scopes:
        group = [f for f in ordered if f["scope"] == scope]
        visible = [f for f in group if show_all or f["verdict"] != "OK"]
        if not visible and scope != "machine":
            continue
        print(scope)
        # Worst verdicts first within a section; sort is stable so the
        # (file, line, check) order is kept inside each verdict.
        visible.sort(key=lambda f: VERDICT_ORDER.index(f["verdict"]))
        for f in visible:
            loc = f["file"] + (f":{f['line']}" if f["line"] else "")
            print(f"  [{f['verdict']}] {f['check']}  {loc}  {f['detail']}")
        if not visible:
            print("  (nothing to report)")
        print()

    counts = Counter(f["verdict"] for f in findings)
    parts = [f"{counts[v]} {v}" for v in VERDICT_ORDER if counts[v]]
    summary = ", ".join(parts) if parts else "no findings"
    print(f"Summary: {summary}; {repos_scanned} repo(s) scanned")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--git-root",
        default=str(Path.home() / "git"),
        help="Root directory containing repo clones (default: ~/git).",
    )
    parser.add_argument(
        "--repo",
        action="append",
        metavar="NAME",
        help="Limit the scan to this repo by directory name "
        '("home" selects the home repo). Repeatable.',
    )
    parser.add_argument("--no-home", action="store_true", help="Skip the home-folder repo.")
    parser.add_argument("--no-machine", action="store_true", help="Skip the machine checks.")
    parser.add_argument(
        "--owner",
        default="ryanspletzer",
        help="Only scan repos whose origin remote belongs to this GitHub "
        "owner (default: ryanspletzer).",
    )
    parser.add_argument(
        "--all-repos", action="store_true", help="Scan every repo regardless of origin owner."
    )
    parser.add_argument(
        "--days", type=int, default=3, help="Required cool-down in days (default: 3)."
    )
    parser.add_argument(
        "--all", action="store_true", help="Include OK findings in the human report."
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit the full findings list as a JSON array."
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Entry point: run the checks and print the report."""
    args = parse_args(argv)
    if args.days < 0:
        print("error: --days must be non-negative", file=sys.stderr)
        return 2

    git_root = Path(args.git_root).expanduser()
    repo_filter = set(args.repo) if args.repo else None
    include_home = not args.no_home and (repo_filter is None or "home" in repo_filter)
    owner = None if args.all_repos else args.owner
    repos = discover_repos(git_root, include_home, repo_filter, owner)

    findings: list[Finding] = []
    if not args.no_machine:
        findings.extend(machine_findings(Path.home(), args.days, os.environ))
    for label, path in repos:
        findings.extend(scan_repo(label, path, args.days))

    if args.json:
        print(json.dumps(sort_findings(findings), indent=2))
        return 0

    print_human_report(findings, args.all, len(repos))
    return 0


if __name__ == "__main__":
    sys.exit(main())

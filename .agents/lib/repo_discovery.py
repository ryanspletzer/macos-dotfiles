"""Shared repo discovery for the skill scripts.

Finds the repos a skill should act on: the home-folder repo plus every git
repo under a git root (default `~/git`) whose `origin` remote belongs to a
given GitHub owner. Imported by the check-* and *-uv-* skill scripts.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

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

"""Tests for the shared repo discovery module and its callers.

Loads ~/.agents/lib/repo_discovery.py by path and exercises it against real
`git init` repos in temp dirs (no network). Also guards that the skill scripts
import the shared module rather than carrying their own copies, and tests the
home-first ordering in update_uv_pins.py.
"""

import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LIB = REPO / ".agents/lib/repo_discovery.py"
SKILLS = REPO / ".agents/skills"
SCRIPTS = [
    SKILLS / "check-cooldowns/scripts/check_cooldowns.py",
    SKILLS / "check-pinned-tools/scripts/check_pinned_tools.py",
    SKILLS / "check-stale-locks/scripts/check_stale_locks.py",
    SKILLS / "update-uv-pins/scripts/update_uv_pins.py",
]
OWNER = "ryanspletzer"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rd():
    return load("repo_discovery", LIB)


def make_repo(root: Path, name: str, origin: str | None) -> Path:
    path = root / name
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if origin is not None:
        subprocess.run(["git", "-C", str(path), "remote", "add", "origin", origin], check=True)
    return path


@pytest.fixture
def root(tmp_path):
    make_repo(tmp_path, "mine-ssh", f"git@github.com:{OWNER}/mine-ssh.git")
    make_repo(tmp_path, "mine-https", f"https://github.com/{OWNER}/mine-https.git")
    make_repo(tmp_path, "mine-case", "https://github.com/RyanSpletzer/mine-case.git")
    make_repo(tmp_path, "theirs", "https://github.com/microsoft/theirs.git")
    make_repo(tmp_path, "no-origin", None)
    make_repo(tmp_path, "not-github", "https://example.com/ryanspletzer/x.git")
    (tmp_path / "plain-dir").mkdir()
    (tmp_path / "file.txt").write_text("x")
    return tmp_path


@pytest.fixture(autouse=True)
def fake_home(monkeypatch, tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    return home


def labels(repos):
    return [label for label, _ in repos]


def test_origin_owner_ssh_and_https(rd, root):
    assert rd.origin_owner(root / "mine-ssh") == OWNER
    assert rd.origin_owner(root / "mine-https") == OWNER
    assert rd.origin_owner(root / "theirs") == "microsoft"


def test_origin_owner_none_without_origin_or_github_url(rd, root):
    assert rd.origin_owner(root / "no-origin") is None
    assert rd.origin_owner(root / "not-github") is None


def test_owner_filter_keeps_only_matching_owner(rd, root):
    repos = rd.discover_repos(root, False, None, OWNER)
    assert labels(repos) == ["mine-case", "mine-https", "mine-ssh"]


def test_non_matching_no_origin_and_non_git_skipped(rd, root):
    found = labels(rd.discover_repos(root, False, None, OWNER))
    for skipped in ("theirs", "no-origin", "not-github", "plain-dir", "file.txt"):
        assert skipped not in found


def test_all_repos_when_owner_is_none(rd, root):
    found = labels(rd.discover_repos(root, False, None, None))
    assert found == ["mine-case", "mine-https", "mine-ssh", "no-origin", "not-github", "theirs"]


def test_explicit_repo_names_override_owner_filter(rd, root):
    repos = rd.discover_repos(root, False, {"theirs", "no-origin"}, OWNER)
    assert labels(repos) == ["no-origin", "theirs"]


def test_home_included_and_excluded(rd, root, fake_home):
    with_home = rd.discover_repos(root, True, None, OWNER)
    assert ("home", fake_home) in with_home
    assert "home" not in labels(rd.discover_repos(root, False, None, OWNER))


def test_repo_filter_home_only(rd, root, fake_home):
    assert rd.discover_repos(root, True, {"home"}, OWNER) == [("home", fake_home)]
    assert rd.discover_repos(root, False, {"home"}, OWNER) == []


def test_results_sorted_by_label(rd, root):
    found = labels(rd.discover_repos(root, True, None, None))
    assert found == sorted(found)


def test_missing_git_root_yields_only_home(rd, tmp_path, fake_home):
    assert rd.discover_repos(tmp_path / "nope", True, None, OWNER) == [("home", fake_home)]
    assert rd.discover_repos(tmp_path / "nope", False, None, OWNER) == []


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_scripts_do_not_redefine_discovery(script):
    text = script.read_text()
    assert not re.search(r"^def (origin_owner|discover_repos)\b", text, re.MULTILINE)
    assert "GITHUB_REMOTE_OWNER_RE" not in text
    assert re.search(r"^from repo_discovery import .*discover_repos", text, re.MULTILINE)


def test_update_uv_pins_home_first():
    mod = load("update_uv_pins", SCRIPTS[3])
    repos = [("a", Path("/a")), ("home", Path("/h")), ("z", Path("/z"))]
    assert mod.home_first(repos) == [("home", Path("/h")), ("a", Path("/a")), ("z", Path("/z"))]
    assert mod.home_first([]) == []

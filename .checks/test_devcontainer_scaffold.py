"""Tests for the devcontainer skill's scaffold script.

Loads ~/.agents/skills/devcontainer/scripts/scaffold_devcontainer.py by path and
exercises devcontainer.json creation, the extensions.json edit, and the dry-run
and apply cycle inside tmp_path. No network, no docker.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/devcontainer/scripts/scaffold_devcontainer.py"
RC = "ms-vscode-remote.remote-containers"


@pytest.fixture(scope="module")
def sc():
    spec = importlib.util.spec_from_file_location("scaffold_devcontainer", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolves annotations through sys.modules
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "demo-repo"
    (root / ".git").mkdir(parents=True)
    return root


def write_extensions(root, text):
    (root / ".vscode").mkdir(exist_ok=True)
    (root / ".vscode/extensions.json").write_text(text)


def go(sc, path, apply=False):
    args = sc.parse_args(["--path", str(path), *(["--apply"] if apply else [])])
    return sc.run(args)


def snapshot(path):
    return {str(p.relative_to(path)): p.read_text() for p in path.rglob("*") if p.is_file()}


def test_blocked_without_git_or_directory(sc, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert go(sc, plain)["outcome"] == "BLOCKED"
    assert go(sc, tmp_path / "nope")["outcome"] == "BLOCKED"


def test_fresh_repo_creates_named_config_without_customizations(sc, repo):
    result = go(sc, repo, apply=True)
    assert result["outcome"] == "CHANGED"
    config = json.loads((repo / ".devcontainer/devcontainer.json").read_text())
    assert config["name"] == "demo-repo"
    assert "customizations" not in config
    assert "image" in config
    assert not (repo / ".vscode").exists()
    assert any(".vscode/extensions.json" in n for n in result["notes"])


def test_extensions_merged_deduped_and_remote_containers_split(sc, repo):
    write_extensions(
        repo,
        json.dumps({"recommendations": ["a.one", RC, "A.One", "b.two"], "unwanted": ["x.y"]}),
    )
    go(sc, repo, apply=True)
    text = (repo / ".devcontainer/devcontainer.json").read_text()
    assert text.endswith("}\n")
    config = json.loads(text)
    assert config["customizations"]["vscode"]["extensions"] == ["a.one", "b.two"]
    assert list(config)[-1] == "customizations"
    edited = json.loads((repo / ".vscode/extensions.json").read_text())
    assert edited["recommendations"] == ["a.one", RC, "A.One", "b.two"]
    assert edited["unwanted"] == ["x.y"]


def test_remote_containers_appended_when_missing(sc, repo):
    write_extensions(repo, json.dumps({"recommendations": ["a.one"], "unwanted": ["x.y"]}))
    result = go(sc, repo, apply=True)
    edit = next(a for a in result["actions"] if a["path"] == ".vscode/extensions.json")
    assert edit["kind"] == "edit"
    edited = json.loads((repo / ".vscode/extensions.json").read_text())
    assert edited == {"recommendations": ["a.one", RC], "unwanted": ["x.y"]}
    assert (repo / ".vscode/extensions.json").read_text().endswith("}\n")


def test_remote_containers_check_is_case_insensitive(sc, repo):
    write_extensions(repo, json.dumps({"recommendations": [RC.upper()]}))
    result = go(sc, repo)
    assert [a["path"] for a in result["actions"]] == [".devcontainer/devcontainer.json"]


def test_jsonc_extensions_left_alone_with_note(sc, repo):
    jsonc = '{\n  // comment\n  "recommendations": ["a.one"]\n}\n'
    write_extensions(repo, jsonc)
    result = go(sc, repo, apply=True)
    assert (repo / ".vscode/extensions.json").read_text() == jsonc
    config = json.loads((repo / ".devcontainer/devcontainer.json").read_text())
    assert "customizations" not in config
    assert any("not strict JSON" in n for n in result["notes"])
    assert all(a["path"] != ".vscode/extensions.json" for a in result["actions"])


@pytest.mark.parametrize("name", [".devcontainer/devcontainer.json", ".devcontainer.json"])
def test_existing_config_left_byte_for_byte(sc, repo, name):
    target = repo / name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(b'{"image": "x"}  \n')
    write_extensions(repo, json.dumps({"recommendations": [RC]}))
    before = snapshot(repo)
    result = go(sc, repo, apply=True)
    assert result["outcome"] == "IN_SYNC"
    assert result["actions"] == []
    assert any("left alone" in n for n in result["notes"])
    assert snapshot(repo) == before


def test_existing_config_still_gets_remote_containers(sc, repo):
    (repo / ".devcontainer.json").write_text("{}\n")
    write_extensions(repo, json.dumps({"recommendations": ["a.one"]}))
    result = go(sc, repo, apply=True)
    assert result["outcome"] == "CHANGED"
    assert [a["path"] for a in result["actions"]] == [".vscode/extensions.json"]
    assert (repo / ".devcontainer.json").read_text() == "{}\n"


def test_dry_run_writes_nothing(sc, repo):
    write_extensions(repo, json.dumps({"recommendations": ["a.one"]}))
    before = snapshot(repo)
    result = go(sc, repo)
    assert result["outcome"] == "WOULD_CHANGE"
    assert snapshot(repo) == before


def test_apply_twice_changed_then_in_sync(sc, repo):
    write_extensions(repo, json.dumps({"recommendations": ["a.one"]}))
    assert go(sc, repo, apply=True)["outcome"] == "CHANGED"
    assert go(sc, repo, apply=True)["outcome"] == "IN_SYNC"


def test_exit_codes(sc):
    assert sc.EXIT_CODES["BLOCKED"] == 2
    assert sc.EXIT_CODES["FAILED"] == 1


def test_json_output_shape(sc, repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["scaffold_devcontainer.py", "--path", str(repo), "--json"])
    with pytest.raises(SystemExit) as exit_info:
        sc.main()
    assert exit_info.value.code == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"outcome", "path", "actions", "notes", "error"}
    assert data["outcome"] == "WOULD_CHANGE"
    assert data["actions"][0]["path"] == ".devcontainer/devcontainer.json"
    assert data["actions"][0]["kind"] == "create"
    assert set(data["actions"][0]) == {"path", "kind", "diff"}


def test_next_steps_printed_only_when_something_changes(sc, repo):
    changed = sc.render(go(sc, repo), apply=False)
    assert "make -C ~/git/claude-devcontainer build" in changed
    (repo / ".devcontainer.json").write_text("{}\n")
    assert "Next steps" not in sc.render(go(sc, repo), apply=False)

"""Tests for the open-pr skill's script.

Loads ~/.agents/skills/open-pr/scripts/open_pr.py by path and exercises the
format validation, mode selection, every BLOCKED reason, command
construction, failure cleanup (with stubbed git and gh), and exit codes.
No git, gh, or network.
"""

import importlib.util
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/open-pr/scripts/open_pr.py"

URL = "https://github.com/ryanspletzer/dotfiles"


@pytest.fixture(scope="module")
def op():
    spec = importlib.util.spec_from_file_location("open_pr", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def entry(rel, **overrides):
    return {"given": rel, "rel": rel, "outside": False, "is_dir": False, **overrides}


@pytest.fixture
def facts(op):
    """Facts of a ready run from the default branch; tests override them."""
    data = op.empty_facts()
    data.update(
        in_work_tree=True,
        root="/repo",
        current="main",
        default="main",
        has_origin=True,
        owned=True,
        repo_url=URL,
        files=[entry("a.txt")],
        status={"a.txt": " M"},
        branch_valid=True,
        message="feat: add thing\n\nWhy.\n",
        pr_body="What.\n",
    )
    return data


def only_reason(op, facts, fragment, requested="feat/thing"):
    reasons = op.evaluate(facts, requested, True)
    assert len(reasons) == 1, reasons
    assert fragment in reasons[0]


@pytest.mark.parametrize(
    "branch", ["feat/thing", "fix/a-b-2", "chore/refresh-uv-locks-20261222-101500", "revert/x"]
)
def test_good_branch_names(op, branch):
    assert op.branch_name_errors(branch) == []


@pytest.mark.parametrize(
    "branch",
    ["feature/thing", "thing", "feat/Thing", "feat/a_b", "feat/a--b", "feat/-a", "feat/a/b"],
)
def test_bad_branch_names(op, branch):
    assert op.branch_name_errors(branch)


@pytest.mark.parametrize(
    "subject",
    [
        "feat: add thing",
        "fix(shell): repair alias",
        "feat!: drop it",
        "refactor(api)!: rename",
        "chore: " + "x" * 65,
    ],
)
def test_good_subjects(op, subject):
    assert op.subject_errors(subject) == []


@pytest.mark.parametrize(
    ("subject", "fragment"),
    [
        ("add thing", "TYPE"),
        ("feature: add thing", "TYPE"),
        ("feat:add thing", "TYPE"),
        ("feat(): add thing", "TYPE"),
        ("feat: Add thing", "upper-case"),
        ("feat: add thing.", "period"),
        ("chore: " + "x" * 66, "73 characters"),
    ],
)
def test_bad_subjects(op, subject, fragment):
    errors = op.subject_errors(subject)
    assert len(errors) == 1
    assert fragment in errors[0]


def test_mode_selection(op):
    assert op.choose_mode("main", "main") == "A"
    assert op.choose_mode("feat/x", "main") == "B"
    assert op.choose_mode(None, "main") is None
    assert op.choose_mode("main", None) is None
    assert op.target_branch("A", "main", "feat/x") == "feat/x"
    assert op.target_branch("B", "feat/x", None) == "feat/x"


def test_ready_facts_have_no_reasons(op, facts):
    assert op.evaluate(facts, "feat/thing", True) == []
    facts["current"] = "feat/thing"
    assert op.evaluate(facts, None, True) == []
    assert op.evaluate(facts, "feat/thing", True) == []


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"has_origin": False}, "no origin"),
        ({"is_fork": True}, "opened by hand"),
        ({"operation": "MERGE_HEAD"}, "in progress"),
        ({"files": [], "status": {}}, "no FILE"),
        ({"files": [entry("../x", outside=True)]}, "outside the work tree"),
        ({"files": [entry("d", is_dir=True)]}, "is a directory"),
        ({"files": [entry("b.txt")], "status": {}}, "no change to commit"),
        ({"status": {"a.txt": "UU"}}, "conflicts"),
        ({"status": {"a.txt": " M", "b.txt": "M "}}, "unnamed paths: b.txt"),
        ({"branch_valid": False}, "not a valid branch name"),
        ({"branch_local": True}, "already exists locally"),
        ({"branch_remote": True}, "already exists on origin"),
        ({"message": None}, "message file"),
        ({"pr_body": "  \n"}, "PR body file"),
        ({"message": "feat: add thing\nmore"}, "blank line"),
        ({"errors": ["gh repo view failed: x"]}, "gh repo view failed"),
    ],
)
def test_each_condition_blocks(op, facts, overrides, fragment):
    facts.update(overrides)
    only_reason(op, facts, fragment)


def test_branch_is_required_on_the_default_branch(op, facts):
    only_reason(op, facts, "--branch is required", requested=None)


def test_branch_must_match_the_current_one(op, facts):
    facts["current"] = "feat/other"
    only_reason(op, facts, "differs from the current branch")


def test_detached_head_and_outside_work_tree(op, facts):
    facts["current"] = None
    only_reason(op, facts, "detached")
    empty = op.empty_facts()
    reasons = op.evaluate(empty, None, True)
    assert any("work tree" in r for r in reasons)
    assert any("no FILE" in r for r in reasons)
    assert any("message file" in r for r in reasons)


def test_every_reason_is_listed(op, facts):
    facts.update(is_fork=True, pr_body="", branch_local=True)
    assert len(op.evaluate(facts, "feat/thing", True)) == 3


def test_house_rules_only_in_owned_repos_and_when_enabled(op, facts):
    facts.update(message="Whatever.", current="Topic")
    assert len(op.evaluate(facts, None, True)) >= 3
    assert op.evaluate(facts, None, False) == []
    facts["owned"] = False
    assert op.evaluate(facts, None, True) == []
    assert any("skipped" in n for n in op.build_notes(facts, "B", True, False))


def test_body_is_not_validated(op, facts):
    facts["message"] = "feat: add thing\n\nAnything Goes." + "x" * 200
    assert op.evaluate(facts, "feat/thing", True) == []


def test_notes(op, facts):
    facts["status"]["other.txt"] = " M"
    facts.update(behind=True, ahead=2)
    notes = op.build_notes(facts, "A", True, False)
    assert "left uncommitted (not named): other.txt" in notes
    assert any("behind origin/main" in n for n in notes)
    assert any("2 earlier commit" in n for n in notes)


def test_parse_status_and_ls_remote(op):
    assert op.parse_status(" M a b\0?? new\0D  gone\0") == {
        "a b": " M",
        "new": "??",
        "gone": "D ",
    }
    assert op.parse_ls_remote("abc\trefs/heads/main\n") == {"refs/heads/main": "abc"}


def test_paths_to_add_and_unstage(op):
    files = [entry(n) for n in ("m", "new", "gone", "staged", "both", "m")]
    status = {"m": " M", "new": "??", "gone": " D", "staged": "D ", "both": "MM"}
    added = op.paths_to_add(files, status)
    assert added == ["m", "new", "gone", "both"]
    assert op.paths_to_unstage(added, status) == ["m", "new", "gone"]


def test_literal_pathspec(op):
    assert op.literal_pathspec("a/b.txt") == "a/b.txt"
    assert op.literal_pathspec("a*[1].txt") == ":(literal)a*[1].txt"
    assert op.literal_pathspec(":x") == ":(literal):x"


def commands(op, mode="A", add=("a.txt",), draft=False, pr_exists=False):
    return op.build_commands(
        mode, "feat/thing", list(add), "feat: add thing", "/m", "/b", URL, draft, pr_exists
    )


def test_commands_from_the_default_branch(op):
    assert commands(op) == [
        ["git", "switch", "-c", "feat/thing"],
        ["git", "add", "--", "a.txt"],
        ["git", "commit", "-F", "/m"],
        ["git", "push", "-u", "origin", "feat/thing"],
        [
            *("gh", "pr", "create", "--repo", URL, "--head", "feat/thing"),
            *("--title", "feat: add thing", "--body-file", "/b"),
        ],
    ]


def test_commands_on_a_branch(op):
    assert [c[1] for c in commands(op, mode="B")] == ["add", "commit", "push", "pr"]
    assert [c[1] for c in commands(op, mode="B", pr_exists=True)] == ["add", "commit", "push"]
    assert [c[1] for c in commands(op, mode="B", add=())] == ["commit", "push", "pr"]


def test_draft_and_no_dangerous_flags(op):
    assert commands(op, draft=True)[-1][-1] == "--draft"
    assert "--draft" not in commands(op)[-1]
    words = {word for command in commands(op, draft=True) for word in command}
    assert not words & {"--no-verify", "--no-gpg-sign", "--force", "-f", "stash", "reset"}


def test_exit_codes(op):
    assert op.EXIT_CODES == {
        "OPENED": 0,
        "UPDATED": 0,
        "WOULD_OPEN": 0,
        "WOULD_UPDATE": 0,
        "BLOCKED": 2,
        "FAILED": 1,
    }


def make_plan(op, mode="A", status=None, pr_exists=False):
    return {
        "mode": mode,
        "root": "/repo",
        "branch": "feat/thing",
        "default": "main",
        "status": status or {"a.txt": " M"},
        "add": ["a.txt"],
        "commands": commands(op, mode=mode, pr_exists=pr_exists),
        "pr_exists": pr_exists,
    }


def perform(op, monkeypatch, plan, fail=None):
    """Run a plan with stubbed git and gh; ``fail`` names the failing subcommand."""
    calls = []

    def fake(args, cwd=None):
        calls.append(args)
        if args[0] == fail:
            return subprocess.CompletedProcess(args, 1, "", "boom: nope\n")
        return subprocess.CompletedProcess(args, 0, f"{URL}/pull/9\n", "")

    monkeypatch.setattr(op, "run_git", fake)
    monkeypatch.setattr(op, "run_gh", fake)
    result = op.new_result()
    op.perform(plan, result)
    return result, calls


def test_perform_opened_and_updated(op, monkeypatch):
    result, _ = perform(op, monkeypatch, make_plan(op))
    assert (result["outcome"], result["pr_url"]) == ("OPENED", f"{URL}/pull/9")
    result, _ = perform(op, monkeypatch, make_plan(op, mode="B", pr_exists=True))
    assert result["outcome"] == "UPDATED"


def test_failed_commit_on_default_branch_leaves_nothing(op, monkeypatch):
    result, calls = perform(op, monkeypatch, make_plan(op), fail="commit")
    assert result["outcome"] == "FAILED"
    assert "boom: nope" in result["error"]
    assert result["left_behind"] == "nothing was left behind"
    assert calls[-3:] == [
        ["restore", "--staged", "--", "a.txt"],
        ["switch", "main"],
        ["branch", "-d", "feat/thing"],
    ]


def test_failed_commit_on_a_branch_only_unstages(op, monkeypatch):
    result, calls = perform(op, monkeypatch, make_plan(op, mode="B"), fail="commit")
    assert calls[-1] == ["restore", "--staged", "--", "a.txt"]
    assert result["left_behind"] == "nothing was left behind"


def test_failed_commit_keeps_what_was_already_staged(op, monkeypatch):
    plan = make_plan(op, status={"a.txt": "MM"})
    result, calls = perform(op, monkeypatch, plan, fail="commit")
    assert not any(c[0] == "restore" for c in calls)
    assert "still staged" in result["left_behind"]


@pytest.mark.parametrize(
    ("fail", "fragment"),
    [
        ("switch", "nothing was left behind"),
        ("push", "was not pushed"),
        ("pr", "no pull request was opened"),
    ],
)
def test_failure_states_what_is_left(op, monkeypatch, fail, fragment):
    result, calls = perform(op, monkeypatch, make_plan(op), fail=fail)
    assert result["outcome"] == "FAILED"
    assert fragment in result["left_behind"]
    assert not any(c[0] in ("restore", "branch") for c in calls)


def test_report_and_options(op):
    args = op.parse_args(["a", "--message-file", "m", "--pr-body-file", "b", "c", "--apply"])
    assert args.files == ["a", "c"]
    assert args.apply
    result = op.new_result()
    result.update(outcome="BLOCKED", reasons=["one", "two"])
    assert op.format_report(result).splitlines() == ["BLOCKED", "  blocked: one", "  blocked: two"]

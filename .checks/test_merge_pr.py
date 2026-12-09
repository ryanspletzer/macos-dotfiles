"""Pure-logic tests for the merge skill's script.

Loads ~/.agents/skills/merge/scripts/merge_pr.py by path and exercises URL
parsing, readiness reasons, method selection, branch-deletion policy, remote
matching, merge argv construction, and post-merge classification. No network.
"""

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/merge/scripts/merge_pr.py"

URL = "https://github.com/ryanspletzer/dotfiles/pull/7"


@pytest.fixture(scope="module")
def mp():
    spec = importlib.util.spec_from_file_location("merge_pr", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_pr(**overrides):
    pr = {
        "number": 7,
        "title": "feat: thing",
        "url": URL,
        "state": "OPEN",
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN",
        "reviewDecision": None,
        "baseRefName": "main",
        "headRefName": "feat/thing",
        "headRepositoryOwner": {"login": "ryanspletzer"},
        "isCrossRepository": False,
    }
    pr.update(overrides)
    return pr


def check(name, bucket):
    return {"name": name, "bucket": bucket}


def test_parse_repo_from_url(mp):
    assert mp.parse_repo_from_url(URL) == "ryanspletzer/dotfiles"
    assert mp.parse_repo_from_url("https://github.com/o/n/pull/3/files") == "o/n"
    assert mp.parse_repo_from_url("not a url") is None


def test_ready_pr_has_no_reasons(mp):
    assert (
        mp.readiness_reasons(make_pr(), [check("ci", "pass"), check("s", "skipping")], False) == []
    )


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"state": "MERGED"}, "MERGED"),
        ({"state": "CLOSED"}, "CLOSED"),
        ({"isDraft": True}, "draft"),
        ({"mergeable": "CONFLICTING"}, "conflicts"),
        ({"mergeable": "UNKNOWN"}, "UNKNOWN"),
        ({"mergeStateStatus": "BEHIND"}, "behind its base"),
        ({"reviewDecision": "CHANGES_REQUESTED"}, "changes were requested"),
        ({"reviewDecision": "REVIEW_REQUIRED"}, "review is required"),
    ],
)
def test_each_condition_blocks(mp, overrides, fragment):
    reasons = mp.readiness_reasons(make_pr(**overrides), [], False)
    assert len(reasons) == 1
    assert fragment in reasons[0]


def test_failed_and_cancelled_checks_block_with_names(mp):
    checks = [check("lint", "fail"), check("test", "cancel"), check("ok", "pass")]
    reasons = mp.readiness_reasons(make_pr(), checks, False)
    assert len(reasons) == 1
    assert "lint" in reasons[0]
    assert "test" in reasons[0]
    assert "ok" not in reasons[0]


def test_every_reason_is_listed(mp):
    pr = make_pr(isDraft=True, mergeable="CONFLICTING")
    assert len(mp.readiness_reasons(pr, [check("x", "fail")], False)) == 3


def test_pending_checks_are_not_readiness_reasons(mp):
    checks = [check("slow", "pending")]
    assert mp.readiness_reasons(make_pr(), checks, False) == []
    assert mp.pending_check_names(checks) == ["slow"]


def test_auto_ignores_review_required_but_not_other_blockers(mp):
    pr = make_pr(reviewDecision="REVIEW_REQUIRED")
    assert mp.readiness_reasons(pr, [], True) == []
    assert mp.readiness_reasons(make_pr(reviewDecision="CHANGES_REQUESTED"), [], True)
    assert mp.readiness_reasons(make_pr(isDraft=True), [], True)
    assert mp.readiness_reasons(make_pr(), [check("x", "fail")], True)


def test_own_repo_forces_merge(mp):
    assert mp.choose_method("RyanSpletzer", "ryanspletzer", "auto", ["merge", "squash"]) == (
        "merge",
        None,
    )
    assert (
        mp.choose_method("ryanspletzer", "ryanspletzer", "merge", ["squash", "merge"])[0] == "merge"
    )


def test_own_repo_refuses_squash_and_rebase(mp):
    for requested in ("squash", "rebase"):
        method, reason = mp.choose_method(
            "ryanspletzer", "ryanspletzer", requested, ["merge", "squash"]
        )
        assert method is None
        assert reason


def test_own_repo_without_merge_commits_is_blocked(mp):
    method, reason = mp.choose_method("ryanspletzer", "ryanspletzer", "auto", ["squash"])
    assert method is None
    assert reason


def test_foreign_repo_auto_preference_order(mp):
    pick = mp.choose_method
    assert pick("other", "me", "auto", ["merge", "squash", "rebase"]) == ("merge", None)
    assert pick("other", "me", "auto", ["squash", "rebase"]) == ("squash", None)
    assert pick("other", "me", "auto", ["rebase"]) == ("rebase", None)


def test_foreign_repo_explicit_method(mp):
    assert mp.choose_method("other", "me", "squash", ["merge", "squash"]) == ("squash", None)
    method, reason = mp.choose_method("other", "me", "rebase", ["merge", "squash"])
    assert method is None
    assert reason


def test_no_method_allowed(mp):
    method, reason = mp.choose_method("other", "me", "auto", [])
    assert method is None
    assert reason


def test_allowed_methods_from_settings(mp):
    settings = {"allow_merge_commit": False, "allow_squash_merge": True, "allow_rebase_merge": True}
    assert mp.allowed_methods(settings) == ["squash", "rebase"]


def test_delete_branch_default_and_keep(mp):
    assert mp.should_delete_branch(make_pr(), "ryanspletzer", False) is True
    assert mp.should_delete_branch(make_pr(), "ryanspletzer", True) is False


@pytest.mark.parametrize("branch", ["main", "master", "develop", "dev", "release/1.0", "release-2"])
def test_long_lived_branches_are_kept(mp, branch):
    assert mp.should_delete_branch(make_pr(headRefName=branch), "ryanspletzer", False) is False


def test_foreign_fork_branch_is_kept(mp):
    pr = make_pr(isCrossRepository=True, headRepositoryOwner={"login": "someone"})
    assert mp.should_delete_branch(pr, "ryanspletzer", False) is False


def test_own_fork_branch_is_deleted(mp):
    pr = make_pr(isCrossRepository=True, headRepositoryOwner={"login": "RyanSpletzer"})
    assert mp.should_delete_branch(pr, "ryanspletzer", False) is True


def test_remotes_match_ssh_and_https(mp):
    ssh = "origin\tgit@github.com:RyanSpletzer/Dotfiles.git (fetch)\n"
    https = "origin\thttps://github.com/ryanspletzer/dotfiles (fetch)\n"
    https_git = "up\thttps://github.com/ryanspletzer/dotfiles.git (push)\n"
    for text in (ssh, https, https_git):
        assert mp.remotes_match(text, "ryanspletzer/dotfiles")


def test_remotes_do_not_match_other_repos(mp):
    text = (
        "origin\tgit@github.com:ryanspletzer/other.git (fetch)\n"
        "origin\thttps://example.com/x/y (fetch)\n"
    )
    assert not mp.remotes_match(text, "ryanspletzer/dotfiles")
    assert not mp.remotes_match("", "ryanspletzer/dotfiles")


def test_merge_argv_never_has_admin(mp):
    for method in ("merge", "squash", "rebase"):
        for auto in (False, True):
            for delete in (False, True):
                argv = mp.build_merge_argv(URL, method, auto, delete)
                assert "--admin" not in argv
                assert argv[:4] == ["gh", "pr", "merge", URL]
                assert f"--{method}" in argv


def test_merge_argv_auto_only_when_requested(mp):
    assert "--auto" not in mp.build_merge_argv(URL, "merge", False, True)
    assert "--auto" in mp.build_merge_argv(URL, "merge", True, True)
    assert "--delete-branch" in mp.build_merge_argv(URL, "merge", False, True)
    assert "--delete-branch" not in mp.build_merge_argv(URL, "merge", False, False)


def test_classify_merged_short_sha(mp):
    view = {"state": "MERGED", "mergeCommit": {"oid": "abcdef1234567"}}
    assert mp.classify_verification(view, False, 0, "") == ("MERGED", "abcdef1", [], None)


def test_classify_merged_despite_nonzero_exit_keeps_stderr_note(mp):
    view = {"state": "MERGED", "mergeCommit": {"oid": "abcdef1234567"}}
    outcome, _, notes, error = mp.classify_verification(view, False, 1, "cleanup failed")
    assert outcome == "MERGED"
    assert error is None
    assert "cleanup failed" in notes[0]


def test_classify_queued_requires_auto_and_request(mp):
    view = {"state": "OPEN", "autoMergeRequest": {"enabledAt": "x"}}
    assert mp.classify_verification(view, True, 0, "")[0] == "QUEUED"
    assert mp.classify_verification(view, False, 0, "")[0] == "FAILED"
    assert (
        mp.classify_verification({"state": "OPEN", "autoMergeRequest": None}, True, 0, "")[0]
        == "FAILED"
    )


def test_classify_failed_carries_stderr_verbatim(mp):
    outcome, _, _, error = mp.classify_verification({"state": "OPEN"}, False, 1, "boom: nope")
    assert outcome == "FAILED"
    assert error == "boom: nope"


def test_exit_codes(mp):
    assert mp.EXIT_CODES["BLOCKED"] == 2
    assert mp.EXIT_CODES["FAILED"] == 1
    for name in ("MERGED", "QUEUED", "WOULD_MERGE", "WOULD_QUEUE"):
        assert mp.EXIT_CODES[name] == 0

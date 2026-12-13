"""Pure-logic tests for the repo-baseline apply script.

Loads ~/.agents/skills/repo-baseline/scripts/apply_repo_baseline.py by path and
exercises planning, ruleset substitution, exceptions, blocking, and the rule
that a dry run can never reach the mutating `execute`. No network.
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / ".agents/skills/repo-baseline/scripts"
SCRIPT = SCRIPTS / "apply_repo_baseline.py"
OWNER = "ryanspletzer"


@pytest.fixture(scope="module")
def ab():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("apply_repo_baseline", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["apply_repo_baseline"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def assets(ab):
    load = ab.checker.load_asset
    return {
        "settings": load("repo-settings.json"),
        "security": load("repo-security-public.json"),
        "ruleset": load("protect-main.ruleset.json"),
    }


def make_repo(assets, **overrides):
    repo = {
        "name": "demo",
        "private": False,
        "visibility": "public",
        "fork": False,
        "archived": False,
        "default_branch": "main",
        **assets["settings"],
        "security_and_analysis": {
            k: dict(v) for k, v in assets["security"]["security_and_analysis"].items()
        },
    }
    repo.update(overrides)
    return repo


def make_state(ab, repo, **overrides):
    tier = ab.tier_for(repo, False)
    state = {
        "workflows": False,
        "tier": tier,
        "terms": [],
        "vuln_alerts": True if ab.is_public_repo(repo) else None,
        "pvr": True if ab.is_public_repo(repo) else None,
        "workflow_perms": (
            {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}
            if tier == "gated"
            else None
        ),
        "rulesets": (
            {"available": True, "exists": True, "others": [], "findings": []}
            if tier == "gated"
            else None
        ),
    }
    state.update(overrides)
    return state


def do_plan(ab, assets, repo, state, checks=None):
    return ab.plan(OWNER, repo, state, assets, state["terms"], checks or [])


def commands(plan):
    return [c.command() for c in plan.calls]


def test_in_sync_plans_nothing(ab, assets):
    repo = make_repo(assets)
    plan = do_plan(ab, assets, repo, make_state(ab, repo))
    assert plan.calls == []


def test_settings_patch_carries_only_differing_keys(ab, assets):
    repo = make_repo(assets, allow_squash_merge=True, has_wiki=True)
    plan = do_plan(ab, assets, repo, make_state(ab, repo))
    assert commands(plan) == [
        "gh api -X PATCH repos/ryanspletzer/demo -F allow_squash_merge=false -F has_wiki=false"
    ]


def test_light_tier_gets_settings_only(ab, assets):
    repo = make_repo(assets, private=True, visibility="private", delete_branch_on_merge=False)
    state = make_state(ab, repo)
    assert state["tier"] == "light"
    plan = do_plan(ab, assets, repo, state)
    assert commands(plan) == [
        "gh api -X PATCH repos/ryanspletzer/demo -F delete_branch_on_merge=true"
    ]


def test_public_security_calls_only_when_off(ab, assets):
    repo = make_repo(assets)
    repo["security_and_analysis"]["secret_scanning"] = {"status": "disabled"}
    state = make_state(ab, repo, vuln_alerts=False, pvr=False)
    cmds = commands(do_plan(ab, assets, repo, state))
    assert "gh api -X PUT repos/ryanspletzer/demo/vulnerability-alerts" in cmds
    assert "gh api -X PUT repos/ryanspletzer/demo/private-vulnerability-reporting" in cmds
    assert len(cmds) == 3
    patch = next(
        c for c in do_plan(ab, assets, repo, state).calls if c.purpose.startswith("security")
    )
    # only one feature differs, so the body carries just that one
    assert patch.body == {"security_and_analysis": {"secret_scanning": {"status": "enabled"}}}


def test_all_security_features_off_uses_the_asset_file(ab, assets):
    repo = make_repo(assets)
    repo["security_and_analysis"] = {
        k: {"status": "disabled"} for k in repo["security_and_analysis"]
    }
    cmds = commands(do_plan(ab, assets, repo, make_state(ab, repo)))
    assert len(cmds) == 1
    assert "--input" in cmds[0]
    assert "repo-security-public.json" in cmds[0]


def test_workflow_permissions_put_when_differing(ab, assets):
    repo = make_repo(assets)
    perms = {"default_workflow_permissions": "write", "can_approve_pull_request_reviews": True}
    cmds = commands(do_plan(ab, assets, repo, make_state(ab, repo, workflow_perms=perms)))
    assert cmds == [
        "gh api -X PUT repos/ryanspletzer/demo/actions/permissions/workflow "
        "-f default_workflow_permissions=read -F can_approve_pull_request_reviews=false"
    ]


def test_private_gated_403_rulesets_notes_no_post(ab, assets):
    repo = make_repo(assets, private=True, visibility="private")
    rulesets = {"available": False, "exists": False, "others": [], "findings": []}
    perms = {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}
    state = make_state(
        ab, repo, workflows=True, tier="gated", rulesets=rulesets, workflow_perms=perms
    )
    plan = do_plan(ab, assets, repo, state)
    assert plan.calls == []
    assert any("not available on this plan" in n for n in plan.notes)


def test_missing_protect_main_plans_post_with_note(ab, assets):
    repo = make_repo(assets)
    rulesets = {"available": True, "exists": False, "others": [], "findings": []}
    plan = do_plan(ab, assets, repo, make_state(ab, repo, rulesets=rulesets))
    assert len(plan.calls) == 1
    assert plan.calls[0].command().startswith("gh api -X POST repos/ryanspletzer/demo/rulesets")
    assert any("CI Summary" in n and "--check" in n for n in plan.notes)


def test_existing_different_protect_main_plans_nothing(ab, assets):
    repo = make_repo(assets)
    findings = ["no active ruleset enforces required_signatures"]
    rulesets = {"available": True, "exists": True, "others": [], "findings": findings}
    plan = do_plan(ab, assets, repo, make_state(ab, repo, rulesets=rulesets))
    assert plan.calls == []
    assert any("differs" in n and "by hand" in n for n in plan.notes)


def test_other_ruleset_gets_fold_note_never_deleted(ab, assets):
    repo = make_repo(assets)
    rulesets = {"available": True, "exists": True, "others": ["main"], "findings": []}
    plan = do_plan(ab, assets, repo, make_state(ab, repo, rulesets=rulesets))
    assert plan.calls == []
    assert any("fold it into protect-main by hand" in n for n in plan.notes)


def test_check_substitution_in_ruleset_body(ab, assets, tmp_path):
    repo = make_repo(assets)
    rulesets = {"available": True, "exists": False, "others": [], "findings": []}
    state = make_state(ab, repo, rulesets=rulesets)
    plan = do_plan(ab, assets, repo, state, checks=["test", "lint", "test"])
    call = plan.calls[0]
    rule = next(r for r in call.body["rules"] if r["type"] == "required_status_checks")
    assert rule["parameters"]["required_status_checks"] == [
        {"context": "test"},
        {"context": "lint"},
    ]
    assert not any("CI Summary" in n for n in plan.notes)
    ab.materialize(plan.calls, tmp_path)
    written = json.loads((tmp_path / "protect-main.ruleset.json").read_text())
    assert written == call.body
    assert str(tmp_path / "protect-main.ruleset.json") in call.command()
    # the template asset itself is untouched
    assert assets["ruleset"]["rules"][-1]["parameters"]["required_status_checks"] == [
        {"context": "CI Summary"}
    ]


def test_exception_term_skips_change(ab, assets):
    repo = make_repo(assets, allow_squash_merge=True, has_wiki=True)
    state = make_state(ab, repo, terms=["allow_squash_merge"])
    plan = do_plan(ab, assets, repo, state)
    assert commands(plan) == ["gh api -X PATCH repos/ryanspletzer/demo -F has_wiki=false"]
    assert any("excepted" in n and "allow_squash_merge" in n for n in plan.notes)


def test_exception_term_skips_missing_ruleset(ab, assets):
    repo = make_repo(assets)
    rulesets = {"available": True, "exists": False, "others": [], "findings": []}
    state = make_state(ab, repo, rulesets=rulesets, terms=["protect-main"])
    plan = do_plan(ab, assets, repo, state)
    assert plan.calls == []
    assert any("excepted" in n for n in plan.notes)


@pytest.mark.parametrize(("fork", "archived"), [(True, False), (False, True)])
def test_fork_or_archived_is_blocked(ab, assets, fork, archived):
    assert ab.block_reason(make_repo(assets, fork=fork, archived=archived))
    assert ab.block_reason(None) == "repo not found"
    assert ab.block_reason(make_repo(assets)) is None


def test_no_planned_command_contains_delete(ab, assets):
    repo = make_repo(
        assets, allow_squash_merge=True, allow_rebase_merge=True, delete_branch_on_merge=False
    )
    repo["security_and_analysis"] = {}
    rulesets = {"available": True, "exists": False, "others": ["main"], "findings": []}
    state = make_state(
        ab,
        repo,
        vuln_alerts=False,
        pvr=False,
        rulesets=rulesets,
        workflow_perms={"default_workflow_permissions": "write"},
    )
    plan = do_plan(ab, assets, repo, state, checks=["ci"])
    assert plan.calls
    assert all("DELETE" not in a for c in plan.calls for a in c.args)
    assert all(ab.refuse_unsafe(c) is None for c in plan.calls)


def test_refuse_unsafe_blocks_delete(ab):
    assert ab.refuse_unsafe(ab.Call(["api", "-X", "DELETE", "repos/o/r/rulesets/1"], "x"))
    assert ab.refuse_unsafe(ab.Call(["repo", "delete", "o/r"], "x"))


def test_execute_stops_at_first_failure(ab, monkeypatch):
    calls = [ab.Call(["api", f"p{i}"], "x") for i in range(3)]

    class Done:
        def __init__(self, rc, err=""):
            self.returncode, self.stderr, self.stdout = rc, err, ""

    seen = []

    def fake(call):
        seen.append(call.args)
        return Done(1, "HTTP 422 nope") if call.args[1] == "p1" else Done(0)

    monkeypatch.setattr(ab, "run_call", fake)
    assert ab.execute(calls) is False
    assert [c.status for c in calls] == ["ok", "FAILED", "not-attempted"]
    assert calls[1].error == "HTTP 422 nope"
    assert len(seen) == 2


def run_with(ab, monkeypatch, repo, state, apply, executor):
    monkeypatch.setattr(ab, "read_state", lambda owner, name: {"repo": repo})
    monkeypatch.setattr(ab, "read_details", lambda owner, r: state)
    monkeypatch.setattr(ab, "execute", executor)
    args = argparse.Namespace(
        repo="demo", owner=OWNER, check=None, pull_requests=None, apply=apply, json=False
    )
    return ab.run(args)


def test_dry_run_never_reaches_execute(ab, assets, monkeypatch):
    repo = make_repo(assets, has_wiki=True)

    def boom(calls):
        raise AssertionError("execute reached on a dry run")

    result = run_with(ab, monkeypatch, repo, make_state(ab, repo), False, boom)
    assert result["outcome"] == "WOULD_APPLY"
    assert result["calls"][0].status == "planned"


def test_apply_runs_execute_and_points_at_checker(ab, assets, monkeypatch):
    repo = make_repo(assets, has_wiki=True)

    def ok(calls):
        for c in calls:
            c.status = "ok"
        return True

    result = run_with(ab, monkeypatch, repo, make_state(ab, repo), True, ok)
    assert result["outcome"] == "APPLIED"
    assert "check_repo_baseline.py --repo demo" in result["verify"]


def test_in_sync_and_blocked_outcomes(ab, assets, monkeypatch):
    repo = make_repo(assets)
    result = run_with(ab, monkeypatch, repo, make_state(ab, repo), True, lambda c: True)
    assert result["outcome"] == "IN_SYNC"
    forked = make_repo(assets, fork=True)
    result = run_with(ab, monkeypatch, forked, make_state(ab, forked), True, lambda c: True)
    assert result["outcome"] == "BLOCKED"
    assert ab.EXIT_CODES["BLOCKED"] == 2
    assert ab.EXIT_CODES["FAILED"] == 1


PR_PATCH = (
    "gh api -X PATCH repos/ryanspletzer/demo -f pull_request_creation_policy=collaborators_only"
)


def pr_plan(ab, assets, choice, **repo_overrides):
    repo = make_repo(assets, **repo_overrides)
    state = make_state(ab, repo)
    return ab.plan(OWNER, repo, state, assets, state["terms"], [], choice)


def test_pull_requests_omitted_plans_nothing(ab, assets):
    assert pr_plan(ab, assets, None, pull_request_creation_policy="all").calls == []


@pytest.mark.parametrize("overrides", [{"pull_request_creation_policy": "all"}, {}])
def test_pull_requests_collaborators_only_when_all_or_missing(ab, assets, overrides):
    plan = pr_plan(ab, assets, "collaborators-only", **overrides)
    assert commands(plan) == [PR_PATCH]
    assert plan.calls[0].purpose == "pull request creation policy"


def test_pull_requests_already_collaborators_only_is_in_sync(ab, assets, monkeypatch):
    repo = make_repo(assets, pull_request_creation_policy="collaborators_only")
    state = make_state(ab, repo)
    assert ab.plan(OWNER, repo, state, assets, [], [], "collaborators-only").calls == []
    monkeypatch.setattr(ab, "read_state", lambda owner, name: {"repo": repo})
    monkeypatch.setattr(ab, "read_details", lambda owner, r: state)
    args = argparse.Namespace(
        repo="demo",
        owner=OWNER,
        check=None,
        pull_requests="collaborators-only",
        apply=False,
        json=False,
    )
    assert ab.run(args)["outcome"] == "IN_SYNC"


def test_pull_requests_all_when_collaborators_only(ab, assets):
    plan = pr_plan(ab, assets, "all", pull_request_creation_policy="collaborators_only")
    assert commands(plan) == [
        "gh api -X PATCH repos/ryanspletzer/demo -f pull_request_creation_policy=all"
    ]


def test_pull_requests_patch_is_separate_from_settings_patch(ab, assets):
    plan = pr_plan(ab, assets, "collaborators-only", has_wiki=True)
    assert commands(plan) == [
        "gh api -X PATCH repos/ryanspletzer/demo -F has_wiki=false",
        PR_PATCH,
    ]

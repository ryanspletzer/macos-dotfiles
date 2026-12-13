#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Close the GitHub-settings gaps between one repo and the house baseline.

Reads the repo's current state with read-only ``gh api`` GETs, plans only the
``gh api`` calls needed to close the gaps, and prints them as copy-pasteable
commands. Without ``--apply`` that is all it does (a dry run). With
``--apply`` it runs the same calls, in order, stopping at the first failure.
Planning is a pure function (``plan``); the only function that can run a
mutating call is ``execute``, and the dry-run path never reaches it.

It shares its helpers (gh wrappers, assets, tier logic, exception terms) with
the sibling read-only checker ``check_repo_baseline.py``, so both agree on
what counts as drift and on recorded exceptions. It never modifies or deletes
an existing ruleset. It changes the pull request creation policy only when
asked (``--pull-requests``). Exactly one outcome is reported: IN_SYNC,
WOULD_APPLY, APPLIED, BLOCKED, or FAILED.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

# The sibling checker owns the shared helpers; importing it keeps both
# scripts' notion of drift and of recorded exceptions identical.
import check_repo_baseline as checker

EXIT_CODES = {"IN_SYNC": 0, "WOULD_APPLY": 0, "APPLIED": 0, "BLOCKED": 2, "FAILED": 1}
RULESET_NAME = "protect-main"
BODY_PLACEHOLDER = "@BODY@"
BODY_FILENAME = "protect-main.ruleset.json"
SECURITY_ASSET = "repo-security-public.json"
RULESET_ASSET = "protect-main.ruleset.json"
PULL_REQUEST_POLICIES = {"all": "all", "collaborators-only": "collaborators_only"}
DEFAULT_CHECK = "CI Summary"
OUT_OF_SCOPE = (
    "out of scope (run the checker): standard files, Dependabot config, labels, "
    "default branch name, description and topics. The pull request creation policy "
    "is changed only when --pull-requests is passed."
)


class StateError(Exception):
    """Reading the repo's state failed; the message is gh's stderr verbatim."""


@dataclass
class Call:
    """One planned ``gh api`` call.

    ``args`` are the arguments after ``gh``. When ``body`` is set, ``args``
    holds BODY_PLACEHOLDER where the ``--input`` path goes; ``materialize``
    writes the body to a file and substitutes the path.
    """

    args: list[str]
    purpose: str
    body: dict[str, Any] | None = None
    status: str = "planned"  # planned, ok, FAILED, not-attempted
    error: str | None = None

    def command(self) -> str:
        """The copy-pasteable shell command."""
        return shlex.join(["gh", *self.args])

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form."""
        return {
            "command": self.command(),
            "purpose": self.purpose,
            "body": self.body,
            "status": self.status,
            "error": self.error,
        }


@dataclass
class Plan:
    """Result of planning: calls to run and notes to show."""

    calls: list[Call] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --- I/O wrappers (read side) --------------------------------------------


def read_state(owner: str, name: str) -> dict[str, Any]:
    """Read the repo's current state with GETs only; raise StateError on failure.

    Returns {"repo": object, "tier": str, "workflows": bool, "terms": [...],
    "vuln_alerts": bool|None, "pvr": bool|None, "workflow_perms": dict|None,
    "rulesets": {"available": bool, "protect_main": dict|None,
    "others": [names], "findings": [str]}|None}.
    The repo object is read first; callers check fork/archived before the rest.
    """
    try:
        repo = checker.gh_json(f"repos/{owner}/{name}")
    except checker.GhError as err:
        if err.status == 404:
            return {"repo": None}
        raise StateError(str(err)) from err
    return {"repo": repo}


def read_details(owner: str, repo: dict[str, Any]) -> dict[str, Any]:
    """Read everything the plan needs beyond the repo object."""
    name = repo["name"]
    try:
        workflows, wf_err = checker.has_workflows(owner, name)
        if wf_err:
            raise StateError(wf_err)
        is_public = is_public_repo(repo)
        state: dict[str, Any] = {
            "workflows": workflows,
            "tier": tier_for(repo, workflows),
            "terms": read_exception_terms(owner, name),
            "vuln_alerts": None,
            "pvr": None,
            "workflow_perms": None,
            "rulesets": None,
        }
        if is_public:
            state["vuln_alerts"] = read_vuln_alerts(owner, name)
            pvr = checker.gh_json(f"repos/{owner}/{name}/private-vulnerability-reporting")
            state["pvr"] = (pvr or {}).get("enabled") is True
        if state["tier"] == "gated":
            state["workflow_perms"] = checker.gh_json(
                f"repos/{owner}/{name}/actions/permissions/workflow"
            )
            state["rulesets"] = read_rulesets(owner, repo, not is_public)
    except checker.GhError as err:
        raise StateError(str(err)) from err
    return state


def read_vuln_alerts(owner: str, name: str) -> bool:
    """True when Dependabot alerts are on: the GET answers 204, or 404 when off."""
    try:
        checker.gh_get(f"repos/{owner}/{name}/vulnerability-alerts")
    except checker.GhError as err:
        if err.status == 404:
            return False
        raise
    return True


def read_exception_terms(owner: str, name: str) -> list[str]:
    """Backticked House-rule exception terms from the repo's AGENTS.md, if any."""
    try:
        text = checker.gh_get(f"repos/{owner}/{name}/contents/AGENTS.md", raw=True)
    except checker.GhError as err:
        if err.status == 404:
            return []
        raise
    return checker.exception_terms(text)


def read_rulesets(owner: str, repo: dict[str, Any], private: bool) -> dict[str, Any]:
    """Summarise the repo's rulesets for the plan.

    ``available`` is False for the private-repo 403 carve-out (GitHub Free).
    ``findings`` is the checker's own ruleset report, collected only when
    protect-main exists, so drift on it is judged exactly as the checker does.
    """
    name = repo["name"]
    branch = repo.get("default_branch") or "main"
    try:
        listing = checker.gh_json(f"repos/{owner}/{name}/rulesets") or []
    except checker.GhError as err:
        if private and err.status == 403:
            return {"available": False, "exists": False, "others": [], "findings": []}
        raise
    exists = False
    others: list[str] = []
    for item in listing:
        if item.get("name") == RULESET_NAME:
            exists = True
            continue
        detail = checker.gh_json(f"repos/{owner}/{name}/rulesets/{item['id']}")
        if (
            detail.get("enforcement") == "active"
            and detail.get("target") == "branch"
            and checker.covers_branch(detail, branch)
        ):
            others.append(str(detail.get("name")))
    findings: list[str] = []
    if exists:
        template = checker.load_asset(RULESET_ASSET)
        findings = checker.check_rulesets(owner, name, branch, template, private=private)
    return {"available": True, "exists": exists, "others": others, "findings": findings}


# --- Pure decisions --------------------------------------------------------


def is_public_repo(repo: dict[str, Any]) -> bool:
    """Public per the checker's rule."""
    return bool(repo.get("visibility") == "public" or not repo.get("private"))


def tier_for(repo: dict[str, Any], workflows: bool) -> str:
    """Gated = public or has workflows; light otherwise."""
    return "gated" if (is_public_repo(repo) or workflows) else "light"


def block_reason(repo: dict[str, Any] | None) -> str | None:
    """Why the baseline does not apply to this repo, or None when it does."""
    if repo is None:
        return "repo not found"
    if repo.get("fork"):
        return "repo is a fork; the baseline does not apply to forks"
    if repo.get("archived"):
        return "repo is archived; the baseline does not apply to archived repos"
    return None


def is_excepted(finding: str, terms: list[str]) -> bool:
    """Same rule as the checker: a finding is excepted when it contains a term."""
    return any(term in finding for term in terms)


def settings_call(
    owner: str,
    name: str,
    repo: dict[str, Any],
    settings: dict[str, Any],
    terms: list[str],
    notes: list[str],
) -> Call | None:
    """One PATCH carrying only the differing, non-excepted settings."""
    fields: list[str] = []
    for key, want in settings.items():
        msgs = checker.check_settings(repo, {key: want})
        if not msgs:
            continue
        if is_excepted(msgs[0], terms):
            notes.append(f"skipped (excepted in AGENTS.md): {msgs[0]}")
            continue
        fields += ["-F", f"{key}={json.dumps(want)}"]
    if not fields:
        return None
    return Call(["api", "-X", "PATCH", f"repos/{owner}/{name}", *fields], "repo settings")


def pull_request_policy_call(
    owner: str, name: str, repo: dict[str, Any], choice: str | None
) -> Call | None:
    """PATCH the pull request creation policy when one was asked for and it differs.

    A missing key counts as "all", as the checker does. No choice means no call.
    """
    if choice is None:
        return None
    want = PULL_REQUEST_POLICIES[choice]
    if repo.get("pull_request_creation_policy", "all") == want:
        return None
    return Call(
        [
            "api",
            "-X",
            "PATCH",
            f"repos/{owner}/{name}",
            "-f",
            f"pull_request_creation_policy={want}",
        ],
        "pull request creation policy",
    )


def public_calls(
    owner: str,
    name: str,
    repo: dict[str, Any],
    state: dict[str, Any],
    security: dict[str, Any],
    terms: list[str],
    notes: list[str],
) -> list[Call]:
    """Calls for the public-only security features."""
    calls: list[Call] = []
    if state.get("vuln_alerts") is False:
        if is_excepted("Dependabot alerts disabled", terms):
            notes.append("skipped (excepted in AGENTS.md): Dependabot alerts disabled")
        else:
            calls.append(
                Call(
                    ["api", "-X", "PUT", f"repos/{owner}/{name}/vulnerability-alerts"],
                    "Dependabot alerts",
                )
            )

    want_all = security["security_and_analysis"]
    have_sa = repo.get("security_and_analysis")
    if have_sa is None:
        notes.append("security_and_analysis not visible on the repo object; not planning it")
    else:
        chosen: dict[str, Any] = {}
        for feature, want in want_all.items():
            have = (have_sa.get(feature) or {}).get("status")
            if have == want["status"]:
                continue
            finding = f"{feature} is {have!r}, expected {want['status']!r}"
            if is_excepted(finding, terms):
                notes.append(f"skipped (excepted in AGENTS.md): {finding}")
            else:
                chosen[feature] = want
        if chosen:
            path = f"repos/{owner}/{name}"
            if chosen == want_all:
                asset = str(checker.ASSETS_DIR / SECURITY_ASSET)
                calls.append(
                    Call(["api", "-X", "PATCH", path, "--input", asset], "security_and_analysis")
                )
            else:
                calls.append(
                    Call(
                        ["api", "-X", "PATCH", path, "--input", BODY_PLACEHOLDER],
                        "security_and_analysis",
                        body={"security_and_analysis": chosen},
                    )
                )

    if state.get("pvr") is False:
        if is_excepted("private vulnerability reporting disabled", terms):
            notes.append(
                "skipped (excepted in AGENTS.md): private vulnerability reporting disabled"
            )
        else:
            calls.append(
                Call(
                    ["api", "-X", "PUT", f"repos/{owner}/{name}/private-vulnerability-reporting"],
                    "private vulnerability reporting",
                )
            )
    return calls


def workflow_permissions_call(
    owner: str,
    name: str,
    perms: dict[str, Any],
    terms: list[str],
    notes: list[str],
) -> Call | None:
    """PUT the read-only token and no-PR-approval settings when either differs."""
    fields: list[str] = []
    have = perms.get("default_workflow_permissions")
    if have != "read":
        finding = f"default_workflow_permissions is {have!r}, expected 'read'"
        if is_excepted(finding, terms):
            notes.append(f"skipped (excepted in AGENTS.md): {finding}")
        else:
            fields += ["-f", "default_workflow_permissions=read"]
    approve = perms.get("can_approve_pull_request_reviews")
    if approve is not False:
        finding = f"can_approve_pull_request_reviews is {approve!r}, expected False"
        if is_excepted(finding, terms):
            notes.append(f"skipped (excepted in AGENTS.md): {finding}")
        else:
            fields += ["-F", "can_approve_pull_request_reviews=false"]
    if not fields:
        return None
    return Call(
        ["api", "-X", "PUT", f"repos/{owner}/{name}/actions/permissions/workflow", *fields],
        "Actions workflow permissions",
    )


def with_checks(template: dict[str, Any], checks: list[str]) -> dict[str, Any]:
    """Copy of the ruleset template whose required status checks are ``checks``."""
    body = json.loads(json.dumps(template))
    contexts = [{"context": c} for c in dict.fromkeys(checks)]
    for rule in body["rules"]:
        if rule["type"] == "required_status_checks":
            rule["parameters"]["required_status_checks"] = contexts
    return body


def ruleset_calls(
    owner: str,
    name: str,
    rulesets: dict[str, Any] | None,
    template: dict[str, Any],
    checks: list[str],
    terms: list[str],
    notes: list[str],
) -> list[Call]:
    """Plan the protect-main POST, or notes. Never modifies or deletes a ruleset."""
    if rulesets is None:
        return []
    if not rulesets["available"]:
        notes.append(
            "rulesets are not available on this plan (private repo); "
            "protect-main skipped until the repo goes public or the plan changes"
        )
        return []
    calls: list[Call] = []
    if rulesets["exists"]:
        drift = [f for f in rulesets["findings"] if not f.startswith(checker.NOTE_PREFIX)]
        live = [f for f in drift if not is_excepted(f, terms)]
        if live:
            notes.append(
                f"{RULESET_NAME} exists but differs from the baseline; "
                "not changing it, change it by hand: " + "; ".join(live)
            )
        if checks:
            notes.append(f"--check ignored: {RULESET_NAME} already exists and is never modified")
    else:
        finding = f"no ruleset named {RULESET_NAME}"
        if is_excepted(finding, terms):
            notes.append(f"skipped (excepted in AGENTS.md): {finding}")
        else:
            path = f"repos/{owner}/{name}/rulesets"
            if checks:
                calls.append(
                    Call(
                        ["api", "-X", "POST", path, "--input", BODY_PLACEHOLDER],
                        "ruleset protect-main",
                        body=with_checks(template, checks),
                    )
                )
            else:
                asset = str(checker.ASSETS_DIR / RULESET_ASSET)
                calls.append(
                    Call(["api", "-X", "POST", path, "--input", asset], "ruleset protect-main")
                )
                notes.append(
                    f"the ruleset will require a status check named {DEFAULT_CHECK!r}; "
                    "pass --check CONTEXT (repeatable) to require the repo's real check names"
                )
    for other in rulesets["others"]:
        notes.append(
            f"ruleset {other!r} also covers the default branch; "
            f"fold it into {RULESET_NAME} by hand (never deleted by this script)"
        )
    return calls


def plan(
    owner: str,
    repo: dict[str, Any],
    state: dict[str, Any],
    assets: dict[str, dict[str, Any]],
    terms: list[str],
    checks: list[str],
    pull_requests: str | None = None,
) -> Plan:
    """Decide the calls needed to close the gaps; pure, no I/O.

    ``assets`` maps "settings", "security", and "ruleset" to the loaded
    baseline JSON. ``state`` is read_details' result.
    """
    name = repo["name"]
    result = Plan()
    notes = result.notes
    tier = state["tier"]

    call = settings_call(owner, name, repo, assets["settings"], terms, notes)
    if call:
        result.calls.append(call)
    call = pull_request_policy_call(owner, name, repo, pull_requests)
    if call:
        result.calls.append(call)
    if is_public_repo(repo):
        result.calls += public_calls(owner, name, repo, state, assets["security"], terms, notes)
    if tier == "gated":
        call = workflow_permissions_call(
            owner, name, state.get("workflow_perms") or {}, terms, notes
        )
        if call:
            result.calls.append(call)
        result.calls += ruleset_calls(
            owner, name, state.get("rulesets"), assets["ruleset"], checks, terms, notes
        )
    elif checks:
        notes.append("--check ignored: light-tier repos get no ruleset")
    return result


# --- Execution ------------------------------------------------------------


def materialize(calls: list[Call], directory: Path) -> None:
    """Write each call's body to a file under ``directory`` and fill in its path."""
    for i, call in enumerate(calls):
        if call.body is None:
            continue
        path = directory / (BODY_FILENAME if i == 0 else f"{i}-{BODY_FILENAME}")
        path.write_text(json.dumps(call.body, indent=2) + "\n")
        call.args = [str(path) if a == BODY_PLACEHOLDER else a for a in call.args]


def refuse_unsafe(call: Call) -> str | None:
    """Reason a call must never run, or None. Blocks DELETE and non-api calls."""
    if call.args[:1] != ["api"]:
        return "only `gh api` calls may run"
    for i, arg in enumerate(call.args):
        if arg.upper() == "DELETE" and call.args[i - 1] in ("-X", "--method"):
            return "DELETE calls are never run"
    return None


def run_call(call: Call) -> subprocess.CompletedProcess[str]:
    """Run one planned call through gh."""
    return subprocess.run(["gh", *call.args], capture_output=True, text=True)


def execute(calls: list[Call]) -> bool:
    """Run the calls in order, stopping at the first failure.

    Sets each call's status (ok, FAILED, not-attempted) and returns True when
    all succeeded. This is the only function that runs a mutating call; the
    dry-run path never reaches it.
    """
    failed = False
    for call in calls:
        if failed:
            call.status = "not-attempted"
            continue
        unsafe = refuse_unsafe(call)
        if unsafe:
            call.status, call.error, failed = "FAILED", unsafe, True
            continue
        result = run_call(call)
        if result.returncode == 0:
            call.status = "ok"
        else:
            call.status, failed = "FAILED", True
            call.error = result.stderr.strip() or result.stdout.strip() or "gh failed"
    return not failed


# --- Orchestration ---------------------------------------------------------


def new_result(owner: str, name: str) -> dict[str, Any]:
    """Return an empty result record."""
    return {
        "repo": f"{owner}/{name}",
        "tier": None,
        "outcome": None,
        "calls": [],
        "notes": [],
        "blockers": [],
        "error": None,
        "out_of_scope": OUT_OF_SCOPE,
        "verify": None,
    }


def checker_command(name: str) -> str:
    """The command that confirms an applied baseline."""
    script = "~/.agents/skills/repo-baseline/scripts/check_repo_baseline.py"
    return f"uv run --script {script} --repo {name}"


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Read state, plan, and (with --apply) execute; return the result record."""
    owner, name = args.owner, args.repo
    result = new_result(owner, name)
    assets = {
        "settings": checker.load_asset("repo-settings.json"),
        "security": checker.load_asset(SECURITY_ASSET),
        "ruleset": checker.load_asset(RULESET_ASSET),
    }
    try:
        repo = read_state(owner, name)["repo"]
        reason = block_reason(repo)
        if reason:
            result["outcome"] = "BLOCKED"
            result["blockers"].append(reason)
            return result
        state = read_details(owner, repo)
    except StateError as exc:
        result["outcome"], result["error"] = "FAILED", str(exc)
        return result

    result["tier"] = state["tier"]
    planned = plan(owner, repo, state, assets, state["terms"], args.check or [], args.pull_requests)
    result["notes"] = planned.notes
    result["calls"] = planned.calls
    if not planned.calls:
        result["outcome"] = "IN_SYNC"
        return result

    # A temp dir is needed only when a call carries a generated body. A dry run
    # leaves it in place so the printed command stays copy-pasteable.
    tmpdir: Path | None = None
    if any(call.body is not None for call in planned.calls):
        tmpdir = Path(tempfile.mkdtemp(prefix="repo-baseline-"))
        materialize(planned.calls, tmpdir)
    if not args.apply:
        result["outcome"] = "WOULD_APPLY"
        return result
    ok = execute(planned.calls)
    if tmpdir is not None:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if ok:
        result["outcome"] = "APPLIED"
        result["verify"] = checker_command(name)
    else:
        result["outcome"] = "FAILED"
        failed = next(c for c in planned.calls if c.status == "FAILED")
        result["error"] = failed.error
    return result


# --- Reporting -------------------------------------------------------------


def format_report(result: dict[str, Any], applying: bool) -> str:
    """Render the human-readable report."""
    lines = [f"repo: {result['repo']}"]
    if result["tier"]:
        lines.append(f"tier: {result['tier']}")
    lines.append(f"outcome: {result['outcome']}")
    for reason in result["blockers"]:
        lines.append(f"blocked: {reason}")
    marks = {"ok": "ok", "FAILED": "FAILED", "not-attempted": "not attempted"}
    for call in result["calls"]:
        prefix = f"[{marks[call.status]}] " if applying and call.status in marks else ""
        lines.append(f"{prefix}{call.command()}")
        if call.body is not None:
            lines.append("  body:")
            lines += [f"    {ln}" for ln in json.dumps(call.body, indent=2).splitlines()]
    if result["error"]:
        lines.append("error (gh stderr, verbatim):")
        lines += [f"  {ln}" for ln in str(result["error"]).splitlines()]
    for note in result["notes"]:
        lines.append(f"note: {note}")
    if result["outcome"] == "WOULD_APPLY":
        lines.append("dry run: nothing was changed; re-run with --apply to run these commands.")
    if result["verify"]:
        lines.append(f"confirm with: {result['verify']}")
    lines.append(f"note: {result['out_of_scope']}")
    return "\n".join(lines)


def serializable(result: dict[str, Any]) -> dict[str, Any]:
    """Result record with calls turned into plain dicts."""
    return {**result, "calls": [c.to_dict() for c in result["calls"]]}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Plan (and optionally apply) the house baseline for one GitHub repo.",
        epilog="Exit codes: 0 IN_SYNC/WOULD_APPLY/APPLIED, 2 BLOCKED, 1 FAILED.",
    )
    parser.add_argument("--repo", required=True, metavar="NAME", help="Repo name (exactly one).")
    parser.add_argument(
        "--owner",
        default="ryanspletzer",
        help="GitHub owner of the repo (default: ryanspletzer).",
    )
    parser.add_argument(
        "--check",
        action="append",
        metavar="CONTEXT",
        help=(
            "Required status check name for a new protect-main ruleset; repeatable. "
            f"Replaces the template's {DEFAULT_CHECK!r}."
        ),
    )
    parser.add_argument(
        "--pull-requests",
        choices=sorted(PULL_REQUEST_POLICIES),
        help=(
            "Set who may open pull requests: all, or collaborators-only (closed and "
            "issues-only repos). Omitted: the policy is left alone."
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Run the planned gh api calls, in order, stopping at the first failure "
        "(default: dry run, print them only).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit one JSON object instead of a human-readable report.",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Entry point: plan or apply the baseline for one repo and report."""
    args = parse_args()
    result = run(args)
    if args.json:
        print(json.dumps(serializable(result), indent=2))
    else:
        print(format_report(result, args.apply))
    sys.exit(EXIT_CODES[result["outcome"]])


if __name__ == "__main__":
    main()

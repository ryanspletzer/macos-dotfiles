#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Deterministically triage open Dependabot pull requests for mergeability.

Queries the GitHub GraphQL API (via the `gh` CLI) for every open Dependabot
PR across an owner's repositories, classifies each PR's mergeability using a
pure, precedence-ordered rule set, and prints a human-readable or JSON
report. This script is read-only: it never merges, approves, or otherwise
mutates anything on GitHub.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

SEARCH_QUERY = """
query($searchQuery: String!, $first: Int!, $after: String) {
  search(query: $searchQuery, type: ISSUE, first: $first, after: $after) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      ... on PullRequest {
        number
        title
        body
        url
        isDraft
        createdAt
        headRefName
        baseRefName
        repository {
          nameWithOwner
        }
        mergeable
        mergeStateStatus
        reviewDecision
        commits(last: 1) {
          nodes {
            commit {
              statusCheckRollup {
                state
                contexts(first: 100) {
                  nodes {
                    __typename
                    ... on CheckRun {
                      name
                      conclusion
                    }
                    ... on StatusContext {
                      context
                      state
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
"""

PR_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      number
      title
      body
      url
      isDraft
      createdAt
      headRefName
      baseRefName
      repository {
        nameWithOwner
      }
      mergeable
      mergeStateStatus
      reviewDecision
      commits(last: 1) {
        nodes {
          commit {
            statusCheckRollup {
              state
              contexts(first: 100) {
                nodes {
                  __typename
                  ... on CheckRun {
                    name
                    conclusion
                  }
                  ... on StatusContext {
                    context
                    state
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
"""

FAILING_CHECK_RUN_CONCLUSIONS = {
    "FAILURE",
    "TIMED_OUT",
    "CANCELLED",
    "ACTION_REQUIRED",
    "STARTUP_FAILURE",
}
FAILING_STATUS_CONTEXT_STATES = {"FAILURE", "ERROR"}
FAILING_ROLLUP_STATES = {"FAILURE", "ERROR"}
PENDING_ROLLUP_STATES = {"PENDING", "EXPECTED"}

# Verdicts in first-match-wins precedence order.
VERDICT_PRECEDENCE = [
    "DRAFT",
    "CONFLICTS",
    "CHECKS_FAILING",
    "CHECKS_PENDING",
    "CHANGES_REQUESTED",
    "NEEDS_APPROVAL",
    "BEHIND_BASE",
    "UNKNOWN",
    "COOLING_DOWN",
    "READY",
]

MAX_UNKNOWN_RETRY_ROUNDS = 3
UNKNOWN_RETRY_DELAY_SECONDS = 3

DEFAULT_COOLDOWN_DAYS = 3
GITHUB_ACTIONS_BRANCH_PREFIX = "dependabot/github_actions/"
# Anchored to the start of a line: Dependabot writes its own update lines
# there, while quoted release notes and changelogs sit inside HTML tags.
UPDATE_PATTERN = re.compile(
    r"^(?:Updates|Bumps) (?:`|\[)([\w.-]+/[\w./-]+?)(?:`|\]\([^)]*\)) "
    r"from (\S+) to (\S+)",
    re.MULTILINE,
)
SHA_PATTERN = re.compile(r"[0-9a-fA-F]{7,40}")


def run_gh_graphql(extra_args: list[str]) -> dict[str, Any]:
    """Run `gh api graphql` with the given extra args and return parsed JSON."""
    command = ["gh", "api", "graphql", *extra_args]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr, end="")
        sys.exit(1)
    return json.loads(result.stdout)


class GhLookupError(Exception):
    """A `gh api` REST call failed for a reason other than "not found"."""


def run_gh_rest(path: str) -> dict[str, Any] | None:
    """Run `gh api <path>`; return parsed JSON, or None when not found.

    Unlike `run_gh_graphql` this never exits the script: a 404 (no such
    release or tag) is an expected outcome and simply means "not found".
    Any other failure (rate limit, network, bad output) raises
    `GhLookupError`, so a caller cannot mistake it for "not found".
    """
    result = subprocess.run(  # noqa: S603
        ["gh", "api", path],  # noqa: S607
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        if "HTTP 404" in result.stderr:
            return None
        raise GhLookupError(result.stderr.strip() or f"gh api {path} failed")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise GhLookupError(f"gh api {path} returned invalid JSON") from error
    if not isinstance(data, dict):
        raise GhLookupError(f"gh api {path} returned an unexpected shape")
    return data


def parse_updates(body: str | None) -> list[tuple[str, str]]:
    """Return de-duplicated (repo, version) pairs bumped to, from a PR body.

    The repo is the first two path segments of the action name, so
    `github/codeql-action/init` yields `github/codeql-action`.
    """
    updates: list[tuple[str, str]] = []
    for name, _old, new in UPDATE_PATTERN.findall(body or ""):
        repo = "/".join(name.split("/")[:2])
        version = new.rstrip(".,;:")
        if (repo, version) not in updates:
            updates.append((repo, version))
    return updates


def _parse_timestamp(value: str) -> datetime:
    """Parse a GitHub ISO-8601 timestamp into an aware datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _commit_date(repo: str, ref: str) -> datetime | None:
    """Return the committer date of a commit/tag, or None if unavailable."""
    data = run_gh_rest(f"repos/{repo}/commits/{ref}")
    if data is None:
        return None
    try:
        return _parse_timestamp(data["commit"]["committer"]["date"])
    except (KeyError, TypeError, ValueError):
        return None


@functools.cache
def release_date(repo: str, version: str) -> datetime | None:
    """Return the latest known release/commit date for a version, or None.

    None means the age could not be established, either because nothing
    was found or because a lookup failed; callers fail closed on it.
    """
    try:
        return _lookup_release_date(repo, version)
    except GhLookupError:
        return None


def _lookup_release_date(repo: str, version: str) -> datetime | None:
    """Look up a version's date, raising `GhLookupError` on a failed call.

    Uses the later of the release publication date and the tagged commit's
    committer date: publication can lag the commit, and commit dates can be
    backdated, so the later one is the conservative choice. A hex SHA
    "version" uses its commit date only.
    """
    if SHA_PATTERN.fullmatch(version):
        return _commit_date(repo, version)

    bare = version.removeprefix("v")
    for tag in (f"v{bare}", bare):
        dates: list[datetime] = []
        release = run_gh_rest(f"repos/{repo}/releases/tags/{tag}")
        if release is not None and release.get("published_at"):
            with contextlib.suppress(ValueError):
                dates.append(_parse_timestamp(release["published_at"]))
        commit_date = _commit_date(repo, tag)
        if commit_date is not None:
            dates.append(commit_date)
        if dates:
            return max(dates)
    return None


def cooldown_blockers(
    pr: dict[str, Any],
    cooldown_days: int,
    now: datetime,
) -> list[dict[str, Any]]:
    """Return blockers for a GitHub Actions PR bumping too-new versions.

    Fails closed: no parsed updates, or an unknown release date, is a
    blocker. Non-Actions PRs and `cooldown_days <= 0` yield no blockers.
    """
    if cooldown_days <= 0:
        return []
    if not pr["headRefName"].startswith(GITHUB_ACTIONS_BRANCH_PREFIX):
        return []

    updates = parse_updates(pr.get("body"))
    if not updates:
        return [
            {
                "dependency": None,
                "version": None,
                "released_at": None,
                "eligible_at": None,
                "reason": "no updates could be parsed from the PR body",
            }
        ]

    blockers: list[dict[str, Any]] = []
    window = timedelta(days=cooldown_days)
    for repo, version in updates:
        released = release_date(repo, version)
        if released is None:
            blockers.append(
                {
                    "dependency": repo,
                    "version": version,
                    "released_at": None,
                    "eligible_at": None,
                    "reason": "release date unknown",
                }
            )
        elif now - released < window:
            blockers.append(
                {
                    "dependency": repo,
                    "version": version,
                    "released_at": released.isoformat(),
                    "eligible_at": (released + window).isoformat(),
                    "reason": f"released less than {cooldown_days} day(s) ago",
                }
            )
    return blockers


def search_dependabot_prs(owner: str) -> list[dict[str, Any]]:
    """Search GitHub for every open Dependabot PR across an owner's repos."""
    search_query = (
        f"is:pr is:open author:app/dependabot user:{owner} archived:false"
    )
    nodes: list[dict[str, Any]] = []
    after: str | None = None
    while True:
        extra_args = [
            "-f",
            f"query={SEARCH_QUERY}",
            "-f",
            f"searchQuery={search_query}",
            "-F",
            "first=100",
        ]
        if after is not None:
            extra_args += ["-f", f"after={after}"]
        data = run_gh_graphql(extra_args)
        search = data["data"]["search"]
        nodes.extend(search["nodes"])
        page_info = search["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        after = page_info["endCursor"]
    return nodes


def fetch_pr(owner: str, name: str, number: int) -> dict[str, Any] | None:
    """Re-fetch a single pull request by repository owner, name, and number."""
    extra_args = [
        "-f",
        f"query={PR_QUERY}",
        "-f",
        f"owner={owner}",
        "-f",
        f"name={name}",
        "-F",
        f"number={number}",
    ]
    data = run_gh_graphql(extra_args)
    repository = data["data"]["repository"]
    if repository is None:
        return None
    return repository["pullRequest"]


def refresh_unknown_mergeability(prs: list[dict[str, Any]]) -> None:
    """Retry PRs stuck at UNKNOWN mergeability in place, up to a few rounds."""
    for _round in range(MAX_UNKNOWN_RETRY_ROUNDS):
        unknown = [pr for pr in prs if pr["mergeable"] == "UNKNOWN"]
        if not unknown:
            return
        time.sleep(UNKNOWN_RETRY_DELAY_SECONDS)
        for pr in unknown:
            owner, name = pr["repository"]["nameWithOwner"].split("/", 1)
            refreshed = fetch_pr(owner, name, pr["number"])
            if refreshed is not None:
                pr.update(refreshed)


def _status_check_rollup(pr: dict[str, Any]) -> dict[str, Any] | None:
    """Return the status-check rollup for a PR's most recent commit, if any."""
    commit_nodes = pr["commits"]["nodes"]
    if not commit_nodes:
        return None
    return commit_nodes[0]["commit"]["statusCheckRollup"]


def rollup_state(pr: dict[str, Any]) -> str | None:
    """Return the overall status-check rollup state for a PR, if any."""
    rollup = _status_check_rollup(pr)
    if rollup is None:
        return None
    return rollup["state"]


def failing_checks(pr: dict[str, Any]) -> list[str]:
    """Return the names of failing checks/statuses on a PR's latest commit."""
    rollup = _status_check_rollup(pr)
    if rollup is None:
        return []
    names: list[str] = []
    for context in rollup["contexts"]["nodes"]:
        typename = context["__typename"]
        if typename == "CheckRun":
            if context["conclusion"] in FAILING_CHECK_RUN_CONCLUSIONS:
                names.append(context["name"])
        elif typename == "StatusContext":
            if context["state"] in FAILING_STATUS_CONTEXT_STATES:
                names.append(context["context"])
    return names


def verdict(
    pr: dict[str, Any], cooldown_blockers: Sequence[dict[str, Any]] = ()
) -> tuple[str, list[str]]:
    """Deterministically classify a pull request's mergeability.

    Returns (verdict, failing_check_names), evaluating rules in precedence
    order and returning on the first match. Pure: precomputed release-age
    blockers are passed in and only turn an otherwise READY PR into
    COOLING_DOWN.
    """
    if pr["isDraft"]:
        return "DRAFT", []

    if pr["mergeable"] == "CONFLICTING" or pr["mergeStateStatus"] == "DIRTY":
        return "CONFLICTS", []

    state = rollup_state(pr)
    checks = failing_checks(pr)
    if state in FAILING_ROLLUP_STATES or checks:
        return "CHECKS_FAILING", checks

    if state in PENDING_ROLLUP_STATES:
        return "CHECKS_PENDING", []

    if pr["reviewDecision"] == "CHANGES_REQUESTED":
        return "CHANGES_REQUESTED", []

    if pr["reviewDecision"] == "REVIEW_REQUIRED":
        return "NEEDS_APPROVAL", []

    if pr["mergeStateStatus"] == "BEHIND":
        return "BEHIND_BASE", []

    if pr["mergeable"] == "UNKNOWN":
        return "UNKNOWN", []

    if cooldown_blockers:
        return "COOLING_DOWN", []

    return "READY", []


def build_report(
    pr: dict[str, Any],
    cooldown_days: int = DEFAULT_COOLDOWN_DAYS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build the flattened, verdict-annotated record used for both outputs.

    Release-date lookups happen only for PRs that would otherwise be READY.
    """
    verdict_name, checks = verdict(pr)
    blockers: list[dict[str, Any]] = []
    if verdict_name == "READY":
        blockers = cooldown_blockers(pr, cooldown_days, now or datetime.now(UTC))
        verdict_name, checks = verdict(pr, blockers)
    return {
        "repo": pr["repository"]["nameWithOwner"],
        "number": pr["number"],
        "title": pr["title"],
        "url": pr["url"],
        "verdict": verdict_name,
        "failing_checks": checks,
        "cooling_down": blockers,
        "mergeable": pr["mergeable"],
        "merge_state_status": pr["mergeStateStatus"],
        "review_decision": pr["reviewDecision"],
        "is_draft": pr["isDraft"],
        "base": pr["baseRefName"],
        "head": pr["headRefName"],
        "created_at": pr["createdAt"],
    }


def format_blocker(blocker: dict[str, Any]) -> str:
    """Render one cool-down blocker as a short human-readable string."""
    if blocker["dependency"] is None:
        return blocker["reason"]
    label = f"{blocker['dependency']} {blocker['version']}"
    if blocker["released_at"] is None:
        return f"{label} {blocker['reason']}"
    return (
        f"{label} released {blocker['released_at'][:10]}, "
        f"eligible {blocker['eligible_at'][:10]}"
    )


def print_human_report(reports: list[dict[str, Any]], owner: str) -> None:
    """Print the grouped, human-readable report to stdout."""
    if not reports:
        print(f"No open Dependabot PRs found for {owner}.")
        return

    by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for report in reports:
        by_repo[report["repo"]].append(report)

    for repo in sorted(by_repo):
        print(repo)
        for report in sorted(by_repo[repo], key=lambda r: r["number"]):
            print(
                f"  #{report['number']}  {report['verdict']}  {report['title']}"
            )
            print(f"    {report['url']}")
            if report["verdict"] == "CHECKS_FAILING" and report["failing_checks"]:
                print(f"    failing: {', '.join(report['failing_checks'])}")
            if report["verdict"] == "COOLING_DOWN":
                for blocker in report["cooling_down"]:
                    print(f"    cooling down: {format_blocker(blocker)}")
        print()

    counts = Counter(report["verdict"] for report in reports)
    print(f"Total: {len(reports)} open Dependabot PR(s)")
    for verdict_name in VERDICT_PRECEDENCE:
        if counts[verdict_name]:
            print(f"  {verdict_name}: {counts[verdict_name]}")

    ready = [report for report in reports if report["verdict"] == "READY"]
    if ready:
        print()
        print("Ready to merge:")
        for report in sorted(ready, key=lambda r: (r["repo"], r["number"])):
            print(f"  {report['url']}")
        print()
        print(
            "Note: this script merges nothing. To merge the READY PRs with each "
            "repo's allowed merge method, run the merge-dependabot-prs skill:"
        )
        print(
            "  uv run --script ~/.agents/skills/merge-dependabot-prs/scripts/"
            "merge_dependabot_prs.py"
        )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Check open Dependabot PRs for mergeability."
    )
    parser.add_argument(
        "--owner",
        default="ryanspletzer",
        help="GitHub owner/org to search (default: ryanspletzer).",
    )
    parser.add_argument(
        "--repo",
        action="append",
        metavar="OWNER/NAME",
        help="Limit results to this repo. Repeatable.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit a JSON array instead of a human-readable report.",
    )
    parser.add_argument(
        "--cooldown-days",
        type=int,
        default=DEFAULT_COOLDOWN_DAYS,
        metavar="N",
        help=(
            "Minimum age in days of GitHub Actions versions a PR bumps "
            f"(default: {DEFAULT_COOLDOWN_DAYS}; 0 disables the gate)."
        ),
    )
    return parser.parse_args(argv)


def main() -> None:
    """Entry point: gather Dependabot PRs and print the requested report."""
    args = parse_args()

    prs = search_dependabot_prs(args.owner)
    if args.repo:
        allowed_repos = set(args.repo)
        prs = [pr for pr in prs if pr["repository"]["nameWithOwner"] in allowed_repos]

    refresh_unknown_mergeability(prs)

    reports = [build_report(pr, args.cooldown_days) for pr in prs]

    if args.json:
        reports_sorted = sorted(reports, key=lambda r: (r["repo"], r["number"]))
        print(json.dumps(reports_sorted, indent=2))
        return

    print_human_report(reports, args.owner)


if __name__ == "__main__":
    main()

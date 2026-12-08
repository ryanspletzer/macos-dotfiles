#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Report drift of GitHub repos from the house baseline.

Loads the baseline from `../assets/` (`repo-settings.json`,
`repo-security-public.json`, `protect-main.ruleset.json`), lists the owner's
non-fork, non-archived repos via `gh api`, and prints one finding per
deviation. This script is strictly read-only: it only issues `gh api` GET
requests (no -X/--method, no -f/-F fields) and never edits anything.

Usage:
  check_repo_baseline.py [--owner NAME] [--repo NAME ...] [--since-days N]

  --owner       GitHub owner (default: `gh api user --jq .login`).
  --repo        Restrict to this repo name. Repeatable.
  --since-days  Skip repos whose pushed_at is older than N days
                (default: 365).

Tiers:
  gated  public repo, or any file under .github/workflows
  light  everything else (only the all-tier checks apply)

Notes (printed as `note: ...`, never counted as drift):
  - a finding excepted under `## House-rule exceptions` in the repo's
    AGENTS.md (matched on the backticked terms in that section)
  - rulesets unavailable on the account's plan (private repo, GitHub Free)
  - an empty repo (no files on the default branch)

Exit codes: 0 no drift, 1 drift found, 2 usage or gh errors.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

REQUIRED_ROOT_FILES = [
    "README.md",
    "AGENTS.md",
    ".gitignore",
    ".editorconfig",
    ".gitattributes",
    ".markdownlint.yaml",
    ".vscode/extensions.json",
]
FORBIDDEN_ROOT_FILES = ["CLAUDE.md"]
CLOSE_WORKFLOW_ASSET = "close-outside-contributions.yml"
CLOSE_WORKFLOW_PATH = f".github/workflows/{CLOSE_WORKFLOW_ASSET}"

HTTP_STATUS_RE = re.compile(r"HTTP (\d{3})")
NOTE_PREFIX = "note: "
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
EXCEPTIONS_HEADING_RE = re.compile(
    r"^##\s+House-rule exceptions\s*$", re.IGNORECASE | re.MULTILINE
)
BACKTICK_RE = re.compile(r"`([^`\n]+)`")


class GhError(Exception):
    """A gh call failed; `status` is the HTTP status when known."""

    def __init__(self, status: int | None, message: str) -> None:
        super().__init__(message)
        self.status = status


# --- gh invocation -------------------------------------------------------


def run_gh(args: list[str]) -> str:
    """Run `gh` with args and return stdout; raise GhError on failure."""
    try:
        result = subprocess.run(
            ["gh", *args], capture_output=True, text=True
        )
    except FileNotFoundError:
        print("error: `gh` CLI not found on PATH", file=sys.stderr)
        sys.exit(2)
    if result.returncode != 0:
        m = HTTP_STATUS_RE.search(result.stderr)
        status = int(m.group(1)) if m else None
        raise GhError(status, result.stderr.strip())
    return result.stdout


def gh_get(path: str, raw: bool = False) -> str:
    """GET an API path (read-only); `raw` asks for the raw file content."""
    args = ["api", path]
    if raw:
        args += ["-H", "Accept: application/vnd.github.raw"]
    return run_gh(args)


def gh_json(path: str) -> Any:
    """GET an API path and decode the JSON body."""
    out = gh_get(path)
    return json.loads(out) if out.strip() else None


def describe(err: GhError) -> str:
    """Short HTTP description for a 'could not read' finding."""
    if err.status is not None:
        return f"HTTP {err.status}"
    first = err.args[0].splitlines()[0] if err.args and err.args[0] else ""
    return first or "unknown error"


def list_owner_repos(owner: str) -> list[dict[str, Any]]:
    """Return all repos owned by `owner` (public and private)."""
    out = run_gh(
        [
            "api",
            "--paginate",
            "--slurp",
            "user/repos?affiliation=owner&per_page=100",
        ]
    )
    pages = json.loads(out)
    repos = [r for page in pages for r in page]
    return [
        r for r in repos
        if r["owner"]["login"].lower() == owner.lower()
    ]


# --- Checks ----------------------------------------------------------------


def check_settings(repo: dict[str, Any], settings: dict[str, Any]) -> list[str]:
    """Check 1: every baseline setting equals the repo's value."""
    msgs = []
    for key, want in settings.items():
        have = repo.get(key, "<missing>")
        if have != want:
            msgs.append(f"{key} is {have!r}, expected {want!r}")
    return msgs


def check_default_branch(repo: dict[str, Any]) -> list[str]:
    """Check 2: default branch is main."""
    branch = repo.get("default_branch")
    if branch != "main":
        return [f"default branch is {branch!r}, expected 'main'"]
    return []


def check_root_files(paths: set[str]) -> list[str]:
    """Check 3: required root files present, forbidden ones absent."""
    msgs = [f"missing {p}" for p in REQUIRED_ROOT_FILES if p not in paths]
    msgs += [f"{p} must not exist" for p in FORBIDDEN_ROOT_FILES if p in paths]
    return msgs


def covers_branch(rs: dict[str, Any], branch: str) -> bool:
    """True if a ruleset targets the default branch (and doesn't exclude it)."""
    ref = (rs.get("conditions") or {}).get("ref_name") or {}
    include = ref.get("include") or []
    exclude = ref.get("exclude") or []
    names = {"~DEFAULT_BRANCH", "~ALL", f"refs/heads/{branch}"}
    if not names & set(include):
        return False
    return not ({"~DEFAULT_BRANCH", f"refs/heads/{branch}"} & set(exclude))


def check_rulesets(
    owner: str,
    name: str,
    branch: str,
    template: dict[str, Any],
    private: bool = False,
) -> list[str]:
    """Check 4: protect-main ruleset, union of rule types, no classic protection."""
    msgs: list[str] = []
    try:
        listing = gh_json(f"repos/{owner}/{name}/rulesets") or []
    except GhError as err:
        if private and err.status == 403 and "upgrade to" in str(err).lower():
            # GitHub Free offers neither rulesets nor classic protection on
            # private repos; the baseline carves this case out.
            return [
                f"{NOTE_PREFIX}rulesets not available on this plan "
                "(private repo); ruleset checks skipped"
            ]
        return [f"could not read rulesets ({describe(err)})"]

    details: list[dict[str, Any]] = []
    for item in listing:
        try:
            details.append(gh_json(f"repos/{owner}/{name}/rulesets/{item['id']}"))
        except GhError as err:
            msgs.append(
                f"could not read ruleset {item.get('name')} ({describe(err)})"
            )

    named = [d for d in details if d.get("name") == template["name"]]
    if not named and not any("could not read ruleset" in m for m in msgs):
        msgs.append(f"no ruleset named {template['name']}")
    for rs in named:
        if rs.get("enforcement") != template["enforcement"]:
            msgs.append(
                f"ruleset {rs['name']} enforcement is "
                f"{rs.get('enforcement')!r}, expected {template['enforcement']!r}"
            )
        if rs.get("target") != template["target"]:
            msgs.append(
                f"ruleset {rs['name']} target is {rs.get('target')!r}, "
                f"expected {template['target']!r}"
            )
        include = ((rs.get("conditions") or {}).get("ref_name") or {}).get(
            "include"
        ) or []
        if "~DEFAULT_BRANCH" not in include:
            msgs.append(f"ruleset {rs['name']} does not target ~DEFAULT_BRANCH")
        if rs.get("bypass_actors") != template["bypass_actors"]:
            msgs.append(f"ruleset {rs['name']} has bypass actors")

    active = [
        d for d in details
        if d.get("enforcement") == "active"
        and d.get("target") == "branch"
        and covers_branch(d, branch)
    ]
    rules = [rule for d in active for rule in d.get("rules") or []]
    present = {rule.get("type") for rule in rules}
    for rule in template["rules"]:
        if rule["type"] not in present:
            msgs.append(f"no active ruleset enforces {rule['type']}")

    want_methods = next(
        r["parameters"]["allowed_merge_methods"]
        for r in template["rules"] if r["type"] == "pull_request"
    )
    for rule in rules:
        if rule.get("type") == "pull_request":
            have = (rule.get("parameters") or {}).get("allowed_merge_methods")
            if have != want_methods:
                msgs.append(
                    f"pull_request allowed_merge_methods is {have!r}, "
                    f"expected {want_methods!r}"
                )
    status_rules = [r for r in rules if r.get("type") == "required_status_checks"]
    if status_rules and not any(
        (r.get("parameters") or {}).get("required_status_checks")
        for r in status_rules
    ):
        msgs.append("required_status_checks lists no checks")

    try:
        gh_get(f"repos/{owner}/{name}/branches/{branch}/protection")
        msgs.append("classic branch protection present; migrate to ruleset")
    except GhError as err:
        if err.status != 404:
            msgs.append(
                f"could not read classic branch protection ({describe(err)})"
            )
    return msgs


def check_dependabot(owner: str, name: str, paths: set[str]) -> list[str]:
    """Check 5: dependabot.yml present and covering github-actions."""
    if ".github/dependabot.yml" not in paths:
        return ["missing .github/dependabot.yml"]
    try:
        text = gh_get(
            f"repos/{owner}/{name}/contents/.github/dependabot.yml", raw=True
        )
    except GhError as err:
        return [f"could not read .github/dependabot.yml ({describe(err)})"]
    if "github-actions" not in text:
        return [".github/dependabot.yml does not cover github-actions"]
    return dependabot_cooldown_findings(text)


DEPENDABOT_ENTRY_RE = re.compile(
    r"^\s*-\s*package-ecosystem:\s*[\"']?([A-Za-z0-9_-]+)", re.MULTILINE
)
DEPENDABOT_COOLDOWN_RE = re.compile(
    r"^\s+cooldown:\s*(?:#.*)?\n(?:\s+[a-z-]+:.*\n)*?\s+default-days:\s*(\d+)",
    re.MULTILINE,
)
DEPENDABOT_DIRECTORY_RE = re.compile(
    r"^\s+directory:\s*[\"']?([^\"'\s#]+)", re.MULTILINE
)
COOLDOWN_DAYS = 3


def dependabot_cooldown_findings(text: str) -> list[str]:
    """Every updates entry sets cooldown default-days of at least three."""
    active = "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    ) + "\n"
    starts = [(m.start(), m.group(1)) for m in DEPENDABOT_ENTRY_RE.finditer(active)]
    msgs = []
    for i, (start, ecosystem) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(active)
        block = active[start:end]
        directory = DEPENDABOT_DIRECTORY_RE.search(block)
        entry = f"{ecosystem} ({directory.group(1)})" if directory else ecosystem
        match = DEPENDABOT_COOLDOWN_RE.search(block)
        if match is None:
            msgs.append(
                f".github/dependabot.yml entry {entry} sets no cooldown default-days"
            )
        elif int(match.group(1)) < COOLDOWN_DAYS:
            msgs.append(
                f".github/dependabot.yml entry {entry} cooldown is "
                f"{match.group(1)} days, below {COOLDOWN_DAYS}"
            )
    return msgs


def check_actions_permissions(owner: str, name: str) -> list[str]:
    """Check 6: read-only default workflow token, no PR approval."""
    try:
        perms = gh_json(f"repos/{owner}/{name}/actions/permissions/workflow")
    except GhError as err:
        return [f"could not read workflow permissions ({describe(err)})"]
    msgs = []
    if perms.get("default_workflow_permissions") != "read":
        msgs.append(
            "default_workflow_permissions is "
            f"{perms.get('default_workflow_permissions')!r}, expected 'read'"
        )
    if perms.get("can_approve_pull_request_reviews") is not False:
        msgs.append(
            "can_approve_pull_request_reviews is "
            f"{perms.get('can_approve_pull_request_reviews')!r}, expected False"
        )
    return msgs


def check_public(
    owner: str,
    name: str,
    repo: dict[str, Any],
    paths: set[str],
    security: dict[str, Any],
) -> list[str]:
    """Checks 7-10: public-repo-only checks."""
    msgs: list[str] = []

    have_sa = repo.get("security_and_analysis")
    if have_sa is None:
        msgs.append("security_and_analysis not visible on repo object")
    else:
        for feature, want in security["security_and_analysis"].items():
            have = (have_sa.get(feature) or {}).get("status")
            if have != want["status"]:
                msgs.append(
                    f"{feature} is {have!r}, expected {want['status']!r}"
                )

    try:
        gh_get(f"repos/{owner}/{name}/vulnerability-alerts")
    except GhError as err:
        if err.status == 404:
            msgs.append("Dependabot alerts disabled")
        else:
            msgs.append(f"could not read Dependabot alerts ({describe(err)})")

    try:
        pvr = gh_json(f"repos/{owner}/{name}/private-vulnerability-reporting")
        if (pvr or {}).get("enabled") is not True:
            msgs.append("private vulnerability reporting disabled")
    except GhError as err:
        msgs.append(
            f"could not read private vulnerability reporting ({describe(err)})"
        )

    license_found = any(
        p.upper().split(".")[0] in ("LICENSE", "LICENCE", "COPYING")
        for p in paths if "/" not in p
    )
    if not license_found:
        msgs.append("missing LICENSE")
    if "SECURITY.md" not in paths:
        msgs.append("missing SECURITY.md")
    if not (repo.get("description") or "").strip():
        msgs.append("description is empty")
    if not repo.get("topics"):
        msgs.append("no topics")
    return msgs


def git_blob_sha(data: bytes) -> str:
    """The SHA-1 git assigns to a blob with this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def check_contribution_policy(
    repo: dict[str, Any], blobs: dict[str, str]
) -> list[str]:
    """Check 11: a repo closed to outside contributions is consistently so.

    A repo is closed when it carries the auto-close workflow or restricts
    pull request creation. Such a repo has no CONTRIBUTING file, and its
    workflow is an unmodified copy of the baseline asset.
    """
    msgs: list[str] = []
    has_workflow = CLOSE_WORKFLOW_PATH in blobs
    restricted = (
        repo.get("pull_request_creation_policy", "all") != "all"
        or repo.get("has_pull_requests") is False
    )
    if has_workflow or restricted:
        for path in sorted(blobs):
            if path.rsplit("/", 1)[-1].lower().startswith("contributing"):
                msgs.append(
                    f"{path} present, but the repo is closed to outside "
                    "contributions"
                )
    if has_workflow:
        try:
            want = git_blob_sha((ASSETS_DIR / CLOSE_WORKFLOW_ASSET).read_bytes())
        except OSError as err:
            msgs.append(f"could not read asset {CLOSE_WORKFLOW_ASSET} ({err})")
        else:
            if blobs[CLOSE_WORKFLOW_PATH] != want:
                msgs.append(
                    f"{CLOSE_WORKFLOW_PATH} differs from the baseline asset"
                )
    return msgs


# --- Exceptions and notes ----------------------------------------------------


def exception_terms(agents_md: str) -> list[str]:
    """Backticked terms under `## House-rule exceptions` in an AGENTS.md."""
    m = EXCEPTIONS_HEADING_RE.search(agents_md)
    if not m:
        return []
    section = agents_md[m.end():]
    nxt = re.search(r"^#{1,2}\s", section, re.MULTILINE)
    if nxt:
        section = section[: nxt.start()]
    return [t.strip() for t in BACKTICK_RE.findall(section) if len(t.strip()) >= 4]


def apply_exceptions(findings: list[str], terms: list[str]) -> list[str]:
    """Turn findings that mention an excepted term into notes."""
    out = []
    for finding in findings:
        if not finding.startswith(NOTE_PREFIX) and any(t in finding for t in terms):
            out.append(f"{NOTE_PREFIX}excepted in AGENTS.md: {finding}")
        else:
            out.append(finding)
    return out


def is_empty_repo(owner: str, name: str, branch: str) -> bool:
    """True if the default branch's head commit has the empty tree."""
    try:
        info = gh_json(f"repos/{owner}/{name}/branches/{branch}")
    except GhError:
        return False
    sha = (((info or {}).get("commit") or {}).get("commit") or {}).get("tree", {})
    return sha.get("sha") == EMPTY_TREE_SHA


# --- Per-repo scan -----------------------------------------------------------


def has_workflows(owner: str, name: str) -> tuple[bool, str | None]:
    """Return (has any workflow file, error message or None)."""
    try:
        listing = gh_json(f"repos/{owner}/{name}/contents/.github/workflows")
    except GhError as err:
        if err.status == 404:
            return False, None
        return False, f"could not read .github/workflows ({describe(err)})"
    return bool(listing), None


def scan_repo(
    owner: str,
    repo: dict[str, Any],
    settings: dict[str, Any],
    security: dict[str, Any],
    ruleset: dict[str, Any],
) -> tuple[str, list[str]]:
    """Return (tier, findings) for one repo."""
    name = repo["name"]
    findings: list[str] = []

    workflows, wf_err = has_workflows(owner, name)
    if wf_err:
        findings.append(wf_err)
    is_public = repo.get("visibility") == "public" or not repo.get("private")
    tier = "gated" if (is_public or workflows) else "light"

    findings += check_settings(repo, settings)
    findings += check_default_branch(repo)
    branch = repo.get("default_branch") or "main"

    paths: set[str] = set()
    blobs: dict[str, str] = {}
    try:
        tree = gh_json(f"repos/{owner}/{name}/git/trees/{branch}?recursive=1")
        blobs = {e["path"]: e.get("sha", "") for e in tree.get("tree", [])}
        paths = set(blobs)
        if tree.get("truncated"):
            findings.append("file tree truncated; file checks may be incomplete")
        findings += check_root_files(paths)
    except GhError as err:
        if err.status in (404, 409) and is_empty_repo(owner, name, branch):
            findings.append(
                f"{NOTE_PREFIX}empty repo (no files on {branch}); "
                "file checks skipped"
            )
        else:
            findings.append(f"could not read file tree ({describe(err)})")

    if tier == "gated":
        findings += check_rulesets(
            owner, name, branch, ruleset, private=not is_public
        )
        if paths:
            findings += check_dependabot(owner, name, paths)
        findings += check_actions_permissions(owner, name)
    if is_public:
        findings += check_public(owner, name, repo, paths, security)
        findings += check_contribution_policy(repo, blobs)

    if "AGENTS.md" in paths and any(
        not f.startswith(NOTE_PREFIX) for f in findings
    ):
        try:
            text = gh_get(f"repos/{owner}/{name}/contents/AGENTS.md", raw=True)
            findings = apply_exceptions(findings, exception_terms(text))
        except GhError as err:
            findings.append(f"could not read AGENTS.md ({describe(err)})")
    return tier, findings


# --- Main ------------------------------------------------------------------


def load_asset(name: str) -> dict[str, Any]:
    """Load a baseline JSON asset, exiting with code 2 if unreadable."""
    path = ASSETS_DIR / name
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot load {path}: {exc}", file=sys.stderr)
        sys.exit(2)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--owner",
        help="GitHub owner (default: the authenticated user).",
    )
    parser.add_argument(
        "--repo",
        action="append",
        metavar="NAME",
        help="Restrict to this repo name. Repeatable.",
    )
    parser.add_argument(
        "--since-days",
        type=int,
        default=365,
        help="Skip repos pushed more than N days ago (default: 365).",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Entry point: scan repos and print the drift report."""
    args = parse_args()
    settings = load_asset("repo-settings.json")
    security = load_asset("repo-security-public.json")
    ruleset = load_asset("protect-main.ruleset.json")

    try:
        owner = args.owner or run_gh(["api", "user", "--jq", ".login"]).strip()
        repos = list_owner_repos(owner)
    except GhError as err:
        print(f"error: gh failed: {err}", file=sys.stderr)
        sys.exit(2)
    except (json.JSONDecodeError, KeyError) as exc:
        print(f"error: unexpected gh output: {exc}", file=sys.stderr)
        sys.exit(2)

    wanted = {r.lower() for r in args.repo} if args.repo else None
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
        days=args.since_days
    )
    selected = []
    for repo in repos:
        if repo.get("fork") or repo.get("archived"):
            continue
        if wanted is not None and repo["name"].lower() not in wanted:
            continue
        pushed = repo.get("pushed_at")
        if pushed:
            when = datetime.datetime.fromisoformat(pushed.replace("Z", "+00:00"))
            if when < cutoff:
                continue
        selected.append(repo)
    selected.sort(key=lambda r: r["name"].lower())

    if wanted is not None:
        missing = wanted - {r["name"].lower() for r in selected}
        for name in sorted(missing):
            print(
                f"warning: {name} not found, fork, archived, or too old",
                file=sys.stderr,
            )

    drifted = 0
    total = 0
    for repo in selected:
        # The list endpoint lacks some fields (e.g. security_and_analysis
        # details); fetch the full repo object.
        try:
            full = gh_json(f"repos/{owner}/{repo['name']}")
        except GhError as err:
            print(f"{repo['name']}: [?] could not read repo ({describe(err)})")
            drifted += 1
            total += 1
            continue
        tier, findings = scan_repo(owner, full, settings, security, ruleset)
        drift = [f for f in findings if not f.startswith(NOTE_PREFIX)]
        if not drift:
            print(f"{repo['name']}: [{tier}] OK")
        for finding in findings:
            print(f"{repo['name']}: [{tier}] {finding}")
        if drift:
            drifted += 1
            total += len(drift)

    print()
    print(
        f"Checked {len(selected)} repo(s); {drifted} with drift; "
        f"{total} finding(s)"
    )
    sys.exit(1 if drifted else 0)


if __name__ == "__main__":
    main()

#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Place the house devcontainer config into one repository.

Does exactly two things, and nothing else:

1. Creates ``.devcontainer/devcontainer.json`` from ``assets/devcontainer.json``
   (with ``name`` set to the repo directory's name and, when
   ``.vscode/extensions.json`` parses, its recommendations as the container's
   VS Code extensions) when the repo has no devcontainer config at all. An
   existing ``.devcontainer/devcontainer.json`` or ``.devcontainer.json`` is
   never overwritten or merged.
2. Ensures ``.vscode/extensions.json`` recommends
   ``ms-vscode-remote.remote-containers`` (the host-side extension that opens
   the container). A missing or unparsable file is never created or changed.

Without ``--apply`` it is a dry run that prints the plan and a unified diff for
each write. Decisions are pure functions over text and dicts; only ``collect``
and ``apply_actions`` touch the filesystem. Exactly one outcome is reported:
IN_SYNC, WOULD_CHANGE, CHANGED, BLOCKED, or FAILED.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EXIT_CODES = {"IN_SYNC": 0, "WOULD_CHANGE": 0, "CHANGED": 0, "BLOCKED": 2, "FAILED": 1}
ASSET = Path(__file__).resolve().parent.parent / "assets" / "devcontainer.json"
DEVCONTAINER_FILES = (".devcontainer/devcontainer.json", ".devcontainer.json")
NEW_DEVCONTAINER = ".devcontainer/devcontainer.json"
EXTENSIONS_FILE = ".vscode/extensions.json"
REMOTE_CONTAINERS = "ms-vscode-remote.remote-containers"
NEXT_STEPS = (
    "Next steps (not run): the image is local until it is published, so build it with "
    "`make -C ~/git/claude-devcontainer build`, then start a session with "
    "`~/.agents/skills/devcontainer/scripts/claude-box` from inside the repo."
)


class Blocked(Exception):
    """The repo cannot be scaffolded; the message says why."""


@dataclass
class Action:
    """One planned file write: ``old`` is None for a new file."""

    path: str
    new: str
    old: str | None = None

    def diff(self) -> str:
        """Unified diff of the change (from /dev/null for a new file)."""
        old_lines = (self.old or "").splitlines(keepends=True)
        return "".join(
            difflib.unified_diff(
                old_lines,
                self.new.splitlines(keepends=True),
                fromfile="/dev/null" if self.old is None else f"a/{self.path}",
                tofile=f"b/{self.path}",
            )
        )


@dataclass
class Plan:
    """Planned writes plus informational notes."""

    actions: list[Action] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --- Pure decisions --------------------------------------------------------


def parse_recommendations(text: str | None) -> tuple[dict[str, Any], list[str]] | None:
    """The parsed extensions.json and its string recommendations, or None.

    None when the text is missing, is not strict JSON (JSONC comments), is not
    an object, or has no ``recommendations`` list.
    """
    if text is None:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("recommendations"), list):
        return None
    return parsed, [r for r in parsed["recommendations"] if isinstance(r, str)]


def container_extensions(recommendations: list[str]) -> list[str]:
    """Recommendations for the container: order kept, case-insensitive duplicates and
    the host-side remote-containers extension dropped."""
    seen = {REMOTE_CONTAINERS}
    result = []
    for ext in recommendations:
        if ext.lower() not in seen:
            seen.add(ext.lower())
            result.append(ext)
    return result


def render_devcontainer(template_text: str, name: str, extensions: list[str] | None) -> str:
    """The new devcontainer.json text; ``customizations`` goes last when set."""
    config = json.loads(template_text)
    config["name"] = name
    config.pop("customizations", None)
    if extensions is not None:
        config["customizations"] = {"vscode": {"extensions": extensions}}
    return json.dumps(config, indent=2) + "\n"


def plan_devcontainer(
    template_text: str, name: str, existing: bool, extensions_text: str | None
) -> Plan:
    """Plan devcontainer.json creation, or a note when a config already exists."""
    plan = Plan()
    if existing:
        plan.notes.append("Existing devcontainer config left alone.")
        return plan
    found = parse_recommendations(extensions_text)
    extensions = None if found is None else container_extensions(found[1])
    if extensions_text is not None and found is None:
        plan.notes.append(
            f"{EXTENSIONS_FILE} is not strict JSON with a recommendations list "
            "(JSONC comments?); customizations omitted from devcontainer.json."
        )
    plan.actions.append(
        Action(NEW_DEVCONTAINER, render_devcontainer(template_text, name, extensions))
    )
    return plan


def plan_remote_containers(extensions_text: str | None) -> Plan:
    """Plan appending the remote-containers recommendation to extensions.json."""
    plan = Plan()
    found = parse_recommendations(extensions_text)
    if found is None:
        plan.notes.append(
            f"{EXTENSIONS_FILE} is missing or not strict JSON with a recommendations list; "
            f"left alone, so {REMOTE_CONTAINERS} was not added."
        )
        return plan
    parsed, recommendations = found
    if REMOTE_CONTAINERS in (r.lower() for r in recommendations):
        return plan
    parsed["recommendations"] = [*parsed["recommendations"], REMOTE_CONTAINERS]
    plan.actions.append(
        Action(EXTENSIONS_FILE, json.dumps(parsed, indent=2) + "\n", old=extensions_text)
    )
    return plan


def plan_repo(template_text: str, name: str, existing: bool, extensions_text: str | None) -> Plan:
    """The full plan for a repo."""
    devcontainer = plan_devcontainer(template_text, name, existing, extensions_text)
    extensions = plan_remote_containers(extensions_text)
    return Plan(devcontainer.actions + extensions.actions, devcontainer.notes + extensions.notes)


def outcome_for(plan: Plan, apply: bool) -> str:
    """The single outcome for a successful plan."""
    if not plan.actions:
        return "IN_SYNC"
    return "CHANGED" if apply else "WOULD_CHANGE"


# --- I/O -------------------------------------------------------------------


def read_text(path: Path) -> str | None:
    """File text, or None when it is missing or unreadable."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def collect(root: Path) -> Plan:
    """Read the repo at ``root`` and plan; raises Blocked."""
    if not root.is_dir():
        raise Blocked(f"{root} is not a directory.")
    if not (root / ".git").exists():
        raise Blocked(f"No .git in {root}; run this from a repository root.")
    return plan_repo(
        ASSET.read_text(encoding="utf-8"),
        root.resolve().name,
        any((root / name).exists() for name in DEVCONTAINER_FILES),
        read_text(root / EXTENSIONS_FILE),
    )


def apply_actions(root: Path, actions: list[Action]) -> None:
    """Write every action's new text under ``root``, creating parent directories."""
    for action in actions:
        target = root / action.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(action.new, encoding="utf-8")


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Plan (and optionally apply); return the result dict."""
    root = Path(args.path)
    result: dict[str, Any] = {
        "outcome": "",
        "path": str(root),
        "actions": [],
        "notes": [],
        "error": None,
    }
    try:
        plan = collect(root)
    except Blocked as err:
        result.update(outcome="BLOCKED", error=str(err))
        return result
    except (OSError, ValueError) as err:
        result.update(outcome="FAILED", error=str(err))
        return result
    result["notes"] = plan.notes
    result["actions"] = [
        {"path": a.path, "kind": "create" if a.old is None else "edit", "diff": a.diff()}
        for a in plan.actions
    ]
    if args.apply and plan.actions:
        try:
            apply_actions(root, plan.actions)
        except OSError as err:
            result.update(outcome="FAILED", error=str(err))
            return result
    result["outcome"] = outcome_for(plan, args.apply)
    return result


def render(result: dict[str, Any], apply: bool) -> str:
    """Human-readable report."""
    lines = [f"{result['outcome']}: {result['path']}"]
    if result["error"]:
        lines.append(result["error"])
    for action in result["actions"]:
        verb = "Created" if apply else "Would create"
        if action["kind"] == "edit":
            verb = "Edited" if apply else "Would edit"
        lines += [f"- {verb} {action['path']}", action["diff"].rstrip("\n")]
    lines += [f"Note: {note}" for note in result["notes"]]
    if result["actions"]:
        lines.append(NEXT_STEPS)
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=(
            "Create .devcontainer/devcontainer.json from the house asset and make sure "
            ".vscode/extensions.json recommends Dev Containers. Dry run unless --apply is given."
        )
    )
    parser.add_argument("--path", default=".", help="Repository root (default: current directory).")
    parser.add_argument(
        "--apply", action="store_true", help="Write the planned changes (default: dry run)."
    )
    parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    return parser.parse_args(argv)


def main() -> None:
    """Entry point: print the report and exit with the outcome's code."""
    args = parse_args()
    result = run(args)
    print(json.dumps(result, indent=2) if args.json else render(result, args.apply))
    sys.exit(EXIT_CODES[result["outcome"]])


if __name__ == "__main__":
    main()

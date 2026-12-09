#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Place the house Python baseline's mechanical pieces into one project.

Does exactly two things for a Python project, and nothing else:

1. Creates ``ruff.toml`` from ``assets/ruff.toml`` (with ``target-version`` set
   to the project's ``requires-python`` floor) when the project has no ruff
   configuration at all. An existing configuration is never overwritten or
   merged.
2. Ensures ``pyproject.toml`` has ``[tool.uv]`` ``exclude-newer = "3 days"``,
   editing the text so comments and formatting survive. A different existing
   value is left alone and reported.

Without ``--apply`` it is a dry run that prints the plan and a unified diff for
each edit. Decisions are pure functions over text and dicts; only ``collect``
and ``apply_actions`` touch the filesystem. Exactly one outcome is reported:
IN_SYNC, WOULD_CHANGE, CHANGED, BLOCKED, or FAILED.

Only ``--lang python`` exists. To add a language, extend ``LANGUAGES`` and add
a planner for it; the rest of the script is language-neutral.
"""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EXIT_CODES = {"IN_SYNC": 0, "WOULD_CHANGE": 0, "CHANGED": 0, "BLOCKED": 2, "FAILED": 1}
LANGUAGES = ("python",)
COOLDOWN = "3 days"
ASSET = Path(__file__).resolve().parent.parent / "assets" / "ruff.toml"
RUFF_FILES = ("ruff.toml", ".ruff.toml")
NEXT_STEPS = (
    "Next steps (not run): `uv lock` (the lockfile's resolution cutoff changed), then "
    "`uv run ruff format` in its own commit, per the code-baseline adoption rule."
)


class Blocked(Exception):
    """The project cannot be scaffolded; the message says why."""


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


def parse_floor(requires_python: str | None) -> str | None:
    """Return the ``3.X`` floor of a ``requires-python`` specifier, or None.

    Handles ``>=3.X``, ``>=3.X,<4``, ``~=3.X``, and ``==3.X.*``.
    """
    if not requires_python:
        return None
    for clause in requires_python.replace(" ", "").split(","):
        match = re.fullmatch(r"(?:>=|~=|==)(3)\.(\d+)(?:\.[\w*]+)*", clause)
        if match:
            return f"{match.group(1)}.{match.group(2)}"
    return None


def target_version(floor: str) -> str:
    """``3.11`` becomes ``py311``."""
    return "py" + floor.replace(".", "")


def has_ruff_config(present_files: set[str], pyproject: dict[str, Any]) -> bool:
    """True when any ruff configuration already exists."""
    return bool(present_files & set(RUFF_FILES)) or "ruff" in pyproject.get("tool", {})


def render_ruff_toml(asset_text: str, floor: str | None) -> tuple[str, list[str]]:
    """The new ``ruff.toml`` text and notes; ``target-version`` follows the floor."""
    if floor is None:
        return asset_text, [
            "requires-python floor not determined; kept the asset's target-version."
        ]
    return re.sub(
        r'^target-version = ".*"$',
        f'target-version = "{target_version(floor)}"',
        asset_text,
        count=1,
        flags=re.MULTILINE,
    ), []


def existing_target_version(
    ruff_tomls: dict[str, dict[str, Any]], pyproject: dict[str, Any]
) -> str | None:
    """The target-version of the first existing ruff configuration that sets one."""
    for parsed in [*ruff_tomls.values(), pyproject.get("tool", {}).get("ruff", {})]:
        if "target-version" in parsed:
            return str(parsed["target-version"])
    return None


def plan_ruff(
    asset_text: str,
    floor: str | None,
    ruff_tomls: dict[str, dict[str, Any]],
    pyproject: dict[str, Any],
) -> Plan:
    """Plan ruff.toml creation, or notes when a configuration already exists."""
    plan = Plan()
    if not has_ruff_config(set(ruff_tomls), pyproject):
        text, notes = render_ruff_toml(asset_text, floor)
        plan.actions.append(Action("ruff.toml", text))
        plan.notes += notes
        return plan
    plan.notes.append("Existing ruff configuration left alone.")
    current = existing_target_version(ruff_tomls, pyproject)
    if floor is not None and current is not None and current != target_version(floor):
        plan.notes.append(
            f'Existing ruff target-version "{current}" differs from the requires-python floor '
            f'"{target_version(floor)}".'
        )
    return plan


def insert_cooldown(text: str, parsed: dict[str, Any]) -> str:
    """Return ``text`` with the cool-down added; raise ValueError if it cannot be placed."""
    block = f'exclude-newer = "{COOLDOWN}"\n'
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if re.fullmatch(r"\[\s*tool\s*\.\s*uv\s*\]\s*(#.*)?\r?\n?", line):
            if not line.endswith("\n"):
                lines[index] = line + "\n"
            lines.insert(index + 1, block)
            return "".join(lines)
    # No [tool.uv] header: append one. A table that exists only through
    # sub-tables ([tool.uv.workspace]) accepts this; dotted or inline
    # definitions do not, and the caller's re-parse catches that.
    if not text.endswith("\n"):
        text += "\n"
    if not text.endswith("\n\n"):
        text += "\n"
    return f"{text}[tool.uv]\n{block}"


def plan_cooldown(text: str, parsed: dict[str, Any], uv_toml: dict[str, Any] | None) -> Plan:
    """Plan the ``pyproject.toml`` edit, verified by re-parsing; ValueError on failure."""
    plan = Plan()
    if uv_toml is not None and "exclude-newer" in uv_toml:
        plan.notes.append("uv.toml sets exclude-newer; cool-down treated as satisfied.")
        return plan
    current = parsed.get("tool", {}).get("uv", {}).get("exclude-newer")
    if current == COOLDOWN:
        return plan
    if current is not None:
        plan.notes.append(f"exclude-newer is already set to {current!r}; left alone (you decide).")
        return plan
    new_text = insert_cooldown(text, parsed)
    expected = copy.deepcopy(parsed)
    expected.setdefault("tool", {}).setdefault("uv", {})["exclude-newer"] = COOLDOWN
    try:
        reparsed = tomllib.loads(new_text)
    except tomllib.TOMLDecodeError as err:
        raise ValueError(f"edited pyproject.toml does not parse: {err}") from err
    if reparsed != expected:
        raise ValueError(
            "edited pyproject.toml differs from the original in more than exclude-newer."
        )
    plan.actions.append(Action("pyproject.toml", new_text, old=text))
    return plan


def plan_python(
    pyproject_text: str,
    ruff_tomls: dict[str, dict[str, Any]],
    uv_toml: dict[str, Any] | None,
    asset_text: str,
) -> Plan:
    """The full plan for a Python project; raises Blocked or ValueError."""
    try:
        parsed = tomllib.loads(pyproject_text)
    except tomllib.TOMLDecodeError as err:
        raise Blocked(f"pyproject.toml does not parse: {err}") from err
    floor = parse_floor(parsed.get("project", {}).get("requires-python"))
    ruff = plan_ruff(asset_text, floor, ruff_tomls, parsed)
    cooldown = plan_cooldown(pyproject_text, parsed, uv_toml)
    return Plan(ruff.actions + cooldown.actions, ruff.notes + cooldown.notes)


def outcome_for(plan: Plan, apply: bool) -> str:
    """The single outcome for a successful plan."""
    if not plan.actions:
        return "IN_SYNC"
    return "CHANGED" if apply else "WOULD_CHANGE"


# --- I/O -------------------------------------------------------------------


def load_toml(path: Path) -> dict[str, Any] | None:
    """Parse a TOML file; None when it is missing or invalid."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None


def collect(root: Path) -> Plan:
    """Read the project at ``root`` and plan; raises Blocked or ValueError."""
    if not root.is_dir():
        raise Blocked(f"{root} is not a directory.")
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        raise Blocked(
            f"No pyproject.toml in {root}; this script does not create projects. "
            "Run `uv init` first."
        )
    ruff_tomls = {}
    for name in RUFF_FILES:
        if (root / name).exists():
            ruff_tomls[name] = load_toml(root / name) or {}
    return plan_python(
        pyproject.read_text(encoding="utf-8"),
        ruff_tomls,
        load_toml(root / "uv.toml"),
        ASSET.read_text(encoding="utf-8"),
    )


def apply_actions(root: Path, actions: list[Action]) -> None:
    """Write every action's new text under ``root``."""
    for action in actions:
        (root / action.path).write_text(action.new, encoding="utf-8")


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
    except ValueError as err:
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
    if apply and result["outcome"] == "CHANGED":
        lines.append(NEXT_STEPS)
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=(
            "Create ruff.toml from the house asset and add the uv dependency cool-down "
            "to pyproject.toml. Dry run unless --apply is given."
        )
    )
    parser.add_argument(
        "--lang",
        required=True,
        choices=LANGUAGES,
        help="Language baseline to scaffold. Only 'python' exists; others have no assets to place.",
    )
    parser.add_argument(
        "--path", default=".", help="Project directory (default: current directory)."
    )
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

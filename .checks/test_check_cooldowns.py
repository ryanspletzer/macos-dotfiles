"""Pure tests for the cool-down audit script.

Loads ~/.agents/skills/check-cooldowns/scripts/check_cooldowns.py by path and
exercises every check against fake homes and fake repos under tmp_path. No
network and no reads of the real home folder.
"""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/check-cooldowns/scripts/check_cooldowns.py"


@pytest.fixture(scope="module")
def cc():
    spec = importlib.util.spec_from_file_location("check_cooldowns", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def verdicts(findings):
    return [f["verdict"] for f in findings]


# --- machine checks -------------------------------------------------------------


def test_npm_ok(cc, tmp_path):
    write(tmp_path, ".npmrc", "min-release-age=3\n")
    assert verdicts(cc.check_npm(tmp_path, 3)) == ["OK"]


def test_npm_missing_file(cc, tmp_path):
    assert verdicts(cc.check_npm(tmp_path, 3)) == ["MISSING"]


def test_npm_missing_key(cc, tmp_path):
    write(tmp_path, ".npmrc", "registry=https://example.com\n")
    assert verdicts(cc.check_npm(tmp_path, 3)) == ["MISSING"]


def test_npm_weak(cc, tmp_path):
    write(tmp_path, ".npmrc", "min-release-age=1\n")
    assert verdicts(cc.check_npm(tmp_path, 3)) == ["WEAK"]


def test_npm_unreadable_value(cc, tmp_path):
    write(tmp_path, ".npmrc", "min-release-age=soon\n")
    assert verdicts(cc.check_npm(tmp_path, 3)) == ["UNKNOWN"]


def test_bun_ok(cc, tmp_path):
    write(tmp_path, ".bunfig.toml", "[install]\nminimumReleaseAge = 259200\n")
    assert verdicts(cc.check_bun(tmp_path, 3)) == ["OK"]


def test_bun_missing_file_and_key(cc, tmp_path):
    assert verdicts(cc.check_bun(tmp_path, 3)) == ["MISSING"]
    write(tmp_path, ".bunfig.toml", "[install]\nexact = true\n")
    assert verdicts(cc.check_bun(tmp_path, 3)) == ["MISSING"]


def test_bun_weak(cc, tmp_path):
    write(tmp_path, ".bunfig.toml", "[install]\nminimumReleaseAge = 3600\n")
    assert verdicts(cc.check_bun(tmp_path, 3)) == ["WEAK"]


def test_bun_parse_error(cc, tmp_path):
    write(tmp_path, ".bunfig.toml", "[install\n")
    assert verdicts(cc.check_bun(tmp_path, 3)) == ["UNKNOWN"]


def test_pnpm_ok(cc, tmp_path):
    write(tmp_path, ".config/pnpm/config.yaml", "minimumReleaseAge: 4320\n")
    assert verdicts(cc.check_pnpm(tmp_path, 3)) == ["OK"]


def test_pnpm_missing(cc, tmp_path):
    assert verdicts(cc.check_pnpm(tmp_path, 3)) == ["MISSING"]
    write(tmp_path, ".config/pnpm/config.yaml", "other: 1\n")
    assert verdicts(cc.check_pnpm(tmp_path, 3)) == ["MISSING"]


def test_pnpm_weak(cc, tmp_path):
    write(tmp_path, ".config/pnpm/config.yaml", "minimumReleaseAge: 1440\n")
    assert verdicts(cc.check_pnpm(tmp_path, 3)) == ["WEAK"]


NUGET_TMPL = (
    "<configuration><packageSources>"
    '<add key="nuget.org" value="https://api.nuget.org/v3/index.json"{attr} />'
    "</packageSources></configuration>"
)


def test_nuget_silent_when_file_absent(cc, tmp_path):
    assert cc.check_nuget(tmp_path, 3) == []


def test_nuget_ok_missing_weak(cc, tmp_path):
    rel = ".nuget/NuGet/NuGet.Config"
    write(tmp_path, rel, NUGET_TMPL.format(attr=' minPublishAgeHours="72"'))
    assert verdicts(cc.check_nuget(tmp_path, 3)) == ["OK"]
    write(tmp_path, rel, NUGET_TMPL.format(attr=""))
    assert verdicts(cc.check_nuget(tmp_path, 3)) == ["MISSING"]
    write(tmp_path, rel, NUGET_TMPL.format(attr=' minPublishAgeHours="24"'))
    assert verdicts(cc.check_nuget(tmp_path, 3)) == ["WEAK"]


def test_nuget_silent_without_nuget_org_source(cc, tmp_path):
    write(
        tmp_path,
        ".nuget/NuGet/NuGet.Config",
        (
            '<configuration><packageSources><add key="corp" value="x" />'
            "</packageSources></configuration>"
        ),
    )
    assert cc.check_nuget(tmp_path, 3) == []


def test_uv_user_level_ok(cc, tmp_path):
    findings = cc.check_uv_user_level(tmp_path, {})
    assert verdicts(findings) == ["OK"]


def test_uv_user_level_forbidden_from_file(cc, tmp_path):
    write(tmp_path, ".config/uv/uv.toml", 'exclude-newer = "3 days"\n')
    assert verdicts(cc.check_uv_user_level(tmp_path, {})) == ["FORBIDDEN"]


def test_uv_user_level_forbidden_from_environ(cc, tmp_path):
    findings = cc.check_uv_user_level(tmp_path, {"UV_EXCLUDE_NEWER": "2026-01-01"})
    assert verdicts(findings) == ["FORBIDDEN"]


def test_uv_user_level_toml_without_key_is_ok(cc, tmp_path):
    write(tmp_path, ".config/uv/uv.toml", "python-preference = 'managed'\n")
    assert verdicts(cc.check_uv_user_level(tmp_path, {})) == ["OK"]


def test_machine_findings_scope_and_checks(cc, tmp_path):
    findings = cc.machine_findings(tmp_path, 3, {})
    assert {f["scope"] for f in findings} == {"machine"}
    assert {f["check"] for f in findings} == {"npm", "bun", "pnpm", "uv-user-level"}


# --- dependabot -----------------------------------------------------------------

DEPENDABOT = """\
version: 2
updates:
  - package-ecosystem: github-actions  # actions
    directory: /
    schedule:
      interval: weekly
    cooldown:
      default-days: 3
  - package-ecosystem: "pip"
    directory: "/api"
    schedule:
      interval: weekly
  - package-ecosystem: npm
    directory: /
    cooldown:
      default-days: 1
  - package-ecosystem: cargo
    directory: /
    cooldown:
      semver-major-days: 7
      semver-minor-days: 3
      default-days: 5
  - package-ecosystem: docker
    directory: /
    cooldown:
      semver-major-days: 7
"""


def test_dependabot_multi_entry(cc, tmp_path):
    write(tmp_path, ".github/dependabot.yml", DEPENDABOT)
    out = cc.check_dependabot(tmp_path, [".github/dependabot.yml"], 3, "r")
    assert verdicts(out) == ["OK", "MISSING", "WEAK", "OK", "UNKNOWN"]
    assert "pip" in out[1]["detail"] and "/api" in out[1]["detail"]
    assert out[1]["line"] == 9


def test_dependabot_default_days_after_other_keys(cc, tmp_path):
    write(tmp_path, ".github/dependabot.yml", DEPENDABOT)
    out = cc.check_dependabot(tmp_path, [".github/dependabot.yml"], 3, "r")
    assert out[3]["verdict"] == "OK"
    assert "default-days 5" in out[3]["detail"]


def test_dependabot_yaml_extension_and_untracked_ignored(cc, tmp_path):
    write(tmp_path, ".github/dependabot.yaml", DEPENDABOT)
    assert cc.check_dependabot(tmp_path, [], 3, "r") == []
    assert len(cc.check_dependabot(tmp_path, [".github/dependabot.yaml"], 3, "r")) == 5


def test_dependabot_days_threshold(cc, tmp_path):
    write(tmp_path, ".github/dependabot.yml", DEPENDABOT)
    out = cc.check_dependabot(tmp_path, [".github/dependabot.yml"], 7, "r")
    assert out[0]["verdict"] == "WEAK"


# --- uv-project -----------------------------------------------------------------


def test_uv_project_ok_pyproject(cc, tmp_path):
    write(tmp_path, "uv.lock", "")
    write(tmp_path, "pyproject.toml", '[tool.uv]\nexclude-newer = "3 days"\n')
    out = cc.check_uv_project(tmp_path, ["uv.lock", "pyproject.toml"], "r")
    assert verdicts(out) == ["OK"]
    assert "3 days" in out[0]["detail"]


def test_uv_project_ok_uv_toml_absolute_date(cc, tmp_path):
    write(tmp_path, "uv.lock", "")
    write(tmp_path, "pyproject.toml", "[project]\nname = 'x'\n")
    write(tmp_path, "uv.toml", 'exclude-newer = "2026-11-01T00:00:00Z"\n')
    out = cc.check_uv_project(tmp_path, ["uv.lock"], "r")
    assert verdicts(out) == ["OK"]
    assert out[0]["file"] == "uv.toml"


def test_uv_project_missing(cc, tmp_path):
    write(tmp_path, "uv.lock", "")
    write(tmp_path, "pyproject.toml", "[project]\nname = 'x'\n")
    out = cc.check_uv_project(tmp_path, ["uv.lock"], "r")
    assert verdicts(out) == ["MISSING"]
    assert out[0]["file"] == "pyproject.toml"


def test_uv_project_unknown_on_parse_error(cc, tmp_path):
    write(tmp_path, "uv.lock", "")
    write(tmp_path, "pyproject.toml", "[tool.uv\n")
    assert verdicts(cc.check_uv_project(tmp_path, ["uv.lock"], "r")) == ["UNKNOWN"]


def test_uv_project_nested_directories(cc, tmp_path):
    write(tmp_path, "a/uv.lock", "")
    write(tmp_path, "a/pyproject.toml", '[tool.uv]\nexclude-newer = "3 days"\n')
    write(tmp_path, "b/uv.lock", "")
    write(tmp_path, "b/pyproject.toml", "[project]\nname='b'\n")
    out = cc.check_uv_project(tmp_path, ["a/uv.lock", "b/uv.lock"], "r")
    assert [(f["file"], f["verdict"]) for f in out] == [
        ("a/pyproject.toml", "OK"),
        ("b/pyproject.toml", "MISSING"),
    ]


def test_uv_project_no_lock_no_findings(cc, tmp_path):
    write(tmp_path, "pyproject.toml", "[project]\nname='x'\n")
    assert cc.check_uv_project(tmp_path, ["pyproject.toml"], "r") == []


# --- workflows ------------------------------------------------------------------

CI = ".github/workflows/ci.yml"


def wf(cc, tmp_path, body, tracked_extra=(), files=None, days=3):
    write(tmp_path, CI, body)
    for rel, text in (files or {}).items():
        write(tmp_path, rel, text)
    tracked = [CI, *tracked_extra, *(files or {}).keys()]
    return cc.check_workflows(tmp_path, tracked, days, "r")


def test_workflow_uvx_ungated(cc, tmp_path):
    out = wf(cc, tmp_path, "      - run: uvx ruff check .\n")
    assert verdicts(out) == ["UNGATED"]
    assert out[0]["line"] == 1
    assert out[0]["detail"] == "uvx ruff check ."


def test_workflow_uvx_gated_by_flag(cc, tmp_path):
    out = wf(cc, tmp_path, '      - run: uvx --exclude-newer "3 days" ruff check .\n')
    assert verdicts(out) == ["OK"]


def test_workflow_uv_gated_by_file_env(cc, tmp_path):
    body = "env:\n  UV_EXCLUDE_NEWER: 2026-11-01\nsteps:\n  - run: uv tool install ruff\n"
    assert verdicts(wf(cc, tmp_path, body)) == ["OK"]


def test_workflow_uv_tool_variants(cc, tmp_path):
    body = "  - run: uv tool install a\n  - run: uv tool run b\n  - run: uv tool upgrade c\n"
    assert verdicts(wf(cc, tmp_path, body)) == ["UNGATED"] * 3


def test_workflow_uv_pip_install_gated_by_project(cc, tmp_path):
    files = {"pyproject.toml": '[tool.uv]\nexclude-newer = "3 days"\n'}
    out = wf(cc, tmp_path, "  - run: uv pip install -e .\n", ["pyproject.toml"], files)
    assert verdicts(out) == ["OK"]


def test_workflow_uv_pip_install_no_project_config_ungated(cc, tmp_path):
    assert verdicts(wf(cc, tmp_path, "  - run: uv pip install -e .\n")) == ["UNGATED"]


def test_workflow_uv_run_with_project_vs_no_project(cc, tmp_path):
    files = {"pyproject.toml": '[tool.uv]\nexclude-newer = "3 days"\n'}
    ok = wf(cc, tmp_path, "  - run: uv run --with pytest pytest\n", files=files)
    assert verdicts(ok) == ["OK"]
    bad = wf(cc, tmp_path, "  - run: uv run --no-project --with pytest pytest\n", files=files)
    assert verdicts(bad) == ["UNGATED"]


def test_workflow_uv_run_without_with_ignored(cc, tmp_path):
    assert wf(cc, tmp_path, "  - run: uv run pytest\n") == []


def test_workflow_uvx_not_gated_by_project_config(cc, tmp_path):
    files = {"pyproject.toml": '[tool.uv]\nexclude-newer = "3 days"\n'}
    assert verdicts(wf(cc, tmp_path, "  - run: uvx ruff\n", files=files)) == ["UNGATED"]


def test_workflow_npx_ungated(cc, tmp_path):
    out = wf(cc, tmp_path, '  - run: npx --yes cowsay@1.0.0 "hi"\n')
    assert verdicts(out) == ["UNGATED"]


@pytest.mark.parametrize("cmd", ["npm install", "npm i left-pad", "npm exec foo", "npm update"])
def test_workflow_npm_commands_ungated(cc, tmp_path, cmd):
    assert verdicts(wf(cc, tmp_path, f"  - run: {cmd}\n")) == ["UNGATED"]


@pytest.mark.parametrize("cmd", ["npm ci", "npm run build", "npm test"])
def test_workflow_npm_ignored_commands(cc, tmp_path, cmd):
    assert wf(cc, tmp_path, f"  - run: {cmd}\n") == []


def test_workflow_npm_gated_by_flag(cc, tmp_path):
    out = wf(cc, tmp_path, "  - run: npm install --min-release-age=3\n")
    assert verdicts(out) == ["OK"]


@pytest.mark.parametrize("name", ["NPM_CONFIG_MIN_RELEASE_AGE", "npm_config_min_release_age"])
def test_workflow_npm_gated_by_env_case_insensitive(cc, tmp_path, name):
    body = f"env:\n  {name}: 3\nsteps:\n  - run: npm install\n"
    assert verdicts(wf(cc, tmp_path, body)) == ["OK"]


def test_workflow_npm_gated_by_root_npmrc(cc, tmp_path):
    files = {".npmrc": "min-release-age=3\n"}
    out = wf(cc, tmp_path, "  - run: npm install\n", files=files)
    assert verdicts(out) == ["OK"]


def test_workflow_npx_local_package_and_version_strip(cc, tmp_path):
    files = {"package.json": json.dumps({"devDependencies": {"markdownlint-cli2": "0.24.2"}})}
    body = '  - run: npx --yes markdownlint-cli2@0.24.2 "**/*.md"\n'
    out = wf(cc, tmp_path, body, files=files)
    assert verdicts(out) == ["OK"]
    assert "runs the locked local install" in out[0]["detail"]


def test_workflow_npx_scoped_local_package(cc, tmp_path):
    files = {"package.json": json.dumps({"dependencies": {"@vscode/vsce": "3.0.0"}})}
    assert verdicts(wf(cc, tmp_path, "  - run: npx @vscode/vsce package\n", files=files)) == ["OK"]
    again = wf(cc, tmp_path, "  - run: npx @vscode/vsce@3.0.0 package\n", files=files)
    assert verdicts(again) == ["OK"]


def test_workflow_npx_non_local_package_ungated(cc, tmp_path):
    files = {"package.json": json.dumps({"devDependencies": {"other": "1"}})}
    assert verdicts(wf(cc, tmp_path, "  - run: npx cowsay\n", files=files)) == ["UNGATED"]


def test_workflow_bun_family(cc, tmp_path):
    body = (
        "  - run: bun install\n"
        "  - run: bun install --frozen-lockfile\n"
        "  - run: bun add left-pad\n"
        "  - run: bun update\n"
        "  - run: bunx cowsay\n"
        "  - run: bun x cowsay\n"
    )
    out = wf(cc, tmp_path, body)
    assert [f["line"] for f in out] == [1, 3, 4, 5, 6]
    assert set(verdicts(out)) == {"UNGATED"}


def test_workflow_bun_gated_by_bunfig(cc, tmp_path):
    files = {"bunfig.toml": "[install]\nminimumReleaseAge = 259200\n"}
    out = wf(cc, tmp_path, "  - run: bun add foo\n", files=files)
    assert verdicts(out) == ["OK"]


def test_workflow_bun_weak_bunfig_does_not_gate(cc, tmp_path):
    files = {"bunfig.toml": "[install]\nminimumReleaseAge = 60\n"}
    out = wf(cc, tmp_path, "  - run: bun add foo\n", files=files)
    assert verdicts(out) == ["UNGATED"]


def test_workflow_bunx_local_package(cc, tmp_path):
    files = {"package.json": json.dumps({"devDependencies": {"prettier": "3"}})}
    out = wf(cc, tmp_path, "  - run: bunx prettier@3.0.0 --check .\n", files=files)
    assert verdicts(out) == ["OK"]


def test_workflow_pnpm_family(cc, tmp_path):
    body = (
        "  - run: pnpm dlx cowsay\n"
        "  - run: pnpm add foo\n"
        "  - run: pnpm install\n"
        "  - run: pnpm install --frozen-lockfile\n"
        "  - run: pnpm update\n"
    )
    out = wf(cc, tmp_path, body)
    assert [f["line"] for f in out] == [1, 2, 3, 5]
    assert set(verdicts(out)) == {"UNGATED"}


def test_workflow_pnpm_gated_by_workspace(cc, tmp_path):
    files = {"pnpm-workspace.yaml": "minimumReleaseAge: 4320\n"}
    assert verdicts(wf(cc, tmp_path, "  - run: pnpm add foo\n", files=files)) == ["OK"]


def test_workflow_comment_name_and_uses_lines_skipped(cc, tmp_path):
    body = (
        "      # - run: npx cowsay\n"
        "      - name: Run npx cowsay and bunx things\n"
        "        uses: actions/checkout@v4 # npx\n"
        "      - run: echo see https://example.com/uvx/docs\n"
    )
    assert wf(cc, tmp_path, body) == []


def test_workflow_command_positions(cc, tmp_path):
    body = (
        "  - run: cd x && npx cowsay\n"
        "  - run: echo hi; bunx cowsay\n"
        "  - run: echo $(npx cowsay)\n"
        "  - run: echo npx cowsay\n"
    )
    out = wf(cc, tmp_path, body)
    assert [f["line"] for f in out] == [1, 2, 3]


def test_workflow_block_scalar_lines(cc, tmp_path):
    body = "      - run: |\n          set -e\n          npm install\n"
    out = wf(cc, tmp_path, body)
    assert [(f["line"], f["verdict"]) for f in out] == [(3, "UNGATED")]


def test_workflow_no_commands_emits_nothing(cc, tmp_path):
    assert wf(cc, tmp_path, "name: ci\non: push\n") == []


def test_workflow_detail_truncated(cc, tmp_path):
    out = wf(cc, tmp_path, "  - run: npx " + "a" * 300 + "\n")
    assert len(out[0]["detail"]) <= 100


def test_workflow_only_workflows_dir_scanned(cc, tmp_path):
    write(tmp_path, "scripts/x.yml", "  - run: npx cowsay\n")
    assert cc.check_workflows(tmp_path, ["scripts/x.yml"], 3, "r") == []


# --- main / JSON ----------------------------------------------------------------


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def make_repo(root: Path, name: str, owner: str = "ryanspletzer") -> Path:
    repo = root / name
    repo.mkdir()
    git("init", "-q", cwd=repo)
    git("remote", "add", "origin", f"https://github.com/{owner}/{name}.git", cwd=repo)
    return repo


def test_main_json_shape_and_owner_filter(cc, tmp_path, capsys):
    mine = make_repo(tmp_path, "mine")
    write(mine, ".github/workflows/ci.yml", "  - run: npx cowsay\n")
    write(
        mine, ".github/dependabot.yml", "updates:\n  - package-ecosystem: npm\n    directory: /\n"
    )
    git("add", ".github", cwd=mine)
    theirs = make_repo(tmp_path, "theirs", owner="someoneelse")
    write(theirs, ".github/workflows/ci.yml", "  - run: npx cowsay\n")
    git("add", ".github", cwd=theirs)

    rc = cc.main(["--json", "--no-machine", "--no-home", "--git-root", str(tmp_path)])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert {f["scope"] for f in data} == {"mine"}
    for f in data:
        assert set(f) == {"scope", "check", "verdict", "file", "line", "detail"}
    assert [(f["check"], f["verdict"]) for f in data] == [
        ("dependabot", "MISSING"),
        ("workflow", "UNGATED"),
    ]


def test_main_untracked_files_are_not_scanned(cc, tmp_path, capsys):
    repo = make_repo(tmp_path, "r")
    write(repo, ".github/workflows/ci.yml", "  - run: npx cowsay\n")
    cc.main(["--json", "--no-machine", "--no-home", "--git-root", str(tmp_path)])
    assert json.loads(capsys.readouterr().out) == []


def test_main_repo_flag_overrides_owner_filter(cc, tmp_path, capsys):
    theirs = make_repo(tmp_path, "theirs", owner="someoneelse")
    write(theirs, ".github/workflows/ci.yml", "  - run: npx cowsay\n")
    git("add", ".github", cwd=theirs)
    cc.main(
        ["--json", "--no-machine", "--no-home", "--repo", "theirs", "--git-root", str(tmp_path)]
    )
    assert verdicts(json.loads(capsys.readouterr().out)) == ["UNGATED"]


def test_main_human_report_hides_ok_unless_all(cc, tmp_path, capsys):
    repo = make_repo(tmp_path, "r")
    write(repo, ".github/workflows/ci.yml", "  - run: npm install --min-release-age=3\n")
    git("add", ".github", cwd=repo)
    args = ["--no-machine", "--no-home", "--git-root", str(tmp_path)]
    cc.main(args)
    quiet = capsys.readouterr().out
    assert "[OK]" not in quiet
    assert "1 OK" in quiet and "1 repo(s) scanned" in quiet
    cc.main([*args, "--all"])
    assert "[OK] workflow" in capsys.readouterr().out


def test_main_human_report_line_format(cc, tmp_path, capsys):
    repo = make_repo(tmp_path, "r")
    write(repo, ".github/workflows/ci.yml", "x\n  - run: npx cowsay\n")
    git("add", ".github", cwd=repo)
    cc.main(["--no-machine", "--no-home", "--git-root", str(tmp_path)])
    out = capsys.readouterr().out
    assert "  [UNGATED] workflow  .github/workflows/ci.yml:2  npx cowsay" in out


def test_main_usage_error_exits_2(cc):
    with pytest.raises(SystemExit) as exc:
        cc.main(["--days", "abc"])
    assert exc.value.code == 2


def test_sort_findings_is_deterministic(cc):
    a = cc.finding("zeta", "workflow", "OK", "b", "d", 2)
    b = cc.finding("machine", "npm", "OK", "~/x", "d")
    c = cc.finding("home", "workflow", "OK", "a", "d", 1)
    assert [f["scope"] for f in cc.sort_findings([a, b, c])] == ["machine", "home", "zeta"]


# --- review additions: lockfile-pinned packages and global npm installs ---------


def test_workflow_bunx_package_pinned_in_bun_lock_is_local(cc, tmp_path):
    files = {
        "package.json": json.dumps({"devDependencies": {"@playwright/test": "^1"}}),
        "bun.lock": (
            '{\n  "packages": {\n'
            '    "@playwright/test": ["@playwright/test@1.65.1", "", {}],\n'
            '    "playwright": ["playwright@1.65.1", "", {}],\n'
            "  }\n}\n"
        ),
    }
    body = (
        "  - run: bunx playwright install chromium\n"
        '  - run: echo "v=$(bunx playwright --version)"\n'
        "  - run: bunx markdownlint-cli2\n"
    )
    out = wf(cc, tmp_path, body, files=files)
    assert verdicts(out) == ["OK", "OK", "UNGATED"]


def test_workflow_npx_package_pinned_in_package_lock_is_local(cc, tmp_path):
    files = {
        "package-lock.json": json.dumps(
            {
                "packages": {
                    "node_modules/@vscode/vsce": {},
                    "node_modules/a/node_modules/semver": {},
                }
            }
        )
    }
    # a nested copy (a/node_modules/semver) is not on npx's bin path
    body = (
        "  - run: npx @vscode/vsce package\n  - run: npx semver 1.2.3\n  - run: npx ovsx publish\n"
    )
    out = wf(cc, tmp_path, body, files=files)
    assert verdicts(out) == ["OK", "UNGATED", "UNGATED"]


def test_workflow_untracked_lockfile_is_ignored(cc, tmp_path):
    write(tmp_path, "bun.lock", '{\n    "cowsay": ["cowsay@1.6.0", "", {}],\n}\n')
    out = wf(cc, tmp_path, "  - run: bunx cowsay hi\n")
    assert verdicts(out) == ["UNGATED"]


@pytest.mark.parametrize("flag", ["-g", "--global"])
def test_workflow_npm_global_install_not_gated_by_repo_npmrc(cc, tmp_path, flag):
    files = {".npmrc": "min-release-age=3\n"}
    out = wf(cc, tmp_path, f"  - run: npm install {flag} markdownlint-cli2\n", files=files)
    assert verdicts(out) == ["UNGATED"]


def test_workflow_npm_global_install_gated_by_flag(cc, tmp_path):
    out = wf(cc, tmp_path, "  - run: npm install -g --min-release-age=3 markdownlint-cli2\n")
    assert verdicts(out) == ["OK"]

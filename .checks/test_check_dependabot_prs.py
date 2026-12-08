"""Pure-logic tests for the Dependabot triage script's release-age gate.

Loads ~/.agents/skills/check-dependabot-prs/scripts/check_dependabot_prs.py
by path and exercises body parsing, cool-down blocker computation (with the
release-date lookup monkeypatched), and verdict() precedence. No network.
"""

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".agents/skills/check-dependabot-prs/scripts/check_dependabot_prs.py"

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def check():
    spec = importlib.util.spec_from_file_location("check_dependabot_prs", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_pr(**overrides):
    pr = {
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN",
        "reviewDecision": None,
        "headRefName": "dependabot/github_actions/actions/checkout-5",
        "body": ("Bumps [actions/checkout](https://github.com/actions/checkout) from 4 to 5."),
        "commits": {"nodes": []},
    }
    pr.update(overrides)
    return pr


def failing_rollup():
    return {
        "nodes": [
            {
                "commit": {
                    "statusCheckRollup": {
                        "state": "FAILURE",
                        "contexts": {
                            "nodes": [
                                {"__typename": "CheckRun", "name": "ci", "conclusion": "FAILURE"}
                            ]
                        },
                    }
                }
            }
        ]
    }


class TestParseUpdates:
    def test_grouped(self, check):
        body = (
            "Updates `actions/checkout` from 4.2.2 to 5.0.0\n"
            "Updates `astral-sh/setup-uv` from 6 to 7"
        )
        assert check.parse_updates(body) == [
            ("actions/checkout", "5.0.0"),
            ("astral-sh/setup-uv", "7"),
        ]

    def test_single_with_trailing_period(self, check):
        body = "Bumps [actions/checkout](https://github.com/actions/checkout) from 4 to 5."
        assert check.parse_updates(body) == [("actions/checkout", "5")]

    def test_subpath_action_uses_first_two_segments(self, check):
        body = "Updates `github/codeql-action/init` from 3 to 4"
        assert check.parse_updates(body) == [("github/codeql-action", "4")]

    def test_duplicates_collapsed(self, check):
        body = (
            "Updates `github/codeql-action/init` from 3 to 4\n"
            "Updates `github/codeql-action/analyze` from 3 to 4\n"
        )
        assert check.parse_updates(body) == [("github/codeql-action", "4")]

    def test_sha_versions(self, check):
        body = "Updates `foo/bar` from 1111111 to abcdef0123456789abcdef0123456789abcdef01"
        assert check.parse_updates(body) == [
            ("foo/bar", "abcdef0123456789abcdef0123456789abcdef01")
        ]

    @pytest.mark.parametrize("body", ["", None, "Nothing to see here"])
    def test_empty_body(self, check, body):
        assert check.parse_updates(body) == []


class TestCooldownBlockers:
    def test_old_enough(self, check, monkeypatch):
        monkeypatch.setattr(check, "release_date", lambda repo, version: NOW - timedelta(days=10))
        assert check.cooldown_blockers(make_pr(), 3, NOW) == []

    def test_too_new(self, check, monkeypatch):
        released = NOW - timedelta(days=1)
        monkeypatch.setattr(check, "release_date", lambda repo, version: released)
        blockers = check.cooldown_blockers(make_pr(), 3, NOW)
        assert len(blockers) == 1
        assert blockers[0]["dependency"] == "actions/checkout"
        assert blockers[0]["version"] == "5"
        assert blockers[0]["released_at"] == released.isoformat()
        assert blockers[0]["eligible_at"] == (released + timedelta(days=3)).isoformat()

    def test_unknown_date_fails_closed(self, check, monkeypatch):
        monkeypatch.setattr(check, "release_date", lambda repo, version: None)
        blockers = check.cooldown_blockers(make_pr(), 3, NOW)
        assert len(blockers) == 1
        assert blockers[0]["released_at"] is None
        assert "unknown" in blockers[0]["reason"]

    def test_zero_parsed_updates_fails_closed(self, check, monkeypatch):
        monkeypatch.setattr(check, "release_date", lambda repo, version: pytest.fail("no lookup"))
        blockers = check.cooldown_blockers(make_pr(body="no updates here"), 3, NOW)
        assert len(blockers) == 1
        assert blockers[0]["dependency"] is None

    def test_non_actions_pr_untouched(self, check, monkeypatch):
        monkeypatch.setattr(check, "release_date", lambda repo, version: pytest.fail("no lookup"))
        pr = make_pr(headRefName="dependabot/uv/requests-2.0", body="")
        assert check.cooldown_blockers(pr, 3, NOW) == []

    def test_cooldown_zero_disables(self, check, monkeypatch):
        monkeypatch.setattr(check, "release_date", lambda repo, version: pytest.fail("no lookup"))
        assert check.cooldown_blockers(make_pr(body=""), 0, NOW) == []


class TestVerdict:
    BLOCKER = (
        {
            "dependency": "a/b",
            "version": "1",
            "released_at": None,
            "eligible_at": None,
            "reason": "release date unknown",
        },
    )

    def test_blocker_overrides_ready(self, check):
        assert check.verdict(make_pr(), self.BLOCKER) == ("COOLING_DOWN", [])

    def test_no_blockers_is_ready(self, check):
        assert check.verdict(make_pr()) == ("READY", [])

    def test_blocker_never_overrides_checks_failing(self, check):
        pr = make_pr(commits=failing_rollup())
        assert check.verdict(pr, self.BLOCKER) == ("CHECKS_FAILING", ["ci"])

    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            ({"isDraft": True}, "DRAFT"),
            ({"mergeable": "CONFLICTING"}, "CONFLICTS"),
            ({"reviewDecision": "CHANGES_REQUESTED"}, "CHANGES_REQUESTED"),
            ({"reviewDecision": "REVIEW_REQUIRED"}, "NEEDS_APPROVAL"),
            ({"mergeStateStatus": "BEHIND"}, "BEHIND_BASE"),
            ({"mergeable": "UNKNOWN"}, "UNKNOWN"),
        ],
    )
    def test_blocker_never_overrides_other_verdicts(self, check, overrides, expected):
        assert check.verdict(make_pr(**overrides), self.BLOCKER)[0] == expected

    def test_precedence_places_cooling_down_before_ready(self, check):
        order = check.VERDICT_PRECEDENCE
        assert order[-2:] == ["COOLING_DOWN", "READY"]
        assert order[-3] == "UNKNOWN"


class TestParseUpdatesAnchoring:
    def test_quoted_release_notes_are_ignored(self, check):
        body = (
            "Updates `astral-sh/setup-uv` from 10.3.0 to 10.3.3\n"
            "<li>Bumps [actions/checkout](https://github.com/actions/checkout) from 4 to 5.</li>\n"
            "<p>Updates `evil/too-new` from 1 to 2</p>"
        )
        assert check.parse_updates(body) == [("astral-sh/setup-uv", "10.3.3")]


class TestLookupFailures:
    def test_not_found_is_none(self, check, monkeypatch):
        check.release_date.cache_clear()
        monkeypatch.setattr(check, "run_gh_rest", lambda path: None)
        assert check.release_date("nope/nope", "1.0.0") is None

    def test_failed_release_lookup_does_not_fall_back_to_commit_date(self, check, monkeypatch):
        check.release_date.cache_clear()

        def fake(path):
            if "/releases/" in path:
                raise check.GhLookupError("HTTP 403: rate limited")
            return {"commit": {"committer": {"date": "2020-01-01T00:00:00Z"}}}

        monkeypatch.setattr(check, "run_gh_rest", fake)
        assert check.release_date("acme/widget", "1.0.0") is None
        check.release_date.cache_clear()

    def test_later_of_release_and_commit_date_wins(self, check, monkeypatch):
        check.release_date.cache_clear()

        def fake(path):
            if "/releases/" in path:
                return {"published_at": "2026-10-28T14:35:19Z"}
            return {"commit": {"committer": {"date": "2026-10-25T00:00:00Z"}}}

        monkeypatch.setattr(check, "run_gh_rest", fake)
        assert check.release_date("acme/widget", "1.0.0") == datetime(
            2026, 10, 28, 14, 35, 19, tzinfo=UTC
        )
        check.release_date.cache_clear()

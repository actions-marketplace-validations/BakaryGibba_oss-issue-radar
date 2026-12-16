"""Tests for per-watchlist exclude_labels support in radar.py.

Run from the repository root with: python -m unittest
"""

from datetime import datetime, timezone
import io
import unittest
from unittest import mock

import radar
from radar import find_candidates, skip_reason, watch_entries


def fake_issue(number, labels, *, url=None):
    return {
        "number": number,
        "title": f"Issue {number}",
        "url": url or f"https://github.com/org/repo/issues/{number}",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "author": {"login": "contributor"},
        "assignees": {"totalCount": 0},
        "comments": {"totalCount": 0, "nodes": []},
        "timelineItems": {"nodes": []},
        "body": "Reproducible bug without a claim.",
        "labels": {"nodes": [{"name": name} for name in labels]},
    }


class ExcludeLabelsTests(unittest.TestCase):
    def test_watch_entries_yields_per_entry_exclude_labels(self):
        cfg = {
            "lookback_days": 7,
            "labelled_lookback_days": 30,
            "repos": [
                "org/plain",
                {"repo": "pandas-dev/pandas", "exclude_labels": ["Needs Triage"]},
            ],
        }
        self.assertEqual(
            list(watch_entries(cfg)),
            [
                ("org/plain", None, 7, ()),
                ("pandas-dev/pandas", None, 30, ["Needs Triage"]),
            ],
        )

    def test_skip_reason_combines_global_and_entry_exclude_labels(self):
        cfg = {"max_comments": 5, "exclude_labels": ["duplicate"]}
        triage_issue = fake_issue(1, ["Needs Triage"])
        dup_issue = fake_issue(2, ["Duplicate"])
        open_issue = fake_issue(3, ["bug"])

        self.assertIsNone(skip_reason(triage_issue, cfg))
        self.assertEqual(
            skip_reason(triage_issue, cfg, ["needs triage"]),
            "excluded label",
        )
        self.assertEqual(
            skip_reason(dup_issue, cfg, ["needs triage"]),
            "excluded label",
        )
        self.assertIsNone(skip_reason(open_issue, cfg, ["needs triage"]))

    def test_find_candidates_scopes_entry_exclude_labels_to_that_repo(self):
        cfg = {
            "lookback_days": 7,
            "max_comments": 5,
            "exclude_labels": ["wontfix"],
            "repos": [
                {"repo": "pandas-dev/pandas", "exclude_labels": ["Needs Triage"]},
                "other/project",
            ],
        }

        def fake_graphql(_token, _query, variables):
            repo = f"{variables['owner']}/{variables['name']}"
            if repo == "pandas-dev/pandas":
                return {
                    "repository": {
                        "issues": {
                            "nodes": [
                                fake_issue(10, ["Needs Triage"], url="https://github.com/pandas-dev/pandas/issues/10"),
                                fake_issue(11, ["bug"], url="https://github.com/pandas-dev/pandas/issues/11"),
                            ]
                        }
                    }
                }
            return {
                "repository": {
                    "issues": {
                        "nodes": [
                            fake_issue(20, ["Needs Triage"], url="https://github.com/other/project/issues/20"),
                        ]
                    }
                }
            }

        with (
            mock.patch.object(radar, "graphql", side_effect=fake_graphql),
            mock.patch.object(radar, "contribution_rules", return_value={"claim": "comment first", "rules": "-"}),
            mock.patch("sys.stderr", new_callable=io.StringIO),
        ):
            candidates = find_candidates("tok", cfg, set())

        self.assertEqual(
            [(c["repo"], c["number"]) for c in candidates],
            [("pandas-dev/pandas", 11), ("other/project", 20)],
        )


if __name__ == "__main__":
    unittest.main()

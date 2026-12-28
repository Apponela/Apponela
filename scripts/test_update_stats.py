import datetime
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_stats


class UpdateStatsTests(unittest.TestCase):
    def test_counts_unique_recent_commits_from_all_branches(self):
        since = "2026-12-20T18:00:00Z"
        until = "2026-12-21T18:00:00Z"
        repos = [
            {
                "full_name": "Apponela/Example",
                "private": False,
                "pushed_at": "2026-12-21T17:00:00Z",
            },
            {
                "full_name": "Apponela/PrivateRepo",
                "private": True,
                "pushed_at": "2026-12-21T17:00:00Z",
            },
            {
                "full_name": "Apponela/OldRepo",
                "private": False,
                "pushed_at": "2026-12-18T17:00:00Z",
            },
        ]
        branches = {
            "Apponela/Example": [{"name": "main"}, {"name": "feature/live"}],
        }
        commits = {
            "main": [
                {
                    "sha": "shared",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-21T12:00:00Z"}},
                },
            ],
            "feature/live": [
                {
                    "sha": "shared",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-21T12:00:00Z"}},
                },
                {
                    "sha": "second",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-21T17:59:59Z"}},
                },
                {
                    "sha": "old",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-20T17:59:59Z"}},
                },
                {
                    "sha": "other-author",
                    "author": {"login": "someone-else"},
                    "commit": {"committer": {"date": "2026-12-21T13:00:00Z"}},
                },
            ],
        }

        def fake_api(path, method="GET", payload=None, authenticated=True):
            parsed = urlparse(path)
            params = parse_qs(parsed.query)
            if parsed.path == "/repos/Apponela/PrivateRepo/branches":
                return [{"name": "feature/private"}]
            if parsed.path == "/repos/Apponela/PrivateRepo/commits":
                return [commits['main'][0], dict(commits['main'][0], sha='private')]
            if parsed.path == "/repos/Apponela/Example/branches":
                return branches["Apponela/Example"] if params["page"] == ["1"] else []
            if parsed.path == "/repos/Apponela/Example/commits":
                branch = params["sha"][0]
                return commits[branch] if params["page"] == ["1"] else []
            raise AssertionError(f"unexpected API request: {path}")

        days, result = update_stats.commit_activity(repos, update_stats.parse_timestamp(since).date(),
                                                    update_stats.parse_timestamp(until), api_call=fake_api)

        self.assertEqual(result, 3)
        self.assertEqual(days, {'2026-12-20': 1, '2026-12-21': 3})

    def test_counts_unique_commits_by_day_from_all_branches(self):
        repos = [
            {"full_name": "Apponela/Example", "private": False, "pushed_at": "2026-12-21T17:00:00Z"},
            {"full_name": "Someone/Other", "private": True, "pushed_at": "2026-12-21T17:00:00Z"},
        ]
        commits = {
            "main": [
                {
                    "sha": "shared",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-21T12:00:00Z"}},
                },
                {
                    "sha": "other-author",
                    "author": {"login": "someone-else"},
                    "commit": {"committer": {"date": "2026-12-21T13:00:00Z"}},
                },
            ],
            "feature/live": [
                {
                    "sha": "shared",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-21T12:00:00Z"}},
                },
                {
                    "sha": "yesterday",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-12-20T23:30:00Z"}},
                },
                {
                    "sha": "too-old",
                    "author": {"login": "Apponela"},
                    "commit": {"committer": {"date": "2026-11-30T23:59:59Z"}},
                },
            ],
        }

        def fake_api(path, method="GET", payload=None, authenticated=True):
            parsed = urlparse(path)
            params = parse_qs(parsed.query)
            if parsed.path == "/repos/Apponela/Example/branches":
                return [{"name": "main"}, {"name": "feature/live"}] if params["page"] == ["1"] else []
            if parsed.path == "/repos/Apponela/Example/commits":
                branch = params["sha"][0]
                return commits[branch] if params["page"] == ["1"] else []
            raise AssertionError(f"unexpected API request: {path}")

        result, _ = update_stats.commit_activity(
            repos,
            datetime.date(2026, 12, 1),
            update_stats.parse_timestamp('2026-12-21T23:59:59Z'),
            api_call=fake_api,
        )

        self.assertEqual(result, {"2026-12-20": 1, "2026-12-21": 1})

    def test_streak_restarts_after_gap_and_allows_unfinished_today(self):
        days = {f'2026-12-{day}': 1 for day in (19, 20, 21, 22, 23, 24, 27, 28)}
        for day, expected in [(26, 0), (27, 1), (28, 2), (29, 2), (30, 0)]:
            self.assertEqual(update_stats.compute_streaks(days, datetime.date(2026, 12, day)), (expected, 6))

    def test_paginates_api_lists_until_a_short_page(self):
        calls = []

        def fake_api(path, method="GET", payload=None, authenticated=True):
            calls.append(path)
            page = parse_qs(urlparse(path).query)["page"][0]
            if page == "1":
                return list(range(100))
            if page == "2":
                return [100]
            return []

        result = update_stats.api_pages("/public/items", api_call=fake_api, authenticated=False)

        self.assertEqual(len(result), 101)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all("per_page=100" in call for call in calls))


if __name__ == "__main__":
    unittest.main()

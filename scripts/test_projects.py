import datetime
import os
import shutil
import sys
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_stats


def repo(name, **fields):
    return {
        "name": name, "full_name": f"Apponela/{name}", "private": False, "visibility": "public",
        "description": "A <tool> & library", "language": "Rust", "stargazers_count": 7,
        "pushed_at": "2026-01-01T00:00:00Z", **fields,
    }


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {'PROFILE_READ_TOKEN': 'test-only'}))
        self.enterContext(redirect_stdout(StringIO()))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.readme = self.root / "README.md"
        shutil.copy(update_stats.ROOT / "README.md", self.readme)
        shutil.copytree(update_stats.ASSETS, self.root / "assets")
        for key, path in (("ROOT", self.root), ("ASSETS", self.root / "assets")):
            self.enterContext(patch.object(update_stats, key, path))

        def api(path, **kwargs):
            if path == "/users/Apponela":
                return {"public_repos": 1, "followers": 0}
            if path == "/graphql":
                day = {"date": datetime.date.today().isoformat(), "contributionCount": 0}
                calendar = {"weeks": [{"contributionDays": [day]}], "totalContributions": 0}
                return {"data": {"user": {"contributionsCollection": {"contributionCalendar": calendar}}}}
            self.fail(f"Unexpected request: {path}")

        def pages(path, **kwargs):
            self.assertTrue(kwargs.get("authenticated", True), f"Anonymous GitHub call: {path}")
            if path == "/users/Apponela/repos?type=owner":
                return self.repos
            if path == '/user/repos?affiliation=owner':
                return [repo('hidden', private=True, owner={'login': 'Apponela'})]
            if path.endswith("/branches"):
                return []
            self.fail(f"Unexpected list request: {path}")

        self.enterContext(patch.object(update_stats, "api", api))
        self.enterContext(patch.object(update_stats, "api_pages", pages))

    def test_card_urls_change_only_when_content_changes(self):
        update_stats.publish_cards()
        before = self.readme.read_text()
        update_stats.publish_cards()
        self.assertEqual(before, self.readme.read_text())
        assets = self.root / 'assets'
        old, = assets.glob('streak-dark-*.svg')
        update_stats.patch_streak('dark', 12345, 12345)
        update_stats.publish_cards()
        new, = assets.glob('streak-dark-*.svg')
        self.assertNotEqual(old, new)
        self.assertEqual(new.read_bytes(), (assets / 'streak-dark.svg').read_bytes())
        self.assertEqual(before.replace(old.name, new.name), self.readme.read_text())

    def test_four_public_repositories_without_activity_access(self):
        self.repos = [repo(name) for name in ('portfolio-site', 'miette', 'rml-landing', 'Apponela')]
        self.repos.append(repo('hidden', private=True))
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}, clear=True), \
                patch.object(update_stats, 'api', side_effect=AssertionError('Stats API called')):
            update_stats.main(projects_only=True)
        rows = [row for row in self.readme.read_text().splitlines() if 'assets/projects/' in row]
        self.assertEqual([row.count('width="49%"') for row in rows], [2, 2])
        self.assertNotIn('hidden', self.readme.read_text())
        self.assertEqual(len(list((self.root / 'assets/projects').glob('*.svg'))), 16)

    def test_stats_refresh_keeps_published_cards(self):
        self.repos = [repo('first')]
        update_stats.main(projects_only=True)
        self.repos = [repo('second')]
        update_stats.main(stats_only=True)
        self.assertIn('assets/projects/first-dark-', self.readme.read_text())
        self.assertNotIn('assets/projects/second-dark-', self.readme.read_text())

    def test_new_star_changes_only_that_repositorys_urls(self):
        self.repos = [repo('first'), repo('second')]
        update_stats.main(projects_only=True)
        directory = self.root / 'assets/projects'
        before = set(directory.glob('*.svg'))
        self.repos[0]['stargazers_count'] += 1
        update_stats.main(projects_only=True)
        after = set(directory.glob('*.svg'))
        self.assertEqual(len(after), 8)
        self.assertEqual(before & after, set(directory.glob('second-*.svg')))
        for path in after:
            self.assertIn(path.name, self.readme.read_text())

    def test_refresh_tracks_visibility_without_fetching_a_fixed_repo(self):
        self.repos = [repo("first"), repo("hidden", private=True)]
        update_stats.main()
        self.assertIn('href="https://github.com/Apponela/first"', self.readme.read_text())
        self.assertNotIn("hidden", self.readme.read_text())
        for theme in ("dark", "light"):
            card, = (self.root / 'assets/projects').glob(f'first-{theme}-????????????????.svg')
            # Parse only the local SVG just generated from this test's fixtures.
            text = list(ET.parse(card).getroot().itertext())
            for value in ("first", "A <tool> & library", "Rust", "7"):
                self.assertIn(value, text)

        self.repos = [repo("first", private=True), repo("second")]
        update_stats.main()
        self.assertIn('href="https://github.com/Apponela/second"', self.readme.read_text())
        self.assertNotIn("/first", self.readme.read_text())
        self.assertEqual(list((self.root / "assets" / "projects").glob("first-*.svg")), [])

    def test_two_columns_newest_active_projects_first_profile_last(self):
        self.repos = [
            repo("Apponela", pushed_at="2026-03-01T00:00:00Z"),
            repo("old"), repo("archived", archived=True), repo("disabled", disabled=True),
            repo("internal", visibility="internal"), repo("foreign", full_name="other/foreign"),
            repo("empty", pushed_at=None, description=None, language=None),
            repo("new", pushed_at="2026-02-01T00:00:00Z"),
        ]
        update_stats.main()
        content = self.readme.read_text()
        rows = [row for row in content.splitlines() if "assets/projects/" in row]
        self.assertEqual([row.count('width="49%"') for row in rows], [2, 2])
        self.assertLess(rows[0].index('/new"'), rows[0].index('/old"'))
        self.assertLess(rows[1].index('/empty"'), rows[1].index('/Apponela/Apponela"'))
        update_stats.main()
        self.assertEqual(self.readme.read_text(), content)

    def test_empty_list_removes_only_generated_cards(self):
        self.repos = [repo("only")]
        update_stats.main()
        directory = self.root / "assets" / "projects"
        unrelated = directory / "icon.svg"
        unrelated.write_text("<svg/>")
        self.repos = []
        update_stats.main()
        self.assertEqual(list(directory.iterdir()), [unrelated])
        content = self.readme.read_text()
        self.assertNotIn("assets/projects/", content)
        self.assertIn("?tab=repositories", content)
        self.assertIn("assets/wave-dark.svg", content)

    def test_long_name_keeps_full_link_and_title_but_fits_card(self):
        name = "a-very-long-repository-name-that-does-not-fit-on-one-line"
        self.repos = [repo(name)]
        update_stats.main()
        self.assertIn(f'href="https://github.com/Apponela/{name}"', self.readme.read_text())
        card, = (self.root / 'assets/projects').glob(f'{name}-dark-????????????????.svg')
        svg = card.read_text()
        self.assertIn(f"<title>{name}</title>", svg)
        self.assertIn("…</text>", svg)
        self.assertNotIn(f">{name}</text>", svg)

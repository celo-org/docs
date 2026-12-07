"""Tests for check_registry.py. Run: python3 -m unittest discover -s .github/freshness -p 'test_*.py'"""
import datetime
import tempfile
import unittest
from pathlib import Path

import yaml

from check_registry import find_problems


def entry(path="learn/ramps.mdx", **fields):
    page = {"path": path, "cadence": "monthly", "last_verified": None}
    page.update(fields)
    return page


class FindProblemsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for page in ("learn/ramps.mdx", "learn/exchanges.mdx"):
            (self.root / page).parent.mkdir(parents=True, exist_ok=True)
            (self.root / page).write_text("---\ntitle: Test\n---\n")

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self, *pages):
        return find_problems({"pages": list(pages)}, root=str(self.root))

    def test_valid_registry(self):
        self.assertEqual(
            self.problems(
                entry(),
                entry("learn/exchanges.mdx", cadence="quarterly", last_verified=datetime.date(2026, 12, 1)),
            ),
            [],
        )

    def test_quoted_date_is_accepted(self):
        self.assertEqual(self.problems(entry(last_verified="2026-12-01")), [])

    def test_date_parsed_from_yaml(self):
        data = yaml.safe_load(
            "pages:\n  - path: learn/ramps.mdx\n    cadence: monthly\n    last_verified: 2026-12-01\n"
        )
        self.assertEqual(find_problems(data, root=str(self.root)), [])

    def test_no_pages(self):
        self.assertEqual(find_problems({}, root=str(self.root)), ["no `pages` list"])
        self.assertEqual(find_problems({"pages": []}, root=str(self.root)), ["no `pages` list"])
        self.assertEqual(find_problems(None, root=str(self.root)), ["no `pages` list"])

    def test_missing_path(self):
        problems = self.problems({"cadence": "monthly", "last_verified": None})
        self.assertEqual(problems, ["entry 0: no path"])

    def test_missing_file(self):
        self.assertEqual(self.problems(entry("learn/gone.mdx")), ["learn/gone.mdx: file not found"])

    def test_duplicate_path(self):
        problems = self.problems(entry(), entry())
        self.assertEqual(problems, ["learn/ramps.mdx: listed twice (entries 0 and 1)"])

    def test_bad_cadence(self):
        for cadence in ("weekly", "Monthly", None):
            with self.subTest(cadence=cadence):
                problems = self.problems(entry(cadence=cadence))
                self.assertEqual(len(problems), 1)
                self.assertIn("cadence", problems[0])

    def test_missing_last_verified(self):
        page = entry()
        del page["last_verified"]
        self.assertEqual(
            self.problems(page), ["learn/ramps.mdx: no last_verified (use null if never verified)"]
        )

    def test_bad_last_verified(self):
        for value in ("yesterday", "2026-13-01", "20261201", "2026-12", 20261201, True,
                      datetime.datetime(2026, 12, 1, 7, 0)):
            with self.subTest(value=value):
                problems = self.problems(entry(last_verified=value))
                self.assertEqual(len(problems), 1)
                self.assertIn("last_verified", problems[0])

    def test_entry_not_a_mapping(self):
        self.assertEqual(self.problems("learn/ramps.mdx"), ["entry 0: not a mapping"])


class RegistryFileTest(unittest.TestCase):
    """The committed registry itself passes, read from the repository root."""

    def test_committed_registry(self):
        repo = Path(__file__).resolve().parents[2]
        with open(repo / ".github/freshness/pages.yml", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.assertEqual(find_problems(data, root=str(repo)), [])


if __name__ == "__main__":
    unittest.main()

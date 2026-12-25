"""Tests for check_registry.py. Run: python3 -m unittest discover -s .github/freshness -p 'test_*.py'"""
import datetime
import os
import subprocess
import sys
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

    def test_duplicate_with_dot_slash_is_caught(self):
        problems = self.problems(entry("learn/ramps.mdx"), entry("./learn/ramps.mdx"))
        self.assertEqual(problems, ["learn/ramps.mdx: listed twice (entries 0 and 1)"])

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

class MainExitCodeTest(unittest.TestCase):
    """main() is what the workflows run; its exit code is the contract."""

    SCRIPT = Path(__file__).with_name("check_registry.py")

    def run_main(self, registry_text):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "learn").mkdir()
            (Path(root) / "learn" / "ramps.mdx").write_text("---\ntitle: Test\n---\n")
            reg = Path(root) / "pages.yml"
            reg.write_text(registry_text)
            return subprocess.run(
                [sys.executable, str(self.SCRIPT), str(reg)],
                cwd=root, capture_output=True, text=True, check=False,
            )

    def test_exit_0_on_valid_registry(self):
        result = self.run_main("pages:\n  - path: learn/ramps.mdx\n    cadence: monthly\n    last_verified: null\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no problems found", result.stdout)

    def test_exit_1_on_problem(self):
        result = self.run_main("pages:\n  - path: learn/gone.mdx\n    cadence: weekly\n    last_verified: null\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("file not found", result.stdout)
        self.assertIn("cadence", result.stdout)

    def test_exit_1_on_unparseable_file(self):
        result = self.run_main("pages: [\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not parse", result.stdout)


if __name__ == "__main__":
    unittest.main()

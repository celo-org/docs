"""Check .github/freshness/pages.yml, the registry the docs freshness run reads.

Fails when the file does not parse, or when an entry
- has no `path`, or names a page that does not exist (moved or deleted),
- lists a path that another entry already lists,
- has a `cadence` other than `monthly` or `quarterly`,
- has a `last_verified` that is neither null nor a YYYY-MM-DD date.

docs-validation.yml runs it on every PR, so a PR that moves or deletes a registered page
fails here rather than in the next monthly run. The freshness run (RUNBOOK.md, step 3)
runs it after it edits the registry.
Run it from the repository root: python3 .github/freshness/check_registry.py
An optional argument names another registry file (the tests use this).
Tests: python3 -m unittest discover -s .github/freshness -p 'test_*.py'
"""

import datetime
import os
import re
import sys

import yaml

REGISTRY = ".github/freshness/pages.yml"
CADENCES = ("monthly", "quarterly")


def find_problems(data, root="."):
    """Return a list of problems in parsed registry data. Paths resolve against root."""
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages:
        return ["no `pages` list"]
    problems = []
    seen = {}
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            problems.append(f"entry {i}: not a mapping")
            continue
        path = page.get("path")
        if isinstance(path, str):
            # `./learn/ramps.mdx` and `learn/ramps.mdx` are the same page.
            path = os.path.normpath(path)
        label = path if path else f"entry {i}"
        if not path:
            problems.append(f"entry {i}: no path")
        else:
            if not os.path.isfile(os.path.join(root, path)):
                problems.append(f"{path}: file not found")
            if path in seen:
                problems.append(f"{path}: listed twice (entries {seen[path]} and {i})")
            else:
                seen[path] = i
        cadence = page.get("cadence")
        if cadence not in CADENCES:
            problems.append(f"{label}: cadence is {cadence!r}, expected monthly or quarterly")
        if "last_verified" not in page:
            problems.append(f"{label}: no last_verified (use null if never verified)")
        else:
            verified = page["last_verified"]
            # PyYAML reads an unquoted YYYY-MM-DD as a date. A quoted one is a string.
            if isinstance(verified, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", verified):
                try:
                    verified = datetime.date.fromisoformat(verified)
                except ValueError:
                    pass
            if verified is not None and (
                not isinstance(verified, datetime.date) or isinstance(verified, datetime.datetime)
            ):
                problems.append(
                    f"{label}: last_verified is {page['last_verified']!r}, expected null or YYYY-MM-DD"
                )
    return problems


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    registry = argv[0] if argv else REGISTRY
    with open(registry, encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            print(f"{registry}: does not parse: {e}")
            return 1
    problems = find_problems(data)
    for problem in problems:
        print(f"{registry}: {problem}")
    if problems:
        return 1
    print(f"{registry}: {len(data['pages'])} pages, all paths exist, no problems found")
    return 0


if __name__ == "__main__":
    sys.exit(main())

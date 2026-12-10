#!/usr/bin/env python3
"""Bump Damready's semantic version and open a CHANGELOG section.

    python scripts/bump_version.py patch|minor|major|X.Y.Z

Updates damready/__init__.py and moves the "Unreleased" notes in
CHANGELOG.md under the new version with today's date. Then commit, tag
vX.Y.Z and push the tag: the Release workflow does the rest.
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "damready" / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"
REPO = "https://github.com/lobojoel2003/Damready"


def current() -> str:
    return re.search(r'__version__ = "([^"]+)"', INIT.read_text()).group(1)


def bumped(version: str, part: str) -> str:
    if re.fullmatch(r"\d+\.\d+\.\d+", part):
        return part
    major, minor, patch = (int(p) for p in version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise SystemExit("usage: bump_version.py patch|minor|major|X.Y.Z")


def main() -> None:
    old = current()
    new = bumped(old, sys.argv[1] if len(sys.argv) > 1 else "")
    INIT.write_text(INIT.read_text().replace(f'__version__ = "{old}"', f'__version__ = "{new}"'))
    text = CHANGELOG.read_text()
    today = dt.date.today().isoformat()
    text = text.replace("## [Unreleased]\n", f"## [Unreleased]\n\n## [{new}] - {today}\n", 1)
    text = re.sub(
        r"^\[Unreleased\]: .*$",
        f"[Unreleased]: {REPO}/compare/v{new}...HEAD\n[{new}]: {REPO}/compare/v{old}...v{new}",
        text,
        count=1,
        flags=re.M,
    )
    CHANGELOG.write_text(text)
    print(f"{old} -> {new}. Next:")
    print(f"  git commit -am 'Release v{new}' && git tag -a v{new} -m 'v{new}' && git push --follow-tags")


if __name__ == "__main__":
    main()

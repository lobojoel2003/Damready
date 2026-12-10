#!/usr/bin/env python3
"""Print the CHANGELOG.md section for one version (used for GitHub release notes).

python scripts/changelog_notes.py 1.0.0 > notes.md
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def section(version: str, text: str) -> str:
    pattern = re.compile(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", re.S | re.M)
    match = pattern.search(text)
    if not match:
        raise SystemExit(f"CHANGELOG.md has no section for {version}")
    body = re.sub(r"^\[[^\]]+\]: .*$", "", match.group(1), flags=re.M)  # drop link references
    return body.strip() + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: changelog_notes.py VERSION")
    sys.stdout.write(section(sys.argv[1].lstrip("v"), CHANGELOG.read_text(encoding="utf-8")))

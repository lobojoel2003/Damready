"""Version and build information.

The semantic version lives in ``damready/__init__.py``. Build metadata is
injected at build time (CI run number and commit) through environment
variables, so the same source tree can report exactly which build is running.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from damready import __version__


@dataclass(frozen=True)
class BuildInfo:
    version: str
    build: str
    commit: str
    built_at: str

    @property
    def short_commit(self) -> str:
        return self.commit[:7] if self.commit else ""

    @property
    def label(self) -> str:
        """Human-readable label such as ``1.0.0 (build 42, 1a2b3c4)``."""
        extras = []
        if self.build:
            extras.append(f"build {self.build}")
        if self.short_commit:
            extras.append(self.short_commit)
        return f"{self.version} ({', '.join(extras)})" if extras else self.version

    def as_dict(self) -> dict[str, str]:
        return {
            "version": self.version,
            "build": self.build,
            "commit": self.commit,
            "built_at": self.built_at,
        }


def get_build_info() -> BuildInfo:
    return BuildInfo(
        version=__version__,
        build=os.environ.get("DAMREADY_BUILD", "").strip(),
        commit=os.environ.get("DAMREADY_COMMIT", "").strip(),
        built_at=os.environ.get("DAMREADY_BUILT_AT", "").strip(),
    )

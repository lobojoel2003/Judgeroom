"""Version and build information.

The release version lives in ``judgeroom/__init__.py``. Build metadata (CI build
number, git commit and build date) is injected at build time, either through the
``JUDGEROOM_BUILD_NUMBER`` / ``JUDGEROOM_GIT_SHA`` / ``JUDGEROOM_BUILD_DATE``
environment variables (Docker images) or through a ``judgeroom/BUILD`` JSON file
written by CI before packaging (wheels and source archives).
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from judgeroom import __version__

BUILD_FILE = Path(__file__).with_name("BUILD")


@dataclass(frozen=True)
class BuildInfo:
    version: str
    build: str
    commit: str
    date: str

    @property
    def short_commit(self) -> str:
        return self.commit[:7] if self.commit else ""

    @property
    def full(self) -> str:
        """SemVer string with build metadata, for example ``1.0.0+build.42.3f2c1ab``."""
        meta = []
        if self.build:
            meta.append(f"build.{self.build}")
        if self.short_commit:
            meta.append(self.short_commit)
        return f"{self.version}+{'.'.join(meta)}" if meta else self.version

    def as_dict(self) -> dict[str, str]:
        data = asdict(self)
        data["full"] = self.full
        return data


@cache
def get_build_info() -> BuildInfo:
    data: dict[str, str] = {}
    if BUILD_FILE.exists():
        try:
            data = json.loads(BUILD_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
    return BuildInfo(
        version=__version__,
        build=str(os.environ.get("JUDGEROOM_BUILD_NUMBER") or data.get("build") or ""),
        commit=str(os.environ.get("JUDGEROOM_GIT_SHA") or data.get("commit") or ""),
        date=str(os.environ.get("JUDGEROOM_BUILD_DATE") or data.get("date") or ""),
    )

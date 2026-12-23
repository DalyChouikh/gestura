"""Prints a version's section of CHANGELOG.md, for the release page: python installer/release_notes.py v1.0.0

Fails when the tag, ``gestura.__version__`` and the changelog don't name the same version. Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def notes(tag: str, app_version: str, changelog: str) -> str:
    version = tag.removeprefix("v")
    if version != app_version:
        raise ValueError(f"the tag says {version}, src/gestura/__init__.py says {app_version}")
    section = re.search(rf"^## {re.escape(version)}\b[^\n]*\n(.*?)(?=^## |\Z)", changelog, re.MULTILINE | re.DOTALL)
    if section is None or not section[1].strip():
        raise ValueError(f"CHANGELOG.md has no section for {version}")
    return section[1].strip() + "\n"


def main() -> int:
    source = (ROOT / "src" / "gestura" / "__init__.py").read_text(encoding="utf-8")
    version = re.search(r'__version__ = "([^"]+)"', source)
    try:
        text = notes(sys.argv[1], version[1] if version else "", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

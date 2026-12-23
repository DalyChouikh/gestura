"""Compiles the interface's shaders (src/gestura/ui/qml/shaders) for every graphics API Qt may use.

    python tools/build_shaders.py

Run it after changing a .frag or .vert file and commit the .qsb files next to them: the app loads those. ``--check``
only says whether they are up to date with their sources, for the tests.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

SHADERS = Path(__file__).resolve().parents[1] / "src" / "gestura" / "ui" / "qml" / "shaders"
SUMS = SHADERS / "sources.sha256"
_TARGETS = ("--glsl", "300 es,330", "--hlsl", "50", "--msl", "12")


def sources() -> list[Path]:
    return sorted(p for p in SHADERS.iterdir() if p.suffix in (".frag", ".vert"))


def digest() -> str:
    """One line per source; line endings don't count (git may change them on Windows)."""
    lines = (f"{hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()}  {p.name}" for p in sources())
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail when a source changed since it was compiled")
    if parser.parse_args().check:
        if SUMS.read_text(encoding="utf-8") == digest():
            return 0
        print("Shaders changed: run python tools/build_shaders.py")
        return 1
    qsb = Path(sys.executable).with_name("pyside6-qsb" + (".exe" if sys.platform == "win32" else ""))
    for source in sources():
        subprocess.run([qsb, *_TARGETS, "-o", f"{source}.qsb", source], check=True)  # noqa: S603 - our own files
        print(f"{source.name} -> {source.name}.qsb")
    SUMS.write_text(digest(), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

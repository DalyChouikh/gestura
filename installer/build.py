"""Builds Gestura for people who don't have Python.

    python installer/build.py              # dist/Gestura, checked by starting it
    python installer/build.py --package    # and on Windows the setup and the portable zip, with their checksums

Needs requirements-build.txt; the setup also needs Inno Setup 6 (iscc).
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BUILD, DIST = ROOT / "build", ROOT / "dist"
sys.path.insert(0, str(ROOT / "src"))

from gestura import APP_NAME, __version__  # noqa: E402
from gestura.infrastructure.model_store import HAND_LANDMARKER, ensure_model  # noqa: E402

#: What ends up in the folder, by distribution name.
_SHIPPED = {"mediapipe", "numpy", "opencv-contrib-python", "pyside6-essentials", "shiboken6"}
#: Mean difference of a small self-test picture from its reference. Another moment of the animations gives 1 to 3.
MOST_DIFFERENT = 8.0
_LICENCE_NAMES = ("license", "licence", "copying", "notice")


def licences() -> None:
    """The licences of everything the folder contains, as their terms ask."""
    target = BUILD / "licenses"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for dist in distributions():
        name = (dist.metadata["Name"] or "").lower()
        if name not in _SHIPPED:
            continue
        for file in dist.files or ():
            if file.name.lower().startswith(_LICENCE_NAMES) and (path := Path(str(dist.locate_file(file)))).is_file():
                folder = target / name
                folder.mkdir(exist_ok=True)
                shutil.copyfile(path, folder / "-".join(file.parts[-2:]))
    if (python := Path(sys.base_prefix, "LICENSE.txt")).is_file():
        shutil.copyfile(python, target / "python.txt")
    shutil.copytree(ROOT / "installer" / "licenses", target / "qt")
    shutil.copyfile(ROOT / "installer" / "THIRD_PARTY.md", target / "THIRD_PARTY.md")


def version_file() -> None:
    """What Windows shows in the properties of the .exe."""
    numbers = ", ".join([*__version__.split("-")[0].split("."), "0"])
    strings = {
        "FileDescription": APP_NAME, "ProductName": APP_NAME, "FileVersion": __version__,
        "ProductVersion": __version__, "OriginalFilename": f"{APP_NAME}.exe",
        "CompanyName": "Mohamed Ali CHOUIKH, Younes CHOUIKH",
    }  # fmt: skip
    table = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in strings.items())
    (BUILD / "version.txt").write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers=({numbers}), prodvers=({numbers})), kids=["
        f"StringFileInfo([StringTable('040904B0', [{table}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n",
        encoding="utf-8",
    )


def executable() -> Path:
    return DIST / APP_NAME / (f"{APP_NAME}.exe" if sys.platform == "win32" else APP_NAME)


def self_test() -> None:
    """Starts the app without a camera, and compares its pictures with those in installer/reference: a missing plugin
    or a shader the graphics card refuses often shows as a black window, not as an error."""
    folder = BUILD / "self-test"
    shutil.rmtree(folder, ignore_errors=True)
    try:
        ended = subprocess.run([executable(), "--self-test", str(folder)], check=False, timeout=120)  # noqa: S603
        code: int | str = ended.returncode
    except subprocess.TimeoutExpired:
        code = "no end at all: it hangs"
    for name in ("steps", "stuck", "result"):
        if (file := folder / f"{name}.txt").is_file() and (text := file.read_text(encoding="utf-8").strip()):
            print(f"--- {name}\n{text}", flush=True)
    if code:
        raise SystemExit(f"The packaged app's self-test ended with {code}")
    for reference in sorted((ROOT / "installer" / "reference").glob("*.png")):
        want, got = cv2.imread(str(reference)), cv2.imread(str(folder / reference.name))
        if want is None or got is None:
            raise SystemExit(f"{reference.name} can't be read")
        small = cv2.resize(got, (want.shape[1], want.shape[0]), interpolation=cv2.INTER_AREA)
        off = float(np.abs(small.astype(float) - want.astype(float)).mean())
        print(f"{reference.name}: {got.shape[1]}x{got.shape[0]}, {off:.1f} of 255 away from the reference", flush=True)
        if off > MOST_DIFFERENT:
            raise SystemExit(f"{reference.name} doesn't look as it should")


def package() -> list[Path]:
    name = f"{APP_NAME}-{__version__}-windows-x64"
    made = [Path(shutil.make_archive(str(DIST / name), "zip", DIST, APP_NAME))]
    iscc = shutil.which("iscc") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    script = ROOT / "installer" / "gestura.iss"
    subprocess.run([iscc, "/Qp", f"/DVersion={__version__}", f"/O{DIST}", str(script)], check=True)  # noqa: S603
    made.append(DIST / f"{APP_NAME}-{__version__}-setup.exe")
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in made)
    (DIST / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
    return made


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", action="store_true", help="also make the setup and the zip (Windows)")
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    ensure_model(HAND_LANDMARKER, BUILD)
    licences()
    version_file()
    spec = str(ROOT / "installer" / "gestura.spec")
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", spec], check=True, cwd=ROOT
    )
    size = sum(p.stat().st_size for p in (DIST / APP_NAME).rglob("*") if p.is_file())
    print(f"{DIST / APP_NAME}: {size / 1e6:.0f} MB")
    self_test()
    print("The packaged app starts, tracks and draws.")
    for made in package() if args.package else ():
        print(f"{made.name}: {made.stat().st_size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

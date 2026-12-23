"""Builds Gestura for people who don't have Python.

    python installer/build.py              # dist/Gestura (dist/Gestura.app on a Mac), checked by starting it
    python installer/build.py --package    # and the files to download, for the system it runs on

Needs requirements-build.txt. The Windows setup also needs Inno Setup 6 (iscc). On Linux, OpenCV brings a Qt of its own
for windows Gestura never opens; build with opencv-contrib-python-headless in its place.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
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
_SHIPPED = {
    "mediapipe", "numpy", "opencv-contrib-python", "opencv-contrib-python-headless", "pyside6-essentials", "shiboken6",
}  # fmt: skip
#: Mean difference of a small self-test picture from its reference. Another moment of the animations gives 1 to 3.
MOST_DIFFERENT = 8.0
_LICENCE_NAMES = ("license", "licence", "copying", "notice")


def licences() -> None:
    """Gestura's licence, and those of everything else the folder contains, as their terms ask."""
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
    shutil.copyfile(ROOT / "LICENSE.md", target / "Gestura.md")


def version_file() -> None:
    """What Windows shows in the properties of the .exe."""
    numbers = ", ".join([*__version__.split("-")[0].split("."), "0"])
    strings = {
        "FileDescription": APP_NAME, "ProductName": APP_NAME, "FileVersion": __version__,
        "ProductVersion": __version__, "OriginalFilename": f"{APP_NAME}.exe",
        "CompanyName": "Mohamed Ali CHOUIKH", "LegalCopyright": "Mohamed Ali CHOUIKH. Free for noncommercial use.",
    }  # fmt: skip
    table = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in strings.items())
    (BUILD / "version.txt").write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers=({numbers}), prodvers=({numbers})), kids=["
        f"StringFileInfo([StringTable('040904B0', [{table}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n",
        encoding="utf-8",
    )


def mac_icon() -> None:
    """An .icns of every size a Mac asks for, with the tools a Mac has."""
    folder = BUILD / "gestura.iconset"
    folder.mkdir(exist_ok=True)
    source = str(ROOT / "src" / "gestura" / "ui" / "assets" / "icon.png")
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            pixels, name = str(size * scale), folder / f"icon_{size}x{size}{suffix}.png"
            _run("sips", "-z", pixels, pixels, source, "--out", str(name), quiet=True)
    _run("iconutil", "-c", "icns", str(folder), "-o", str(BUILD / "gestura.icns"))


def _run(*command: str, quiet: bool = False) -> None:
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL if quiet else None)  # noqa: S603


def app() -> Path:
    """What people get: a folder, or on a Mac the app itself."""
    return DIST / (f"{APP_NAME}.app" if sys.platform == "darwin" else APP_NAME)


def executable() -> Path:
    inside = {"win32": f"{APP_NAME}.exe", "darwin": f"Contents/MacOS/{APP_NAME}"}
    return app() / inside.get(sys.platform, APP_NAME)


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


def windows_package() -> list[Path]:
    name = f"{APP_NAME}-{__version__}-windows-x64"
    made = [Path(shutil.make_archive(str(DIST / name), "zip", DIST, APP_NAME))]
    iscc = shutil.which("iscc") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    _run(iscc, "/Qp", f"/DVersion={__version__}", f"/O{DIST}", str(ROOT / "installer" / "gestura.iss"))
    made.append(DIST / f"{APP_NAME}-{__version__}-setup.exe")
    return made


def linux_package() -> list[Path]:
    """A .deb for Debian, Ubuntu and what comes from them, and an archive for every other system."""
    archive = shutil.make_archive(str(DIST / f"{APP_NAME}-{__version__}-linux-x64"), "gztar", DIST, APP_NAME)
    files, root = ROOT / "installer" / "linux", BUILD / "deb"
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(app(), root / "opt" / "gestura", symlinks=True)
    places = {
        "gestura.desktop": "usr/share/applications/gestura.desktop",
        "70-gestura.rules": "usr/lib/udev/rules.d/70-gestura.rules",
        "modules.conf": "usr/lib/modules-load.d/gestura.conf",
        "postinst": "DEBIAN/postinst",
        "postrm": "DEBIAN/postrm",
    }
    for name, place in places.items():
        (root / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(files / name, root / place)
        (root / place).chmod(0o755 if place.startswith("DEBIAN") else 0o644)
    terms = root / "usr/share/doc/gestura/copyright"
    terms.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "LICENSE.md", terms)
    icon = root / "usr/share/icons/hicolor/512x512/apps/gestura.png"
    icon.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "src" / "gestura" / "ui" / "assets" / "icon.png", icon)
    (root / "usr" / "bin").mkdir()
    (root / "usr" / "bin" / "gestura").symlink_to("/opt/gestura/Gestura")
    size = sum(p.lstat().st_size for p in root.rglob("*") if p.is_file()) // 1024
    control = (files / "control").read_text(encoding="utf-8")
    # In Debian's order, 1.1.0~beta.1 comes before 1.1.0, so the finished version replaces it.
    control = control.replace("@VERSION@", __version__.replace("-", "~")).replace("@SIZE@", str(size))
    (root / "DEBIAN" / "control").write_text(control, encoding="utf-8", newline="\n")
    deb = DIST / f"{APP_NAME}-{__version__}-linux-x64.deb"
    _run("dpkg-deb", "--root-owner-group", "-Zxz", "-z4", "--build", str(root), str(deb), quiet=True)
    return [deb, Path(archive)]


def mac_package() -> list[Path]:
    """A disk image with the app and a way into the Applications folder."""
    folder, image = BUILD / "dmg", DIST / f"{APP_NAME}-{__version__}-macos-arm64.dmg"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    _run("ditto", str(app()), str(folder / app().name))  # keeps the signature
    (folder / "Applications").symlink_to("/Applications")
    command = ("hdiutil", "create", "-volname", APP_NAME, "-srcfolder", str(folder), "-ov", "-format", "UDZO")
    for attempt in range(5):  # it fails with "resource busy" now and then
        try:
            _run(*command, str(image), quiet=True)
            break
        except subprocess.CalledProcessError:
            if attempt == 4:
                raise
            time.sleep(5)
    return [image]


def package() -> list[Path]:
    return {"win32": windows_package, "darwin": mac_package}.get(sys.platform, linux_package)()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", action="store_true", help="also make the files to download")
    args = parser.parse_args()
    if (Path(cv2.__file__).parent / "qt").exists():
        raise SystemExit("Build with opencv-contrib-python-headless in place of opencv-contrib-python (see above)")
    BUILD.mkdir(exist_ok=True)
    ensure_model(HAND_LANDMARKER, BUILD)
    licences()
    if sys.platform == "win32":
        version_file()
    if sys.platform == "darwin":
        mac_icon()
    spec = str(ROOT / "installer" / "gestura.spec")
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", spec], check=True, cwd=ROOT
    )
    size = sum(p.stat().st_size for p in app().rglob("*") if p.is_file() and not p.is_symlink())
    print(f"{app()}: {size / 1e6:.0f} MB")
    self_test()
    print("The packaged app starts, tracks and draws.")
    for made in package() if args.package else ():
        print(f"{made.name}: {made.stat().st_size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

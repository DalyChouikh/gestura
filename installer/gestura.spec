# Builds the app's folder: pyinstaller installer/gestura.spec (or installer/build.py, which also prepares and checks).
# ruff: noqa: F821 - PyInstaller defines Analysis, PYZ, EXE, COLLECT and SPECPATH
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "src" / "gestura" / "ui" / "assets"

a = Analysis(
    [str(ROOT / "installer" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[
        *collect_data_files("gestura", excludes=["**/*.frag", "**/*.vert"]),
        (str(ROOT / "build" / "hand_landmarker.task"), "gestura/models"),
        (str(ROOT / "build" / "licenses"), "licenses"),
    ],
    hiddenimports=["mediapipe.tasks.c"],
    runtime_hooks=[str(ROOT / "installer" / "without_matplotlib.py")],
    excludes=[
        "matplotlib", "PIL", "tkinter", "unittest", "pydoc", "PySide6.QtWidgets", "PySide6.QtOpenGLWidgets",
        "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtPrintSupport",
    ],
)  # fmt: skip

# Qt's hook takes every QML module there is; the interface imports QtQuick and QtQuick.Shapes. OpenCV's own copy of
# FFmpeg plays files, and Gestura only opens cameras.
_UNUSED = re.compile(
    r"opencv_videoio_ffmpeg|opengl32sw|Qt6?(Quick(Controls2|Dialogs|Templates|Layouts|Particles|Effects|Timeline"
    r"|VectorImage|LocalStorage)|LabsAnimation|Labs|Sql|Test|Widgets|Designer|PrintSupport|Pdf|VirtualKeyboard)"
    r"|qml[/\\](Qt[/\\]|QtTest|QtNetwork|Assets|QtQuick[/\\](?!Shapes|Window|qmldir|plugins|libqtquick2|qtquick2))"
    r"|PySide6[/\\](Qt[/\\])?translations|plugins[/\\](sqldrivers|qmltooling|platforminputcontexts|designer|printsupport)",
    re.IGNORECASE,
)
a.binaries = [entry for entry in a.binaries if not _UNUSED.search(entry[0])]
a.datas = [entry for entry in a.datas if not _UNUSED.search(entry[0])]

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="Gestura",
    icon=str(ASSETS / "gestura.ico"),
    version=str(ROOT / "build" / "version.txt") if (ROOT / "build" / "version.txt").exists() else None,
    console=False,
    upx=False,
)
COLLECT(exe, a.binaries, a.datas, name="Gestura", upx=False)

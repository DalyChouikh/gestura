"""Per-user locations for settings, logs and downloaded models."""

from __future__ import annotations

import os
import shutil
import sys
from contextlib import suppress
from functools import cache
from pathlib import Path

from yeddin import APP_NAME

_FORMER_NAME = "Gestura"  # up to version 1.1.1


@cache
def data_dir() -> Path:
    """Root data folder: %LOCALAPPDATA%\\Yeddin on Windows, ~/Library/Application Support/Yeddin on a Mac,
    ~/.local/share/Yeddin on Linux."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        named = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
        base = Path(named) if named else Path.home() / ".local" / "share"
    _take_over(base / _FORMER_NAME, base / APP_NAME)
    return _ensure(base / APP_NAME)


def models_dir() -> Path:
    return _ensure(data_dir() / "models")


def logs_dir() -> Path:
    return _ensure(data_dir() / "logs")


def settings_file() -> Path:
    return data_dir() / "settings.json"


def _take_over(former: Path, folder: Path) -> None:
    """Once: the folder from before the app got its present name, with the settings in it, becomes its folder."""
    if folder.exists() or not former.is_dir():
        return
    try:
        former.rename(folder)
    except OSError:  # Windows, while the former app still runs and has its log open
        with suppress(OSError):
            _ensure(folder)
            shutil.copyfile(former / "settings.json", folder / "settings.json")


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path

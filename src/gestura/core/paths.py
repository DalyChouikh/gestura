"""Per-user locations for settings, logs and downloaded models."""

from __future__ import annotations

import os
import sys
from functools import cache
from pathlib import Path

from gestura import APP_NAME


@cache
def data_dir() -> Path:
    """Root data folder: %LOCALAPPDATA%\\Gestura on Windows, ~/Library/Application Support/Gestura on a Mac,
    ~/.local/share/Gestura on Linux."""
    if sys.platform == "darwin":
        return _ensure(Path.home() / "Library" / "Application Support" / APP_NAME)
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return _ensure(Path(base) / APP_NAME)


def models_dir() -> Path:
    return _ensure(data_dir() / "models")


def logs_dir() -> Path:
    return _ensure(data_dir() / "logs")


def settings_file() -> Path:
    return data_dir() / "settings.json"


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path

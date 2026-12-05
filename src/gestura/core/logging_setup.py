"""Application-wide logging: console + rotating file in the user's data folder."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

from gestura.core.paths import logs_dir

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def configure_logging(level: str = "INFO") -> None:
    # Silence MediaPipe's native (glog/absl) INFO chatter; must be set before mediapipe is imported.
    os.environ.setdefault("GLOG_minloglevel", "2")
    root = logging.getLogger()
    root.setLevel(level.upper())
    root.handlers.clear()
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))
    file = RotatingFileHandler(logs_dir() / "gestura.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file.setFormatter(logging.Formatter(_FORMAT))
    root.addHandler(console)
    root.addHandler(file)

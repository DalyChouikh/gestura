"""Which kind of desktop Gestura runs on, where that makes a difference."""

from __future__ import annotations

import os
import sys


def on_wayland() -> bool:
    """A Wayland session, also when this program's own windows go through X11 (see ``gestura.ui.app.prepare``)."""
    return sys.platform == "linux" and (
        bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"
    )

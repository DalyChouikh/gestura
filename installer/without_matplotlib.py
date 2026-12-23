"""Runs before the packaged app. MediaPipe imports matplotlib for drawing helpers Gestura never calls; an empty module
in its place saves 30 MB and half a second at the start."""

import sys
import types

_matplotlib = types.ModuleType("matplotlib")
_matplotlib.pyplot = types.ModuleType("matplotlib.pyplot")  # type: ignore[attr-defined]
sys.modules["matplotlib"] = _matplotlib
sys.modules["matplotlib.pyplot"] = _matplotlib.pyplot  # type: ignore[attr-defined]

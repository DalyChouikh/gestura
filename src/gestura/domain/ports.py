"""Interfaces (ports) the application depends on. Concrete adapters live in ``gestura.infrastructure``.

Depending on these protocols, not on OpenCV or MediaPipe directly, keeps the pipeline testable with fakes and
lets an adapter be swapped (another camera API, another hand model) without touching the rest of the code.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np
import numpy.typing as npt

from gestura.domain.hand import Hand

ImageArray = npt.NDArray[np.uint8]


class FrameSourceError(RuntimeError):
    """The frame source could not be opened or stopped delivering frames."""


class FrameSource(Protocol):
    """Gives video frames as (H, W, 3) uint8 **BGR** arrays."""

    def open(self) -> None: ...

    def read(self) -> ImageArray | None:
        """Next frame, or ``None`` if the device produced nothing this time."""
        ...

    def close(self) -> None: ...

    @property
    def description(self) -> str: ...


class HandTracker(Protocol):
    """Finds hands in an (H, W, 3) uint8 **RGB** image. Timestamps must increase strictly."""

    def detect(self, rgb: ImageArray, timestamp_ms: int) -> tuple[Hand, ...]: ...

    def close(self) -> None: ...

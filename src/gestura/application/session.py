"""A running Gestura session: the tracking engine plus the controllers that act on its output."""

from __future__ import annotations

from dataclasses import dataclass
from types import TracebackType

from gestura.application.engine import FrameResult, TrackingEngine
from gestura.application.mouse_control import ControlStatus, MouseController


@dataclass(frozen=True, slots=True, eq=False)
class SessionFrame:
    frame: FrameResult
    control: ControlStatus


class Session:
    """Owns the engine and the mouse controller. Same threading rule as the engine: one thread only, except
    ``set_control_enabled``, which may be called from any thread."""

    def __init__(self, engine: TrackingEngine, mouse: MouseController) -> None:
        self._engine = engine
        self._mouse = mouse

    @property
    def source_description(self) -> str:
        return self._engine.source_description

    def set_control_enabled(self, enabled: bool) -> None:
        self._mouse.set_enabled(enabled)

    def step(self) -> SessionFrame | None:
        frame = self._engine.step()
        if frame is None:
            return None
        return SessionFrame(frame, self._mouse.update(frame.tracking))

    def close(self) -> None:
        try:
            self._mouse.close()  # never leave a mouse button pressed
        finally:
            self._engine.close()

    def __enter__(self) -> Session:
        self._engine.start()
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

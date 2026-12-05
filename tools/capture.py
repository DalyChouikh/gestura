"""Guided capture of hand landmarks, for tuning the mouse and (later) training gesture models.

Shows the webcam with on-screen instructions and records, for every frame, the 21 hand landmarks (image and world
coordinates), handedness and confidence. No image is saved.

    python tools/capture.py                   # mouse script, about 2 minutes
    python tools/capture.py --script sleep    # fist (sleep gesture) vs pinches and normal use, about 1 minute
    python tools/capture.py --out x.npz

Recordings are saved to %LOCALAPPDATA%\\Gestura\\captures\\ unless --out is given.

Esc aborts without saving.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from gestura import __version__
from gestura.application.engine import FrameResult
from gestura.application.mouse_control import region_in_image
from gestura.bootstrap import build_engine
from gestura.core.logging_setup import configure_logging
from gestura.core.paths import data_dir, settings_file
from gestura.core.settings import Settings
from gestura.domain.hand import HAND_CONNECTIONS, NUM_LANDMARKS
from gestura.domain.ports import FrameSourceError

READY = -1  # phase index of the "get ready" pauses (not used for analysis)
READY_S = 3.0
WINDOW = "Gestura capture (Esc to abort)"


@dataclass(frozen=True, slots=True)
class Phase:
    name: str
    seconds: float
    instruction: str


MOUSE = (
    Phase("open_palm", 6, "Hold an OPEN PALM still (this wakes the mouse)"),
    Phase("point_still", 8, "POINT with your index finger, keep your hand STILL"),
    Phase("point_move", 12, "POINT and move SLOWLY around the dashed box. No pinching"),
    Phase("pinch_index", 12, "Pinch thumb + INDEX about once per second (left clicks)"),
    Phase("pinch_middle", 12, "Pinch thumb + MIDDLE about once per second (right clicks)"),
    Phase("drag", 12, "Pinch thumb + index, HOLD it, move, release. Repeat"),
    Phase("natural", 15, "Use your hand naturally: point, move, turn it. NO pinches"),
)
SLEEP = (
    Phase("fist_hold", 8, "Make a FIST (thumb folded over your fingers) and HOLD it"),
    Phase("fist_cycles", 15, "Open your hand, then close it into a FIST for ~1 s. Repeat"),
    Phase("pinch_hold", 10, "Pinch thumb + INDEX and HOLD it while moving (like a drag)"),
    Phase("pinch_middle_hold", 8, "Pinch thumb + MIDDLE and HOLD it"),
    Phase("natural", 15, "Use your hand naturally: move, turn, point. NO fist"),
)
SCRIPTS = {"mouse": MOUSE, "sleep": SLEEP}


def _schedule(phases: tuple[Phase, ...]) -> list[tuple[int, float, str]]:
    """(phase index, duration, text) including the pauses before each phase."""
    steps: list[tuple[int, float, str]] = []
    for i, phase in enumerate(phases):
        steps.append((READY, READY_S, f"Get ready ({i + 1}/{len(phases)}): {phase.instruction}"))
        steps.append((i, phase.seconds, phase.instruction))
    return steps


def _screen_size() -> tuple[int, int]:
    if sys.platform != "win32":
        return 0, 0
    metrics = ctypes.windll.user32.GetSystemMetrics
    return int(metrics(78)), int(metrics(79))  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN


class Recording:
    def __init__(self) -> None:
        self.t_ms: list[int] = []
        self.phase: list[int] = []
        self.n_hands: list[int] = []
        self.handedness: list[str] = []
        self.score: list[float] = []
        self.image: list[np.ndarray] = []
        self.world: list[np.ndarray] = []

    def add(self, result: FrameResult, phase: int) -> None:
        hands = result.tracking.hands
        empty = np.full((NUM_LANDMARKS, 3), np.nan, np.float32)
        first = hands[0] if hands else None  # all hands are kept apart from the first only when max_hands > 1
        self.t_ms.append(result.tracking.timestamp_ms)
        self.phase.append(phase)
        self.n_hands.append(len(hands))
        self.handedness.append(str(first.handedness) if first else "")
        self.score.append(first.score if first else float("nan"))
        self.image.append(first.landmarks if first else empty)
        self.world.append(first.world if first else empty)

    def save(self, path: Path, settings: Settings, frame_size: tuple[int, int], script: str) -> None:
        meta = {
            "version": __version__,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "script": script,
            "frame_size": frame_size,
            "screen_size": _screen_size(),
            "phases": [asdict(p) for p in SCRIPTS[script]],
            "settings": asdict(settings),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            t_ms=np.asarray(self.t_ms, np.int64),
            phase=np.asarray(self.phase, np.int8),
            n_hands=np.asarray(self.n_hands, np.int8),
            handedness=np.asarray(self.handedness),
            score=np.asarray(self.score, np.float32),
            image=np.stack(self.image),
            world=np.stack(self.world),
            meta=np.asarray(json.dumps(meta, default=str)),
        )


def _draw(frame_bgr: np.ndarray, result: FrameResult, settings: Settings, text: str, progress: float) -> None:
    h, w = frame_bgr.shape[:2]
    left, top, right, bottom = region_in_image(settings.control, mirrored=settings.camera.mirror)
    cv2.rectangle(frame_bgr, (int(left * w), int(top * h)), (int(right * w), int(bottom * h)), (200, 200, 200), 1)
    for hand in result.tracking.hands:
        pts = [(int(x * w), int(y * h)) for x, y in hand.landmarks[:, :2]]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame_bgr, pts[a], pts[b], (197, 209, 79), 2, cv2.LINE_AA)
        for p in pts:
            cv2.circle(frame_bgr, p, 3, (255, 255, 255), -1, cv2.LINE_AA)
    cv2.rectangle(frame_bgr, (0, 0), (w, 44), (20, 16, 14), -1)
    cv2.putText(frame_bgr, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.rectangle(frame_bgr, (0, 40), (int(w * progress), 44), (255, 139, 109), -1)


def run(out: Path, script: str = "mouse") -> int:
    settings = Settings.load(settings_file())
    recording = Recording()
    frame_size = (settings.camera.width, settings.camera.height)
    with build_engine(settings) as engine:
        for phase, seconds, text in _schedule(SCRIPTS[script]):
            started = time.monotonic()
            while (elapsed := time.monotonic() - started) < seconds:
                result = engine.step()
                if result is None:
                    continue
                recording.add(result, phase)
                frame = cv2.cvtColor(result.frame_rgb, cv2.COLOR_RGB2BGR)
                frame_size = (frame.shape[1], frame.shape[0])
                _draw(frame, result, settings, text, elapsed / seconds)
                cv2.imshow(WINDOW, frame)
                if cv2.waitKey(1) & 0xFF == 27:  # Esc
                    cv2.destroyAllWindows()
                    print("Aborted, nothing saved.")
                    return 1
    cv2.destroyAllWindows()
    recording.save(out, settings, frame_size, script)
    print(f"Saved {len(recording.t_ms)} frames to {out}")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--script", choices=sorted(SCRIPTS), default="mouse", help="which guided steps to record")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out = args.out or data_dir() / "captures" / time.strftime(f"capture-{args.script}-%Y%m%d-%H%M%S.npz")
    configure_logging("WARNING")
    try:
        return run(out, args.script)
    except FrameSourceError as exc:
        print(f"Camera problem: {exc}. Close Gestura or any other app using the camera, then try again.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

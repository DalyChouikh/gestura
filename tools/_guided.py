"""Runs a guided recording session: shows each instruction over the webcam and records landmarks per segment."""

from __future__ import annotations

import ctypes
import dataclasses
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
from _overlay import draw_banner, draw_cue, draw_hands, draw_region

from gestura.application.mouse_control import region_in_image
from gestura.bootstrap import build_engine
from gestura.core.paths import settings_file
from gestura.core.settings import Settings
from gestura.domain.ports import FrameSourceError
from gestura.infrastructure.recordings import NO_SEGMENT, Recording, RecordingWriter, Segment, summarize

WINDOW = "Gestura recording (Esc to stop)"
ESC = 27


@dataclass(frozen=True, slots=True)
class Step:
    segment: int  # index into the segments, or NO_SEGMENT for a pause
    seconds: float
    text: str  # banner text
    cue: str = ""  # large text in the middle of the image
    direction: tuple[float, float] | None = None  # arrow drawn with the cue


def duration(steps: Sequence[Step]) -> float:
    return sum(s.seconds for s in steps)


def screen_size() -> tuple[int, int]:
    if sys.platform != "win32":
        return 0, 0
    metrics = ctypes.windll.user32.GetSystemMetrics
    return int(metrics(78)), int(metrics(79))  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN


def load_settings() -> Settings:
    """The user's settings, tracking two hands so the dominant one can be picked when both are visible."""
    settings = Settings.load(settings_file())
    return dataclasses.replace(settings, tracking=dataclasses.replace(settings.tracking, max_hands=2))


def run_guided(
    steps: Sequence[Step], segments: Sequence[Segment], out: Path, extra_meta: Mapping[str, Any] | None = None
) -> int:
    """Record ``steps``; Esc stops early and keeps the segments already finished. Returns a process exit code."""
    settings = load_settings()
    writer = RecordingWriter(segments, settings.control.dominant_hand)
    region = region_in_image(settings.control, mirrored=settings.camera.mirror)
    frame_size = (settings.camera.width, settings.camera.height)
    completed = 0
    stopped = False
    try:
        with build_engine(settings) as engine:
            total = len(steps)
            for n, step in enumerate(steps, start=1):
                started = time.monotonic()
                while (elapsed := time.monotonic() - started) < step.seconds:
                    result = engine.step()
                    if result is None:
                        continue
                    writer.add(result.tracking, step.segment)
                    frame = cv2.cvtColor(result.frame_rgb, cv2.COLOR_RGB2BGR)
                    frame_size = (frame.shape[1], frame.shape[0])
                    draw_region(frame, region)
                    draw_hands(frame, result.tracking.hands)
                    draw_banner(frame, step.text, elapsed / step.seconds, f"step {n}/{total}")
                    if step.cue:
                        draw_cue(frame, step.cue, step.direction)
                    cv2.imshow(WINDOW, frame)
                    if cv2.waitKey(1) & 0xFF == ESC:
                        stopped = True
                        break
                if stopped:
                    if step.segment != NO_SEGMENT:
                        writer.discard_segment(step.segment)
                    break
                completed += step.segment != NO_SEGMENT
    except FrameSourceError as exc:
        print(f"Camera problem: {exc}. Close Gestura or any other app using the camera, then try again.")
        return 2
    finally:
        cv2.destroyAllWindows()

    if completed == 0:
        print("Stopped before any segment was finished; nothing saved.")
        return 1
    meta = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "complete": not stopped,
        "frame_size": frame_size,
        "screen_size": screen_size(),
        "settings": dataclasses.asdict(settings),
        **(extra_meta or {}),
    }
    writer.save(out, meta)
    print(
        f"Saved {writer.frames} frames to {out}" + ("" if not stopped else " (stopped early, finished segments kept)")
    )
    print_summary(Recording.load(out))
    return 0 if not stopped else 1


def print_summary(recording: Recording) -> None:
    print(f"\n{'label':>14}  {'frames':>6}  hand found")
    for label, frames, found in summarize(recording):
        warning = "   <- hand often lost, consider recording again" if found < 0.8 else ""
        print(f"{label:>14}  {frames:>6}  {found:>9.0%}{warning}")

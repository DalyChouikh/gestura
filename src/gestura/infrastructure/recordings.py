"""Landmark recordings: what the guided recorders save, and what tuning and training read.

A recording is one ``.npz`` file. Only hand landmarks are stored, never images. Every frame belongs to a *segment*
(one instruction shown to the user, e.g. "fist, move it around"), to a pause between segments
(``segment == NO_SEGMENT``), or to an attempt the user dropped with R (``segment == DISCARDED``), whose content is
unknown and must never be used. A segment carries the *label* its frames should be learned as, so a label is never
guessed after the fact. The file layout is documented in docs/DATASET.md.

Format 1 replaced the first tuning captures, which called segments "phases"; those still load.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from gestura import __version__
from gestura.domain.hand import NUM_LANDMARKS, Hand, Handedness, TrackingResult

FORMAT = 1
NO_SEGMENT = -1  # a pause between segments
DISCARDED = -2  # a dropped attempt (until Dec 6 2026 these were stored as NO_SEGMENT)


class LabelKind(StrEnum):
    POSE = "pose"  # recognisable from one frame (open palm, pinch...)
    MOTION = "motion"  # needs a sequence of frames (swipes)


@dataclass(frozen=True, slots=True)
class Segment:
    name: str  # unique in a recording, e.g. "fist/move"
    label: str  # what the frames are, e.g. "fist"
    kind: LabelKind
    seconds: float
    instruction: str


class RecordingWriter:
    """Collects one frame at a time, keeping the dominant hand when several are visible."""

    def __init__(self, segments: Sequence[Segment], dominant: Handedness) -> None:
        names = [s.name for s in segments]
        if len(set(names)) != len(names):
            raise ValueError("segment names must be unique")
        self._segments = tuple(segments)
        self._dominant = dominant
        self._t_ms: list[int] = []
        self._segment: list[int] = []
        self._n_hands: list[int] = []
        self._handedness: list[str] = []
        self._score: list[float] = []
        self._image: list[npt.NDArray[np.float32]] = []
        self._world: list[npt.NDArray[np.float32]] = []

    @property
    def frames(self) -> int:
        return len(self._t_ms)

    def add(self, tracking: TrackingResult, segment: int) -> Hand | None:
        """Record a frame; returns the hand that was kept (``None`` if no hand was found)."""
        if not NO_SEGMENT <= segment < len(self._segments):
            raise ValueError(f"segment {segment} out of range")
        hands = tracking.hands
        hand = next((h for h in hands if h.handedness is self._dominant), hands[0] if hands else None)
        empty = np.full((NUM_LANDMARKS, 3), np.nan, np.float32)
        self._t_ms.append(tracking.timestamp_ms)
        self._segment.append(segment)
        self._n_hands.append(len(hands))
        self._handedness.append(str(hand.handedness) if hand else "")
        self._score.append(hand.score if hand else float("nan"))
        self._image.append(hand.landmarks if hand else empty)
        self._world.append(hand.world if hand else empty)
        return hand

    def discard_segment(self, segment: int) -> None:
        """Mark a segment's frames so far as DISCARDED (the user redid it, or stopped in the middle of it)."""
        self._segment = [DISCARDED if s == segment else s for s in self._segment]

    def save(self, path: Path, meta: Mapping[str, Any]) -> None:
        """Write atomically. ``meta`` is stored as JSON next to the format version and the segment list."""
        full = {"format": FORMAT, "version": __version__, **meta, "segments": [asdict(s) for s in self._segments]}
        path.parent.mkdir(parents=True, exist_ok=True)
        empty = np.empty((0, NUM_LANDMARKS, 3), np.float32)
        tmp = tempfile.NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False)  # noqa: SIM115
        try:
            with tmp:
                self._write(tmp, full, empty)
            Path(tmp.name).replace(path)
        except BaseException:
            Path(tmp.name).unlink(missing_ok=True)
            raise

    def _write(self, file: Any, meta: Mapping[str, Any], empty: npt.NDArray[np.float32]) -> None:
        np.savez_compressed(
            file,
            t_ms=np.asarray(self._t_ms, np.int64),
            segment=np.asarray(self._segment, np.int16),
            n_hands=np.asarray(self._n_hands, np.int8),
            handedness=np.asarray(self._handedness, dtype="<U5"),
            score=np.asarray(self._score, np.float32),
            image=np.stack(self._image) if self._image else empty,
            world=np.stack(self._world) if self._world else empty,
            meta=np.asarray(json.dumps(meta, default=str)),
        )


@dataclass(frozen=True)
class Recording:
    t_ms: npt.NDArray[np.int64]
    segment: npt.NDArray[np.int16]  # index into ``segments``, NO_SEGMENT for pauses, DISCARDED
    n_hands: npt.NDArray[np.int8]
    handedness: npt.NDArray[np.str_]  # "Left", "Right" or "" when no hand
    score: npt.NDArray[np.float32]
    image: npt.NDArray[np.float32]  # (N, 21, 3) image landmarks, NaN when no hand
    world: npt.NDArray[np.float32]  # (N, 21, 3) world landmarks, NaN when no hand
    meta: dict[str, Any]
    segments: tuple[Segment, ...] = field(default=())

    @classmethod
    def load(cls, path: Path) -> Recording:
        with np.load(path) as z:
            arrays = {k: z[k] for k in z.files}
        meta = json.loads(str(arrays.pop("meta")))
        if "phase" in arrays:  # first tuning captures, before format 1
            arrays["segment"] = arrays.pop("phase")
            meta["segments"] = [{**p, "label": p["name"], "kind": LabelKind.POSE} for p in meta.pop("phases")]
        segments = tuple(
            Segment(s["name"], s["label"], LabelKind(s["kind"]), float(s["seconds"]), s["instruction"])
            for s in meta["segments"]
        )
        return cls(meta=meta, segments=segments, **arrays)

    # ------------------------------------------------------------------------------------------- queries
    @property
    def segment_names(self) -> list[str]:
        return [s.name for s in self.segments]

    @property
    def labels(self) -> list[str]:
        """Distinct labels, in recording order."""
        return list(dict.fromkeys(s.label for s in self.segments))

    @property
    def aspect(self) -> float:
        width, height = self.meta["frame_size"]
        return float(width / height)

    @property
    def mirrored(self) -> bool:
        return bool(self.meta["settings"]["camera"]["mirror"])

    @property
    def dominant_hand(self) -> Handedness:
        return Handedness(self.meta["settings"]["control"]["dominant_hand"])

    def found(self) -> npt.NDArray[np.bool_]:
        return np.asarray(~np.isnan(self.image[:, 0, 0]), dtype=bool)

    def mask(self, segment_name: str) -> npt.NDArray[np.bool_]:
        return np.asarray(self.segment == self.segment_names.index(segment_name), dtype=bool)

    def label_mask(self, label: str) -> npt.NDArray[np.bool_]:
        ids = [i for i, s in enumerate(self.segments) if s.label == label]
        return np.isin(self.segment, ids)

    def hands(self) -> list[Hand | None]:
        return [
            Hand(self.image[i], self.world[i], Handedness(self.handedness[i]), float(self.score[i]), self.aspect)
            if found
            else None
            for i, found in enumerate(self.found())
        ]


def summarize(recording: Recording) -> list[tuple[str, int, float]]:
    """(label, frames, fraction of frames with a hand) per label, in recording order."""
    found = recording.found()
    rows = []
    for label in recording.labels:
        m = recording.label_mask(label)
        rows.append((label, int(m.sum()), float(found[m].mean()) if m.any() else 0.0))
    return rows


def latest(paths: Iterable[Path]) -> Path | None:
    files = sorted(paths, key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None

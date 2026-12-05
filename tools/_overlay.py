"""Drawing helpers shared by the guided recording tools (OpenCV window, BGR images)."""

from __future__ import annotations

import cv2
import numpy as np

from gestura.domain.hand import HAND_CONNECTIONS, Hand

BANNER_H = 44
_WHITE = (255, 255, 255)
_ACCENT = (255, 139, 109)  # BGR of the app's accent colour
_BONE = (197, 209, 79)
_FONT = cv2.FONT_HERSHEY_SIMPLEX


def draw_hands(frame: np.ndarray, hands: tuple[Hand, ...]) -> None:
    h, w = frame.shape[:2]
    for hand in hands:
        pts = [(int(x * w), int(y * h)) for x, y in hand.landmarks[:, :2]]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], _BONE, 2, cv2.LINE_AA)
        for p in pts:
            cv2.circle(frame, p, 3, _WHITE, -1, cv2.LINE_AA)


def draw_region(frame: np.ndarray, region: tuple[float, float, float, float]) -> None:
    h, w = frame.shape[:2]
    left, top, right, bottom = region
    cv2.rectangle(frame, (int(left * w), int(top * h)), (int(right * w), int(bottom * h)), (200, 200, 200), 1)


def draw_banner(frame: np.ndarray, text: str, progress: float, detail: str = "") -> None:
    """Instruction bar at the top with a progress line; ``detail`` goes in small print on the right."""
    w = frame.shape[1]
    cv2.rectangle(frame, (0, 0), (w, BANNER_H), (20, 16, 14), -1)
    cv2.putText(frame, text, (10, 28), _FONT, 0.5, _WHITE, 1, cv2.LINE_AA)
    if detail:
        (tw, _), _ = cv2.getTextSize(detail, _FONT, 0.4, 1)
        cv2.putText(frame, detail, (w - tw - 10, 14), _FONT, 0.4, (180, 180, 180), 1, cv2.LINE_AA)
    cv2.rectangle(frame, (0, BANNER_H - 4), (int(w * min(progress, 1.0)), BANNER_H), _ACCENT, -1)


def draw_cue(frame: np.ndarray, text: str, direction: tuple[float, float] | None = None) -> None:
    """Large centred cue (e.g. 'SWIPE LEFT'), with an arrow pointing in ``direction`` (x, y in -1..1)."""
    h, w = frame.shape[:2]
    cx, cy = w // 2, h // 2
    if direction is not None:
        length = min(w, h) * 0.3
        start = (int(cx - direction[0] * length / 2), int(cy - direction[1] * length / 2))
        end = (int(cx + direction[0] * length / 2), int(cy + direction[1] * length / 2))
        cv2.arrowedLine(frame, start, end, _ACCENT, 10, cv2.LINE_AA, tipLength=0.3)
    (tw, _), _ = cv2.getTextSize(text, _FONT, 1.2, 3)
    origin = (cx - tw // 2, int(h * 0.85))
    cv2.putText(frame, text, origin, _FONT, 1.2, (0, 0, 0), 6, cv2.LINE_AA)
    cv2.putText(frame, text, origin, _FONT, 1.2, _WHITE, 3, cv2.LINE_AA)


def draw_warning(frame: np.ndarray, text: str) -> None:
    """Red notice under the banner (e.g. when the hand is not visible)."""
    (tw, th), _ = cv2.getTextSize(text, _FONT, 0.6, 2)
    x, y = 10, BANNER_H + 10
    cv2.rectangle(frame, (x - 6, y - 4), (x + tw + 6, y + th + 8), (40, 40, 200), -1)
    cv2.putText(frame, text, (x, y + th), _FONT, 0.6, _WHITE, 2, cv2.LINE_AA)

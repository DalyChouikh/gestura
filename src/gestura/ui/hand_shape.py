"""Draws a hand from its 21 landmarks as a solid glyph. The same drawing serves the gesture guide, the status and the
start screen, so every icon of a gesture is a hand really making it, as the tracker sees it.

Fingers are thick rounded strokes over a filled palm. The nearer ones are drawn last, each with a gap cut around it
(erased, not painted over), so a folded finger stays readable on any background.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPolygonF

from gestura.domain.hand import FloatArray

# landmark indices, from the palm to the tip
_FINGERS = ((5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))
_THUMB = (1, 2, 3, 4)
_PALM = (0, 1, 2, 5, 9, 13, 17)
_WRIST = 0.25  # half its width; the tracker gives only its middle
# widths in palm lengths
_WIDTH, _THUMB_WIDTH, _PALM_WIDTH, _GAP = 0.25, 0.27, 0.30, 0.09


def _smooth(points: Sequence[QPointF]) -> QPainterPath:
    """A line through ``points`` that bends at the joints instead of breaking."""
    path = QPainterPath(points[0])
    for a, b in pairwise(points[1:]):
        path.quadTo(a, (a + b) / 2 if b is not points[-1] else b)
    return path


def _hull(points: list[QPointF]) -> list[QPointF]:
    """The convex outline of ``points``: a palm seen from the side would otherwise fold over itself."""
    left_to_right = sorted(points, key=lambda p: (p.x(), p.y()))

    def half(ordered: list[QPointF]) -> list[QPointF]:
        out: list[QPointF] = []
        for p in ordered:
            while len(out) >= 2 and (
                (out[-1].x() - out[-2].x()) * (p.y() - out[-2].y())
                - (out[-1].y() - out[-2].y()) * (p.x() - out[-2].x())
                <= 0
            ):
                out.pop()
            out.append(p)
        return out[:-1]

    return half(left_to_right) + half(left_to_right[::-1])


def _stroke(path: QPainterPath, width: float) -> QPainterPath:
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(path)


def _web(at: list[QPointF]) -> QPainterPath:
    """The skin between the thumb and the index finger."""
    thumb, index = (at[2] + at[3]) / 2, at[5] * 0.75 + at[6] * 0.25
    path = QPainterPath(at[1])
    path.lineTo(thumb)
    path.quadTo((at[2] + at[5]) / 2, index)
    path.lineTo(at[9])
    path.closeSubpath()
    return path


def draw_hand(painter: QPainter, points: FloatArray, box: QRectF, color: QColor, *, scale: float | None = None) -> None:
    """``points``: (21, 3) in palm lengths, y down, z towards the camera negative. Fitted in ``box`` and centred, or at
    ``scale`` pixels per palm length from the box's centre, for a hand that changes shape without changing size.
    The painter must draw on a transparent layer: gaps are erased from it."""
    xy = np.asarray(points[:, :2], np.float64)
    low, high = xy.min(axis=0), xy.max(axis=0)
    if scale is None:
        size = high - low + _WIDTH
        scale = float(min(box.width() / size[0], box.height() / size[1]))
    centre = box.center()
    middle = (low + high) / 2
    at = [QPointF(centre.x() + (x - middle[0]) * scale, centre.y() + (y - middle[1]) * scale) for x, y in xy]

    # The wrist is as wide across as the palm is long, whichever way the hand points.
    along = at[9] - at[0]
    across = QPointF(-along.y(), along.x()) * _WRIST
    palm = QPainterPath()
    palm.addPolygon(QPolygonF(_hull([*(at[i] for i in _PALM), at[0] + across, at[0] - across])))
    palm.closeSubpath()
    palm = palm.united(_stroke(palm, _PALM_WIDTH * scale)).united(_web(at)).simplified()

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    depth = points[:, 2]
    palm_depth = float(depth[list(_PALM)].mean())
    parts = [(float(depth[list(f[1:])].mean()), f, _WIDTH) for f in _FINGERS]
    parts.append((float(depth[list(_THUMB[1:])].mean()), _THUMB, _THUMB_WIDTH))
    parts.sort(key=lambda part: -part[0])
    drawn_palm = False
    for z, finger, width in parts:
        if not drawn_palm and z <= palm_depth + 0.05:
            painter.fillPath(palm, color)
            drawn_palm = True
        line = _stroke(_smooth([at[i] for i in finger]), width * scale)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        folded = drawn_palm and palm.contains(at[finger[-1]])
        # The gap runs around the part beyond the knuckle: at its root, a finger belongs to the palm.
        beyond = [at[i] for i in finger]
        if not folded:
            beyond = beyond[2:] if finger is _THUMB else [(beyond[1] + beyond[2]) / 2, *beyond[2:]]
        tip = _stroke(_smooth(beyond), (width + 2 * _GAP) * scale)
        painter.fillPath(tip, Qt.GlobalColor.black)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.fillPath(line, color)
    if not drawn_palm:
        painter.fillPath(palm, color)
    painter.restore()

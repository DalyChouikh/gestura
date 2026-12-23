"""Draws the README's gesture pictures from the app's own hands: docs/images/hands/*.png

python tools/draw_hands.py
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

from gestura.ui.hand_shape import draw_hand
from gestura.ui.items import hand_shapes

SIZE = 176  # shown at half of it
OUT = Path(__file__).resolve().parents[1] / "docs" / "images" / "hands"


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication([])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, shape in hand_shapes().items():
        hand = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32_Premultiplied)
        hand.fill(0)
        painter = QPainter(hand)
        draw_hand(painter, shape, QRectF(24, 24, SIZE - 48, SIZE - 48), QColor("#f5f7f9"), scale=SIZE * 0.29)
        painter.end()
        tile = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32_Premultiplied)
        tile.fill(0)
        painter = QPainter(tile)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#22343a"))
        painter.drawRoundedRect(QRectF(0, 0, SIZE, SIZE), 40, 40)
        painter.drawImage(0, 0, hand)
        painter.end()
        tile.save(str(OUT / f"{name}.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

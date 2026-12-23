"""Renders the app's icon with the interface's own glass and hand: assets/icon.png and assets/gestura.ico.

    python tools/build_icon.py

Needs a graphics card, or a software one (Linux: xvfb-run). Small sizes get the flat hand, which stays readable.
"""

from __future__ import annotations

import os
import struct
from functools import partial

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QRadialGradient
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow

from gestura.ui.app import UI, prepare
from gestura.ui.hand_shape import draw_hand
from gestura.ui.items import hand_shapes

SIZE = 512
FLAT_BELOW = 64
QML = """
import QtQuick
import Gestura
Window {
    id: root
    width: %(size)d; height: %(size)d; visible: true; color: "black"
    GlassStage {
        id: stage
        anchors.fill: parent
        light: Qt.vector2d(-0.55, -0.85)
        ShaderEffect {
            anchors.fill: parent
            fragmentShader: "shaders/ridges.frag.qsb"
            property vector2d size: Qt.vector2d(width * 1.5, height * 1.5)
            property vector2d light: stage.light
            property color one: Theme.mouse
            property color two: Theme.swipe
            property color three: Theme.hold
            property real trouble: 0
            property real wave: 0.12
            property real time: 40
            property real lamps: 2.1
        }
    }
    GlassHand {
        anchors.fill: parent
        palm: width * 0.335
        stage: stage
        pose: "open_palm"
        tint: "#30ffffff"
    }
}
"""


def tile(size: int) -> QImage:
    """The ground of the small sizes: the start screen's light without its lines."""
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#1b2024"))
    p = QPainter(image)
    for x, y, r, color in ((0.0, 0.1, 0.95, "#7ee6bd"), (1.0, 0.2, 0.95, "#8fc3ff"), (0.55, 1.15, 0.7, "#ffc979")):
        light = QRadialGradient(QPointF(x * size, y * size), r * size)
        inner, outer = QColor(color), QColor(color)
        inner.setAlpha(130)
        outer.setAlpha(0)
        light.setColorAt(0, inner)
        light.setColorAt(1, outer)
        p.fillRect(image.rect(), light)
    p.end()
    return image


def rounded(image: QImage) -> QImage:
    out = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(0)
    size = image.width()
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(0, 0, size, size), size * 0.225, size * 0.225)
    p.setClipPath(shape)
    p.drawImage(0, 0, image)
    p.end()
    return out


def flat(size: int) -> QImage:
    big = 8 * size
    layer = QImage(big, big, QImage.Format.Format_ARGB32_Premultiplied)
    layer.fill(0)
    p = QPainter(layer)
    draw_hand(
        p,
        hand_shapes()["open_palm"],
        QRectF(0, 0, big, big).adjusted(*(big * k for k in (0.1, 0.1, -0.1, -0.1))),
        QColor("white"),
    )
    p.end()
    image = tile(big)
    p = QPainter(image)
    p.drawImage(0, 0, layer)
    p.end()
    smooth = Qt.TransformationMode.SmoothTransformation
    return rounded(image).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, smooth)


def png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


def ico(images: list[QImage]) -> bytes:
    """An .ico of PNG images, which Windows reads since Vista."""
    blobs = [png(i) for i in images]
    head, offset = struct.pack("<HHH", 0, 1, len(images)), 6 + 16 * len(images)
    for image, blob in zip(images, blobs, strict=True):
        side = image.width() % 256  # 0 stands for 256
        head += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    return head + b"".join(blobs)


def main() -> int:
    os.environ["QT_SCALE_FACTOR"] = "1"
    prepare()
    app = QGuiApplication([])
    engine = QQmlApplicationEngine()
    engine.loadData((QML % {"size": SIZE}).encode(), QUrl.fromLocalFile(str(UI / "qml" / "BuildIcon.qml")))
    window = engine.rootObjects()[0]
    drawn: list[QImage] = []

    def grab(window: QQuickWindow) -> None:
        drawn.append(window.grabWindow())
        app.quit()

    QTimer.singleShot(900, partial(grab, window))
    app.exec()
    glass = rounded(drawn[0])
    smooth = Qt.TransformationMode.SmoothTransformation

    def at(size: int) -> QImage:
        return flat(size) if size < FLAT_BELOW else glass.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, smooth)

    glass.save(str(UI / "assets" / "icon.png"))
    (UI / "assets" / "gestura.ico").write_bytes(ico([at(s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)]))
    del window, engine
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""The custom toggle switch and segmented control, with Qt drawing offscreen."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication

from gestura.ui import theme
from gestura.ui.controls import SegmentedControl, ToggleSwitch


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _click(widget, x, y):
    event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        QPointF(x, y),
        QPointF(x, y),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    widget.mousePressEvent(event)


def test_a_switch_set_before_showing_is_drawn_on(app):
    switch = ToggleSwitch("Mirror image")
    switch.setChecked(True)
    image = switch.grab().toImage()
    track = image.pixelColor(8, switch.height() // 2)  # left end of the track, beside the knob
    assert track == QColor(theme.TEXT)
    assert switch.accessibleName() == "Mirror image"


def test_a_switch_toggles_and_reports_it(app):
    switch = ToggleSwitch()
    seen = []
    switch.toggled.connect(seen.append)
    switch.click()
    switch.click()
    assert seen == [True, False]


def test_segmented_control_follows_clicks_and_arrow_keys(app):
    control = SegmentedControl(("Right", "Left"), 0, accessible_name="Control hand")
    control.resize(200, 32)
    seen = []
    control.changed.connect(seen.append)
    _click(control, 150, 16)
    assert control.current == 1
    control.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier))
    control.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier))
    assert control.current == 0
    assert seen == [1, 0]  # no signal when the choice doesn't change


def test_segmented_control_needs_options(app):
    with pytest.raises(ValueError, match="options"):
        SegmentedControl(())

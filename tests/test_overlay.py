"""The screen overlay's behaviour (what the edge and the card show), with Qt drawing offscreen."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from gestura.application.gesture_control import ControlState, ControlStatus
from gestura.core.settings import InterfaceSettings
from gestura.domain.gestures import Pose
from gestura.ui import overlay as overlay_module
from gestura.ui import theme
from gestura.ui.gesture_guide import hold_title, mode_look
from gestura.ui.overlay import ScreenOverlay


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(overlay_module.time, "monotonic", lambda: now[0])
    return now


@pytest.fixture
def overlay(app, clock):
    o = ScreenOverlay(InterfaceSettings(hint_seconds=4.0), natural_scroll=True)
    yield o
    o.close()


def test_every_awake_mode_shows_how_to_sleep_and_the_volume():
    for state in (ControlState.MOUSE, ControlState.SWIPE):
        actions = [h.action for h in mode_look(state).hints]
        assert "Sleep" in actions
        assert "Volume" in actions
    assert [h.action for h in mode_look(ControlState.SLEEPING).hints] == ["Wake up"]
    assert mode_look(ControlState.DISABLED).hints == ()
    assert hold_title(ControlState.MOUSE, ControlState.SWIPE) == "Switching to swipe mode"


def test_swipe_directions_follow_the_scroll_setting():
    natural = mode_look(ControlState.SWIPE, natural_scroll=True).hints[0].action
    classic = mode_look(ControlState.SWIPE, natural_scroll=False).hints[0].action
    assert natural.startswith("Next")
    assert classic == "Scroll up"


def test_hints_show_after_a_mode_change_then_shrink_to_a_pill(overlay, clock):
    overlay.show_status(ControlStatus(ControlState.MOUSE))
    card = overlay._card
    assert card.isVisible()
    assert card._view.hints == mode_look(ControlState.MOUSE).hints
    tall = card.height()
    clock[0] += 4.1
    overlay.show_status(ControlStatus(ControlState.MOUSE, action="Volume up"))
    assert card._view.hints == ()
    assert card._view.action == "Volume up"
    assert card.height() < tall
    overlay.show_status(ControlStatus(ControlState.SWIPE))
    assert card._view.title == "Swipe mode"
    assert card._view.hints


def test_holding_a_mode_change_shows_progress_and_an_amber_edge(overlay, clock):
    overlay.show_status(ControlStatus(ControlState.MOUSE))
    assert overlay._edges._color == QColor(theme.SUCCESS)
    clock[0] += 10
    held = ControlStatus(ControlState.MOUSE, Pose.OPEN_PALM, 0.5, ControlState.SWIPE)
    overlay.show_status(held)
    view = overlay._card._view
    assert view.progress == 0.5
    assert view.progress_text == "Switching to swipe mode"
    assert view.hints
    assert overlay._edges._color == QColor(theme.WARNING)


def test_edge_is_dim_while_sleeping_and_gone_while_gestures_are_off(overlay):
    overlay.show_status(ControlStatus(ControlState.SLEEPING))
    assert overlay._edges._opacity < 1
    overlay.show_status(ControlStatus(ControlState.DISABLED))
    assert overlay._edges._color is None
    assert overlay._card._view.title == "Gestures off"


def test_turned_off_it_shows_nothing(app, clock):
    o = ScreenOverlay(InterfaceSettings(screen_overlay=False), natural_scroll=True)
    o.show_status(ControlStatus(ControlState.MOUSE))
    assert not o._card.isVisible()
    assert o._edges._color is None
    o.close()


def test_hiding_clears_everything(overlay):
    overlay.show_status(ControlStatus(ControlState.SWIPE))
    overlay.hide()
    assert not overlay._card.isVisible()
    assert overlay._edges._color is None


def test_invalid_interface_settings_are_rejected():
    with pytest.raises(ValueError, match="edge_width"):
        InterfaceSettings(edge_width=0)

"""Main window: live preview, performance stats and camera/tracking settings."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from enum import Enum
from typing import Any, override

from PySide6.QtCore import Qt, QThread, QTimer, Slot
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from gestura import APP_NAME
from gestura.application.engine import FrameResult
from gestura.application.mouse_control import region_in_image
from gestura.core.settings import Settings
from gestura.domain.hand import Handedness
from gestura.ui.controls import SegmentedControl, SettingRow, ToggleSwitch
from gestura.ui.hotkey import GlobalHotkey
from gestura.ui.overlay import ScreenOverlay
from gestura.ui.preview import PreviewWidget
from gestura.ui.widgets import Card, Collapsible, GuideCard, StatLine, StatusPill, app_icon, repolish, styled
from gestura.ui.worker import FramePacket, TrackingWorker

log = logging.getLogger(__name__)

STATS_REFRESH_MS = 250
STOP_TIMEOUT_MS = 3000


class State(Enum):
    """Pipeline state -> (pill style, pill text). Values are distinct tuples, so no member aliases another."""

    IDLE = ("idle", "Idle")
    STARTING = ("busy", "Starting")
    LIVE = ("live", "Live")
    STOPPING = ("busy", "Stopping")
    ERROR = ("error", "Error")


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, save_settings: Callable[[Settings], None]) -> None:
        super().__init__()
        self._settings = settings
        self._save_settings = save_settings
        self._thread: QThread | None = None
        self._worker: TrackingWorker | None = None
        self._latest: FrameResult | None = None
        self._restart_requested = False
        self._state = State.IDLE
        self._control_enabled = settings.control.enabled_on_start

        self.setWindowTitle(APP_NAME)
        self.resize(1180, 720)
        self.setMinimumSize(900, 560)
        self._overlay = ScreenOverlay(settings.interface, natural_scroll=settings.control.natural_scroll, parent=self)
        self._build_ui()
        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(STATS_REFRESH_MS)
        self._stats_timer.timeout.connect(self._refresh_stats)
        self._set_state(State.IDLE)
        self._set_control_enabled(self._control_enabled)
        self._refresh_overlay_options()
        self._hotkey = GlobalHotkey(settings.control.hotkey, self)
        self._hotkey.activated.connect(self._mouse_toggle.toggle)
        if not self._hotkey.register():
            self.statusBar().showMessage(
                f"Global hotkey {settings.control.hotkey} unavailable; use the Gestures button"
            )

    # ------------------------------------------------------------------------------------------------- layout
    def _build_ui(self) -> None:
        root = styled(QWidget(), "root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 20, 24, 16)
        layout.setSpacing(18)
        layout.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(24)
        self._preview = PreviewWidget()
        body.addWidget(self._preview, 1)
        body.addWidget(self._build_side_panel())
        layout.addLayout(body, 1)

        self.setCentralWidget(root)
        self.statusBar().showMessage("Ready")

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(12)
        logo = styled(QLabel(), "logo")
        logo.setPixmap(app_icon().pixmap(40, 40))
        header.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(styled(QLabel(APP_NAME), "title"))
        titles.addWidget(styled(QLabel("Hand gesture control"), "subtitle"))
        header.addLayout(titles)
        header.addStretch(1)
        self._pill = StatusPill()
        header.addWidget(self._pill, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addSpacing(8)
        self._mouse_toggle = styled(QPushButton("Gestures off"), "gestures")
        self._mouse_toggle.setCheckable(True)
        self._mouse_toggle.setMinimumWidth(124)
        self._mouse_toggle.setToolTip(f"Let your hand control the PC ({self._settings.control.hotkey} from anywhere)")
        self._mouse_toggle.toggled.connect(self._set_control_enabled)
        header.addWidget(self._mouse_toggle)
        self._toggle = styled(QPushButton("Start"), "primary")
        self._toggle.setMinimumWidth(110)
        self._toggle.setShortcut(QKeySequence("Ctrl+Return"))
        self._toggle.setToolTip("Start / stop the camera (Ctrl+Enter)")
        self._toggle.clicked.connect(self._on_toggle)
        header.addWidget(self._toggle)
        return header

    def _build_side_panel(self) -> QWidget:
        """In a scroll area: on a short window, the panel scrolls instead of squashing its rows."""
        panel = styled(QWidget(), "sidePanelBody")
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        self._guide = GuideCard(natural_scroll=self._settings.control.natural_scroll)
        column.addWidget(self._guide)
        column.addWidget(self._build_settings_card())

        diagnostics = Collapsible("DIAGNOSTICS")
        card = Card()
        card.body.setSpacing(6)
        self._tile_fps = StatLine("Frame rate", "fps")
        self._tile_latency = StatLine("Hand tracking", "ms")
        self._tile_hands = StatLine("Hands")
        self._tile_confidence = StatLine("Confidence", "%")
        self._tiles = (self._tile_fps, self._tile_latency, self._tile_hands, self._tile_confidence)
        for tile in self._tiles:
            card.body.addWidget(tile)
        self._source_label = styled(QLabel("Camera: not started"), "detail")
        self._source_label.setWordWrap(True)
        card.body.addWidget(self._source_label)
        diagnostics.body.addWidget(card)
        column.addWidget(diagnostics)
        column.addStretch(1)

        scroll = styled(QScrollArea(), "sidePanel")
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(332)  # 320 of panel and room for the scroll bar
        return scroll

    def _build_settings_card(self) -> Card:
        card = Card("Settings")
        card.body.setSpacing(2)
        cam, trk, ctl = self._settings.camera, self._settings.tracking, self._settings.control

        self._camera_index = QComboBox()
        self._camera_index.addItems(["Default camera"] + [f"Camera {i}" for i in range(1, 10)])
        self._camera_index.setCurrentIndex(cam.index)
        self._camera_index.setMinimumWidth(150)
        self._camera_index.currentIndexChanged.connect(lambda i: self._update_camera(index=i))
        card.body.addWidget(SettingRow("Camera", self._camera_index, "Which webcam, in the order Windows lists them"))

        hands = (Handedness.RIGHT, Handedness.LEFT)
        self._hand_choice = SegmentedControl(
            ("Right", "Left"), hands.index(ctl.dominant_hand), accessible_name="Control hand"
        )
        self._hand_choice.changed.connect(lambda i: self._update_control(dominant_hand=hands[i]))
        card.body.addWidget(SettingRow("Control hand", self._hand_choice, "Only this hand makes gestures"))

        self._max_hands = SegmentedControl(("1", "2"), trk.max_hands - 1, accessible_name="Hands to track")
        self._max_hands.changed.connect(lambda i: self._update_tracking(max_hands=i + 1))
        card.body.addWidget(SettingRow("Hands to track", self._max_hands, "Track one hand, or both"))

        self._mirror = ToggleSwitch("Mirror image")
        self._mirror.setChecked(cam.mirror)
        self._mirror.toggled.connect(lambda on: self._update_camera(mirror=on))
        card.body.addWidget(SettingRow("Mirror image", self._mirror, "Selfie view: the image moves like a mirror"))

        self._overlay_choice = ToggleSwitch("Screen overlay")
        self._overlay_choice.setChecked(self._settings.interface.screen_overlay)
        self._overlay_choice.toggled.connect(lambda on: self._update_interface(screen_overlay=on))
        card.body.addWidget(
            SettingRow(
                "Screen overlay", self._overlay_choice, "While the camera runs: a coloured screen edge and a card"
            )
        )
        return card

    # ------------------------------------------------------------------------------------------ state & settings
    def _set_state(self, state: State) -> None:
        self._state = state
        self._pill.set_state(*state.value)
        running = state in (State.STARTING, State.LIVE)
        self._toggle.setText("Stop" if running else "Start")
        self._toggle.setProperty("running", running)
        self._toggle.setEnabled(state is not State.STOPPING)
        repolish(self._toggle)

    def _update_camera(self, **changes: Any) -> None:
        self._apply_settings(replace(self._settings, camera=replace(self._settings.camera, **changes)))

    def _update_tracking(self, **changes: Any) -> None:
        self._apply_settings(replace(self._settings, tracking=replace(self._settings.tracking, **changes)))

    def _update_control(self, **changes: Any) -> None:
        self._apply_settings(replace(self._settings, control=replace(self._settings.control, **changes)))

    def _update_interface(self, **changes: Any) -> None:
        """Interface settings apply at once, without restarting the camera."""
        self._settings = replace(self._settings, interface=replace(self._settings.interface, **changes))
        self._overlay.configure(self._settings.interface, natural_scroll=self._settings.control.natural_scroll)
        self._save()

    def _apply_settings(self, settings: Settings) -> None:
        self._settings = settings
        self._refresh_overlay_options()
        self._save()
        if self._thread is not None:  # apply immediately by restarting the pipeline
            self._restart_requested = True
            self._stop_tracking()

    def _save(self) -> None:
        try:
            self._save_settings(self._settings)
        except OSError as exc:
            log.error("Could not save settings: %s", exc)
            self.statusBar().showMessage(f"Settings not saved: {exc}", 5000)

    def _refresh_overlay_options(self) -> None:
        s = self._settings
        self._preview.set_overlay_options(region_in_image(s.control, mirrored=s.camera.mirror), s.control.hotkey)

    @Slot(bool)
    def _set_control_enabled(self, enabled: bool) -> None:
        self._control_enabled = enabled
        if self._mouse_toggle.isChecked() != enabled:
            self._mouse_toggle.setChecked(enabled)  # re-enters this slot once, harmlessly
        self._mouse_toggle.setText("Gestures on" if enabled else "Gestures off")
        if self._worker is not None:
            self._worker.set_control_enabled(enabled)
        self.statusBar().showMessage("Gestures on: hold an open palm to wake" if enabled else "Gestures off")

    # ------------------------------------------------------------------------------------------- tracking life
    @Slot()
    def _on_toggle(self) -> None:
        if self._thread is None:
            self._start_tracking()
        else:
            self._restart_requested = False
            self._stop_tracking()

    def _start_tracking(self) -> None:
        self._latest = None
        self._thread = QThread(self)
        self._worker = TrackingWorker(self._settings, self._control_enabled)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.frame_ready.connect(self._on_frame)
        self._worker.status_changed.connect(self._on_status)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._on_thread_finished)
        self._set_state(State.STARTING)
        self._preview.show_message("Starting camera…")
        self._thread.start()
        self._stats_timer.start()

    def _stop_tracking(self) -> None:
        if self._worker is not None and self._state is not State.STOPPING:
            self._set_state(State.STOPPING)
            self._worker.stop()

    @Slot(object)
    def _on_frame(self, packet: FramePacket) -> None:
        if self._state is State.STARTING:
            self._set_state(State.LIVE)
        frame = packet.frame.frame
        self._latest = frame
        self._preview.show_frame(packet.image, frame.tracking.hands, packet.frame.control)
        control = packet.frame.control
        self._overlay.show_status(control)
        self._guide.show_status(control.state, control.pose)
        if self._worker is not None:
            self._worker.frame_consumed()

    @Slot(str)
    def _on_status(self, text: str) -> None:
        self.statusBar().showMessage(text)
        if self._state is State.STARTING:
            self._source_label.setText(f"Camera: {text}")

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._restart_requested = False
        self._set_state(State.ERROR)
        self._preview.show_message(message)
        self.statusBar().showMessage(message)

    @Slot()
    def _on_thread_finished(self) -> None:
        if self._thread is not None:
            self._thread.deleteLater()
        self._thread = self._worker = None
        self._stats_timer.stop()
        self._overlay.hide()
        self._guide.show_idle()
        self._latest = None
        for tile in self._tiles:
            tile.set_value(StatLine.EMPTY)
        if self._restart_requested:
            self._restart_requested = False
            self._start_tracking()
            return
        if self._state is not State.ERROR:
            self._set_state(State.IDLE)
            self._preview.show_message("Camera stopped. Press Start to resume.")
            self.statusBar().showMessage("Stopped")

    @Slot()
    def _refresh_stats(self) -> None:
        result = self._latest
        if result is None:
            return
        hands = result.tracking.hands
        self._tile_fps.set_value(f"{result.fps:.1f}")
        self._tile_latency.set_value(f"{result.inference_ms:.0f}")
        self._tile_hands.set_value(str(len(hands)))
        self._tile_confidence.set_value(f"{100 * max(h.score for h in hands):.0f}" if hands else StatLine.EMPTY)
        if self._state is State.LIVE:
            self._pill.set_state("live", f"Live · {result.fps:.0f} fps")

    # ---------------------------------------------------------------------------------------------- shutdown
    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        self._hotkey.unregister()
        self._overlay.close()
        if self._thread is not None:
            self._restart_requested = False
            if self._worker is not None:
                self._worker.stop()
            if not self._thread.wait(STOP_TIMEOUT_MS):
                log.warning("Tracking thread did not stop within %d ms", STOP_TIMEOUT_MS)
        super().closeEvent(event)

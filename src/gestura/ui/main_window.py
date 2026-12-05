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
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from gestura import APP_NAME
from gestura.application.engine import FrameResult
from gestura.application.mouse_control import region_in_image
from gestura.core.settings import Settings
from gestura.domain.hand import Handedness
from gestura.ui.hotkey import GlobalHotkey
from gestura.ui.preview import PreviewWidget
from gestura.ui.widgets import Card, StatTile, StatusPill, repolish, styled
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
            self.statusBar().showMessage(f"Global hotkey {settings.control.hotkey} unavailable; use the Mouse button")

    # ------------------------------------------------------------------------------------------------- layout
    def _build_ui(self) -> None:
        root = styled(QWidget(), "root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)
        layout.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(16)
        self._preview = PreviewWidget()
        body.addWidget(self._preview, 1)
        body.addWidget(self._build_side_panel())
        layout.addLayout(body, 1)

        self.setCentralWidget(root)
        self.statusBar().showMessage("Ready")

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(styled(QLabel(APP_NAME), "title"))
        titles.addWidget(styled(QLabel("Hand gesture control"), "subtitle"))
        header.addLayout(titles)
        header.addStretch(1)
        self._pill = StatusPill()
        header.addWidget(self._pill, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addSpacing(8)
        self._mouse_toggle = styled(QPushButton("Mouse off"), "mouse")
        self._mouse_toggle.setCheckable(True)
        self._mouse_toggle.setMinimumWidth(110)
        self._mouse_toggle.setToolTip(
            f"Let your hand control the mouse ({self._settings.control.hotkey} from anywhere)"
        )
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
        panel = QWidget()
        panel.setFixedWidth(300)
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)

        grid = QGridLayout()
        grid.setSpacing(12)
        self._tile_fps = StatTile("Frame rate", "fps")
        self._tile_latency = StatTile("Inference", "ms")
        self._tile_hands = StatTile("Hands")
        self._tile_confidence = StatTile("Confidence", "%")
        self._tiles = (self._tile_fps, self._tile_latency, self._tile_hands, self._tile_confidence)
        for i, tile in enumerate(self._tiles):
            grid.addWidget(tile, i // 2, i % 2)
        column.addLayout(grid)
        column.addWidget(self._build_settings_card())

        source_card = Card("Source")
        self._source_label = styled(QLabel("Not started"), "detail")
        self._source_label.setWordWrap(True)
        source_card.body.addWidget(self._source_label)
        column.addWidget(source_card)
        column.addStretch(1)
        return panel

    def _build_settings_card(self) -> Card:
        card = Card("Camera & tracking")
        form = QFormLayout()
        form.setSpacing(10)
        cam, trk = self._settings.camera, self._settings.tracking

        self._camera_index = QSpinBox(minimum=0, maximum=9, value=cam.index)
        self._camera_index.setToolTip("Index of the webcam (0 = default camera)")
        self._camera_index.valueChanged.connect(lambda v: self._update_camera(index=v))
        form.addRow("Camera", self._camera_index)

        self._max_hands = QComboBox()
        self._max_hands.addItems(["1 hand", "2 hands"])
        self._max_hands.setCurrentIndex(trk.max_hands - 1)
        self._max_hands.currentIndexChanged.connect(lambda i: self._update_tracking(max_hands=i + 1))
        form.addRow("Track", self._max_hands)

        self._mirror = QCheckBox("Mirror image (selfie view)")
        self._mirror.setChecked(cam.mirror)
        self._mirror.toggled.connect(lambda on: self._update_camera(mirror=on))
        form.addRow(self._mirror)

        self._hand_choice = QComboBox()
        hands = (Handedness.RIGHT, Handedness.LEFT)
        self._hand_choice.addItems([f"{h} hand" for h in hands])
        self._hand_choice.setCurrentIndex(hands.index(self._settings.control.dominant_hand))
        self._hand_choice.setToolTip("Only this hand controls the mouse")
        self._hand_choice.currentIndexChanged.connect(lambda i: self._update_control(dominant_hand=hands[i]))
        form.addRow("Mouse hand", self._hand_choice)
        card.body.addLayout(form)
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

    def _apply_settings(self, settings: Settings) -> None:
        self._settings = settings
        self._refresh_overlay_options()
        try:
            self._save_settings(self._settings)
        except OSError as exc:
            log.error("Could not save settings: %s", exc)
            self.statusBar().showMessage(f"Settings not saved: {exc}", 5000)
        if self._thread is not None:  # apply immediately by restarting the pipeline
            self._restart_requested = True
            self._stop_tracking()

    def _refresh_overlay_options(self) -> None:
        s = self._settings
        self._preview.set_overlay_options(region_in_image(s.control, mirrored=s.camera.mirror), s.control.hotkey)

    @Slot(bool)
    def _set_control_enabled(self, enabled: bool) -> None:
        self._control_enabled = enabled
        if self._mouse_toggle.isChecked() != enabled:
            self._mouse_toggle.setChecked(enabled)  # re-enters this slot once, harmlessly
        self._mouse_toggle.setText("Mouse on" if enabled else "Mouse off")
        if self._worker is not None:
            self._worker.set_control_enabled(enabled)
        self.statusBar().showMessage("Mouse control on: hold an open palm to wake" if enabled else "Mouse control off")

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
        if self._worker is not None:
            self._worker.frame_consumed()

    @Slot(str)
    def _on_status(self, text: str) -> None:
        self.statusBar().showMessage(text)
        if self._state is State.STARTING:
            self._source_label.setText(text)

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
        self._latest = None
        for tile in self._tiles:
            tile.set_value(StatTile.EMPTY)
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
        self._tile_confidence.set_value(f"{100 * max(h.score for h in hands):.0f}" if hands else StatTile.EMPTY)

    # ---------------------------------------------------------------------------------------------- shutdown
    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        self._hotkey.unregister()
        if self._thread is not None:
            self._restart_requested = False
            if self._worker is not None:
                self._worker.stop()
            if not self._thread.wait(STOP_TIMEOUT_MS):
                log.warning("Tracking thread did not stop within %d ms", STOP_TIMEOUT_MS)
        super().closeEvent(event)

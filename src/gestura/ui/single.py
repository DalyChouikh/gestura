"""One Gestura at a time: starting it again shows the one that already runs, perhaps with its window closed.

Two of them would fight over the camera and the mouse.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sys

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from gestura.core.paths import data_dir

log = logging.getLogger(__name__)

_ANSWER_MS = 1000


def _address() -> str:
    """The user's own, so named after Gestura's folder. Not in that folder: a socket's path may only have about 100
    letters."""
    name = f"gestura-{hashlib.sha256(str(data_dir()).encode()).hexdigest()[:16]}"
    private = os.environ.get("XDG_RUNTIME_DIR") if sys.platform == "linux" else None
    return f"{private}/{name}" if private else name  # else Qt's choice: a pipe, or the folder for temporary files


class OnlyOne(QObject):
    called = Signal()  # it was started again

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_call)

    def claim(self) -> bool:
        """False if Gestura runs already; that one has been asked to show itself."""
        address = _address()
        if self._call(address):
            return False
        QLocalServer.removeServer(address)  # what a crash left behind
        if not self._server.listen(address):
            log.warning("Can't tell whether Gestura runs already: %s", self._server.errorString())
        return True

    def release(self) -> None:
        self._server.close()

    def _call(self, address: str) -> bool:
        if sys.platform == "win32":  # only the program the user just started may bring another one to the front
            import ctypes

            ctypes.WinDLL("user32").AllowSetForegroundWindow(-1)
        socket = QLocalSocket()
        socket.connectToServer(address)
        if not socket.waitForConnected(_ANSWER_MS):
            return False
        # The answer matters: a Gestura that hangs must not keep a new one from starting.
        answered = socket.waitForReadyRead(_ANSWER_MS) or socket.bytesAvailable() > 0
        socket.disconnectFromServer()
        return answered

    @Slot()
    def _on_call(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.write(b"here")
            socket.flush()
            socket.disconnected.connect(socket.deleteLater)
            self.called.emit()

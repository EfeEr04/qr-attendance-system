from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget

from qr_attendance.config import Settings
from qr_attendance.desktop.common import qr_pixmap, run_window
from qr_attendance.qr import checkin_url
from qr_attendance.security import RotatingToken

QR_SIZE = 420
TICK_MS = 250

STYLE = """
QWidget { background-color: #0f172a; color: #f8fafc; }
QLabel#hint { color: #94a3b8; font-size: 13px; }
QProgressBar { border: none; background: #1e293b; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #38bdf8; border-radius: 3px; }
"""


class QrKioskWindow(QWidget):
    def __init__(self, token: RotatingToken, base_url: str) -> None:
        super().__init__()
        self._token = token
        self._base_url = base_url
        self._counter: int | None = None

        self.setWindowTitle("Attendance - Scan to check in / out")
        self.setMinimumSize(560, 680)
        self.setStyleSheet(STYLE)

        title = QLabel("SCAN TO CHECK IN / OUT")
        title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)

        self._qr = QLabel()
        self._qr.setAlignment(Qt.AlignCenter)
        self._qr.setMinimumSize(QR_SIZE, QR_SIZE)

        self._progress = QProgressBar()
        self._progress.setTextVisible(False)
        self._progress.setRange(0, token.step_seconds * 1000)

        hint = QLabel("The code changes every few seconds. Photos of it stop working quickly.")
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(20)
        layout.addWidget(title)
        layout.addWidget(self._qr, stretch=1)
        layout.addWidget(self._progress)
        layout.addWidget(hint)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._timer.start(TICK_MS)
        self.tick()

    def tick(self) -> None:
        counter = self._token.counter()
        if counter != self._counter:
            self._counter = counter
            url = checkin_url(self._base_url, self._token.token_for(counter))
            self._qr.setPixmap(qr_pixmap(url, QR_SIZE))
        self._progress.setValue(int(self._token.seconds_remaining() * 1000))


def main() -> None:
    def build(settings: Settings) -> QWidget:
        token = RotatingToken(settings.qr_secret, settings.qr_step_seconds)
        return QrKioskWindow(token, settings.public_base_url)

    run_window(build, "qr_secret", "public_base_url")

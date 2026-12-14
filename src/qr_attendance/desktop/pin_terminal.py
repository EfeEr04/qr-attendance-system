from __future__ import annotations

import logging

from PyQt5.QtCore import QRegExp, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QRegExpValidator
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from qr_attendance.bootstrap import build_attendance_service
from qr_attendance.desktop.common import COLORS, run_window
from qr_attendance.models import EventSource, EventType
from qr_attendance.security import PIN_MAX_LENGTH
from qr_attendance.service import AttendanceService, Outcome
from qr_attendance.timeutil import format_local_time

logger = logging.getLogger(__name__)

CLIENT_KEY = "terminal:local"
RESET_DELAY_MS = 4000

STYLE = """
QWidget { background-color: #020617; color: #f8fafc; }
QFrame#card { background-color: #0f172a; border-radius: 28px; border: 1px solid #1e293b; }
QFrame#card QLabel { background: transparent; }
QLineEdit {
    background-color: #020617; border: 2px solid #3b82f6; border-radius: 14px;
    padding: 14px; font-size: 26px; color: #f8fafc; letter-spacing: 8px;
}
QPushButton {
    background-color: #2563eb; color: white; border-radius: 14px;
    padding: 16px; font-weight: bold; font-size: 15px; border: none;
}
QPushButton:hover { background-color: #3b82f6; }
"""


class PinTerminalWindow(QWidget):
    def __init__(self, service: AttendanceService) -> None:
        super().__init__()
        self._service = service
        self.setWindowTitle("Attendance - PIN Terminal")
        self.setFixedSize(500, 480)
        self.setStyleSheet(STYLE)

        card = QFrame()
        card.setObjectName("card")
        card.setFixedSize(420, 400)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(40)
        shadow.setColor(QColor(0, 0, 0, 200))
        card.setGraphicsEffect(shadow)

        title = QLabel("CHECK IN / OUT")
        title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)

        self._pin = QLineEdit()
        self._pin.setPlaceholderText("PIN")
        self._pin.setEchoMode(QLineEdit.Password)
        self._pin.setAlignment(Qt.AlignCenter)
        self._pin.setMaxLength(PIN_MAX_LENGTH)
        self._pin.setValidator(QRegExpValidator(QRegExp(rf"\d{{0,{PIN_MAX_LENGTH}}}"), self))
        self._pin.returnPressed.connect(self.submit)

        button = QPushButton("CONFIRM")
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(self.submit)

        self._status = QLabel()
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setWordWrap(True)
        self._status.setMinimumHeight(60)

        inner = QVBoxLayout(card)
        inner.setContentsMargins(36, 36, 36, 36)
        inner.setSpacing(16)
        inner.addWidget(title)
        inner.addStretch()
        inner.addWidget(self._pin)
        inner.addWidget(button)
        inner.addWidget(self._status)

        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignCenter)
        outer.addWidget(card)

        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.timeout.connect(self.reset)
        self.reset()

    def reset(self) -> None:
        self._show("Enter your PIN and press Enter.", COLORS["muted"])

    def submit(self) -> None:
        pin = self._pin.text()
        self._pin.clear()
        self._pin.setFocus()
        if not pin:
            return
        try:
            result = self._service.register(pin, EventSource.TERMINAL, CLIENT_KEY)
        except SQLAlchemyError:
            logger.exception("Database error while registering attendance")
            self._show("System unavailable. Please contact IT.", COLORS["error"])
            return

        if result.outcome is Outcome.RECORDED:
            entered = result.event_type is EventType.IN
            when = format_local_time(result.occurred_at)
            text = (
                f"Welcome, {result.employee_name}\nChecked in at {when}"
                if entered
                else f"Goodbye, {result.employee_name}\nChecked out at {when}"
            )
            self._show(text, COLORS["ok"])
        elif result.outcome is Outcome.DUPLICATE:
            self._show(f"{result.employee_name}, you were just recorded.", COLORS["info"])
        elif result.outcome is Outcome.LOCKED_OUT:
            self._show(f"Too many attempts. Try again in {result.retry_after} s.", COLORS["error"])
        else:
            QApplication.beep()
            self._show("Access denied: invalid PIN.", COLORS["error"])
        self._reset_timer.start(RESET_DELAY_MS)

    def _show(self, text: str, color: str) -> None:
        self._status.setText(text)
        self._status.setStyleSheet(f"color: {color}; font-size: 15px; font-weight: 600;")


def main() -> None:
    run_window(
        lambda settings: PinTerminalWindow(build_attendance_service(settings)),
        "database_url",
        "pin_pepper",
    )

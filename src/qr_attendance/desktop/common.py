from __future__ import annotations

import sys
from collections.abc import Callable

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QImage, QPainter, QPixmap
from PyQt5.QtWidgets import QApplication, QWidget

from qr_attendance.bootstrap import configure_logging
from qr_attendance.config import ConfigError, Settings
from qr_attendance.qr import qr_matrix

DEFAULT_FONT = "Segoe UI"

COLORS = {
    "ok": "#22c55e",
    "error": "#ef4444",
    "info": "#38bdf8",
    "muted": "#94a3b8",
}


def qr_pixmap(data: str, target_size: int) -> QPixmap:
    matrix = qr_matrix(data)
    modules = len(matrix)
    cell = max(1, target_size // modules)
    image = QImage(modules * cell, modules * cell, QImage.Format_RGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if dark:
                painter.fillRect(x * cell, y * cell, cell, cell, Qt.black)
    painter.end()
    return QPixmap.fromImage(image)


def run_window(build: Callable[[Settings], QWidget], *required: str) -> None:
    configure_logging()
    try:
        settings = Settings.from_env().require(*required)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setFont(QFont(DEFAULT_FONT, 10))
    window = build(settings)
    window.show()
    sys.exit(app.exec_())

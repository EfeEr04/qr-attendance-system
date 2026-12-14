from __future__ import annotations

import logging

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from qr_attendance.bootstrap import build_attendance_service
from qr_attendance.desktop.common import COLORS, run_window
from qr_attendance.models import EventType
from qr_attendance.service import ActivityRow, AttendanceService, PresenceRow
from qr_attendance.timeutil import format_local_time

logger = logging.getLogger(__name__)

REFRESH_MS = 5000
ACTIVITY_LIMIT = 200
ALL_TAB = "All"
ACTIVITY_TAB = "Activity"
PRESENCE_HEADERS = ["FULL NAME", "DEPARTMENT", "INSIDE SINCE"]
ACTIVITY_HEADERS = ["FULL NAME", "DEPARTMENT", "EVENT", "SOURCE", "TIME"]
HIGHLIGHT_BACKGROUND = QColor(240, 253, 244)
HIGHLIGHT_FOREGROUND = QColor(21, 128, 61)

STYLE = """
QWidget { background-color: #f1f5f9; color: #1e293b; }
QTabWidget::pane { border: 1px solid #cbd5e1; background: white; border-radius: 12px; top: -1px; }
QTabBar::tab {
    background: #e2e8f0; padding: 12px 24px; margin-right: 4px; color: #475569;
    border-top-left-radius: 10px; border-top-right-radius: 10px;
}
QTabBar::tab:selected { background: white; color: #2563eb; font-weight: bold; }
QTableWidget { background-color: white; border: none; font-size: 14px; }
QHeaderView::section {
    background-color: #f8fafc; color: #64748b; padding: 12px; border: none;
    font-weight: bold; border-bottom: 2px solid #e2e8f0;
}
QLabel#counter {
    background: #0ea5e9; color: white; border-radius: 14px;
    font-weight: bold; font-size: 15px;
}
"""


def _make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.verticalHeader().setVisible(False)
    table.setShowGrid(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.NoSelection)
    return table


def _fill(table: QTableWidget, rows: list[tuple[str, ...]], highlight_first: bool) -> None:
    table.setRowCount(len(rows))
    for row_index, values in enumerate(rows):
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignCenter)
            if highlight_first and row_index == 0:
                item.setBackground(HIGHLIGHT_BACKGROUND)
                item.setForeground(HIGHLIGHT_FOREGROUND)
            table.setItem(row_index, column, item)


def _presence_values(row: PresenceRow) -> tuple[str, ...]:
    return row.full_name, row.department, format_local_time(row.since)


def _activity_values(row: ActivityRow) -> tuple[str, ...]:
    event = "Check-in" if row.event_type is EventType.IN else "Check-out"
    return (
        row.full_name,
        row.department,
        event,
        row.source.value.title(),
        format_local_time(row.occurred_at),
    )


class DashboardWindow(QWidget):
    def __init__(self, service: AttendanceService) -> None:
        super().__init__()
        self._service = service
        self._departments: list[str] = []
        self._presence_tables: dict[str, QTableWidget] = {}

        self.setWindowTitle("Attendance - Admin Dashboard")
        self.resize(1080, 820)
        self.setStyleSheet(STYLE)

        title = QLabel("Attendance Dashboard")
        title.setFont(QFont("Segoe UI", 22, QFont.Bold))
        self._status_dot = QLabel("●")
        self._status_text = QLabel("CONNECTING TO DATABASE...")
        status_row = QHBoxLayout()
        status_row.addWidget(self._status_dot)
        status_row.addWidget(self._status_text)
        status_row.addStretch()
        title_column = QVBoxLayout()
        title_column.addWidget(title)
        title_column.addLayout(status_row)

        self._counter = QLabel("0 INSIDE")
        self._counter.setObjectName("counter")
        self._counter.setFixedSize(220, 60)
        self._counter.setAlignment(Qt.AlignCenter)

        header = QHBoxLayout()
        header.addLayout(title_column)
        header.addStretch()
        header.addWidget(self._counter)

        self._tabs = QTabWidget()
        self._activity_table = _make_table(ACTIVITY_HEADERS)
        self._add_presence_tab(ALL_TAB)
        self._tabs.addTab(self._activity_table, ACTIVITY_TAB)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(20)
        layout.addLayout(header)
        layout.addWidget(self._tabs)

        self._set_status(None)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(REFRESH_MS)
        self.refresh()

    def refresh(self) -> None:
        try:
            departments = self._service.departments()
            presence = self._service.presence()
            activity = self._service.recent_activity(ACTIVITY_LIMIT)
        except SQLAlchemyError:
            logger.exception("Dashboard refresh failed")
            self._set_status(False)
            return

        self._set_status(True)
        self._sync_department_tabs(departments)
        _fill(
            self._presence_tables[ALL_TAB],
            [_presence_values(row) for row in presence],
            highlight_first=True,
        )
        for department in self._departments:
            rows = [_presence_values(row) for row in presence if row.department == department]
            _fill(self._presence_tables[department], rows, highlight_first=True)
        _fill(
            self._activity_table,
            [_activity_values(row) for row in activity],
            highlight_first=True,
        )
        self._counter.setText(f"{len(presence)} INSIDE")

    def _add_presence_tab(self, name: str) -> None:
        table = _make_table(PRESENCE_HEADERS)
        self._presence_tables[name] = table
        self._tabs.insertTab(self._tabs.count() - (name != ALL_TAB), table, name)

    def _sync_department_tabs(self, departments: list[str]) -> None:
        if departments == self._departments:
            return
        for name in self._departments:
            table = self._presence_tables.pop(name)
            self._tabs.removeTab(self._tabs.indexOf(table))
            table.deleteLater()
        self._departments = list(departments)
        for name in self._departments:
            self._add_presence_tab(name)

    def _set_status(self, online: bool | None) -> None:
        if online is None:
            color, text = COLORS["muted"], "CONNECTING TO DATABASE..."
        elif online:
            color, text = COLORS["ok"], "ONLINE - LIVE DATA"
        else:
            color, text = COLORS["error"], "DATABASE CONNECTION LOST - RETRYING"
        self._status_dot.setStyleSheet(f"color: {color}; font-size: 20px;")
        self._status_text.setText(text)
        self._status_text.setStyleSheet(
            f"color: {color}; font-size: 11px; font-weight: bold; letter-spacing: 1px;"
        )


def main() -> None:
    run_window(
        lambda settings: DashboardWindow(build_attendance_service(settings)),
        "database_url",
        "pin_pepper",
    )

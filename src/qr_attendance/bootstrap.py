from __future__ import annotations

import logging

from qr_attendance.config import Settings
from qr_attendance.db import SessionFactory, create_db_engine, create_session_factory
from qr_attendance.security import AttemptLimiter
from qr_attendance.service import AttendanceService


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )


def build_session_factory(settings: Settings) -> SessionFactory:
    settings.require("database_url")
    return create_session_factory(create_db_engine(settings.database_url))


def build_attendance_service(settings: Settings) -> AttendanceService:
    settings.require("database_url", "pin_pepper")
    limiter = AttemptLimiter(settings.max_failed_attempts, settings.failed_attempt_window_seconds)
    return AttendanceService(
        build_session_factory(settings),
        settings.pin_pepper,
        limiter,
        settings.duplicate_scan_seconds,
    )

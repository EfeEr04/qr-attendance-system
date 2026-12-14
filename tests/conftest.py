from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from qr_attendance.admin import AdminService
from qr_attendance.config import Settings
from qr_attendance.db import create_db_engine, create_session_factory, init_schema
from qr_attendance.security import AttemptLimiter
from qr_attendance.service import AttendanceService

PEPPER = "p" * 40


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class FakeMonotonic:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def session_factory():
    engine = create_db_engine("sqlite://")
    init_schema(engine)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 12, 14, 8, 0, 0))


@pytest.fixture
def monotonic() -> FakeMonotonic:
    return FakeMonotonic()


@pytest.fixture
def limiter(monotonic: FakeMonotonic) -> AttemptLimiter:
    return AttemptLimiter(max_failures=3, window_seconds=60, clock=monotonic)


@pytest.fixture
def admin(session_factory, clock) -> AdminService:
    return AdminService(session_factory, PEPPER, clock=clock)


@pytest.fixture
def service(session_factory, limiter, clock) -> AttendanceService:
    return AttendanceService(
        session_factory, PEPPER, limiter, duplicate_window_seconds=10, clock=clock
    )


@pytest.fixture
def staff(admin: AdminService) -> dict[str, int]:
    admin.create_department("Software")
    admin.create_department("Avionics")
    return {
        "ayse": admin.create_employee("Ayse Yilmaz", "Software", "1111"),
        "mehmet": admin.create_employee("Mehmet Demir", "Avionics", "2222"),
    }


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite://",
        pin_pepper=PEPPER,
        qr_secret="q" * 40,
        flask_secret_key="f" * 40,
        public_base_url="https://attendance.example.com",
        secure_cookies=False,
    )

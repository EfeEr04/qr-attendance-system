from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import func, select

from qr_attendance.db import SessionFactory
from qr_attendance.models import AttendanceEvent, Department, Employee, EventSource, EventType
from qr_attendance.security import (
    AttemptLimiter,
    InvalidPinFormatError,
    hash_pin,
    validate_pin_format,
)
from qr_attendance.timeutil import utc_now

logger = logging.getLogger(__name__)


class Outcome(StrEnum):
    RECORDED = "recorded"
    DUPLICATE = "duplicate"
    UNKNOWN_PIN = "unknown_pin"
    INVALID_PIN_FORMAT = "invalid_pin_format"
    LOCKED_OUT = "locked_out"


@dataclass(frozen=True)
class AttendanceResult:
    outcome: Outcome
    employee_name: str | None = None
    event_type: EventType | None = None
    occurred_at: datetime | None = None
    retry_after: int = 0


@dataclass(frozen=True)
class PresenceRow:
    employee_id: int
    full_name: str
    department: str
    since: datetime


@dataclass(frozen=True)
class ActivityRow:
    full_name: str
    department: str
    event_type: EventType
    source: EventSource
    occurred_at: datetime


class AttendanceService:
    def __init__(
        self,
        session_factory: SessionFactory,
        pin_pepper: str,
        limiter: AttemptLimiter,
        duplicate_window_seconds: int = 10,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._session_factory = session_factory
        self._pin_pepper = pin_pepper
        self._limiter = limiter
        self._duplicate_window = duplicate_window_seconds
        self._clock = clock

    def register(self, pin: str, source: EventSource, client_key: str) -> AttendanceResult:
        if self._limiter.is_locked(client_key):
            logger.warning("Rejected attempt from locked client %s", client_key)
            return AttendanceResult(
                Outcome.LOCKED_OUT, retry_after=self._limiter.retry_after(client_key)
            )
        try:
            validate_pin_format(pin)
        except InvalidPinFormatError:
            self._limiter.record_failure(client_key)
            return AttendanceResult(Outcome.INVALID_PIN_FORMAT)

        pin_hash = hash_pin(pin, self._pin_pepper)
        with self._session_factory() as session, session.begin():
            employee = session.scalar(
                select(Employee)
                .where(Employee.pin_hash == pin_hash, Employee.is_active.is_(True))
                .with_for_update()
            )
            if employee is None:
                self._limiter.record_failure(client_key)
                logger.warning("Unknown PIN from %s", client_key)
                return AttendanceResult(Outcome.UNKNOWN_PIN)
            self._limiter.reset(client_key)

            now = self._clock()
            last = session.scalar(
                select(AttendanceEvent)
                .where(AttendanceEvent.employee_id == employee.id)
                .order_by(AttendanceEvent.occurred_at.desc(), AttendanceEvent.id.desc())
                .limit(1)
            )
            if (
                last is not None
                and (now - last.occurred_at).total_seconds() < self._duplicate_window
            ):
                return AttendanceResult(
                    Outcome.DUPLICATE,
                    employee_name=employee.full_name,
                    event_type=last.event_type,
                    occurred_at=last.occurred_at,
                )

            event_type = (
                EventType.OUT
                if last is not None and last.event_type is EventType.IN
                else EventType.IN
            )
            session.add(
                AttendanceEvent(
                    employee_id=employee.id,
                    event_type=event_type,
                    source=source,
                    occurred_at=now,
                )
            )
            name = employee.full_name

        logger.info("Recorded %s for employee %s via %s", event_type, name, source)
        return AttendanceResult(
            Outcome.RECORDED, employee_name=name, event_type=event_type, occurred_at=now
        )

    def presence(self) -> list[PresenceRow]:
        ranked = select(
            AttendanceEvent.employee_id,
            AttendanceEvent.event_type,
            AttendanceEvent.occurred_at,
            func.row_number()
            .over(
                partition_by=AttendanceEvent.employee_id,
                order_by=(AttendanceEvent.occurred_at.desc(), AttendanceEvent.id.desc()),
            )
            .label("position"),
        ).subquery()
        statement = (
            select(Employee.id, Employee.full_name, Department.name, ranked.c.occurred_at)
            .join(ranked, ranked.c.employee_id == Employee.id)
            .join(Department, Department.id == Employee.department_id)
            .where(
                ranked.c.position == 1,
                ranked.c.event_type == EventType.IN,
                Employee.is_active.is_(True),
            )
            .order_by(ranked.c.occurred_at.desc())
        )
        with self._session_factory() as session:
            return [
                PresenceRow(employee_id=row[0], full_name=row[1], department=row[2], since=row[3])
                for row in session.execute(statement)
            ]

    def recent_activity(self, limit: int = 100) -> list[ActivityRow]:
        statement = (
            select(
                Employee.full_name,
                Department.name,
                AttendanceEvent.event_type,
                AttendanceEvent.source,
                AttendanceEvent.occurred_at,
            )
            .join(Employee, Employee.id == AttendanceEvent.employee_id)
            .join(Department, Department.id == Employee.department_id)
            .order_by(AttendanceEvent.occurred_at.desc(), AttendanceEvent.id.desc())
            .limit(limit)
        )
        with self._session_factory() as session:
            return [ActivityRow(*row) for row in session.execute(statement)]

    def departments(self) -> list[str]:
        with self._session_factory() as session:
            return list(session.scalars(select(Department.name).order_by(Department.name)))

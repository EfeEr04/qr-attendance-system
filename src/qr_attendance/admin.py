from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from qr_attendance.db import SessionFactory
from qr_attendance.models import Department, Employee
from qr_attendance.security import InvalidPinFormatError, hash_pin, validate_pin_format
from qr_attendance.timeutil import utc_now


class AdminError(ValueError):
    pass


@dataclass(frozen=True)
class EmployeeInfo:
    id: int
    full_name: str
    department: str
    is_active: bool
    created_at: datetime


def _clean_name(value: str, label: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise AdminError(f"{label} must not be empty")
    return cleaned


class AdminService:
    def __init__(
        self,
        session_factory: SessionFactory,
        pin_pepper: str,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._session_factory = session_factory
        self._pin_pepper = pin_pepper
        self._clock = clock

    def create_department(self, name: str) -> int:
        name = _clean_name(name, "Department name")
        with self._session_factory() as session, session.begin():
            if session.scalar(select(Department.id).where(Department.name == name)) is not None:
                raise AdminError(f"Department {name!r} already exists")
            department = Department(name=name)
            session.add(department)
            session.flush()
            return department.id

    def create_employee(self, full_name: str, department: str, pin: str) -> int:
        full_name = _clean_name(full_name, "Full name")
        pin_hash = self._hash_valid_pin(pin)
        with self._session_factory() as session, session.begin():
            department_id = session.scalar(
                select(Department.id).where(Department.name == department.strip())
            )
            if department_id is None:
                raise AdminError(f"Department {department!r} does not exist")
            self._ensure_pin_free(session, pin_hash)
            employee = Employee(
                full_name=full_name,
                department_id=department_id,
                pin_hash=pin_hash,
                is_active=True,
                created_at=self._clock(),
            )
            session.add(employee)
            session.flush()
            return employee.id

    def list_employees(self) -> list[EmployeeInfo]:
        with self._session_factory() as session:
            employees = session.scalars(select(Employee).order_by(Employee.full_name))
            return [
                EmployeeInfo(e.id, e.full_name, e.department.name, e.is_active, e.created_at)
                for e in employees
            ]

    def set_active(self, employee_id: int, active: bool) -> None:
        with self._session_factory() as session, session.begin():
            self._get_employee(session, employee_id).is_active = active

    def reset_pin(self, employee_id: int, pin: str) -> None:
        pin_hash = self._hash_valid_pin(pin)
        with self._session_factory() as session, session.begin():
            employee = self._get_employee(session, employee_id)
            self._ensure_pin_free(session, pin_hash, exclude_id=employee_id)
            employee.pin_hash = pin_hash

    def _hash_valid_pin(self, pin: str) -> str:
        try:
            validate_pin_format(pin)
        except InvalidPinFormatError as exc:
            raise AdminError(str(exc)) from exc
        return hash_pin(pin, self._pin_pepper)

    @staticmethod
    def _get_employee(session: Session, employee_id: int) -> Employee:
        employee = session.get(Employee, employee_id)
        if employee is None:
            raise AdminError(f"Employee #{employee_id} does not exist")
        return employee

    @staticmethod
    def _ensure_pin_free(session: Session, pin_hash: str, exclude_id: int | None = None) -> None:
        owner = session.scalar(select(Employee.id).where(Employee.pin_hash == pin_hash))
        if owner is not None and owner != exclude_id:
            raise AdminError("This PIN is already assigned to another employee")

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Unicode
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class EventType(StrEnum):
    IN = "IN"
    OUT = "OUT"


class EventSource(StrEnum):
    WEB = "WEB"
    TERMINAL = "TERMINAL"


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Unicode(80), unique=True)


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(Unicode(120))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), index=True)
    pin_hash: Mapped[str] = mapped_column(String(64), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)

    department: Mapped[Department] = relationship(lazy="joined")


class AttendanceEvent(Base):
    __tablename__ = "attendance_events"
    __table_args__ = (Index("ix_attendance_employee_time", "employee_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    event_type: Mapped[EventType] = mapped_column(Enum(EventType, native_enum=False, length=3))
    source: Mapped[EventSource] = mapped_column(Enum(EventSource, native_enum=False, length=10))
    occurred_at: Mapped[datetime] = mapped_column(DateTime, index=True)

    employee: Mapped[Employee] = relationship(lazy="joined")

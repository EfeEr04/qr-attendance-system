from __future__ import annotations

import argparse
import getpass
import secrets
import sys

from qr_attendance.admin import AdminError, AdminService
from qr_attendance.bootstrap import build_session_factory, configure_logging
from qr_attendance.config import ConfigError, Settings
from qr_attendance.db import create_db_engine, init_schema
from qr_attendance.timeutil import format_local_time


def _read_pin(value: str | None) -> str:
    if value:
        return value
    pin = getpass.getpass("PIN: ")
    if pin != getpass.getpass("Repeat PIN: "):
        raise AdminError("PINs do not match")
    return pin


def _admin(settings: Settings) -> AdminService:
    settings.require("database_url", "pin_pepper")
    return AdminService(build_session_factory(settings), settings.pin_pepper)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qr-attendance-admin", description="Manage the attendance database."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init-db", help="Create the database tables if they do not exist.")
    commands.add_parser("generate-secret", help="Print a random secret for the .env file.")

    department = commands.add_parser("add-department", help="Create a department.")
    department.add_argument("name")

    employee = commands.add_parser("add-employee", help="Create an employee.")
    employee.add_argument("--name", required=True)
    employee.add_argument("--department", required=True)
    employee.add_argument("--pin", help="PIN (prompted securely when omitted).")

    commands.add_parser("list-employees", help="List all employees.")

    for name, text in (("deactivate", "Deactivate"), ("activate", "Activate")):
        toggle = commands.add_parser(name, help=f"{text} an employee.")
        toggle.add_argument("employee_id", type=int)

    reset = commands.add_parser("reset-pin", help="Assign a new PIN to an employee.")
    reset.add_argument("employee_id", type=int)
    reset.add_argument("--pin", help="PIN (prompted securely when omitted).")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "generate-secret":
        print(secrets.token_urlsafe(48))
        return 0

    settings = Settings.from_env()
    if args.command == "init-db":
        settings.require("database_url")
        init_schema(create_db_engine(settings.database_url))
        print("Database schema is ready.")
        return 0

    admin = _admin(settings)
    if args.command == "add-department":
        print(f"Department #{admin.create_department(args.name)} created.")
    elif args.command == "add-employee":
        employee_id = admin.create_employee(args.name, args.department, _read_pin(args.pin))
        print(f"Employee #{employee_id} created.")
    elif args.command == "list-employees":
        for e in admin.list_employees():
            state = "active" if e.is_active else "inactive"
            created = format_local_time(e.created_at)
            print(f"#{e.id:<5} {e.full_name:<30} {e.department:<20} {state:<9} {created}")
    elif args.command in {"activate", "deactivate"}:
        admin.set_active(args.employee_id, args.command == "activate")
        print(f"Employee #{args.employee_id} {args.command}d.")
    elif args.command == "reset-pin":
        admin.reset_pin(args.employee_id, _read_pin(args.pin))
        print(f"PIN of employee #{args.employee_id} updated.")
    return 0


def main() -> None:
    configure_logging()
    try:
        sys.exit(run())
    except (AdminError, ConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)

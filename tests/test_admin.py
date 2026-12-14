import pytest

from qr_attendance.admin import AdminError
from qr_attendance.models import EventSource
from qr_attendance.service import Outcome


def test_department_names_are_unique_and_normalised(admin):
    admin.create_department("  Human   Resources ")
    with pytest.raises(AdminError):
        admin.create_department("Human Resources")
    with pytest.raises(AdminError):
        admin.create_department("   ")


def test_employee_requires_existing_department(admin):
    with pytest.raises(AdminError, match="does not exist"):
        admin.create_employee("Ali Veli", "Unknown", "1234")


def test_pins_must_be_unique_and_well_formed(admin, staff):
    with pytest.raises(AdminError, match="already assigned"):
        admin.create_employee("Ali Veli", "Software", "1111")
    with pytest.raises(AdminError, match="digits"):
        admin.create_employee("Ali Veli", "Software", "12ab")


def test_list_employees_reports_status(admin, staff):
    admin.set_active(staff["mehmet"], False)
    employees = {e.full_name: e for e in admin.list_employees()}
    assert employees["Ayse Yilmaz"].is_active
    assert employees["Ayse Yilmaz"].department == "Software"
    assert not employees["Mehmet Demir"].is_active


def test_reset_pin_replaces_old_pin(admin, service, staff):
    admin.reset_pin(staff["ayse"], "4321")
    assert service.register("1111", EventSource.WEB, "ip").outcome is Outcome.UNKNOWN_PIN
    assert service.register("4321", EventSource.WEB, "ip").outcome is Outcome.RECORDED


def test_reset_pin_rejects_pin_of_other_employee_but_allows_own(admin, staff):
    with pytest.raises(AdminError):
        admin.reset_pin(staff["ayse"], "2222")
    admin.reset_pin(staff["ayse"], "1111")


def test_unknown_employee_id_is_reported(admin):
    with pytest.raises(AdminError, match="#42"):
        admin.set_active(42, False)

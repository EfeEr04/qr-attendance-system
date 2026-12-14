from qr_attendance.models import EventSource, EventType
from qr_attendance.service import Outcome


def test_first_scan_checks_in_and_second_checks_out(service, staff, clock):
    first = service.register("1111", EventSource.WEB, "ip-1")
    assert first.outcome is Outcome.RECORDED
    assert first.event_type is EventType.IN
    assert first.employee_name == "Ayse Yilmaz"

    clock.advance(3600)
    second = service.register("1111", EventSource.TERMINAL, "ip-1")
    assert second.outcome is Outcome.RECORDED
    assert second.event_type is EventType.OUT

    clock.advance(60)
    assert service.register("1111", EventSource.WEB, "ip-1").event_type is EventType.IN


def test_repeated_scan_within_window_is_reported_as_duplicate(service, staff, clock):
    service.register("1111", EventSource.WEB, "ip-1")
    clock.advance(5)
    result = service.register("1111", EventSource.WEB, "ip-1")
    assert result.outcome is Outcome.DUPLICATE
    assert result.event_type is EventType.IN
    assert len(service.recent_activity()) == 1


def test_unknown_and_malformed_pins_count_towards_lockout(service, staff):
    assert service.register("9999", EventSource.WEB, "ip-1").outcome is Outcome.UNKNOWN_PIN
    assert service.register("12", EventSource.WEB, "ip-1").outcome is Outcome.INVALID_PIN_FORMAT
    assert service.register("8888", EventSource.WEB, "ip-1").outcome is Outcome.UNKNOWN_PIN

    locked = service.register("1111", EventSource.WEB, "ip-1")
    assert locked.outcome is Outcome.LOCKED_OUT
    assert locked.retry_after > 0
    assert service.register("1111", EventSource.WEB, "ip-2").outcome is Outcome.RECORDED


def test_lockout_expires(service, staff, monotonic):
    for _ in range(3):
        service.register("9999", EventSource.WEB, "ip-1")
    assert service.register("1111", EventSource.WEB, "ip-1").outcome is Outcome.LOCKED_OUT
    monotonic.now += 61
    assert service.register("1111", EventSource.WEB, "ip-1").outcome is Outcome.RECORDED


def test_inactive_employee_cannot_register(service, admin, staff):
    admin.set_active(staff["ayse"], False)
    assert service.register("1111", EventSource.WEB, "ip-1").outcome is Outcome.UNKNOWN_PIN


def test_presence_lists_only_employees_whose_last_event_is_in(service, staff, clock):
    service.register("1111", EventSource.WEB, "ip")
    clock.advance(60)
    service.register("2222", EventSource.WEB, "ip")
    clock.advance(60)
    service.register("1111", EventSource.WEB, "ip")

    presence = service.presence()
    assert [row.full_name for row in presence] == ["Mehmet Demir"]
    assert presence[0].department == "Avionics"


def test_presence_is_ordered_newest_first(service, staff, clock):
    service.register("1111", EventSource.WEB, "ip")
    clock.advance(60)
    service.register("2222", EventSource.WEB, "ip")
    assert [row.full_name for row in service.presence()] == ["Mehmet Demir", "Ayse Yilmaz"]


def test_recent_activity_returns_newest_first_with_details(service, staff, clock):
    service.register("1111", EventSource.WEB, "ip")
    clock.advance(60)
    service.register("1111", EventSource.TERMINAL, "ip")

    activity = service.recent_activity()
    assert [(row.event_type, row.source) for row in activity] == [
        (EventType.OUT, EventSource.TERMINAL),
        (EventType.IN, EventSource.WEB),
    ]
    assert service.recent_activity(limit=1)[0].event_type is EventType.OUT


def test_departments_are_sorted(service, staff):
    assert service.departments() == ["Avionics", "Software"]

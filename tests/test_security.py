import pytest

from qr_attendance.security import (
    AttemptLimiter,
    InvalidPinFormatError,
    RotatingToken,
    hash_pin,
    validate_pin_format,
)


@pytest.mark.parametrize("pin", ["1234", "12345678", "0000"])
def test_valid_pins_are_accepted(pin):
    assert validate_pin_format(pin) == pin


@pytest.mark.parametrize("pin", ["", "123", "123456789", "12a4", " 1234", "²²²²"])
def test_invalid_pins_are_rejected(pin):
    with pytest.raises(InvalidPinFormatError):
        validate_pin_format(pin)


def test_pin_hash_is_deterministic_and_depends_on_pepper():
    assert hash_pin("1234", "a" * 32) == hash_pin("1234", "a" * 32)
    assert hash_pin("1234", "a" * 32) != hash_pin("1234", "b" * 32)
    assert hash_pin("1234", "a" * 32) != hash_pin("1235", "a" * 32)


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_rotating_token_accepts_current_and_previous_step_only():
    clock = Clock(1_000_000.0)
    token = RotatingToken("s" * 32, step_seconds=30, clock=clock)
    issued = token.current()

    assert token.verify(issued)
    clock.now += 30
    assert token.verify(issued)
    clock.now += 30
    assert not token.verify(issued)


def test_rotating_token_changes_every_step_and_rejects_tampering():
    clock = Clock(1_000_000.0)
    token = RotatingToken("s" * 32, step_seconds=30, clock=clock)
    first = token.current()
    clock.now += 30
    assert token.current() != first
    assert not token.verify("")
    assert not token.verify(first[:-1] + ("A" if first[-1] != "A" else "B"))
    assert not RotatingToken("t" * 32, 30, clock).verify(token.current())


def test_seconds_remaining_counts_down_within_step():
    clock = Clock(900.0)
    token = RotatingToken("s" * 32, step_seconds=30, clock=clock)
    assert token.seconds_remaining() == 30
    clock.now += 12
    assert token.seconds_remaining() == 18


def test_limiter_locks_after_max_failures_and_unlocks_after_window():
    clock = Clock(0.0)
    limiter = AttemptLimiter(max_failures=3, window_seconds=60, clock=clock)
    for _ in range(3):
        assert not limiter.is_locked("ip")
        limiter.record_failure("ip")
    assert limiter.is_locked("ip")
    assert limiter.retry_after("ip") == 60
    assert not limiter.is_locked("other")

    clock.now += 60
    assert not limiter.is_locked("ip")
    assert limiter.retry_after("ip") == 0


def test_limiter_reset_clears_failures():
    limiter = AttemptLimiter(max_failures=1, window_seconds=60, clock=Clock(0.0))
    limiter.record_failure("ip")
    assert limiter.is_locked("ip")
    limiter.reset("ip")
    assert not limiter.is_locked("ip")

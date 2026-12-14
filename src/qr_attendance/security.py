from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import time
from collections import deque
from collections.abc import Callable
from threading import Lock

PIN_MIN_LENGTH = 4
PIN_MAX_LENGTH = 8


class InvalidPinFormatError(ValueError):
    pass


def validate_pin_format(pin: str) -> str:
    if not (PIN_MIN_LENGTH <= len(pin) <= PIN_MAX_LENGTH and pin.isascii() and pin.isdigit()):
        raise InvalidPinFormatError(f"PIN must be {PIN_MIN_LENGTH} to {PIN_MAX_LENGTH} digits")
    return pin


def hash_pin(pin: str, pepper: str) -> str:
    return hmac.new(pepper.encode(), pin.encode(), hashlib.sha256).hexdigest()


class RotatingToken:
    def __init__(
        self,
        secret: str,
        step_seconds: int = 30,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if step_seconds <= 0:
            raise ValueError("step_seconds must be positive")
        self._key = secret.encode()
        self.step_seconds = step_seconds
        self._clock = clock

    def counter(self) -> int:
        return int(self._clock() // self.step_seconds)

    def token_for(self, counter: int) -> str:
        digest = hmac.new(self._key, struct.pack(">Q", counter), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest[:12]).decode()

    def current(self) -> str:
        return self.token_for(self.counter())

    def seconds_remaining(self) -> float:
        return self.step_seconds - (self._clock() % self.step_seconds)

    def verify(self, token: str, tolerance_steps: int = 1) -> bool:
        if not token:
            return False
        counter = self.counter()
        candidate = token.encode()
        matched = False
        for offset in range(tolerance_steps + 1):
            expected = self.token_for(counter - offset).encode()
            matched |= hmac.compare_digest(candidate, expected)
        return matched


class AttemptLimiter:
    def __init__(
        self,
        max_failures: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_failures = max_failures
        self._window = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> deque[float] | None:
        failures = self._failures.get(key)
        if failures is None:
            return None
        while failures and now - failures[0] >= self._window:
            failures.popleft()
        if not failures:
            del self._failures[key]
            return None
        return failures

    def is_locked(self, key: str) -> bool:
        with self._lock:
            failures = self._prune(key, self._clock())
            return failures is not None and len(failures) >= self._max_failures

    def retry_after(self, key: str) -> int:
        with self._lock:
            now = self._clock()
            failures = self._prune(key, now)
            if failures is None or len(failures) < self._max_failures:
                return 0
            oldest_relevant = failures[len(failures) - self._max_failures]
            return max(1, int(oldest_relevant + self._window - now + 0.999))

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            self._prune(key, now)
            self._failures.setdefault(key, deque()).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

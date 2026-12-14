from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import find_dotenv, load_dotenv

MIN_SECRET_LENGTH = 32

ENV_NAMES = {
    "database_url": "DATABASE_URL",
    "pin_pepper": "PIN_PEPPER",
    "qr_secret": "QR_SECRET",
    "flask_secret_key": "FLASK_SECRET_KEY",
    "public_base_url": "PUBLIC_BASE_URL",
}
SECRET_FIELDS = frozenset({"pin_pepper", "qr_secret", "flask_secret_key"})


class ConfigError(RuntimeError):
    pass


def _get(name: str) -> str:
    return os.environ.get(name, "").strip()


def _get_int(name: str, default: int, minimum: int) -> int:
    raw = _get(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be at least {minimum}, got {value}")
    return value


def _get_bool(name: str, default: bool) -> bool:
    raw = _get(name).lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be true or false, got {raw!r}")


@dataclass(frozen=True)
class Settings:
    database_url: str = ""
    pin_pepper: str = ""
    qr_secret: str = ""
    flask_secret_key: str = ""
    public_base_url: str = ""
    qr_step_seconds: int = 30
    checkin_window_seconds: int = 120
    duplicate_scan_seconds: int = 10
    max_failed_attempts: int = 10
    failed_attempt_window_seconds: int = 300
    trusted_proxy_count: int = 0
    secure_cookies: bool = True
    web_host: str = "0.0.0.0"
    web_port: int = 8000

    @classmethod
    def from_env(cls, load_dotenv_file: bool = True) -> Settings:
        if load_dotenv_file:
            load_dotenv(find_dotenv(usecwd=True))
        return cls(
            database_url=_get("DATABASE_URL"),
            pin_pepper=_get("PIN_PEPPER"),
            qr_secret=_get("QR_SECRET"),
            flask_secret_key=_get("FLASK_SECRET_KEY"),
            public_base_url=_get("PUBLIC_BASE_URL").rstrip("/"),
            qr_step_seconds=_get_int("QR_STEP_SECONDS", 30, minimum=10),
            checkin_window_seconds=_get_int("CHECKIN_WINDOW_SECONDS", 120, minimum=30),
            duplicate_scan_seconds=_get_int("DUPLICATE_SCAN_SECONDS", 10, minimum=0),
            max_failed_attempts=_get_int("MAX_FAILED_ATTEMPTS", 10, minimum=1),
            failed_attempt_window_seconds=_get_int("FAILED_ATTEMPT_WINDOW_SECONDS", 300, minimum=1),
            trusted_proxy_count=_get_int("TRUSTED_PROXY_COUNT", 0, minimum=0),
            secure_cookies=_get_bool("SECURE_COOKIES", True),
            web_host=_get("WEB_HOST") or "0.0.0.0",
            web_port=_get_int("WEB_PORT", 8000, minimum=1),
        )

    def require(self, *fields: str) -> Settings:
        missing = [ENV_NAMES[name] for name in fields if not getattr(self, name)]
        if missing:
            raise ConfigError("Missing required environment variables: " + ", ".join(missing))
        weak = [
            ENV_NAMES[name]
            for name in fields
            if name in SECRET_FIELDS and len(getattr(self, name)) < MIN_SECRET_LENGTH
        ]
        if weak:
            raise ConfigError(
                f"These secrets must be at least {MIN_SECRET_LENGTH} characters long: "
                + ", ".join(weak)
            )
        if "public_base_url" in fields and not self.public_base_url.startswith(
            ("https://", "http://")
        ):
            raise ConfigError("PUBLIC_BASE_URL must start with https:// or http://")
        return self

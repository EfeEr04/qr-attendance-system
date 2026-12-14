import pytest

from qr_attendance.config import ConfigError, Settings
from qr_attendance.qr import checkin_url, qr_matrix


def test_require_reports_missing_variables():
    with pytest.raises(ConfigError, match="DATABASE_URL, PIN_PEPPER"):
        Settings().require("database_url", "pin_pepper")


def test_require_rejects_short_secrets():
    with pytest.raises(ConfigError, match="QR_SECRET"):
        Settings(qr_secret="short").require("qr_secret")


def test_require_validates_public_url():
    with pytest.raises(ConfigError, match="PUBLIC_BASE_URL"):
        Settings(public_base_url="attendance.example.com").require("public_base_url")


def test_from_env_reads_and_validates_values(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.com/")
    monkeypatch.setenv("QR_STEP_SECONDS", "45")
    monkeypatch.setenv("SECURE_COOKIES", "false")
    settings = Settings.from_env(load_dotenv_file=False)
    assert settings.public_base_url == "https://example.com"
    assert settings.qr_step_seconds == 45
    assert settings.secure_cookies is False

    monkeypatch.setenv("QR_STEP_SECONDS", "5")
    with pytest.raises(ConfigError, match="QR_STEP_SECONDS"):
        Settings.from_env(load_dotenv_file=False)

    monkeypatch.setenv("QR_STEP_SECONDS", "abc")
    with pytest.raises(ConfigError, match="integer"):
        Settings.from_env(load_dotenv_file=False)


def test_checkin_url_encodes_token():
    url = checkin_url("https://example.com/", "a+b/c=")
    assert url == "https://example.com/c?t=a%2Bb%2Fc%3D"


def test_qr_matrix_is_square_and_contains_dark_modules():
    matrix = qr_matrix("https://example.com/c?t=abc")
    assert len(matrix) == len(matrix[0])
    assert any(any(row) for row in matrix)

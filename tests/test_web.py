from __future__ import annotations

import re

import pytest

from qr_attendance.security import RotatingToken
from qr_attendance.web.app import create_app


class WallClock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def wall() -> WallClock:
    return WallClock()


@pytest.fixture
def token(settings, wall) -> RotatingToken:
    return RotatingToken(settings.qr_secret, settings.qr_step_seconds, clock=wall)


@pytest.fixture
def client(settings, service, token, wall, staff):
    app = create_app(settings, service, token, clock=wall)
    app.testing = True
    return app.test_client()


def scan(client, token: RotatingToken) -> str:
    response = client.get(f"/c?t={token.current()}")
    assert response.status_code == 303
    assert response.headers["Location"].endswith("/checkin")
    form = client.get("/checkin")
    assert form.status_code == 200
    return re.search(r'name="nonce" value="([^"]+)"', form.get_data(as_text=True)).group(1)


def test_health_endpoint(client):
    assert client.get("/healthz").get_json() == {"status": "ok"}


def test_invalid_or_missing_token_is_rejected(client):
    assert client.get("/c?t=forged").status_code == 403
    assert client.get("/c").status_code == 403
    assert client.get("/checkin").status_code == 403


def test_full_check_in_and_out_flow(client, token, clock):
    nonce = scan(client, token)
    response = client.post("/checkin", data={"nonce": nonce, "pin": "1111"})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Welcome, Ayse Yilmaz" in body

    clock.advance(3600)
    nonce = scan(client, token)
    response = client.post("/checkin", data={"nonce": nonce, "pin": "1111"})
    assert "Goodbye, Ayse Yilmaz" in response.get_data(as_text=True)


def test_nonce_is_single_use(client, token):
    nonce = scan(client, token)
    assert client.post("/checkin", data={"nonce": nonce, "pin": "1111"}).status_code == 200
    assert client.post("/checkin", data={"nonce": nonce, "pin": "2222"}).status_code == 403


def test_post_without_scan_is_rejected(client):
    assert client.post("/checkin", data={"nonce": "x", "pin": "1111"}).status_code == 403


def test_wrong_nonce_is_rejected(client, token):
    scan(client, token)
    assert client.post("/checkin", data={"nonce": "other", "pin": "1111"}).status_code == 403


def test_check_in_window_expires(client, token, wall, settings):
    nonce = scan(client, token)
    wall.now += settings.checkin_window_seconds + 1
    assert client.post("/checkin", data={"nonce": nonce, "pin": "1111"}).status_code == 403


def test_expired_qr_token_is_rejected(client, token, wall):
    old = token.current()
    wall.now += token.step_seconds * 2
    assert client.get(f"/c?t={old}").status_code == 403


def test_wrong_pin_allows_retry_with_same_scan(client, token):
    nonce = scan(client, token)
    response = client.post("/checkin", data={"nonce": nonce, "pin": "0000"})
    assert response.status_code == 401
    assert "Invalid PIN" in response.get_data(as_text=True)
    assert client.post("/checkin", data={"nonce": nonce, "pin": "2222"}).status_code == 200


def test_too_many_failures_lock_the_client(client, token):
    nonce = scan(client, token)
    for _ in range(3):
        client.post("/checkin", data={"nonce": nonce, "pin": "0000"})
    response = client.post("/checkin", data={"nonce": nonce, "pin": "1111"})
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_duplicate_scan_is_reported(client, token):
    client.post("/checkin", data={"nonce": scan(client, token), "pin": "1111"})
    response = client.post("/checkin", data={"nonce": scan(client, token), "pin": "1111"})
    assert "Already recorded" in response.get_data(as_text=True)


def test_security_headers_are_set(client):
    headers = client.get("/").headers
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"


def test_employee_names_are_html_escaped(admin, client, token):
    admin.create_employee("<script>x</script>", "Software", "5555")
    response = client.post("/checkin", data={"nonce": scan(client, token), "pin": "5555"})
    body = response.get_data(as_text=True)
    assert "<script>x</script>" not in body
    assert "&lt;script&gt;" in body

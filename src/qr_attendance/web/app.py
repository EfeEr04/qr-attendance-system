from __future__ import annotations

import hmac
import secrets
import time
from collections.abc import Callable

from flask import Flask, Response, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from qr_attendance.config import Settings
from qr_attendance.models import EventSource, EventType
from qr_attendance.security import RotatingToken
from qr_attendance.service import AttendanceService, Outcome
from qr_attendance.timeutil import format_local_time

SESSION_KEY = "checkin"

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app(
    settings: Settings,
    service: AttendanceService,
    token: RotatingToken,
    clock: Callable[[], float] = time.time,
) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=settings.flask_secret_key,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.secure_cookies,
        MAX_CONTENT_LENGTH=4096,
    )
    if settings.trusted_proxy_count:
        hops = settings.trusted_proxy_count
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    def page(template: str, status: int = 200, **context) -> tuple[str, int]:
        return render_template(template, **context), status

    def message(title: str, text: str, tone: str, status: int = 200) -> tuple[str, int]:
        return page("message.html", status, title=title, message=text, tone=tone)

    def expired() -> tuple[str, int]:
        session.pop(SESSION_KEY, None)
        return message("QR code expired", "Scan the QR code at the entrance again.", "error", 403)

    def active_nonce() -> str | None:
        data = session.get(SESSION_KEY)
        if not isinstance(data, dict):
            return None
        nonce, issued = data.get("nonce"), data.get("issued")
        if not isinstance(nonce, str) or not isinstance(issued, int | float):
            return None
        if clock() - issued > settings.checkin_window_seconds:
            return None
        return nonce

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/")
    def index() -> tuple[str, int]:
        return message(
            "Attendance",
            "Scan the QR code shown at the entrance to check in or out.",
            "info",
        )

    @app.get("/c")
    def scan():
        if not token.verify(request.args.get("t", "")):
            return expired()
        session[SESSION_KEY] = {"nonce": secrets.token_urlsafe(24), "issued": clock()}
        return redirect(url_for("checkin_form"), code=303)

    @app.get("/checkin")
    def checkin_form() -> tuple[str, int]:
        nonce = active_nonce()
        if nonce is None:
            return expired()
        return page("checkin.html", nonce=nonce)

    @app.post("/checkin")
    def checkin_submit():
        nonce = active_nonce()
        if nonce is None or not hmac.compare_digest(nonce, request.form.get("nonce", "")):
            return expired()

        client_key = f"web:{request.remote_addr or 'unknown'}"
        result = service.register(request.form.get("pin", ""), EventSource.WEB, client_key)

        if result.outcome is Outcome.RECORDED:
            session.pop(SESSION_KEY, None)
            checked_in = result.event_type is EventType.IN
            return message(
                f"{'Welcome' if checked_in else 'Goodbye'}, {result.employee_name}",
                f"You checked {'in' if checked_in else 'out'} at "
                f"{format_local_time(result.occurred_at)}.",
                "success",
            )
        if result.outcome is Outcome.DUPLICATE:
            session.pop(SESSION_KEY, None)
            return message(
                "Already recorded",
                f"{result.employee_name}, your last scan was recorded a few seconds ago.",
                "info",
            )
        if result.outcome is Outcome.LOCKED_OUT:
            session.pop(SESSION_KEY, None)
            body, status = message(
                "Too many attempts",
                f"Try again in {result.retry_after} seconds.",
                "error",
                429,
            )
            return body, status, {"Retry-After": str(result.retry_after)}
        return page("checkin.html", 401, nonce=nonce, error="Invalid PIN. Please try again.")

    return app

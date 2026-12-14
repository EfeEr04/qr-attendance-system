from __future__ import annotations

import logging
import sys

from waitress import serve

from qr_attendance.bootstrap import build_attendance_service, configure_logging
from qr_attendance.config import ConfigError, Settings
from qr_attendance.security import RotatingToken
from qr_attendance.web.app import create_app

logger = logging.getLogger(__name__)


def main() -> None:
    configure_logging()
    try:
        settings = Settings.from_env().require(
            "database_url", "pin_pepper", "qr_secret", "flask_secret_key"
        )
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)

    app = create_app(
        settings,
        build_attendance_service(settings),
        RotatingToken(settings.qr_secret, settings.qr_step_seconds),
    )
    logger.info("Check-in web app listening on %s:%s", settings.web_host, settings.web_port)
    serve(app, host=settings.web_host, port=settings.web_port, threads=8)

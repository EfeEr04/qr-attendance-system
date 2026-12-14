from __future__ import annotations

from urllib.parse import urlencode

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def checkin_url(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/c?{urlencode({'t': token})}"


def qr_matrix(data: str, border: int = 2) -> list[list[bool]]:
    code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=border)
    code.add_data(data)
    code.make(fit=True)
    return code.get_matrix()

# DECISIONS.md

Project decisions for QR Attendance System. Appended, never silently edited.

### P-001: Rebuild of the 2025 prototype
- Date: 2026-12-14
- Status: Accepted
- Context: The 2025 prototype (four scripts: `Patron.py`, `Turnike.py`, `q.py`, `web.py`) worked only on the local network. It deleted all attendance logs whenever the admin panel started, recorded entries only (so the "inside" count was the number of scans), used a static QR code, kept PINs in plain text and had no attempt limit.
- Decision: Rebuild as one tested package that keeps the original idea and stack (PyQt5, Flask, SQL Server) and fixes these defects.
- Consequences: Data model and UI texts changed. Old data is not migrated.

### P-002: Check-in and check-out by toggling
- Date: 2026-12-14
- Status: Accepted
- Options: separate "in" and "out" buttons; toggle based on the last event.
- Decision: Toggle. The first scan records IN, the next OUT. A repeat within `DUPLICATE_SCAN_SECONDS` is ignored.
- Rationale: one action for the employee; no wrong-button errors.

### P-003: Rotating QR token
- Date: 2026-12-14
- Status: Accepted
- Decision: The QR encodes `/c?t=<token>`, where token = HMAC-SHA256(QR_SECRET, time step), cut to 96 bits. The current and the previous step are accepted. A valid scan opens a session with a single-use nonce that is valid for `CHECKIN_WINDOW_SECONDS`.
- Rationale: The kiosk needs no network connection to the server. Saved links stop working within 60 seconds. The nonce also protects against CSRF.

### P-004: Access from other networks
- Date: 2026-12-14
- Status: Accepted
- Options: port forwarding; Cloudflare Tunnel; hosting on a VPS.
- Decision: The app reads `PUBLIC_BASE_URL` and supports reverse proxies (`TRUSTED_PROXY_COUNT`). The documented default is Cloudflare Tunnel, and a VPS also works.
- Rationale: no open ports on the company router; HTTPS included.

### P-005: PIN storage
- Date: 2026-12-14
- Status: Accepted
- Options: plain text; salted slow hash (bcrypt/PBKDF2); keyed hash (HMAC with a server-side pepper).
- Decision: HMAC-SHA256 with `PIN_PEPPER`, with a unique index.
- Rationale: The PIN alone identifies the employee, so the hash must be searchable. With only 10^4 to 10^8 possible PINs, a slow salted hash does not stop offline guessing. Keeping the pepper secret does.
- Consequences: Rotating `PIN_PEPPER` requires resetting all PINs.

### P-006: Database access
- Date: 2026-12-14
- Status: Accepted
- Decision: SQLAlchemy 2 ORM. SQL Server through pyodbc in production, SQLite for tests and local trials. Schema created with `init-db` (`create_all`). No migration tool for v1.
- Consequences: Future schema changes need Alembic or manual scripts.

### P-007: In-memory attempt limiter
- Date: 2026-12-14
- Status: Accepted
- Decision: A sliding-window limiter per client key (IP for web, fixed key for the terminal), kept in process memory.
- Consequences: The web app must run as a single process (Waitress, multiple threads). Documented under limits in the README.

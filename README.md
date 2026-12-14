# QR Attendance System

[![CI](https://github.com/EfeEr04/qr-attendance-system/actions/workflows/ci.yml/badge.svg)](https://github.com/EfeEr04/qr-attendance-system/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Employee check-in / check-out tracking for factories and offices.
An entrance screen shows a QR code that **changes every 30 seconds**. Employees scan it with their
phone and enter a personal PIN. The system records the entry or exit in **Microsoft SQL Server**,
and a live desktop dashboard shows who is inside, per department.

The check-in page is a normal web app, so phones do not have to be on the company Wi-Fi.
Employees can use mobile data, and the dashboard can run in another building.

| Entrance QR kiosk | Desk PIN terminal |
|---|---|
| ![QR kiosk](docs/images/qr-kiosk.png) | ![PIN terminal](docs/images/pin-terminal.png) |

| Dashboard: who is inside | Dashboard: activity log |
|---|---|
| ![Dashboard](docs/images/dashboard.png) | ![Activity](docs/images/dashboard-activity.png) |

## Features

- **Rotating QR code:** each code carries an HMAC token that expires after one or two 30-second
  steps. A saved link or a forwarded photo of the code stops working quickly.
- **Check-in and check-out:** the first scan of an employee records `IN`, the next one `OUT`.
  The "inside" count comes from each employee's latest event, so it is always correct.
- **Duplicate protection:** a second scan within 10 seconds does not toggle the state again.
- **Secure PINs:** PINs are stored as keyed hashes (HMAC-SHA256 with a server-side pepper),
  never in plain text. PINs are unique per employee.
- **Brute-force protection:** a client is locked out after repeated wrong PINs, both in the web
  app and on the desk terminal.
- **Hardened web app:** single-use session nonce (works as CSRF protection), CSP and anti-framing
  headers, `no-referrer` so the token does not leak, secure cookies, reverse-proxy support.
- **Desk PIN terminal:** a PyQt5 kiosk for employees without a smartphone.
- **Live dashboard:** a PyQt5 app with tabs built from the departments in the database, an activity
  log and a connection status. Logs are never deleted when the app starts.
- **Admin CLI:** manage departments, employees and PINs without touching SQL.
- **Tested:** 50 automated tests for the service, the security rules and the full web flow. CI runs
  them on every push.

## Architecture

```mermaid
flowchart LR
    subgraph Entrance
        K[QR kiosk<br/>PyQt5]
        T[PIN terminal<br/>PyQt5]
    end
    P[Employee phone<br/>any network] -- scans --> K
    P -- HTTPS --> TUN[Cloudflare Tunnel<br/>or reverse proxy]
    TUN --> W[Check-in web app<br/>Flask + Waitress]
    W --> DB[(SQL Server)]
    T --> DB
    D[Admin dashboard<br/>PyQt5] --> DB
    A[Admin CLI] --> DB
```

The kiosk and the web app share `QR_SECRET`. The kiosk computes the current token locally, with no
network call. The web app checks it on each scan. More detail in
[docs/architecture.md](docs/architecture.md). Design decisions are in
[DECISIONS.md](DECISIONS.md).

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Microsoft SQL Server (Express is enough) and
  [ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server)
- For access from other networks: a public HTTPS address, for example
  [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
  or a server with a reverse proxy

## Quick start

```bash
git clone https://github.com/EfeEr04/qr-attendance-system.git
cd qr-attendance-system
uv sync --extra desktop
cp .env.example .env
```

Generate the three secrets and paste them into `.env`:

```bash
uv run qr-attendance-admin generate-secret
```

Create an empty database named `AttendanceDB` in SQL Server, then:

```bash
uv run qr-attendance-admin init-db
uv run qr-attendance-admin add-department "Software"
uv run qr-attendance-admin add-employee --name "Ayse Yilmaz" --department "Software"
```

The PIN is asked for twice in the terminal and is never echoed.

Start the components (each in its own terminal, or on separate machines that share the same `.env`
values):

```bash
uv run qr-attendance-web
uv run qr-attendance-kiosk
uv run qr-attendance-terminal
uv run qr-attendance-dashboard
```

### Trying it without SQL Server

Set `DATABASE_URL=sqlite:///attendance.db` in `.env`. Everything works the same. SQLite is meant for
development and tests only.

## Configuration

All settings come from environment variables or a `.env` file in the working directory.

| Variable | Used by | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | web, terminal, dashboard, CLI | none | SQLAlchemy URL, see examples below |
| `PIN_PEPPER` | web, terminal, dashboard, CLI | none | Secret key for PIN hashes (min. 32 chars). Changing it invalidates all PINs |
| `QR_SECRET` | web, kiosk | none | Secret for rotating QR tokens (min. 32 chars) |
| `FLASK_SECRET_KEY` | web | none | Signs session cookies (min. 32 chars) |
| `PUBLIC_BASE_URL` | kiosk | none | Public address of the web app, e.g. `https://attendance.example.com` |
| `QR_STEP_SECONDS` | web, kiosk | `30` | How often the QR code changes |
| `CHECKIN_WINDOW_SECONDS` | web | `120` | Time to enter the PIN after scanning |
| `DUPLICATE_SCAN_SECONDS` | web, terminal | `10` | Repeat scans within this time are ignored |
| `MAX_FAILED_ATTEMPTS` | web, terminal | `10` | Wrong PINs allowed per client and window |
| `FAILED_ATTEMPT_WINDOW_SECONDS` | web, terminal | `300` | Lockout window |
| `TRUSTED_PROXY_COUNT` | web | `0` | Number of reverse proxies in front of the app (1 behind Cloudflare Tunnel) |
| `SECURE_COOKIES` | web | `true` | Set to `false` only for local HTTP testing |
| `WEB_HOST` / `WEB_PORT` | web | `0.0.0.0` / `8000` | Listen address |

`DATABASE_URL` examples:

```text
mssql+pyodbc://localhost\SQLEXPRESS/AttendanceDB?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
mssql+pyodbc://attendance_app:password@db.example.com:1433/AttendanceDB?driver=ODBC+Driver+18+for+SQL+Server
sqlite:///attendance.db
```

The first form uses Windows authentication. Give the application its own SQL login with access to
this database only.

## Access from other networks

The web app listens on port 8000. To reach it from phones on mobile data, publish it on an HTTPS
address. The simplest way with no open ports on the router is a Cloudflare Tunnel:

```bash
cloudflared tunnel --url http://localhost:8000
```

For a permanent setup, create a named tunnel with your own domain. Then set
`PUBLIC_BASE_URL=https://<your-domain>` for the kiosk and `TRUSTED_PROXY_COUNT=1` for the web app.
A VPS with Caddy or Nginx in front of the app works the same way.

## Development

```bash
uv sync --extra desktop
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
```

The tests use an in-memory SQLite database, a fake clock and Flask's test client. They need no SQL
Server and no display.

## Project structure

```text
src/qr_attendance/
├── config.py          settings from environment / .env
├── models.py          SQLAlchemy models: departments, employees, attendance_events
├── db.py              engine and session factory (SQL Server or SQLite)
├── security.py        PIN hashing, rotating QR token, attempt limiter
├── service.py         check-in / check-out rules, presence and activity queries
├── admin.py           department, employee and PIN management
├── cli.py             qr-attendance-admin command
├── qr.py              check-in URL and QR matrix
├── web/               Flask app, templates and styles
└── desktop/           PyQt5 kiosk, PIN terminal and dashboard
tests/                 pytest suite
docs/                  requirements, architecture, screenshots
```

## Security notes and limits

- The rotating code limits remote check-ins but cannot stop someone at the door from sending a live
  photo to a colleague within the time window. Add device binding or a geofence if that matters.
- The attempt limiter is kept in memory per process. Run the web app as a single process, or move
  the limiter to a shared store before scaling out.
- Many employees behind one company IP share one lockout counter. `MAX_FAILED_ATTEMPTS` is kept
  generous for this reason.
- Employees who forget to check out stay "inside" until their next scan. There is no automatic
  checkout at the end of the day.

## License

[MIT](LICENSE)

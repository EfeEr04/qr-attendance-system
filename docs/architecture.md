# Architecture

## Components

| Component | Entry point | Talks to |
|---|---|---|
| Check-in web app | `qr-attendance-web` | SQL Server |
| QR kiosk | `qr-attendance-kiosk` | nothing (computes tokens locally) |
| PIN terminal | `qr-attendance-terminal` | SQL Server |
| Dashboard | `qr-attendance-dashboard` | SQL Server |
| Admin CLI | `qr-attendance-admin` | SQL Server |

All components share one Python package. Business rules live in `service.py` and `admin.py`. The
web app and the desktop apps are thin layers over them.

## Check-in flow

```mermaid
sequenceDiagram
    participant K as QR kiosk
    participant P as Phone
    participant W as Web app
    participant DB as SQL Server
    K->>K: token = HMAC(QR_SECRET, step)
    P->>K: scan QR
    P->>W: GET /c?t=token
    W->>W: verify token (current or previous step)
    W-->>P: 303 to /checkin + session(nonce, issued)
    P->>W: GET /checkin
    W-->>P: PIN form with nonce
    P->>W: POST /checkin (nonce, PIN)
    W->>W: check nonce and window, check lockout
    W->>DB: find employee by HMAC(PIN_PEPPER, PIN) with row lock
    W->>DB: read last event, insert IN or OUT
    W-->>P: "Welcome" / "Goodbye"
```

The token is removed from the address bar by the redirect, and `Referrer-Policy: no-referrer`
keeps it out of other sites' logs.

## Data model

```mermaid
erDiagram
    departments ||--o{ employees : has
    employees ||--o{ attendance_events : records
    departments {
        int id PK
        nvarchar name UK
    }
    employees {
        int id PK
        nvarchar full_name
        int department_id FK
        varchar pin_hash UK
        bit is_active
        datetime created_at
    }
    attendance_events {
        int id PK
        int employee_id FK
        varchar event_type "IN or OUT"
        varchar source "WEB or TERMINAL"
        datetime occurred_at "UTC"
    }
```

Presence is derived, not stored: an employee is inside when their latest event is `IN`. The query
uses `ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY occurred_at DESC)`, which SQL Server and
SQLite both support. An index on `(employee_id, occurred_at)` keeps it fast.

## Concurrency
Registering an attendance event locks the employee row (`SELECT ... WITH (UPDLOCK, ROWLOCK)` on SQL
Server), so two parallel scans by the same employee cannot both record IN.

## Time
Times are stored in UTC and shown in the local time zone of the machine that displays them.

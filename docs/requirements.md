# Requirements

## Goal
Record when employees enter and leave a site, and show who is inside, per department, in real time.

## Users
- Employees: check in and out with a phone (QR + PIN) or at a desk terminal (PIN).
- Administrators: watch presence and activity, and manage departments, employees and PINs.

## Functional requirements
- FR-1: The entrance screen shows a QR code that changes every `QR_STEP_SECONDS`.
- FR-2: Scanning the code opens a web page where the employee enters a 4 to 8 digit PIN.
- FR-3: A valid PIN records IN if the employee is outside and OUT if they are inside.
- FR-4: A repeat scan within `DUPLICATE_SCAN_SECONDS` records nothing.
- FR-5: A desk terminal records attendance with a PIN only.
- FR-6: The dashboard shows employees currently inside, in an "All" tab and one tab per department, the total count and the latest 200 events.
- FR-7: The dashboard shows whether the database is reachable and retries automatically.
- FR-8: An admin CLI creates the schema, departments and employees, lists employees, activates or deactivates them and resets PINs.
- FR-9: The web app works from any network through a public HTTPS address.

## Non-functional requirements
- Security: PINs stored as keyed hashes; lockout after repeated failures; expiring QR tokens; single-use nonces; security headers; no secrets in code.
- Reliability: attendance data is never deleted by the applications; the dashboard survives database outages.
- Maintainability: one package, typed code, ruff lint and format, automated tests in CI.
- Platforms: Windows and Linux for the server parts; Windows for the PyQt5 desktop apps (Linux works too).

## Out of scope
- Payroll, shifts and overtime calculation.
- Automatic checkout at the end of the day.
- Device binding, geofencing and photo capture.
- Multi-site tenancy and role-based admin accounts.

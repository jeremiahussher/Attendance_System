# AttendTrack | University attendance management

## First run on Windows
From the extracted source folder, with Python 3.11+ and a fresh SQLite setup, run these commands once in PowerShell.

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe server.py --demo

Stop the demo server with Ctrl+C before pressing F5. Sample passwords are public. Use fictional data only for the demo.

## Start in VS Code

Open the **Ditabes** folder in VS Code. Join the same trusted Wi-Fi as the phones. Choose **AttendTrack** in Run and Debug and press **F5** (debug) or **Ctrl+F5** (run). With server.py open, **Debug Python File** and **Run Python File** use the same automatic startup. No PowerShell activation script is needed.

In a **new VS Code terminal** you can also run:

    python server.py

Outside VS Code, use `.\.venv\Scripts\python.exe server.py` from the project folder. If VS Code previously saved a different interpreter, use **Python: Select Interpreter** once and choose `.venv\Scripts\python.exe`. The AttendTrack launch configuration selects it explicitly.

With no arguments in classroom mode, AttendTrack opens http://127.0.0.1:5051 once after the homepage responds. It uses the initialized database, prefers an active private Wi-Fi IPv4 address and falls back to Ethernet. Use the printed **Smartphone URL** or scan the professor's QR. Without a suitable Windows adapter, the server stays local and manual attendance remains available. Restart after changing networks. If port 5051 is occupied, stop the previous AttendTrack session in its original terminal with Ctrl+C or use Shift+F5 after completing any open register. No process is stopped automatically.

Automatic classroom mode binds all IPv4 interfaces. Use a trusted network for demonstrations. Use `--skip-init` alone for localhost-only work. Explicit arguments and production mode retain manual network and initialization behavior and do not launch a browser. An existing ATTEND_BASE_URL overrides the generated address on LAN.

## Phase 7 · Database administration

Sign in as an administrator and open Database Management for health checks, protected backup creation, verification and retention previews. Activity Logs supports search and filtering. Settings provides staff password changes and administrator resets. See [Phase 7 implementation and verification](PHASE7_DOCUMENTATION.md), [Recovery guide](RECOVERY_GUIDE.md) and [Maintenance schedule](MAINTENANCE_SCHEDULE.md). Existing installations need no schema migration. Never run demonstration SQL or test scripts on your live database.

## Phase 6 · Analytics and reporting

See [Phase 6 documentation](PHASE6_DOCUMENTATION.md) for the complete formulas, reports, test procedures and research mapping. Dashboard starts with authorized classes. Student Analytics opens individual profiles. Attendance Monitoring flags patterns for manual review. Reports includes period summaries, the class record matrix, individual histories, late arrivals, frequent absentees and risk classifications. Use Apply Filters before exporting. Select Attendance register for historical corrections.

The local Chart.js bundle works offline. Database migration is unnecessary. Configure ATTEND_MIN_SESSIONS, ATTEND_WARNING and ATTEND_HIGH before launch to override the demonstration defaults of 5 records, 10% and 20% absence. These values have no official academic policy status. Run analytics_queries.sql on a MySQL 8.4 reporting database to examine the ten documented SQL examples.

AttendTrack implements the six-table database in *A Web-Based School Attendance Management System for Automated Attendance Recording, Monitoring, and Reporting*. It supports manual registers and professor-supervised QR check-in. A submitted signature is temporary review evidence. Only a professor can create the official register for an assigned class.

## Start on Windows

Use Python 3.11 or newer. In PowerShell, open the project folder. The following two installation commands are only needed for a fresh checkout or a rebuilt environment.

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

### Optional manual classroom configuration

Join the same trusted Wi-Fi on the computer and phones. The following uses the existing initialized SQLite database. Run these commands in a new PowerShell window without MySQL environment variables.

    Set-Location 'C:\Projects\AttendTrack'
    $wifi = (Get-NetIPConfiguration -InterfaceAlias 'Wi-Fi').IPv4Address.IPAddress | Select-Object -First 1
    if (-not $wifi) { throw 'Connect to Wi-Fi or check the adapter name with Get-NetIPConfiguration.' }
    $address = "http://${wifi}:5051"
    Write-Output $address
    .\.venv\Scripts\python.exe .\server.py --skip-init --port 5051 --lan --base-url $address

The professor can open http://127.0.0.1:5051 on this computer. Have a phone open the **Smartphone URL** printed by the server, or use its Camera app to open the projected code directly. Keep PowerShell open. Press Ctrl+C after finalizing or canceling every open activity.

- LAN mode binds all IPv4 interfaces. Use a trusted classroom network and fictional data for HTTP demonstrations. If Windows prompts, allow Python on the appropriate trusted private network only. Client isolation on campus or guest Wi-Fi can block phone access. Try a trusted hotspot if devices cannot reach one another.
- For a different network adapter, use Get-NetIPConfiguration to identify the Wi-Fi IPv4 address. The example command for 192.168.100.129 is below. Replace it if the network changes.

      .\.venv\Scripts\python.exe .\server.py --skip-init --port 5051 --lan --base-url http://192.168.100.129:5051

- With --lan alone the server attempts to select a single private IPv4 address. If multiple addresses are available, specify --base-url. Changing --port also requires changing the port in an explicit classroom URL. The ATTEND_BASE_URL environment variable can supply the origin instead. The app rejects loopback and unspecified addresses. For a reverse proxy, set the student-facing HTTPS origin and omit --lan when the proxy is on this machine.
- Use a device's native Camera app or **Student Attendance → Upload a QR image** when the browser cannot start a camera on HTTP. Live in-browser scanning works in supported secure contexts with camera permission. Images are decoded locally. The web scanner opens the matching check-in path on the current AttendTrack server. Use the same server as the professor.
- QR generation, jsQR 1.4.0 (jsQR.js with jsQR-LICENSE.txt), icons, styles, signature capture and fonts work without an internet connection after installation. Phones still need access to the computer.

### Local manual mode

    .\.venv\Scripts\python.exe .\server.py --skip-init

Open http://127.0.0.1:5051. Without a student-facing address, QR generation is disabled. Manual attendance and reports remain available.

### Fresh installation

On a new empty database only, replace --skip-init with --demo to create the fictional accounts and roster. The application seeds demo data only if Users is empty. Demo credentials remain valid after a restart.

| Demo username | Role | Password |
|---|---|---|
| mgarcia | Professor for IT201 and IT202 | SampleOnly42! |
| areyes | Administrator | SampleOnly42! |
| jcruz | Professor for IT203 | SampleOnly42! |

For a separate installation, set ATTEND_DB to a new SQLite path or select an empty MySQL database. Set ADMIN_PASSWORD to a unique 12–128 character secret with at least three character types and run `.\.venv\Scripts\python.exe server.py --port 5051` once to initialize. The initial administrator is areyes. Staff logins expire on restart even with a persistent SECRET_KEY. Never distribute the database, backups or secrets with the application.

## Defense walkthrough

1. Choose **Staff Login**, sign in as mgarcia and select IT201. The dashboard shows real totals and recent sessions for the selected class and report period. An empty history displays no fabricated attendance.
2. Open **Attendance**, choose 1–120 minutes (default 5), then **Start QR attendance**. Enlarge the QR for projection. Keep the class register private during review.
3. On the phone scan the displayed code. Use 2026-0001, 2026-0002 or 2026-0003 for the original demo IT201 roster. Draw a signature and submit. The professor's open register checks for new entries every three seconds. The phone receives a pending confirmation message.
4. View each signature. Set the late cutoff before opening the QR window. The server suggests Late at or after that many minutes from the original start, even after regeneration. Earlier check-ins suggest Present. Approval applies the suggestion unless a manual selection exists. Rejection clears an automatic suggestion. Manual selections survive the three-second refresh. Manually choose Present, Late or Absent for each student, including students without phones. Duplicate submissions are refused even after regeneration or rejection. The professor can reverse a decision or correct a mark manually.
5. **Close scanning** or let the code expire. Both preserve existing submissions. **Regenerate QR** reopens the same activity with a new URL and preserves the entries. **Cancel activity** discards all temporary submissions. Review can continue after closing or expiry.
6. Use **Mark remaining absent** to fill unmarked rows after explicit confirmation. Pending reviews are excluded. Choose **Finalize Attendance** and verify the totals. An open QR window, unreviewed current submissions, stale register or missing marks prevent confirmation. The database saves the session and all marks in one transaction using the Parañaque City posting date. Finalization and cancellation remove the temporary signatures. Previously saved sessions remain unchanged. Multiple meetings on one date are allowed.
7. For manual recording, select the statuses directly without starting a QR activity. Mark all present is available in manual mode. Use **Reports → Session history** for corrections by the recording professor.
8. Apply inclusive date filters, print the A4 summary, save as PDF or export CSV and Excel files. Present percentage is Present divided by all recorded marks, including Late in the denominator. Absence ranking uses Absent divided by all marks. Apply dates before printing.
9. Use areyes to add accounts and students in Directory, assign a professor to a class and manage enrollment in Class roster. Removing or deactivating students preserves previous attendance. Administrators have read-only attendance reports.

## Temporary data and limits

- Use one Waitress process with threads. Each class has at most one active QR register. A server-side lock guards changes, including duplicate submission checks and confirmation. A random activity key and revision protect against repeated or stale confirmations. Final status changes remain in the browser until saved. Reloading may discard unsaved manual adjustments.
- Temporary signatures, submission times and decisions stay in RAM until confirmation, cancellation or process exit. Closing the browser, signing out and QR expiration leave them available for the assigned professor to resume. A server restart loses all unconfirmed work. Do not run multiple processes or restart during a session.
- Students submit through a limited check-in form. The server checks the active roster, validates the signature image and limits check-in attempts to 30 per minute per source address per code. A handwritten signature and student number cannot independently verify identity or physical presence. Professors should verify attendees in person. No signature is included in reports, CSV, printed output or database records.
- For real student information, deploy through HTTPS with appropriate secure cookies, restricted network access, staff login throttling and privacy controls. Classroom HTTP is unencrypted. Avoid exposing demo credentials or running the demonstration on a public network.

## MySQL 8.4

SQLite uses attendtrack.db by default. For MySQL, create attendance_management_db using utf8mb4. Configure the following environment variables in the launching shell.

| Variable | Value |
|---|---|
| MYSQL_DATABASE | attendance_management_db |
| MYSQL_HOST | localhost or database host |
| MYSQL_PORT | Optional, default 3306 |
| MYSQL_USER | Database account |
| MYSQL_PASSWORD | Database password |
| MYSQL_SOCKET | Optional Unix socket path |

For an empty database use the setup procedure above with an account allowed to create tables and references and insert and read rows. The application applies schema.sql. Switch to a restricted runtime account and use --skip-init for subsequent starts. The runtime account needs SELECT and INSERT on all six tables, UPDATE on Users.is_active, Users.password_hash, Students.is_active and AttendanceLines.status, and DELETE on ClassRoster only. Do not expose the database port to phones.

## Research rules and verification

No schema migration is needed. Users, Students, Classes, ClassRoster, Sessions and AttendanceLines retain their original columns. SQLite adapts key generation and collation during initialization. There is no automatic import from older browser, Firestore or attendance.db records.

| Rule | Enforcement and test coverage |
|---|---|
| BR01 | Primary keys and unique usernames and student numbers. Duplicate creation is tested. |
| BR02 | Each class has a required professor reference. Creation checks for an active professor and permits an empty class. |
| BR03 | Active staff only, salted password hashes and restricted roles. Tests exercise deactivation. |
| BR04 | Class ownership checks on reports, CSV, QR operations, signature views, confirmation and corrections. |
| BR05 | A nonempty roster, authenticated recorder, class and Philippine local date are required for posting. |
| BR06 | One mark per student per session. Duplicate QR submissions and concurrent confirmations are tested. |
| BR07 | Only Present, Late or Absent are accepted. The application rejects invalid and missing marks. |
| BR08 | Header and lines commit together. An invalid final line leaves no partial session and retains the temporary review. |
| BR09 | Inactive students are excluded from new sessions. Historical records remain queryable. |

For isolated SQLite tests run the following without MySQL variables.

    .\.venv\Scripts\python.exe .\test_system.py -v

For MySQL run the same command with MYSQL_DATABASE set to an empty disposable database whose name ends in _test. The suite populates that database. It checks table and column names, authorization, enrollment, history, reports, rollback, QR lifecycle and simultaneous requests.

The optional Chrome smoke test uses a temporary SQLite database, simulated video, QR image upload and mobile emulation. It requires installed Chrome and Playwright. Set ATTEND_TEST_LAN to your computer's Wi-Fi IPv4 address only when intentionally testing LAN access. This briefly opens a demo server on an ephemeral port.

    .\.venv\Scripts\python.exe -m pip install playwright
    .\.venv\Scripts\python.exe .\test_browser.py

## Recovery

Use the online backup manager from the project directory. Configure separate restricted MySQL credentials first when applicable. Keep the matching JSON manifest with every backup. Follow RECOVERY_GUIDE.md to restore to an isolated destination.

    .\.venv\Scripts\python.exe backup_manager.py create
    .\.venv\Scripts\python.exe backup_manager.py history
    .\.venv\Scripts\python.exe backup_manager.py preview --days 30

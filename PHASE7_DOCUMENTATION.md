# AttendTrack · Phase 7 verification report

Polytechnic University of the Philippines  
Parañaque City Campus  
17 December 2026 · Philippine Standard Time

Reference: *A Web-Based School Attendance Management System for Automated Attendance Recording, Monitoring, and Reporting*, FINAL (1).pdf, Phase 4, pages 42–55. The results below distinguish actual tests from operating recommendations.

## 1. Database security architecture

The running server processes pointed to this workspace's server.py with neither MYSQL_DATABASE nor ATTEND_DB set. The default source was attendtrack.db, SQLite 3.50.4. No migration was necessary. Users, Students, Classes, ClassRoster, Sessions and AttendanceLines retain their required columns and relationships. Database administration uses the same Flask staff session and server-side account check as the register. Administrative controls use fixed operations. There is no user-entered SQL, web restore, database upload or backup download endpoint.

The application serves only named static assets. Backups, their manifests and audit files use a private directory outside the project. On this computer the managed SQLite backup inherited full access for the operating account and SYSTEM only. Existing legacy backups in the project were not relocated or deleted. Keep them out of source control and protect the workspace and its cloud sync.

## 2. Permission matrix

| Action | Admin | Professor | Guest / QR student |
|---|---|---|---|
| Home, staff sign-in and scanner | Yes | Yes | Yes |
| Check-in | Valid active token and enrolled number | Same | Same |
| Staff, student, class and enrollment management | Yes | No | No |
| Staff settings and own password change | Yes | Yes | No |
| Reset a different staff account | Yes, with reauthentication and confirmation | No | No |
| Dashboard, profiles, monitoring, reports and exports | Institutional | Assigned classes only | No |
| Start/close QR, review temporary signatures, finalize | No | Active assigned professor only | No |
| Correct a saved register | No | Assigned original recorder | No |
| Database Management and Activity Logs | Yes | No | No |
| Create and verify a managed backup | Yes | No | No |
| Restore, raw backup access, schema changes and grants | No web privilege | No | No |

MySQL accounts are server identities. Admin and Professor are application roles stored in Users. The shared runtime login must read authenticated accounts, update password hashes, manage directory rows and post attendance. A database grant cannot distinguish two professors behind that login. The application filters authorized classes and checks the original recorder on corrections. SQL examples separate attendance_reader, attendance_operator and attendance_dba from the additional runtime and backup roles. Readers exclude the password hash. A database reader can see multiple classes and is reserved for authorized institutional reporting. Never distribute service credentials to professors. Review host restrictions, database wildcard escaping and grants before any separate production provisioning.

## 3. Passwords and authentication

Werkzeug creates salted scrypt hashes. Existing account hashes were left intact. New passwords are 12–128 characters with at least three of uppercase, lowercase, digits and symbols. Settings requires the current password, new value and confirmation. Administrator resets require the administrator's own password, a different staff account, explicit acknowledgement and confirmation. Never send passwords in ordinary email or store them in logs. Use a trusted channel and have the recipient change the reset password promptly.

The default cooldown is 300 seconds after five failed username attempts. The per-address cap is five times that limit. ATTEND_LOGIN_LIMIT and ATTEND_COOLDOWN configure these in the service environment. Requests use the direct client address. Plan for shared networks and configure independent edge throttling behind a proxy. Signed HttpOnly SameSite=Lax cookies carry a random session ticket checked against an in-memory registry. ATTEND_SESSION_MINUTES defaults to 240 minutes, with an absolute server-side deadline. Logout revokes the current ticket. Password changes, resets and staff status changes revoke that user's tickets. Restart invalidates all staff tickets. A persistent secret alone does not preserve sessions.

POST requests require CSRF checks. The application validates active accounts, roles, ownership, input limits and status lists. SQL values are parameterized. Internal schema checks use fixed table and column constants. Headers restrict scripts, framing, referrer transmission, browser capabilities, caching and content sniffing. Classroom mode permits HTTP for fictional demonstrations. ATTEND_MODE=production requires a stable random SECRET_KEY of at least 32 characters and enables Secure cookies and HSTS. It does not install a certificate or create a TLS listener. Terminate HTTPS at a trusted proxy, prevent direct unencrypted access and set the public HTTPS origin. Provision separate non-demo accounts and a restricted database before real use.

## 4. Transaction management

SQLite uses foreign keys and BEGIN IMMEDIATE for attendance writes. The application uses InnoDB and SERIALIZABLE on MySQL. The assigned professor's finalization validates the roster, QR activity, revision and pending decisions, inserts the header and lines, commits once and only then removes temporary evidence. Manual posting uses the same save function. Invalid requests close the uncommitted connection, rolling back pending writes. Directory integrity errors also use explicit rollback. The QR lock protects single-process activity changes. It does not provide coordination across multiple server processes.

transaction_examples.sql demonstrates an authorized fictional session, a savepoint, corrected selection, commit and an intentional whole-operation rollback. test_security.py additionally provokes a real duplicate-key failure and rolls back the preceding header and mark. Do not run these examples on existing records.

## 5. ACID demonstration

| Property | Evidence on isolated SQLite and MySQL |
|---|---|
| Atomicity | Invalid marks and a duplicate-key failure retained no partial header or line. The SQL example returned zero retained failed headers and lines. |
| Consistency | Primary keys, foreign keys, required columns, unique keys, valid status checks and authorized roster validation passed. Wrong assignment and empty sessions triggered Critical. Inactive students and prior roster removals preserved valid history. |
| Isolation | Two simultaneous check-ins and two simultaneous QR confirmations each had exactly one successful operation. The second request was rejected. Multiple legitimate meetings per date remain allowed. |
| Durability | A new interpreter importing the server reconnected and read all three committed marks after the original connection closed. This was an application reconnect test, not a power-loss or server-crash test. |

## 6. Backup strategy and starting evidence

Initial snapshot at 16:57:49 PHT used SQLite's online backup API within a read transaction. The separate read-only reopen matched all rows, foreign keys and counts. The managed verifier also passed at 17:08:02 PHT.

- File: AttendTrack_Backup_2026-12-17_165749.db
- Size: 45,056 bytes
- SHA-256: bc28ece3aed5903f27ba543ababf89a02d968662e3b6113650d544e937f8a2cd
- Live file SHA-256 before and after testing: e9e320f964128df677dffbe4603593514fbce677878df76f370df563b375a2d0
- Health: Healthy, no integrity findings or foreign-key violations. The final logical dump matched the initial snapshot exactly.

| Table | Both December 16 and earlier December 17 backups | Phase 7 start and end |
|---|---:|---:|
| Users | 5 | 6 |
| Students | 5 | 6 |
| Classes | 5 | 5 |
| ClassRoster | 6 | 13 |
| Sessions | 0 | 6 |
| AttendanceLines | 0 | 24 |

The legacy backups shared digest 68886155d5e77251a0ab08ed5d50a42bb6e4c609987a3be6b89705176c9154dc. Earlier Phase 6 observations already showed six sessions and 24 marks. There is no contemporaneous write audit identifying the source of the earlier change. The later account and roster counts establish differences across snapshots only. A running application can legitimately change a database during comparison. SQLite page metadata and journal modes also make raw file hashes unsuitable for attributing actions. The online backup's digest is expected to be recorded independently from the source file's digest.

The backup utility supports manual, daily, weekly and monthly labels and dry-run retention previews. A scheduled trigger must be configured separately. Protect a second off-site copy and its digest. See MAINTENANCE_SCHEDULE.md for operator instructions.

## 7. Recovery procedure

See RECOVERY_GUIDE.md for command examples, trusted storage, RPO/RTO, independent restore checks and offline operator-controlled replacement. SQLite only creates a new recovery directory. MySQL requires a different empty schema ending in _restore_test and a dedicated restricted restore identity. Roles and infrastructure settings are administered separately. No automated cutover is provided.

## 8. Actual recovery results

Each benchmark started after the recovery test. First the drill seeded synthetic data, created and verified the backup, modified the disposable backup to confirm checksum rejection, restored its original test bytes, then removed one attendance line from the isolated source. The source retained two marks. Restoration used a separate destination. Exact row comparisons covered all six tables including key values. Counts were 5 staff, 5 students, 5 classes, 5 enrollments, 1 session and 3 lines. All three attendance joins were readable. Both restored copies were Healthy.

| Engine | Backup bytes | Final drill time PHT | Verification and restore elapsed | Outcome |
|---|---:|---|---:|---|
| SQLite 3.50.4 | 45,056 | 17:07:37 | 0.055 s | All rows matched |
| MySQL Community 8.4.10 | 8,957 | 17:07:43–17:07:43 | 0.781 s | All rows matched |

MySQL ran on a temporary loopback-only instance with independent backup and restore accounts. The restricted reader SELECT succeeded, UPDATE and password-hash SELECT were denied. GRANT, REVOKE, SET DEFAULT ROLE, SHOW GRANTS, savepoint and transaction demonstrations executed there. The runtime account could perform the health review. The disposable server was shut down. No production MySQL account was changed. Drill timings exclude database provisioning and service recovery. They do not establish production RTO.

## 9. Maintenance

Daily backups, weekly isolated recovery checks, monthly integrity, access, query-plan and storage reviews, and annual policy-driven archival reviews follow page 52. Review again after major system or personnel changes. Rotated logs require protected archiving. No live ANALYZE, VACUUM, CHECK TABLE, index addition or automatic cleanup was performed. Windows reported Restricted script execution. The scheduler script parsed with zero syntax errors. Execution was blocked by that policy. No task was registered and no execution policy was changed.

## 10. Query performance

The disposable fixture added 5,000 sessions and 100,000 attendance lines across ten classes. The measured query retrieved 140 joined lines for one class over seven dates. Each comparison used 25 timed executions after a warm-up with statistics refreshed on both sides. Results are local wall-clock medians including Python fetch and ordering, not application-wide latency.

| Engine | Existing indexes | Sessions(class_id, session_date) candidate |
|---|---:|---:|
| SQLite | 0.4034 ms | 0.1932 ms |
| MySQL 8.4.10 | 2.5535 ms | 4.5668 ms |

SQLite EXPLAIN QUERY PLAN changed from a Sessions scan and temporary sort to a covering range lookup. MySQL SHOW INDEX and EXPLAIN showed the class foreign-key lookup estimating 500 rows with filesort changing to a seven-row range using the candidate index. Its measured time increased. A preliminary run with inconsistent statistics estimated one attendance line after DDL and selected a scan. Refreshing statistics on both tables fixed that estimate. The plan alone does not justify deployment. Repeat under representative load before deciding. CHECK TABLE reported OK for both MySQL attendance tables.

The existing composite unique indexes support class roster and session-line joins. The student number unique key supports exact QR lookup. Phase 6 substring search happens after authorized data retrieval. A simple name index would not speed that Python operation. Benchmark SQL-side filtering and pagination separately if data grows. Do not change the live schema using performance_optimization.sql.

## 11. Security assessment

Authentication, authorization failures, directory operations, password lifecycle, attendance events, backup, recovery and integrity operations emit timestamped JSON lines. Actors and records use identifiers where available. Public submissions do not log student numbers, QR URLs or signatures. Passwords, hashes, cookies, credentials and query bodies are excluded. The viewer is read-only and limited to administrators. Ordinary local files are editable by their owner. Failures to write the log generate an operational error and do not roll back committed database operations. Forward events to an independent protected system for stronger assurance. No independent tamper detection or centralized monitoring is claimed.

## 12. Research alignment and verification

| Paper pages / evidence | Result in the isolated environment |
|---|---|
| 42–46 · S01–S02 | Scoped reader permissions and denial demonstrated. Runtime, operator, DBA and backup grants demonstrated. Staff access checked in the application. |
| 47–49 · T01–T02 | Commit, rollback, savepoint, duplicate and persistence checks passed. |
| 50–51 · B01–B02 | SQLite and MySQL full backups verified and recovered separately. |
| 52–55 · M01 | Actual query plans, index comparisons, physical SQLite checks and MySQL table checks recorded. |

test_system.py, test_security.py, test_browser.py and test_analytics.py passed with independent SQLite and MySQL databases. Separate Chrome sessions exercised the QR workflow, temporary signature, duplicate refusal, approval, finalization, reports, access controls and administrator pages. SQLite additionally exercised browser backup creation and re-verification, chart rendering and PDF checks. MySQL backup and recovery were exercised via the utility. Password changes, administrator resets, cooldown, CSRF, session expiration, logout replay, log filtering and direct access denial were checked. test_backup_recovery.py exercised both database engines. pip check reported no broken requirements.

## 13. Remaining limitations

The security model assumes one trusted service process, an appropriately protected host and properly provisioned credentials. Local HTTP is for fictional demonstrations only. Account lockout counters, tickets and QR state are in memory. The file-based backup and logging controls cannot protect against a compromised host. Scheduling, off-device replication, production TLS, incremental backups, binary log replay, physical smartphone testing and power-loss testing were outside the completed demonstrations. A database outage can prevent authentication, in which case the server returns a generic unavailable response rather than exposing an unauthenticated management dashboard.

## 14. Research defense demonstration

1. Start the application using README.md on a trusted network. Use a separate fictional installation for write demonstrations.
2. Sign in as administrator, open Database Management and explain actual counts, last review, version, health and storage. Run Integrity Checks.
3. Create and verify a backup. Explain the protected manifest and show the read-only retention preview. Open Activity Logs and filter by Backup.
4. Sign in as professor. Demonstrate that staff Settings is available while /database and /activity are denied. Run a fictional QR register and show that only confirmed records appear.
5. Show an isolated failed transaction and compare the recovered attendance join with the pre-loss fixture. Discuss RPO, RTO and the different benchmark outcomes.
6. Show the permission matrix and explain why a MySQL account alone cannot restrict each professor's class rows.

For a fresh SQLite test run use the project interpreter with test_security.py, test_backup_recovery.py, test_system.py, test_browser.py and test_analytics.py, each in a separate process with no MYSQL_DATABASE. The privilege lab requires a separately provisioned disposable MySQL instance on loopback port 35387, an empty schema ending in _test, compatible client tools, temporary provisioning credentials and ATTEND_DISPOSABLE=YES. Use a different empty test schema for each script. Set ATTEND_BROWSER_MYSQL=1 for the browser test. Never run privilege or benchmark demonstrations on an existing institutional server.


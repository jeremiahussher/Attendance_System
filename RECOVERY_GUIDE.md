# AttendTrack · Recovery guide

Polytechnic University of the Philippines · Parañaque City Campus

## What can be recovered

The recovery manager restores a full database to a separate destination. It cannot replace the working database. An administrator can create and verify a backup in Database Management. Restoration is a command-line DBA operation. There is no HTTP upload, raw backup download or SQL console.

SQLite uses a physical snapshot created with the online backup API. MySQL uses a logical SQL dump of the six InnoDB tables, including definitions, constraints and data. The manager does not back up the server's accounts, roles, logs, routines, events or triggers. This application has no custom stored programs or triggers. The paper's broader routines and triggers option would require a separate reviewed export if such objects were added.

The full backup includes staff password hashes and student records. Protect it like the source. It excludes process memory, pending QR submissions, signatures, session tickets, operating-system credentials and audit files. Preserve deployment settings, source, access grants, audit logs and keys through separate restricted procedures. Maintain an encrypted off-device copy with its matching JSON manifest. Keep a second trusted checksum record separately. A SHA-256 digest alone cannot authenticate files if an attacker can rewrite both the dump and manifest.

## Backup and verification

Use the same Windows account, project version, source database configuration and storage root as the application. Run PowerShell from the project directory.

    Set-Location 'C:\Projects\AttendTrack'
    .\.venv\Scripts\python.exe backup_manager.py create
    .\.venv\Scripts\python.exe backup_manager.py history
    .\.venv\Scripts\python.exe backup_manager.py verify --name AttendTrack_Backup_2026-12-17_165749.db

Replace the example name with an exact entry from history. The default SQLite location is under %LOCALAPPDATA%\AttendTrack\sqlite-main. Other source paths and MySQL databases have separate hashed subdirectories. ATTEND_STORAGE selects an alternate private root outside the project. Keep database identity and path settings stable. Files manually placed in the web project are never offered by the manager. Only recognized filenames and matching manifests in the selected managed folder are eligible. No ordinary user-supplied paths are accepted.

A failed command returns a nonzero exit status. Preserve failed artifacts for investigation. An interrupted operation can leave an unlisted incomplete file. Check storage, permissions, six-table schema, table counts and client compatibility. Never create a replacement checksum for a suspect backup. Repeat with a fresh name.

### SQLite drill

    .\.venv\Scripts\python.exe recovery_manager.py AttendTrack_Backup_2026-12-17_165749.db

This command creates a fresh recovery directory under the current managed location. It verifies the source checksum, copies through SQLite's backup API and reopens the result read-only. It compares schema, constraints, counts, foreign keys, status values, session completeness and the attendance join. The result identifies the new directory and elapsed time. Only run a live-data drill in an approved protected environment. The Phase 7 automated demonstration used fictional data exclusively.

### MySQL 8.4 prerequisites

Use a compatible MySQL 8.4 client installation. Set MYSQL_BIN to the directory containing mysql.exe and mysqldump.exe, or install the tools on the trusted service PATH. MYSQL_DATABASE, MYSQL_HOST and MYSQL_PORT identify the source. The application uses MYSQL_USER and MYSQL_PASSWORD. Supply BACKUP_USER and BACKUP_PASSWORD separately using the operator's secret store. The operator must have SELECT for the complete six-table database. Keep backup credentials separate from the runtime login. BACKUP_HOST and BACKUP_PORT may override the source connection for that service account only when they reach the same database.

The manager calls mysqldump with --single-transaction, --quick, --no-tablespaces, --skip-triggers, --skip-add-locks, --skip-disable-keys, --skip-add-drop-table, --skip-extended-insert and --set-gtid-purged=OFF. Credentials go in a temporary private option file, outside command arguments. No shell redirection or text re-encoding is used. Client warnings and nonzero exits fail the operation. Avoid DDL and prefer quiet periods. The independent row-count check can reject a consistent snapshot if a commit occurs between sampling and dumping. Retry during a quiet window. Do not loosen verification to make a failure disappear.

MySQL verification checks the file checksum, size, dump trailer, six table definitions and per-table INSERT counts against the manifest. A successful file check alone cannot demonstrate recoverability. Run a separate restoration drill weekly.

1. Have the DBA create a new, empty utf8mb4 schema ending in _restore_test on a separate test instance. Example name is attend_weekly_restore_test. Never reuse a failed destination.
2. Grant a dedicated restore account only CREATE, INSERT, SELECT and REFERENCES on the exact new schema. Escape schema wildcard characters when provisioning grants. Do not grant DROP, FILE, global privileges, source writes or access to other schemas.
3. Configure RESTORE_HOST and RESTORE_PORT for that instance, plus RESTORE_USER and RESTORE_PASSWORD through a separate operator environment. Keep restore credentials out of the web process. The source MYSQL_DATABASE settings still select the trusted backup folder.
4. Verify the independent digest and origin. Treat SQL as executable. Never accept an arbitrary uploaded dump. Replace the example filename with a verified MySQL entry.

       .\.venv\Scripts\python.exe recovery_manager.py AttendTrack_Backup_2026-12-17_170742_478815.sql --mysql-target attend_weekly_restore_test

5. Confirm all six restored counts, integrity result, joined line count, timestamps and elapsed time. Use a known report to check student identifiers, dates, grade-independent attendance statuses and class links. Document warnings and investigate every discrepancy. Keep the source offline from the recovery credentials. An interrupted import can leave a partially populated test schema. Escalate to the DBA for separate disposal approval.

## Live cutover is a separate controlled decision

1. Obtain named owner and DBA approval, identify the recovery point, notify operators and agree how to handle legitimate newer records. Finish pending registers if possible.
2. Stop the application, automation and all writers. Confirm no other client is writing. Create and verify a fresh pre-restoration backup. Preserve the old source and its logs. If a safe backup cannot be made, stop and escalate.
3. Restore into a separate location. Validate the drill checklist and compare a known report. Confirm access grants, encryption, restricted ownership and available disk space.
4. Require explicit recorded operator confirmation of the source, target, hash and rollback location before switching configuration. Prefer selecting the verified new location while preserving the previous one. No automated overwrite command is provided.
5. Restart with restricted credentials and --skip-init. Check active roles, class access, reports and the next verified backup. Keep the previous copy protected until formal acceptance. If verification fails, stop writes again and consult the DBA before switching back.

## Planning terminology

- **Recovery point objective (RPO)** is the acceptable data-loss interval. Paper page 51 assumes at most 24 hours with successful daily copies. A missed backup increases exposure.
- **Recovery time objective (RTO)** is the target time to restore and verify service. The paper proposes four hours. Small drill timings exclude provisioning, approvals, transfer and reopening service.
- A **full backup** captures the complete database at a point in time. A **physical backup** copies database pages. A **logical backup** reconstructs objects and rows with SQL.
- An **incremental backup** captures changes since a previous baseline. This project creates full backups only.
- **Point-in-time recovery** on MySQL requires a validated baseline, matching log coordinates, continuous protected binary logs, retention and a tested replay procedure ending before the unwanted change. Those controls are not configured here. Local SQLite snapshots have no automatic log replay service.


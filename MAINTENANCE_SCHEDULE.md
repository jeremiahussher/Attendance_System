# AttendTrack · Maintenance schedule

Polytechnic University of the Philippines · Parañaque City Campus

Phase 4, pages 50–54 assigns responsibility to the designated DBA or system administrator. Record who ran each task, the date, result, corrective action and next review. Keep evidence outside public folders.

| Frequency | Responsible role and work | Evidence |
|---|---|---|
| Each teaching day | Administrator checks backup history, failed sign-ins and unresolved backup warnings. Run a full backup after the final register. | Verified manifest, protected off-device copy, checksum and job exit status |
| Weekly | DBA restores one verified backup into an isolated destination. Check records, joins, application reports and elapsed time. | Recovery report and comparison with backup counts |
| Monthly and after major changes | DBA reviews integrity and constraints, runs query-plan comparisons on a copy and evaluates indexes. | Dated health report, EXPLAIN results, measured before and after timings |
| Monthly | DBA reviews database, backup and audit volume growth, remaining free space and retention preview. | Byte counts, available space, growth trend and capacity decision |
| Monthly and when staff roles change | Administrator reviews active staff and class assignments. DBA reviews SHOW GRANTS and service accounts. | Authorized access review and removal of outdated access |
| Annually or as campus policy requires | Records custodian reviews archival, privacy, backup disposal and recovery objectives. | Written approval, legal holds, tested archives and disposal register |

## Scheduler setup

The utility uses the project interpreter and absolute script path. Provision the same database settings and protected storage under the scheduled account. An interactive PowerShell environment is not automatically available to a scheduled task. If using MySQL, confirm MYSQL_DATABASE, MYSQL_HOST, MYSQL_PORT, MYSQL_BIN and separate backup credentials are available to that identity. Verify the engine in history before relying on the job. Do not place passwords in task arguments.

Preview commands only, when local script policy permits:

    .\setup_backup_schedule.ps1 -Schedule daily -At 21:00
    .\setup_backup_schedule.ps1 -Schedule weekly -Weekday SUN -At 18:00
    .\setup_backup_schedule.ps1 -Schedule monthly -MonthDay 1 -At 18:30

The script creates nothing without -Register. Review the XML, schedule and identity before intentionally registering a task. The sample uses local Windows time, the current interactive user, least privilege and IgnoreNew. It does not silently replace an existing task. Review Settings for power, wake behavior and missed runs. A signed-out account may miss jobs. For continuous coverage use an institution-approved managed service identity and credential storage. The weekly backup option does not perform a restore drill.

Where scripts are restricted, use Windows Task Scheduler directly without changing machine policy.

1. Choose Create Task. Select the approved operator and least privilege.
2. Choose Daily at 21:00 local time or the approved weekly or monthly recurrence.
3. Choose Start a program. Program is C:\Projects\AttendTrack\.venv\Scripts\python.exe
4. Arguments are "C:\Projects\AttendTrack\backup_manager.py" create --schedule daily
5. Start in C:\Projects\AttendTrack
6. Select single-instance operation and an appropriate missed-run policy. Verify task history, exit code 0, correct database identity, manifest and test restoration. Monitor failures separately.

## Retention and independent copies

    .\.venv\Scripts\python.exe backup_manager.py create --schedule manual
    .\.venv\Scripts\python.exe backup_manager.py history
    .\.venv\Scripts\python.exe backup_manager.py preview --days 30

ATTEND_RETENTION_DAYS defaults to 30 for preview only. The preview lists verified copies older than the selected number of days, preserving the newest verified copy. It never deletes any files. Missing, changed, failed and unmanaged backups require separate investigation. Reverify candidates and retained copies, confirm legal holds, and obtain records-owner approval before separate manual disposal.

Use 3-2-1 storage. Keep three copies including the live source, on two independent storage types, with one protected copy off site. For example, maintain the working database, an encrypted removable backup rotated offline, and an encrypted institution-managed remote repository with separate credentials, versioning and restricted recovery access. A second directory on the same computer cannot meet the off-site requirement. No automated transfer, encryption service or deletion is configured.

## Diagnostic procedures

- Database Management → Integrity Checks runs read-only diagnostics. Maintenance → Run read-only review records a review without altering tables. Investigate Critical immediately. For Unable to verify, check permissions and connection before assuming health.
- SQLite uses PRAGMA integrity_check, PRAGMA foreign_key_check and EXPLAIN QUERY PLAN. ANALYZE writes planner statistics. VACUUM rewrites the database, requires extra space and can block access. Use only after a verified backup, approval and downtime. Avoid manipulating SQLite sidecar files.
- MySQL uses SHOW INDEX and EXPLAIN. CHECK TABLE can consume resources and acquire locks. ANALYZE TABLE updates optimizer statistics and can affect plans. Schedule both under change control. performance_optimization.sql contains DDL and is strictly a disposable test script.
- Monitor storage using Get-PSDrive -PSProvider FileSystem and the database cards. MySQL size is the sum of reported data and index lengths, an estimate. SQLite size is the page count times page size. Neither includes backups, logs or unrelated server files.
- Activity logs rotate by Philippine date and at approximately 2 MB. Review failed events and missing log intervals. Export protected archives through approved administrative procedures. Rotation is separate from retention. No automatic log deletion is enabled.


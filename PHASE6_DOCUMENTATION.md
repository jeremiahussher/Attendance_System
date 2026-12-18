# AttendTrack · Phase 6

Polytechnic University of the Philippines  
Parañaque City Campus

## Using analytics

Open Dashboard after signing in. Administrators start with all classes. Professors start with their assignments. The top Class filter controls analytics, while Selected class controls the register and historical corrections. Selecting a class from the register also sets the initial report scope. Reset Filters returns to all authorized classes. Use Apply Filters after changing search, course, professor, student, status, date, month, risk, monitoring group or sort fields. The server recalculates the charts and reports for the new scope. Reload to see sessions finalized on another device.

The dashboard counts distinct students across the selected classes and distinct completed sessions. The unfiltered administrator student count includes the whole directory, including unenrolled students. Student Analytics lists student-class pairs with a roster membership or retained history. Students with records in multiple subjects may appear in multiple rows. Today shows Present marks over all marks posted on the current Philippine date within the filtered view. Attention counts distinct students with at least one warning or high-risk class. The class count includes authorized classes with no current marks.

The distribution shows each status and its share. Trends group entries by Philippine posting date, Monday-start week or month. Class performance compares Present rates. The absentee chart ranks up to ten student-class pairs by absence count. Select any colored calendar day to see its sessions, including multiple meetings. Calendar colors use 90% and 80% Present as visual guides only. Text keys accompany the charts. Chart.js 4.4.9 and its license are included locally.

Student Analytics supports search, column sorting and 15-row pages. View details opens a full student-class profile with the assigned professor, course, class identifier, schedule when available, breakdown, calendar and chronological register. The database has no separate section field. The profile opens full history independently of list filters. Individual report and exports opens the same student's report. When Individual is selected directly from Reports, the first matching student is shown initially. Use the student picker to change the student.

## Metrics and early warning

For a student and class in the applicable period, N is the count of recorded AttendanceLines. P, L and A count the three official statuses. The same formulas apply to pooled marks for a class, day or institution.

| Measure | Calculation |
|---|---|
| Present percentage | 100 × P / N |
| Late percentage | 100 × L / N |
| Absence percentage | 100 × A / N |
| Recorded entries | P + L + A |
| Session count | Number of distinct recorded session IDs |

Each displayed rate uses two decimal places or N/A when N is zero. Pooled rates divide totals directly. Late remains separate from Present. A missing entry never contributes to any count. Selecting a status finds student-class pairs with that status and limits register lines to matches. The distribution, calendar, grouped summaries, matrix, risk classification and percentage denominator retain the complete period for those pairs. Date range endpoints are inclusive. A month filter intersects the range.

The following are configurable demonstration thresholds. They have no official PUP policy status. The feature performs no disciplinary action, changes no accounts and assigns no grades.

| Classification | Defaults |
|---|---|
| Insufficient data | Fewer than 5 marks, regardless of absence rate |
| Good standing | Below 10% absence |
| Warning | At least 10% and below 20% |
| High risk | At least 20% |

The server compares unrounded rates. Configure the following environment variables before launching the server. Keep the minimum positive and 0 < warning < high ≤ 100. Configure them in the launch environment for persistence across restarts.

    $env:ATTEND_MIN_SESSIONS = '5'
    $env:ATTEND_WARNING = '10'
    $env:ATTEND_HIGH = '20'

Attendance Monitoring identifies two or more absences, two or more late arrivals, two latest recorded entries both absent, or fewer Present marks in the latest two entries than the preceding two. Entries are ordered by date then session ID. These descriptive signals can appear even with insufficient data for a risk rating. Professor attention selects Warning and High risk. Use the monitoring group and risk filters together to narrow the results.

## Reports and files

| Report | Content |
|---|---|
| Attendance register | Individual marks, session IDs, dates, recorders and student identifiers |
| Daily, weekly, monthly | Class totals and percentages grouped by posting period |
| Individual | Selected student's session history and classification |
| Class summary | One summary per authorized class |
| Frequent absentees | Two or more recorded absences in the period |
| Late arrivals | At least one late mark, with totals and rates |
| Attendance risk | Per-student classification and complete denominators |
| Attendance matrix | One row per student-class pair, one column per session, with P, L, A and Present rate |

Matrix headers include session IDs for same-day meetings. The em dash denotes no recorded entry, including sessions in other classes. Select one class for a traditional class sheet. Frozen identifiers and horizontal scrolling support wider sheets. Print groups up to six session columns at a time and repeats student identifiers and period totals. Use Print / Save PDF in Chrome with A4 landscape, the CSS page size and browser headers disabled. Page numbers depend on browser support. Physical printers may use different margins.

Exports include all matching rows, independent of pagination. Use the filter sort controls for server ordering. Clicking a column changes the on-screen order only. Excel uses frozen headers, typed percentages, status colors and branded metadata. CSV uses a UTF-8 byte-order mark. Formula-like text is prefixed with an apostrophe. Correct historical marks under Attendance register with the relevant Selected class and student filters cleared.

## Research alignment and data integrity

| Paper requirement | Implementation |
|---|---|
| DR01–04, BR01–04 | Signed staff sessions, active account checks, roster membership and server-side class authorization restrict data access. |
| DR05–07, BR05–08 | Only committed Sessions joined with AttendanceLines supply marks. Existing save validation, unique session-student keys, three status values and atomic transactions remain in effect. |
| DR08, BR09 | Filtered summaries, calendars, individual records, monitoring, matrices and exports support retrieval and participation monitoring. Historical records remain available for inactive or removed students. |
| Phase 3 | analytics_queries.sql contains ten documented MySQL 8.4 reporting examples. The application uses parameterized queries compatible with both database engines. |
| Phase 4 | Reports use authorized read queries. QR evidence stays in temporary server memory and is excluded from reports. The UI makes no automatic academic decisions. |

The existing six tables and original columns remain unchanged. No migration, seed operation or password reset is required. Analytics are computed per request. Paging is in the browser, so large data sets benefit from date and class filters. The materialized matrix grows with students × sessions. This release does not establish capacity for an institution-wide production workload.

## Reproducing verification

Use a fresh PowerShell session without MySQL settings for isolated SQLite checks. The browser checks require Chrome and Playwright. Set ATTEND_SCREENSHOTS to an existing private folder to retain PDF and screenshot examples.

    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m pip install playwright
    .\.venv\Scripts\python.exe test_system.py -v
    .\.venv\Scripts\python.exe test_analytics.py
    .\.venv\Scripts\python.exe test_browser.py

For MySQL set MYSQL_HOST, MYSQL_PORT, MYSQL_USER and MYSQL_PASSWORD for the isolated test server. Create a different empty disposable database ending in _test for each script. Use MYSQL_DATABASE to select it. Set ATTEND_BROWSER_MYSQL to 1 for the browser workflow. The analytics script executes the ten SQL examples on MySQL and generates the sample PDFs on SQLite. Test databases remain populated after use.

### Implementation files

New files include analytics.py, analytics.html, analytics.js, analytics.css, chart.js, chart-LICENSE.md, analytics_queries.sql, test_analytics.py and PHASE6_DOCUMENTATION.md. Updated files include server.py, index.html, script.js, reports.html, test_browser.py, requirements.txt and README.md. The existing check-in module, schema and credentials are unchanged.

## Verification report · 17 December 2026

| Check | Observed result |
|---|---|
| test_system.py | Passed on isolated SQLite and MySQL Community Server 8.4.10 databases. Both unittest cases passed per engine, including authorization, QR expiration, duplicate requests, corrections and transaction rollback. |
| test_analytics.py | Passed on both engines. Fixtures covered multiple professors and classes, 14 IT201 meetings, same-day sessions, all-present, all-absent, mixed, inactive, late-enrolled and zero-record students. Threshold, search, date, role, CSV and matrix assertions passed. |
| Workbook verification | Reopened exports for the register and nine report types using openpyxl on each engine. Checked campus, frozen panes, formula protection and matrix percentage format. |
| analytics_queries.sql | All ten examples executed on the isolated MySQL server. |
| test_browser.py | Passed against both engines in Chrome. Separate staff and student sessions exercised simulated QR video, image upload, signing, duplicate refusal, approval, manual overrides, finalization, reports and administrator access. |
| Browser analytics | Chrome with SQLite rendered four charts and the calendar, switched trend intervals, checked two same-day meetings, tested pagination and a student profile, and checked narrow screens and dark mode. |
| PDF inspection | Generated and inspected Chrome A4 landscape examples for daily, individual, risk and matrix reports. The 14-session matrix used four pages with repeating identifiers. Sample text bounds stayed within page dimensions. |
| Dependency verification | pip check found no broken requirements in .venv. |

No physical phone or printer was tested. Temporary output is under the Windows temporary directory in attend-phase6-tests. The disposable MySQL server was shut down. The live SQLite file changed during verification while a separate server was using the default database. Read-only checks returned integrity_check = ok, no foreign-key violations, no Phase 6 fixture student numbers or names and no test staff username. The specific write could not be attributed. No live data was restored or reset.

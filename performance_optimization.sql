-- MySQL 8.4 disposable benchmark only. Never source on a live database.
SHOW INDEX FROM Sessions;
SHOW INDEX FROM AttendanceLines;
SHOW INDEX FROM ClassRoster;
SET @class=1, @start='2026-12-01', @end='2026-12-07';
ANALYZE TABLE Sessions, AttendanceLines;
EXPLAIN SELECT s.session_id,s.session_date,a.student_id,a.status FROM Sessions s
 INNER JOIN AttendanceLines a USING(session_id)
 WHERE s.class_id=@class AND s.session_date BETWEEN @start AND @end ORDER BY s.session_date,s.session_id;
-- Equality on class then a range scan by date. InnoDB appends the session primary key.
CREATE INDEX ix_sessions_class_date ON Sessions(class_id,session_date);
ANALYZE TABLE Sessions, AttendanceLines;
EXPLAIN SELECT s.session_id,s.session_date,a.student_id,a.status FROM Sessions s
 INNER JOIN AttendanceLines a USING(session_id)
 WHERE s.class_id=@class AND s.session_date BETWEEN @start AND @end ORDER BY s.session_date,s.session_id;
-- Existing unique (session_id,student_id) and (class_id,student_id) already cover the two main joins.
-- Student number uses its UNIQUE index. Current substring filtering is in Python.
-- CHECK TABLE Sessions, AttendanceLines; -- review cost and arrange an approved maintenance window.


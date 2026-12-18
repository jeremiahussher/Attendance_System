-- AttendTrack / Polytechnic University of the Philippines, Parañaque City Campus
-- MySQL 8.4. Run with a reporting account in the selected attendance database.
-- DBA examples across classes. Apply the professor predicate from Q8 for staff views.
SET @professor_id = 2, @student_id = 1, @minimum = 5, @threshold = 20;
SET @from_date = '2026-01-01', @through_date = '2026-12-31';

-- 1. Overall summary. Sessions INNER JOIN AttendanceLines, COUNT DISTINCT and SUM CASE.
-- One row of completed sessions, marks and rates supports DR08 institutional monitoring.
SELECT COUNT(DISTINCT s.session_id) AS meetings, COUNT(*) AS marks,
 SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END) AS present_count,
 SUM(CASE WHEN a.status='Late' THEN 1 ELSE 0 END) AS late_count,
 SUM(CASE WHEN a.status='Absent' THEN 1 ELSE 0 END) AS absent_count,
 ROUND(100*AVG(a.status='Present'),2) AS present_pct
FROM Sessions s INNER JOIN AttendanceLines a USING(session_id);

-- 2. Individual participation. Students LEFT JOIN AttendanceLines, AVG and COUNT.
-- One student row with NULL percentages for no entries supports DR06 and DR08.
SELECT s.student_number,s.full_name,COUNT(a.attendance_id) AS marks,
 ROUND(100*AVG(a.status='Present'),2) AS present_pct,
 ROUND(100*AVG(a.status='Late'),2) AS late_pct,
 ROUND(100*AVG(a.status='Absent'),2) AS absent_pct
FROM Students s LEFT JOIN AttendanceLines a USING(student_id)
WHERE s.student_id=@student_id GROUP BY s.student_id,s.student_number,s.full_name;

-- 3. Class comparison. Classes LEFT JOIN Sessions and AttendanceLines with GROUP BY.
-- One rate per class including empty classes supports BR02 and DR08.
SELECT c.class_id,c.course_code,COUNT(a.attendance_id) AS marks,
 ROUND(100*AVG(a.status='Present'),2) AS present_pct
FROM Classes c LEFT JOIN Sessions s USING(class_id)
LEFT JOIN AttendanceLines a USING(session_id)
GROUP BY c.class_id,c.course_code ORDER BY present_pct DESC;

-- 4. Frequent absences. Students, Sessions and AttendanceLines JOIN, GROUP BY and HAVING.
-- Student-class pairs with two or more absences support DR08 review.
SELECT s.class_id,p.student_number,p.full_name,COUNT(*) AS absences
FROM AttendanceLines a JOIN Sessions s USING(session_id) JOIN Students p USING(student_id)
WHERE a.status='Absent' GROUP BY s.class_id,p.student_number,p.full_name
HAVING COUNT(*)>=2 ORDER BY absences DESC;

-- 5. Frequent late arrivals. Students, Sessions and AttendanceLines JOIN and HAVING.
-- Two or more late entries per student and class support separate BR07 status monitoring.
SELECT s.class_id,p.student_number,p.full_name,COUNT(*) AS late_count
FROM AttendanceLines a JOIN Sessions s USING(session_id) JOIN Students p USING(student_id)
WHERE a.status='Late' GROUP BY s.class_id,p.student_number,p.full_name
HAVING COUNT(*)>=2 ORDER BY late_count DESC;

-- 6. Inclusive period. Sessions JOIN AttendanceLines with BETWEEN and ORDER BY.
-- One result per attendance line preserves same-day meetings for DR05 and DR08.
SELECT s.class_id,s.session_id,s.session_date,a.student_id,a.status
FROM Sessions s JOIN AttendanceLines a USING(session_id)
WHERE s.session_date BETWEEN @from_date AND @through_date
ORDER BY s.session_date,s.session_id,a.student_id;

-- 7. Trends. Sessions JOIN AttendanceLines, DATE_FORMAT, COUNT and AVG.
-- A weighted rate per recorded month supports DR08 reporting.
SELECT DATE_FORMAT(s.session_date,'%Y-%m') AS calendar_month,COUNT(*) AS marks,
 ROUND(100*AVG(a.status='Present'),2) AS present_pct
FROM Sessions s JOIN AttendanceLines a USING(session_id)
GROUP BY calendar_month ORDER BY calendar_month;

-- 8. Assigned classes. Users, Classes, Sessions, AttendanceLines and Students INNER JOIN.
-- WHERE limits the rows to the active professor's classes for BR03 and BR04.
SELECT u.full_name AS professor,c.course_code,s.session_date,s.session_id,
 p.student_number,p.full_name,a.status
FROM Users u JOIN Classes c ON c.user_id=u.user_id JOIN Sessions s USING(class_id)
JOIN AttendanceLines a USING(session_id) JOIN Students p USING(student_id)
WHERE u.user_id=@professor_id AND u.role='Professor' AND u.is_active=1
ORDER BY s.session_date,s.session_id,p.full_name;

-- 9. Missing records. ClassRoster JOIN Students and NOT EXISTS on Sessions and AttendanceLines.
-- Each enrolled student with no marks in that class supports BR06 without invented absences.
SELECT r.class_id,p.student_number,p.full_name FROM ClassRoster r JOIN Students p USING(student_id)
WHERE NOT EXISTS (SELECT 1 FROM Sessions s JOIN AttendanceLines a USING(session_id)
 WHERE s.class_id=r.class_id AND a.student_id=r.student_id);

-- 10. Demonstration threshold. Sessions JOIN AttendanceLines and Students, GROUP BY and HAVING.
-- Student-class pairs at or above the configured rate support DR08 without modifying BR09 history.
SELECT s.class_id,p.student_number,p.full_name,COUNT(*) AS marks,
 ROUND(100*AVG(a.status='Absent'),2) AS absent_pct
FROM Sessions s JOIN AttendanceLines a USING(session_id) JOIN Students p USING(student_id)
GROUP BY s.class_id,p.student_number,p.full_name
HAVING COUNT(*)>=@minimum AND 100*AVG(a.status='Absent')>=@threshold
ORDER BY absent_pct DESC;

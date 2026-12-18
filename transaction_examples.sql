-- MySQL 8.4. Disposable freshly seeded demo schema only. IT201 has students 1,2,3.
-- The application checks authorization and validates the complete roster in its transaction.
START TRANSACTION;
INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES (1,2,'2026-12-01');
SET @meeting = LAST_INSERT_ID();
INSERT INTO AttendanceLines(session_id,student_id,status) VALUES (@meeting,1,'Present');
SAVEPOINT first_mark;
INSERT INTO AttendanceLines(session_id,student_id,status) VALUES (@meeting,2,'Absent');
ROLLBACK TO SAVEPOINT first_mark;
INSERT INTO AttendanceLines(session_id,student_id,status) VALUES (@meeting,2,'Late'),(@meeting,3,'Present');
COMMIT;
SELECT COUNT(*) AS committed_marks FROM AttendanceLines WHERE session_id=@meeting;
-- Simulate failed validation after a partial write. The operator must roll back the whole transaction.
START TRANSACTION;
INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES (1,2,'2026-12-02');
SET @failed = LAST_INSERT_ID();
INSERT INTO AttendanceLines(session_id,student_id,status) VALUES (@failed,1,'Present');
-- A duplicate would violate uq_attendance_session_student. test_security.py also executes a failing insert.
ROLLBACK;
SELECT COUNT(*) AS retained_headers FROM Sessions WHERE session_id=@failed;
SELECT COUNT(*) AS retained_lines FROM AttendanceLines WHERE session_id=@failed;


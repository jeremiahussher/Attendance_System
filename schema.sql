CREATE TABLE IF NOT EXISTS Users (
user_id INT AUTO_INCREMENT PRIMARY KEY,
username VARCHAR(50) NOT NULL UNIQUE,
password_hash VARCHAR(255) NOT NULL,
full_name VARCHAR(120) NOT NULL,
role VARCHAR(20) NOT NULL,
is_active BOOLEAN NOT NULL DEFAULT TRUE,
CONSTRAINT chk_users_role CHECK (role IN ('Admin', 'Professor')),
CONSTRAINT chk_users_active CHECK (is_active IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS Students (
student_id INT AUTO_INCREMENT PRIMARY KEY,
student_number VARCHAR(30) NOT NULL UNIQUE,
full_name VARCHAR(120) NOT NULL,
is_active BOOLEAN NOT NULL DEFAULT TRUE,
CONSTRAINT chk_students_active CHECK (is_active IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



CREATE TABLE IF NOT EXISTS Classes (
class_id INT AUTO_INCREMENT PRIMARY KEY,
user_id INT NOT NULL,
course_code VARCHAR(20) NOT NULL,
course_name VARCHAR(120) NOT NULL,
schedule VARCHAR(120) NULL,
CONSTRAINT fk_classes_user FOREIGN KEY (user_id)
REFERENCES Users(user_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS ClassRoster (
roster_id INT AUTO_INCREMENT PRIMARY KEY,
class_id INT NOT NULL,
student_id INT NOT NULL,
CONSTRAINT uq_roster_class_student UNIQUE (class_id, student_id),
CONSTRAINT fk_roster_class FOREIGN KEY (class_id)
REFERENCES Classes(class_id) ON UPDATE CASCADE ON DELETE RESTRICT,
CONSTRAINT fk_roster_student FOREIGN KEY (student_id)
REFERENCES Students(student_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS Sessions (
session_id INT AUTO_INCREMENT PRIMARY KEY,
class_id INT NOT NULL,
recorded_by_user_id INT NOT NULL,
session_date DATE NOT NULL,
CONSTRAINT fk_sessions_class FOREIGN KEY (class_id)
REFERENCES Classes(class_id) ON UPDATE CASCADE ON DELETE RESTRICT,
CONSTRAINT fk_sessions_recorder FOREIGN KEY (recorded_by_user_id)


REFERENCES Users(user_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS AttendanceLines (
attendance_id INT AUTO_INCREMENT PRIMARY KEY,
session_id INT NOT NULL,
student_id INT NOT NULL,
status VARCHAR(10) COLLATE utf8mb4_bin NOT NULL,
CONSTRAINT uq_attendance_session_student UNIQUE (session_id, student_id),
CONSTRAINT chk_attendance_status CHECK (status IN ('Present', 'Absent', 'Late')),
CONSTRAINT fk_attendance_session FOREIGN KEY (session_id)
REFERENCES Sessions(session_id) ON UPDATE CASCADE ON DELETE RESTRICT,
CONSTRAINT fk_attendance_student FOREIGN KEY (student_id)
REFERENCES Students(student_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

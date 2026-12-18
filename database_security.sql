-- MySQL 8.4 lab template. Run only on an isolated server with a grant administrator.
-- Substitute the schema and provision named local accounts separately using a secret manager.
-- A DBA may assign roles, but no service receives global administrative privileges.
CREATE ROLE IF NOT EXISTS 'attendance_reader','attendance_operator','attendance_dba','attendance_runtime','attendance_backup';
GRANT SELECT(user_id,full_name,role,is_active) ON attendance_management_db.Users TO 'attendance_reader';
GRANT SELECT ON attendance_management_db.Classes TO 'attendance_reader';
GRANT SELECT ON attendance_management_db.Students TO 'attendance_reader';
GRANT SELECT ON attendance_management_db.ClassRoster TO 'attendance_reader';
GRANT SELECT ON attendance_management_db.Sessions TO 'attendance_reader';
GRANT SELECT ON attendance_management_db.AttendanceLines TO 'attendance_reader';
GRANT 'attendance_reader' TO 'attendance_operator';
GRANT INSERT ON attendance_management_db.Sessions TO 'attendance_operator';
GRANT INSERT, UPDATE(status) ON attendance_management_db.AttendanceLines TO 'attendance_operator';
GRANT 'attendance_operator' TO 'attendance_runtime';
GRANT SELECT, INSERT, UPDATE(is_active,password_hash) ON attendance_management_db.Users TO 'attendance_runtime';
GRANT INSERT, UPDATE(is_active) ON attendance_management_db.Students TO 'attendance_runtime';
GRANT INSERT ON attendance_management_db.Classes TO 'attendance_runtime';
GRANT INSERT, DELETE ON attendance_management_db.ClassRoster TO 'attendance_runtime';
-- This operator must read the password hashes in a full dump. Keep its credentials separate.
GRANT SELECT ON attendance_management_db.* TO 'attendance_backup';
-- Scoped maintenance only. Account creation and grants stay with the provisioning DBA.
GRANT SELECT, INDEX, ALTER ON attendance_management_db.* TO 'attendance_dba';
-- Example of temporarily granting and removing a schema privilege in the lab.
GRANT CREATE TEMPORARY TABLES ON attendance_management_db.* TO 'attendance_dba';
REVOKE CREATE TEMPORARY TABLES ON attendance_management_db.* FROM 'attendance_dba';
SHOW GRANTS FOR 'attendance_reader';
SHOW GRANTS FOR 'attendance_operator';
SHOW GRANTS FOR 'attendance_runtime';
SHOW GRANTS FOR 'attendance_backup';
SHOW GRANTS FOR 'attendance_dba';
-- The following assume dedicated pre-created accounts. Example provisioning syntax:
-- CREATE USER 'at_report'@'localhost' IDENTIFIED BY '<unique-secret-from-vault>';
GRANT 'attendance_reader' TO 'at_report'@'localhost';
SET DEFAULT ROLE 'attendance_reader' TO 'at_report'@'localhost';
GRANT 'attendance_runtime' TO 'at_runtime'@'localhost';
SET DEFAULT ROLE 'attendance_runtime' TO 'at_runtime'@'localhost';
GRANT 'attendance_backup' TO 'at_backup'@'localhost';
SET DEFAULT ROLE 'attendance_backup' TO 'at_backup'@'localhost';
SHOW GRANTS FOR 'at_report'@'localhost' USING 'attendance_reader';
-- These roles do not filter class rows. Only the application verifies Classes.user_id.


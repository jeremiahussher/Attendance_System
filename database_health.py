"""Read-only diagnostics. No DDL, repairs, or automatic record removal."""
import re
import sqlite3
from contextlib import closing
from security_logging import db_path

FIELDS={
 "Users":"user_id username password_hash full_name role is_active",
 "Students":"student_id student_number full_name is_active",
 "Classes":"class_id user_id course_code course_name schedule",
 "ClassRoster":"roster_id class_id student_id",
 "Sessions":"session_id class_id recorded_by_user_id session_date",
 "AttendanceLines":"attendance_id session_id student_id status"
}
FK=[("Classes","user_id","Users","user_id"),("ClassRoster","class_id","Classes","class_id"),
    ("ClassRoster","student_id","Students","student_id"),("Sessions","class_id","Classes","class_id"),
    ("Sessions","recorded_by_user_id","Users","user_id"),("AttendanceLines","session_id","Sessions","session_id"),
    ("AttendanceLines","student_id","Students","student_id")]
UNIQUE={"Users":"username","Students":"student_number","ClassRoster":"class_id,student_id",
        "AttendanceLines":"session_id,student_id"}
CHECKS={"Users":["role in ('Admin','Professor')","is_active in (0,1)"],
        "Students":["is_active in (0,1)"],"AttendanceLines":["status in ('Present','Absent','Late')"]}


def read_sqlite(path=None):
    db=sqlite3.connect((path or db_path()).as_uri()+"?mode=ro",uri=True)
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    return db


def query(db,sql):
    with closing(db.cursor()) as cur:
        cur.execute(sql)
        return [tuple(row.values()) if isinstance(row,dict) else tuple(row) for row in cur.fetchall()]


def counts(db):
    return {t:query(db,"SELECT COUNT(*) FROM "+t)[0][0] for t in FIELDS}


def inspect(db):
    mysql=not isinstance(db,sqlite3.Connection)
    result=dict(engine="MySQL" if mysql else "SQLite",version="Unknown",size=None,
                tables=0,counts={},findings=[],status="Healthy",connected=True)
    def flag(title,action,level="Critical"):
        result["findings"].append((level,title,action))
        if level=="Critical" or result["status"]=="Healthy":
            result["status"]=level
    def one(sql):
        return query(db,sql)[0][0]
    try:
        if mysql:
            result["version"]=one("SELECT VERSION()")
            tables=query(db,"SELECT TABLE_NAME,ENGINE,DATA_LENGTH+INDEX_LENGTH FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()")
            result["size"]=sum(int(r[2] or 0) for r in tables)
            if any(r[1]!="InnoDB" for r in tables):
                flag("Non-InnoDB table","Review transactional storage with the DBA.")
        else:
            result["version"]=one("SELECT sqlite_version()")
            result["size"]=one("PRAGMA page_size")*one("PRAGMA page_count")
            tables=query(db,"SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
            if one("PRAGMA integrity_check")!="ok":
                flag("SQLite integrity failure","Preserve a copy and consult the DBA immediately.")
            if query(db,"PRAGMA foreign_key_check"):
                flag("SQLite foreign-key failure","Review orphaned records against a verified backup.")
        result["tables"]=len(tables)
        if {r[0].lower() for r in tables}!={t.lower() for t in FIELDS}:
            flag("Unexpected table inventory","Compare with schema.sql before using this database.")
            return result
        for t,fields in FIELDS.items():
            if mysql:
                cols=query(db,"SHOW COLUMNS FROM "+t)
                names=[r[0] for r in cols]
                pk=[r[0] for r in cols if r[3]=="PRI"]
                nullable=[r[0] for r in cols if r[2]=="YES"]
                ddl=query(db,"SHOW CREATE TABLE "+t)[0][1]
                idx=query(db,"SHOW INDEX FROM "+t)
                keys={",".join(r[4] for r in sorted(idx,key=lambda r:r[3]) if r[2]==k)
                      for k in {r[2] for r in idx if not r[1]}}
            else:
                cols=query(db,"PRAGMA table_info("+t+")")
                names=[r[1] for r in cols]
                pk=[r[1] for r in cols if r[5]]
                nullable=[r[1] for r in cols if not r[3] and not r[5]]
                ddl=one("SELECT sql FROM sqlite_master WHERE lower(name)=lower('"+t+"')")
                keys={",".join(c[2] for c in query(db,'PRAGMA index_info("'+r[1].replace('"','""')+'")'))
                      for r in query(db,"PRAGMA index_list("+t+")") if r[2] and not r[4]}
            if names!=fields.split() or pk!=fields.split()[:1] or nullable!=(["schedule"] if t=="Classes" else []):
                flag(t+" columns or primary key differ","Review required fields and nullability.")
            if t in UNIQUE and UNIQUE[t] not in keys:
                flag(t+" missing unique constraint","Review duplicate keys before a DBA migration.")
            normal=lambda v:re.sub(r"[\s`()]|_utf8mb4|_utf8mb3","",v.lower())
            text=normal(ddl)
            for check in CHECKS.get(t,[]):
                if "check"+normal(check) not in text or "notenforced" in text:
                    flag(t+" missing or unexpected CHECK","Review the permitted status and role values.")
            for table,col,parent,ref in FK:
                if table!=t: continue
                if mysql:
                    # MySQL omits default RESTRICT actions from SHOW CREATE.
                    ok=one(f"""SELECT COUNT(*) FROM information_schema.KEY_COLUMN_USAGE k
                      JOIN information_schema.REFERENTIAL_CONSTRAINTS r ON k.CONSTRAINT_SCHEMA=r.CONSTRAINT_SCHEMA
                      AND k.CONSTRAINT_NAME=r.CONSTRAINT_NAME AND k.TABLE_NAME=r.TABLE_NAME
                      WHERE k.TABLE_SCHEMA=DATABASE() AND k.REFERENCED_TABLE_SCHEMA=DATABASE()
                      AND k.TABLE_NAME='{t}' AND k.COLUMN_NAME='{col}' AND k.REFERENCED_TABLE_NAME='{parent}'
                      AND k.REFERENCED_COLUMN_NAME='{ref}' AND r.DELETE_RULE IN ('RESTRICT','NO ACTION')
                      AND r.UPDATE_RULE='CASCADE'""")
                else:
                    ok=any(r[2:7]==(parent,col,ref,"CASCADE","RESTRICT") for r in query(db,"PRAGMA foreign_key_list("+t+")"))
                if not ok:
                    flag(t+"."+col+" foreign key","Compare references and actions with schema.sql.")
                if one(f"SELECT COUNT(*) FROM {t} a LEFT JOIN {parent} b ON b.{ref}=a.{col} WHERE b.{ref} IS NULL"):
                    flag(t+" missing parent "+parent,"Investigate missing references without deleting history.")
        result["counts"]=counts(db)
        for t,key in UNIQUE.items():
            if query(db,f"SELECT COUNT(*) FROM {t} GROUP BY {key} HAVING COUNT(*)>1 LIMIT 1"):
                flag("Duplicate "+t+" key","Reconcile identifiers with source records.")
        for label,sql in [
            ("Invalid attendance status","AttendanceLines WHERE status NOT IN ('Present','Late','Absent')"),
            ("Invalid staff status or role","Users WHERE is_active NOT IN (0,1) OR role NOT IN ('Admin','Professor')"),
            ("Invalid student status","Students WHERE is_active NOT IN (0,1)"),
            ("Invalid class assignment","Classes c JOIN Users u USING(user_id) WHERE u.role<>'Professor'"),
            ("Incomplete attendance session","Sessions s LEFT JOIN AttendanceLines a USING(session_id) WHERE a.attendance_id IS NULL")]:
            n=one("SELECT COUNT(*) FROM "+sql)
            if n:
                flag(f"{label} ({n})","Review with the responsible administrator before making corrections.")
        if one("SELECT COUNT(*) FROM Classes c JOIN Users u USING(user_id) WHERE u.is_active=0"):
            flag("Inactive instructor assigned","Review teaching assignments. Preserve prior records.","Warning")
    except Exception:
        flag("Some checks could not run","Check metadata access, schema and database connectivity.","Unable to verify")
    return result


if __name__=="__main__":
    import server
    with closing(server.connect() if server.MYSQL else read_sqlite()) as db:
        print(inspect(db))


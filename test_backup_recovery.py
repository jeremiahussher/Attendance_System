"""Destructive steps are confined to a newly created, empty laboratory database."""
from contextlib import closing
from pathlib import Path
import os
import secrets
import tempfile
import time
import statistics
import sqlite3

import pymysql
import backup_manager as b
import database_health as h
from recovery_manager import restore
import server as s
from security_logging import storage
PREFIX="at"+secrets.token_hex(4)+"_"


def schema_script(db,filename):
    sql=Path(filename).read_text(encoding="utf8")
    clean="\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
    results=[]
    for stmt in clean.split(";"):
        if stmt.strip():
            stmt=stmt.replace("attendance_management_db",os.environ["MYSQL_DATABASE"])
            results.append(h.query(db,stmt.replace("'at_","'"+PREFIX).replace("'attendance_","'"+PREFIX+"attendance_")))
    return results


def lab_mysql():
    # Additional safeguards because this lab creates accounts and roles.
    if (os.getenv("ATTEND_DISPOSABLE")!="YES" or os.getenv("MYSQL_HOST")!="127.0.0.1"
            or os.getenv("MYSQL_PORT")!="35387" or not os.environ["MYSQL_DATABASE"].endswith("_test")):
        raise RuntimeError("Only the explicit loopback lab is supported for privilege demonstrations")
    dest="at"+secrets.token_hex(5)+"_restore_test"
    with closing(s.connect()) as db:
        if h.query(db,"SHOW TABLES"):
            raise RuntimeError("Use a fresh disposable MySQL instance without existing lab accounts")
        h.query(db,"CREATE DATABASE "+dest+" CHARACTER SET utf8mb4")
        for name in ("report","runtime","backup","restore"):
            pw=secrets.token_urlsafe(32)
            db.cursor().execute("CREATE USER '"+PREFIX+name+"'@'localhost' IDENTIFIED BY %s",(pw,))
            os.environ[name.upper()+"_USER"]=PREFIX+name
            os.environ[name.upper()+"_PASSWORD"]=pw
        h.query(db,"GRANT CREATE, INSERT, SELECT, REFERENCES ON "+dest+".* TO '"+PREFIX+"restore'@'localhost'")
    return dest


def role_checks():
    with closing(s.connect()) as db:
        schema_script(db,"database_security.sql")
        statements=schema_script(db,"transaction_examples.sql")
        assert statements[9]==[(3,)] and statements[-2:]==[[(0,)],[(0,)]],statements
        print("Roles, savepoint, commit and rollback passed",h.query(db,"SELECT VERSION()"))
    with closing(pymysql.connect(database=os.environ["MYSQL_DATABASE"],**b.mysql_options("REPORT"))) as reader:
        assert h.query(reader,"SELECT COUNT(*) FROM Students")[0][0]==5
        for sql in ["UPDATE Students SET is_active=0 WHERE student_id=1","SELECT password_hash FROM Users"]:
            try:
                h.query(reader,sql)
            except pymysql.MySQLError as exc:
                assert exc.args[0] in (1142,1143),exc.args[0]
            else:
                raise AssertionError("Missing permission boundary")
        print("Reader SELECT allowed, UPDATE and hash access denied")
    with closing(pymysql.connect(database=os.environ["MYSQL_DATABASE"],**b.mysql_options("RUNTIME"))) as runtime:
        result=h.inspect(runtime)
        print("Runtime health",result["status"],result["findings"])
        assert result["status"]=="Healthy"


def content(db):
    return {t:h.query(db,"SELECT * FROM "+t+" ORDER BY 1") for t in h.FIELDS}


def drill():
    with closing(s.connect()) as db:
        before=content(db)
        assert h.inspect(db)["status"]=="Healthy",h.inspect(db)
    m=b.create()
    name=m["name"]
    print("Verified full backup",name,m["size"],m["counts"])
    assert b.verify(name)["sha256"]==m["sha256"]
    f=b.trusted(name)
    raw=f.read_bytes()
    f.write_bytes(raw+b"wrong")
    try:
        b.verify(name)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid checksum accepted")
    f.write_bytes(raw)
    b.verify(name)
    for bad in ("../"+name,"fake.sql",name+".txt"):
        try:
            b.verify(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid backup selection")
    with closing(s.connect()) as source:
        source.cursor().execute("DELETE FROM AttendanceLines WHERE student_id=3")
        source.commit()
        assert len(content(source)["AttendanceLines"])==2
    result=restore(name,destination)
    print("Recovery",result)
    if s.MYSQL:
        db=pymysql.connect(database=destination,**b.mysql_options("RESTORE"))
    else:
        db=h.read_sqlite(storage()/result["target"])
    with closing(db):
        assert content(db)==before
    print("Restored rows identical on all six tables")
    with closing(s.connect()) as original:
        assert len(content(original)["AttendanceLines"])==2


def benchmark():
    from datetime import date,timedelta
    with closing(s.connect()) as db:
        cur=db.cursor()
        marker="%s" if s.MYSQL else "?"
        # 10 sections and 500 meetings each, 20 learners per section.
        def many(table,columns,rows):
            cols=columns.split(",")
            cur.executemany("INSERT INTO "+table+"("+columns+") VALUES("+",".join([marker]*len(cols))+")",rows)
        many("Classes","user_id,course_code,course_name",[(2,"LAB"+str(k),"Lab section") for k in range(10)])
        many("Students","student_number,full_name",[("LAB"+str(k),"Learner "+str(k)) for k in range(20)])
        many("ClassRoster","class_id,student_id",[(c,i) for c in range(6,16) for i in range(6,26)])
        many("Sessions","class_id,recorded_by_user_id,session_date",[(6+i%10,2,str(date(2025,10,1)+timedelta(days=i//10))) for i in range(5000)])
        ids=[r[0] for r in h.query(db,"SELECT session_id FROM Sessions WHERE class_id>=6")]
        many("AttendanceLines","session_id,student_id,status",[(k,i,("Present","Late","Absent","Present","Present")[(i*k)%5]) for k in ids for i in range(6,26)])
        db.commit()
        query="""SELECT s.session_id,s.session_date,a.student_id,a.status FROM Sessions s
             JOIN AttendanceLines a USING(session_id) WHERE s.class_id=6
             AND s.session_date BETWEEN '2026-12-01' AND '2026-12-07' ORDER BY s.session_date,s.session_id"""
        def measure():
            print(h.query(db,("EXPLAIN " if s.MYSQL else "EXPLAIN QUERY PLAN ")+query))
            assert len(h.query(db,query))==140
            runs=[]
            for _ in range(25):
                start=time.perf_counter()
                h.query(db,query)
                runs.append((time.perf_counter()-start)*1000)
            print("Median ms",round(statistics.median(runs),4))
        if s.MYSQL:
            for table in ("Sessions","AttendanceLines","ClassRoster"):
                print(table,{r[2] for r in h.query(db,"SHOW INDEX FROM "+table)})
        analyze="ANALYZE TABLE Sessions, AttendanceLines" if s.MYSQL else "ANALYZE"
        h.query(db,analyze)
        measure()
        h.query(db,"CREATE INDEX ix_sessions_class_date ON Sessions(class_id,session_date)")
        h.query(db,analyze)
        measure()
        if s.MYSQL:
            print(h.query(db,"CHECK TABLE Sessions,AttendanceLines"))


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ["ATTEND_DB"]=str(Path(temp)/"fictional.db")
        os.environ["ATTEND_STORAGE"]=str(Path(temp)/"ops")
        destination=lab_mysql() if s.MYSQL else None
        with s.app.app_context():
            s.init(True)
            if not s.MYSQL:
                s.run("INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES(1,2,'2026-12-01')")
                for i,mark in enumerate(("Present","Late","Absent"),1):
                    s.run("INSERT INTO AttendanceLines(session_id,student_id,status) VALUES(1,?,?)",i,mark)
                s.g.db.commit()
        if s.MYSQL:
            role_checks()
        drill()
        benchmark()


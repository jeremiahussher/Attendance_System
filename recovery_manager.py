"""Restore only into a new SQLite file or empty, pre-provisioned MySQL drill schema."""
import argparse
from contextlib import closing
import json
import os
import re
import sqlite3
import tempfile
import time
import pymysql
import backup_manager as backup
import database_health as health
from security_logging import audit, storage, now


def restore(name,target=None):
    started=time.monotonic()
    start=now()
    try:
        meta=backup.verify(name)
        source=backup.trusted(name)
        if backup.engine()=="SQLite":
            if target is not None:
                raise ValueError("SQLite always uses a fresh directory")
            dest=tempfile.mkdtemp(prefix="recovery-",dir=storage())
            path=storage()/dest/"recovered.db"
            path.touch(exist_ok=False,mode=0o600)
            with closing(health.read_sqlite(source)) as original, closing(sqlite3.connect(path)) as copy:
                original.backup(copy)
            db=health.read_sqlite(path)
            label=path.parent.name+"/"+path.name
        else:
            if (not target or not re.fullmatch("[A-Za-z0-9_]+_restore_test",target)
                    or target.lower()==os.environ["MYSQL_DATABASE"].lower()):
                raise ValueError("Choose a different empty *_restore_test schema")
            opts=backup.mysql_options("RESTORE")
            with closing(pymysql.connect(database=target,**opts)) as check:
                if health.query(check,"SHOW TABLES"):
                    raise ValueError("Target must be empty")
            with source.open("rb") as stream:
                backup.mysql_tool("mysql","RESTORE",["--binary-mode","--local-infile=0",target],stdin=stream)
            db=pymysql.connect(database=target,**opts)
            label=target
        with closing(db):
            result=health.inspect(db)
            joins=health.query(db,"""SELECT COUNT(*) FROM AttendanceLines a
                 JOIN Sessions s USING(session_id) JOIN Students p USING(student_id)
                 JOIN Classes c USING(class_id)""")[0][0]
            if (result["status"] not in ("Healthy","Warning") or result["counts"]!=meta["counts"]
                    or joins!=meta["counts"]["AttendanceLines"] or backup.digest(source)!=meta["sha256"]):
                raise ValueError("Restored records failed verification")
        report=dict(start=start,end=now(),target=label,counts=result["counts"],joined=joins,
                    health=result["status"],elapsed=round(time.monotonic()-started,3))
        audit("Recovery","Restore verification")
        return report
    except Exception:
        audit("Recovery","Restore verification","Failed")
        raise


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("name")
    cli.add_argument("--mysql-target")
    args=cli.parse_args()
    try:
        print(json.dumps(restore(args.name,args.mysql_target),indent=2))
    except Exception as exc:
        raise SystemExit("Recovery failed ("+type(exc).__name__+"). Keep the recovery copy isolated.")


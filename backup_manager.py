"""Full backups and non-destructive retention reporting. Never accepts a client path."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import threading
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import pymysql
import database_health as health
from security_logging import ZONE, storage, audit, now

mutex = threading.RLock()
NAME = re.compile(r"AttendTrack_Backup_\d{4}-\d\d-\d\d_\d{6}(?:_\d+)?\.(db|sql)")


def engine():
    return "MySQL" if os.getenv("MYSQL_DATABASE") else "SQLite"


def trusted(name):
    if not NAME.fullmatch(name) or name.endswith(".db") != (engine()=="SQLite"):
        raise ValueError("Unrecognized backup")
    f=storage()/name
    for p in (f,f.with_suffix(".json")):
        if p.is_symlink() or p.resolve().parent!=storage().resolve():
            raise ValueError("Untrusted location")
    return f


def digest(f):
    with f.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def manifest(f,m):
    with tempfile.NamedTemporaryFile("w",dir=storage(),delete=False,encoding="utf8") as stream:
        json.dump(m,stream,indent=2)
    Path(stream.name).replace(f.with_suffix(".json"))


def history():
    records=[]
    for path in sorted(storage().glob("AttendTrack_Backup_*.json"),reverse=True):
        try:
            if path.is_symlink():
                continue
            m=json.loads(path.read_text(encoding="utf8"))
            f=trusted(m["name"])
            if f.with_suffix(".json")!=path or m["engine"]!=engine():
                continue
            datetime.fromisoformat(m["created"])
            if not f.is_file() or f.stat().st_size!=m["size"]:
                m["status"]="Missing or changed"
            records.append(m)
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return records


def mysql_options(role):
    host=os.getenv(role+"_HOST",os.getenv("MYSQL_HOST","localhost"))
    user=os.environ[role+"_USER"]
    if user.lower()=="root" or user==os.getenv("MYSQL_USER"):
        raise ValueError("Use a separate restricted operator")
    return dict(user=user,password=os.environ[role+"_PASSWORD"],host=host,
                port=int(os.getenv(role+"_PORT",os.getenv("MYSQL_PORT","3306"))),charset="utf8mb4")


def mysql_tool(program,role,arguments,**streams):
    options=mysql_options(role)
    binary=Path(os.getenv("MYSQL_BIN",""))/program
    if os.name=="nt":
        binary=binary.with_suffix(".exe")
    # Only the option file's name is visible to process-list viewers.
    with tempfile.TemporaryDirectory(dir=storage()) as directory:
        cnf=Path(directory)/"client.cnf"
        def quote(value):
            return str(value).replace("\\","\\\\").replace('"','\\"').replace("\n","\\n").replace("\r","\\r")
        cnf.write_text("[client]\n"+"".join(f'{k}="{quote(v)}"\n' for k,v in options.items() if k!="charset"),encoding="utf8")
        env={k:v for k,v in os.environ.items() if "PASSWORD" not in k and k not in ("MYSQL_PWD","SECRET_KEY")}
        result=subprocess.run([str(binary),"--defaults-file="+str(cnf),"--no-login-paths",
                               "--default-character-set=utf8mb4",*arguments],
                              env=env,stderr=subprocess.PIPE,timeout=900,**streams)
        if result.returncode or result.stderr.strip():
            raise RuntimeError("MySQL tool error or warning. Check client and privileges.")


def inspect_dump(path):
    counts={t:0 for t in health.FIELDS}
    found=set()
    with path.open(encoding="utf8") as stream:
        for line in stream:
            create=re.match(r"CREATE TABLE `(\w+)`",line,re.I)
            row=re.match(r"INSERT INTO `(\w+)` VALUES ",line,re.I)
            if create or row:
                key=next(t for t in counts if t.lower()==(create or row)[1].lower())
                if create:
                    found.add(key)
                else:
                    counts[key]+=1
    if found!=set(counts) or not line.startswith("-- Dump completed"):
        raise ValueError("Incomplete SQL dump")
    return counts


def snapshot(path):
    if engine()=="SQLite":
        with closing(health.read_sqlite()) as db, closing(sqlite3.connect(path)) as copy:
            before=health.counts(db)
            db.backup(copy)
        return before
    name=os.environ["MYSQL_DATABASE"]
    if not re.fullmatch(r"[a-zA-Z0-9_]+",name):
        raise ValueError("Unexpected database identifier")
    with closing(pymysql.connect(database=name,**mysql_options("BACKUP"))) as db:
        tables=health.query(db,"SELECT TABLE_NAME,ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()")
        if len(tables)!=6 or any(row[1]!="InnoDB" for row in tables):
            raise ValueError("Expected six InnoDB tables")
        before=health.counts(db)
    with path.open("wb") as out:
        mysql_tool("mysqldump","BACKUP",["--single-transaction","--quick","--no-tablespaces",
            "--skip-extended-insert","--skip-triggers","--skip-add-locks","--skip-disable-keys",
            "--skip-add-drop-table","--set-gtid-purged=OFF",name],stdout=out)
    return before


def verify(name,actor=None):
    with mutex:
        f=trusted(name)
        m=json.loads(f.with_suffix(".json").read_text(encoding="utf8"))
        try:
            if m["name"]!=name or m["engine"]!=engine() or m["sha256"]!=digest(f) or f.stat().st_size!=m["size"]:
                raise ValueError("Checksum mismatch")
            if engine()=="SQLite":
                with closing(health.read_sqlite(f)) as db:
                    result=health.inspect(db)
                    if result["status"] not in ("Healthy","Warning"):
                        raise ValueError("Schema or integrity failure")
                    counts=result["counts"]
            else:
                counts=inspect_dump(f)
            if counts!=m["counts"]:
                raise ValueError("Count mismatch")
        except Exception:
            m["status"]="Failed"
            manifest(f,m)
            audit("Backup","Verify","Failed",actor)
            raise
        m.update(status="Verified",verified=now())
        manifest(f,m)
        audit("Backup","Verify",actor=actor)
        return m


def create(schedule="manual",actor=None):
    with mutex:
        start=datetime.now(ZONE)
        ext=".db" if engine()=="SQLite" else ".sql"
        f=trusted(start.strftime("AttendTrack_Backup_%Y-%m-%d_%H%M%S_%f")+ext)
        try:
            f.touch(mode=0o600,exist_ok=False)
            counts=snapshot(f)
            manifest(f,dict(name=f.name,engine=engine(),created=start.isoformat(timespec="seconds"),
                size=f.stat().st_size,counts=counts,sha256=digest(f),status="Pending",schedule=schedule))
            m=verify(f.name,actor)
        except Exception:
            audit("Backup","Create","Failed",actor)
            raise
        audit("Backup","Create "+schedule,actor=actor)
        return m


def preview(days):
    if days<1:
        raise ValueError("Positive retention days required")
    cutoff=datetime.now(ZONE)-timedelta(days=days)
    good=[m for m in history() if m["status"]=="Verified"]
    return [m["name"] for m in good[1:] if datetime.fromisoformat(m["created"])<cutoff]


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["create","verify","history","preview"])
    parser.add_argument("--name")
    parser.add_argument("--schedule",choices=["manual","daily","weekly","monthly"],default="manual")
    parser.add_argument("--days",type=int,default=int(os.getenv("ATTEND_RETENTION_DAYS","30")))
    args=parser.parse_args()
    try:
        print(json.dumps(dict(create=lambda:create(args.schedule),verify=lambda:verify(args.name or ""),
                              history=history,preview=lambda:preview(args.days))[args.action](),indent=2))
    except Exception as exc:
        raise SystemExit("Backup operation failed ("+type(exc).__name__+"). Check storage, configuration and verification history.")


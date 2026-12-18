"""Private data directory, audit trail and single-process authentication controls."""
import hashlib
import logging
import os
import secrets
import subprocess
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo
import json

ZONE = ZoneInfo("Asia/Manila")
BASE = Path(__file__).resolve().parent
guard = threading.RLock()
sessions = {}
attempts = defaultdict(deque)


def now():
    return datetime.now(ZONE).isoformat(timespec="seconds")


def db_path():
    return Path(os.getenv("ATTEND_DB", BASE / "attendtrack.db")).resolve()


def storage():
    default = Path(os.getenv("LOCALAPPDATA", Path.home())) / "AttendTrack"
    root = Path(os.getenv("ATTEND_STORAGE", default)).resolve()
    if root == BASE or BASE in root.parents:
        raise ValueError("Select a private folder outside the project.")
    mysql = os.getenv("MYSQL_DATABASE")
    identity = "|".join([os.getenv("MYSQL_HOST","localhost"),os.getenv("MYSQL_PORT","3306"),mysql]) if mysql else str(db_path())
    key = hashlib.sha256(identity.encode()).hexdigest()[:20]
    folder = root / (("mysql-" if mysql else "sqlite-")+key if mysql or db_path()!=BASE/"attendtrack.db" else "sqlite-main")
    return protect(folder)


@lru_cache(maxsize=32)
def protect(folder):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name == "nt":
        sid = subprocess.check_output(["whoami","/user","/fo","csv","/nh"]).decode(errors="replace").strip().split(",")[-1].strip('"')
        subprocess.run(["icacls",str(folder),"/inheritance:r","/grant:r",
                        "*"+sid+":(OI)(CI)F","*S-1-5-18:(OI)(CI)F"],
                       check=True,capture_output=True)
    else:
        folder.chmod(0o700)
    return folder


def audit(category,action,result="Success",actor=None,record=None):
    # Callers pass constant event names and integer identifiers only.
    try:
        event = dict(timestamp=now(),category=category,action=action,result=result,
                     actor=int(actor) if actor else None,record=int(record) if record else None)
        with guard:
            folder=storage()
            path=folder/("audit-"+event["timestamp"][:10]+".jsonl")
            if path.exists() and path.stat().st_size>2_000_000:
                path.rename(folder/(path.stem+"-"+secrets.token_hex(5)+".jsonl"))
            with path.open("a",encoding="utf8") as out:
                out.write(json.dumps(event)+"\n")
    except Exception:
        logging.error("Audit event could not be written. Check storage permissions and space.")


def events():
    result=[]
    for path in storage().glob("audit-*.jsonl"):
        with path.open(encoding="utf8",errors="replace") as stream:
            for line in stream:
                try:
                    item=json.loads(line)
                    if isinstance(item,dict) and all(isinstance(item.get(k),str) for k in ("timestamp","category","action","result")):
                        result.append(item)
                except ValueError:
                    continue
    return sorted(result,key=lambda e:e["timestamp"],reverse=True)


def strong(value):
    return (12<=len(value)<=128 and not value.isspace()
            and sum(any(test(c) for c in value) for test in
                    (str.islower,str.isupper,str.isdigit,lambda c:not c.isalnum() and not c.isspace()))>=3)


def login_allowed(ip,username,failed=False,success=False):
    limit=max(1,int(os.getenv("ATTEND_LOGIN_LIMIT","5")))
    seconds=max(1,int(os.getenv("ATTEND_COOLDOWN","300")))
    current=time.monotonic()
    with guard:
        for key in list(attempts):
            q=attempts[key]
            if not q or current-q[-1]>=seconds:
                del attempts[key]
        for key,bound in [(("user",username.casefold()),limit),(("ip",ip),limit*5)]:
            if success:
                if key[0]=="user":
                    attempts.pop(key,None)
                continue
            q=attempts[key]
            if failed:
                q.append(current)
            elif len(q)>=bound:
                return False
        return True


def issue(cookie,uid):
    with guard:
        sessions.pop(cookie.get("ticket"),None)
        cookie.clear()
        cookie.permanent=True
        ticket=secrets.token_urlsafe(32)
        cookie.update(uid=uid,ticket=ticket,csrf=secrets.token_hex(24))
        sessions[ticket]=(uid,time.monotonic()+max(1,int(os.getenv("ATTEND_SESSION_MINUTES","240")))*60)


def valid(cookie):
    with guard:
        instant=time.monotonic()
        for key,(_,expiry) in list(sessions.items()):
            if expiry<=instant:
                sessions.pop(key,None)
        return sessions.get(cookie.get("ticket"),(None,))[0]==cookie.get("uid") and bool(cookie.get("uid"))


def revoke(uid):
    with guard:
        for key,(user,_) in list(sessions.items()):
            if user==uid:
                del sessions[key]


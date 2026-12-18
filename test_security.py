"""Staff security and browser checks against empty disposable databases."""
import os
import sys
import tempfile
import subprocess
import threading
from pathlib import Path
from contextlib import closing

import server as s
import database_health as h
import security_logging as sec

DEMO="SampleOnly42!"
ALT="TestOnly!Pass709"


def exercise():
    def client():
        c=s.app.test_client()
        c.get("/login")
        return c
    def post(c,path="/",**data):
        with c.session_transaction() as state:
            data["csrf"]=state["csrf"]
        return c.post(path,data=data)
    def login(c,user,password=DEMO):
        c.get("/login")
        return post(c,action="login",username=user,password=password)

    visitor=client()
    for path in ["/database","/activity","/settings","/?csv=1","/?xlsx=1","/attendance/pending?class_id=1"]:
        assert visitor.get(path).status_code==403,path
    assert visitor.get("/assets/attendtrack.db").status_code==404
    assert visitor.get("/scan").status_code==200
    for _ in range(5):
        assert login(visitor,"areyes","bad").status_code==302
    assert login(visitor,"areyes").status_code==429
    sec.attempts.clear()
    admin,teacher=client(),client()
    login(admin,"areyes")
    login(teacher,"mgarcia")
    for path in ["/database","/activity","/?class_id=3&xlsx=1","/attendance/pending?class_id=3"]:
        assert teacher.get(path).status_code==403,path
    assert admin.post("/database",data=dict(action="create")).status_code==403
    assert post(teacher,"/database",action="create").status_code==403
    assert post(teacher,"/settings",action="reset",target=1,confirmed="yes").status_code==403
    assert post(admin,"/settings",action="reset",target=2).status_code==400
    assert admin.get("/database").status_code==200
    assert teacher.get("/settings").status_code==200
    assert post(teacher,"/settings",action="change",current=DEMO,new=ALT,confirm=ALT).status_code==302
    assert teacher.get("/settings").status_code==403
    login(teacher,"mgarcia",ALT)
    assert teacher.get("/settings").status_code==200
    assert post(admin,"/settings",action="reset",target=2,confirmed="yes",current=DEMO,new=DEMO,confirm=DEMO).status_code==302
    assert teacher.get("/settings").status_code==403
    login(teacher,"mgarcia")
    with teacher.session_transaction() as state:
        sec.sessions[state["ticket"]]=(2,0)
    assert teacher.get("/settings").status_code==403
    stale=admin.get_cookie("attendtrack_session").value
    post(admin,action="logout")
    admin.set_cookie("attendtrack_session",stale)
    assert admin.get("/database").status_code==403
    assert all(DEMO not in str(e) and ALT not in str(e) and stale not in str(e) for e in sec.events())
    print("Authorization, CSRF, cooldown, staff password change, reset, expiry, logout replay and log checks passed")

    with closing(s.connect()) as db:
        cur=db.cursor()
        cur.execute("UPDATE Users SET role='Admin' WHERE user_id=2")
        assert h.inspect(db)["status"]=="Critical"
        db.rollback()
        cur.execute("UPDATE Users SET is_active=0 WHERE user_id=2")
        assert h.inspect(db)["status"]=="Warning"
        db.rollback()
        cur.execute("INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES(1,2,'2026-12-10')")
        sid=cur.lastrowid
        assert h.inspect(db)["status"]=="Critical"
        sql=f"INSERT INTO AttendanceLines(session_id,student_id,status) VALUES({sid},1,'Present')"
        cur.execute(sql)
        try:
            cur.execute(sql)
        except (s.sqlite3.IntegrityError,s.pymysql.IntegrityError):
            db.rollback()
        else:
            raise AssertionError("Unique key missing")
        assert h.counts(db)["Sessions"]==0
        cur.execute("INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES(1,2,'2026-12-11')")
        sid=cur.lastrowid
        for i in (1,2,3):
            cur.execute(f"INSERT INTO AttendanceLines(session_id,student_id,status) VALUES({sid},{i},'Present')")
        db.commit()
        assert h.inspect(db)["status"]=="Healthy"
        cur.execute("UPDATE Students SET is_active=0 WHERE student_id=1")
        cur.execute("DELETE FROM ClassRoster WHERE student_id=2")
        assert h.inspect(db)["status"]=="Healthy"
        db.rollback()
        with closing(s.sqlite3.connect(":memory:")) as empty:
            assert h.inspect(empty)["status"]=="Critical"
    subprocess.run([sys.executable,"-c","import server,database_health as h; db=server.connect(); assert h.counts(db)['AttendanceLines']==3;db.close()"],check=True)
    print("Real duplicate-key rollback, commit and fresh interpreter persistence passed")


def browser():
    from waitress import create_server
    from playwright.sync_api import sync_playwright,expect
    http=create_server(s.app,host="127.0.0.1",port=0)
    threading.Thread(target=http.run,daemon=True).start()
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel="chrome")
            t=b.new_page()
            t.set_default_timeout(15000)
            errors=[]
            t.on("pageerror",lambda error:errors.append(str(error)))
            t.goto("http://127.0.0.1:"+str(http.effective_port)+"/login")
            t.fill("[name=username]","areyes")
            t.fill("[name=password]",DEMO)
            t.click("form button")
            t.click('nav a[href="/database"]')
            expect(t.locator(".dbstats")).to_contain_text("Healthy")
            t.click("#theme")
            for tab in ("checks","security","recovery","maintenance","backup"):
                t.click(f'a[href="/database?tab={tab}"]')
                t.wait_for_selector(".management .card")
            if not s.MYSQL:
                t.click("text=Create Backup")
                t.click('dialog [value="ok"]')
                t.wait_for_selector("text=Verify Backup")
                t.click("text=Verify Backup")
                expect(t.locator(".notice")).to_contain_text("verified")
            t.set_viewport_size({"width":375,"height":812})
            t.click('nav a[href="/activity"]')
            t.fill('[name=search]',"Login")
            t.click("text=Filter")
            t.wait_for_selector(".management table")
            assert t.evaluate("document.documentElement.scrollWidth<=innerWidth")
            t.click('nav a[href="/settings"]')
            t.wait_for_selector('input[name=target],select[name=target]')
            t.click('nav a[href="/#overview"]')
            t.wait_for_selector("#overview .banner")
            assert not errors,errors
            b.close()
            print("Chrome admin tabs, logs, settings, dashboard navigation and mobile passed")
    finally:
        http.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(ATTEND_DB=str(Path(tmp)/"test.db"),ATTEND_STORAGE=str(Path(tmp)/"private"),
                          ATTEND_LOGIN_LIMIT="5",ATTEND_COOLDOWN="300")
        if s.MYSQL:
            if not os.environ["MYSQL_DATABASE"].endswith("_test"):
                raise RuntimeError("Empty test schema required")
            with closing(s.connect()) as db:
                if h.query(db,"SHOW TABLES"):
                    raise RuntimeError("Expected no tables")
        with s.app.app_context():
            s.init(True)
        exercise()
        browser()

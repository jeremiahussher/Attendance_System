"""Fictional Phase 6 fixtures in a temporary SQLite file or an empty *_test database."""
import csv
import io
import os
import tempfile
import threading
from pathlib import Path
from openpyxl import load_workbook
import server as s
import analytics as a


def fixture():
    if s.MYSQL:
        assert os.environ["MYSQL_DATABASE"].endswith("_test")
        with s.connect() as db:
            assert db.cursor().execute("SHOW TABLES")==0
    s.init(True)
    for i in range(18):
        student=s.run("INSERT INTO Students(student_number,full_name) VALUES(?,?)",
                      f"F-{i:02d}", f"Fixture {i:02d}" if i else "=SUM(1,2)").lastrowid
        s.run("INSERT INTO ClassRoster(class_id,student_id) VALUES(1,?)",student)
    for i in range(14):
        sid=s.run("INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES(1,2,?)",
                  f"2026-12-{max(1,i):02d}").lastrowid
        for student in [1,2,3,6,7]:
            if student==7 and i<10:
                continue
            status={1:"Present",2:"Absent",3:("Present","Late","Absent")[i%3],
                    6:"Present",7:"Late"}[student]
            s.run("INSERT INTO AttendanceLines(session_id,student_id,status) VALUES(?,?,?)",sid,student,status)
    for c,teacher,student in [(2,2,4),(3,3,5)]:
        sid=s.run("INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES(?,?,?)",
                  c,teacher,"2026-11-10").lastrowid
        s.run("INSERT INTO AttendanceLines(session_id,student_id,status) VALUES(?,?,'Present')",sid,student)
    s.run("UPDATE Students SET is_active=0 WHERE student_id=2")
    s.g.db.commit()
    if s.MYSQL:
        sql=Path("analytics_queries.sql").read_text(encoding="utf8")
        for statement in sql.split(";"):
            if statement.strip():
                cur=s.run(statement.replace("%","%%"))
                cur.fetchall()
        print("All MySQL statements executed")


def verify():
    limits=(5,10,20)
    assert [a.risk(n,k,limits) for n,k in [(4,4),(10,0),(10,1),(10,2)]]==[a.RISKS[i] for i in [3,0,1,2]]
    c=s.app.test_client()
    assert c.get("/?scope=1&xlsx=1").status_code==403
    def get(url):
        res=c.get("/?"+url)
        assert res.status_code==200,res.status_code
        return res.data
    def records(q):
        return list(csv.reader(io.StringIO(get(q+"&csv=1").decode("utf-8-sig"))))
    with c.session_transaction() as sess:
        s.security.issue(sess,2)
    assert c.get("/?scope=3&xlsx=1").status_code==403
    assert c.get("/?scope=1&student=5").status_code==403
    assert c.get("/?professor=3").status_code==403
    matrix=records("scope=1&kind=matrix")
    assert len(matrix)==22 and len([v for v in matrix[0] if "2026-12-01" in v])==2
    by={r[1]:r for r in matrix[1:]}
    assert by["2026-0001"][20]=="100.00%" and by["2026-0002"][20]=="0.00%"
    assert by["2026-0003"][20]=="35.71%"
    assert by["F-02"][20]=="N/A" and by["F-01"][3:13]==["—"]*10
    assert by["F-00"][0].startswith("'=")
    assert len(records("scope=1&search=ana&start=2026-12-01&end=2026-12-01"))==3
    assert len(records("scope=1&month=2026-11"))==1
    assert records("scope=1&kind=risk&status=Late&name=Cara")[1][9]=="35.71%"
    assert len(records("scope=1&risk=High+risk&kind=risk"))==3
    assert len(records("scope=0&kind=summary"))==3
    with c.session_transaction() as sess:
        s.security.issue(sess,1)
    assert len(records("scope=0&kind=summary"))==6
    assert len(records("scope=0&professor=3&kind=summary"))==2
    for kind in a.TITLES:
        book=load_workbook(io.BytesIO(get(f"scope=1&kind={kind}&xlsx=1")))
        sheet=book.active
        assert sheet["A2"].value==s.CAMPUS and sheet.freeze_panes
        assert not any(cell.data_type=="f" for row in sheet for cell in row)
        if kind=="matrix":
            assert sheet.freeze_panes.startswith("C")
            assert any(cell.number_format=="0.00%" for row in sheet for cell in row)
    print("Analytics, access, thresholds, CSV and re-opened Excel files passed")


def browser(out):
    from playwright.sync_api import sync_playwright
    from waitress import create_server
    http=create_server(s.app,host="127.0.0.1",port=0)
    origin="http://127.0.0.1:"+str(http.effective_port)
    threading.Thread(target=http.run,daemon=True).start()
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel="chrome")
            tab=b.new_page()
            errors=[]
            tab.on("pageerror",lambda e:errors.append(str(e)))
            tab.set_default_timeout(12000)
            tab.goto(origin+"/login")
            tab.fill("[name=username]","mgarcia")
            tab.fill("[name=password]","SampleOnly42!")
            tab.click("form button")
            tab.wait_for_selector("#interval")
            assert tab.evaluate("Object.keys(Chart.instances).length")==4
            for step in ["Weekly","Monthly","Daily"]:
                tab.select_option("#interval",step)
            tab.click("#theme")
            tab.click('.days [title*="2026-12-01"]')
            assert tab.locator(".day-detail p").count()==2
            tab.screenshot(path=str(out/"charts.png"),full_page=True)
            tab.click("nav a[href='#students']")
            tab.click("#students .pager button:last-child")
            tab.click("#students .pager button:first-child")
            tab.locator("#students a").first.click()
            tab.wait_for_selector("#students .calendar")
            tab.click(".print-profile")
            tab.wait_for_selector("#report .report-brand")
            tab.pdf(path=str(out/"profile.pdf"),prefer_css_page_size=True)
            for kind in ["risk","matrix","daily"]:
                tab.goto(origin+"/?scope=1&kind="+kind+"#report")
                tab.wait_for_selector("#report .report-grid")
                tab.pdf(path=str(out/(kind+".pdf")),prefer_css_page_size=True)
            tab.set_viewport_size({"width":375,"height":812})
            for name in ["overview","students","monitoring","report"]:
                tab.click(f"nav a[href='#{name}']")
                assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth"),name
            assert not errors,errors
            b.close()
            print("Chart, calendar, student, pagination, PDF and mobile checks passed")
    finally:
        http.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ATTEND_DB"]=str(Path(tmp)/"analytics.db")
        with s.app.app_context():
            fixture()
        verify()
        if not s.MYSQL:
            browser(Path(os.getenv("ATTEND_SCREENSHOTS",tmp)))


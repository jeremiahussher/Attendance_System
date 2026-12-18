"""Test a fresh temporary SQLite database or an explicitly named empty MySQL test database."""

import os
import tempfile
import unittest
import base64
import io
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from PIL import Image, ImageDraw
import checkins
import server as s


class AttendanceTest(unittest.TestCase):
    def test_network(self):
        for url in ["http://localhost:5050", "http://127.0.0.1", "http://127.1",
                    "http://0.0.0.0", "http://[::1]", "http://user@127.0.0.1"]:
            with self.assertRaises((ValueError, OSError)):
                checkins.network_url(url, 5050)
        self.assertEqual(checkins.network_url("http://192.168.10.2:5050/", 5050),
                         "http://192.168.10.2:5050")

    def test_workflow(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.environ["ATTEND_DB"] = tmp.name + "/test.db"
        if s.MYSQL:
            self.assertTrue(os.environ["MYSQL_DATABASE"].endswith("_test"))
            with s.connect() as db:
                self.assertEqual(db.cursor().execute("SHOW TABLES"), 0)
        with s.app.app_context():
            s.init(True)
        s.app.testing = True
        c = s.app.test_client()

        def post(action, expected=302, url="/?class_id=1", **data):
            c.get("/")
            with c.session_transaction() as cookie:
                data.update(csrf=cookie["csrf"], action=action)
            res = c.post(url, data=data)
            self.assertEqual(res.status_code, expected, res.data[:300])

        def login(username):
            post("login", username=username, password="SampleOnly42!")

        def counts():
            with s.app.app_context():
                s.g.db = s.connect()
                return [
                    s.one("SELECT COUNT(*) AS n FROM " + t)["n"]
                    for t in ["Sessions", "AttendanceLines"]
                ]

        login("mgarcia")
        self.assertEqual(c.get("/?class_id=3&csv=1").status_code, 403)
        post("student", 403)
        post("save", 409, mark_1="Late")
        post("save", 400, mark_1="Late", mark_2="Present", mark_3="Excused")
        self.assertEqual(counts(), [0, 0])
        marks = dict(mark_1="Late", mark_2="Absent", mark_3="Present")
        post("save", **marks)
        self.assertEqual(counts(), [1, 3])
        self.assertIn(b"33.33%", c.get("/").data)
        self.assertNotIn(b"Ana Cruz", c.get("/?end=2000-01-01&csv=1").data)
        marks["mark_1"] = "Present"
        sid = c.get("/?csv=1").data.splitlines()[1].split(b",")[1].decode()
        post("save", session_id=sid, **marks)
        self.assertIn(b"66.67%", c.get("/").data)
        post("logout")
        login("areyes")
        post("save", 403, **marks)
        post("toggleStudent", id=1)
        post(
            "user",
            username="teacher",
            full_name="Test Teacher",
            password="TestPassword1",
            role="Professor",
        )
        post("class", prof=6, name="Example", code="ABC", schedule="")
        post("enroll", url="/?class_id=6", id=2)
        post("logout")
        login("mgarcia")
        post("save", 409, **marks)
        self.assertIn(b"Ana Cruz", c.get("/?csv=1").data)
        post("save", mark_2="Present", mark_3="Absent")
        self.assertEqual(counts(), [2, 5])
        post("logout")
        login("areyes")
        post("toggleUser", id=2)
        post("logout")
        login("mgarcia")
        self.assertIn(b"Staff Login", c.get("/").data)
        self.assertIn(b"Staff sign in", c.get("/login").data)
        self.assertNotIn(b"School directory", c.get("/").data)
        # Restore the demo account and roster for the QR scenarios.
        login("areyes")
        post("toggleUser", id=2)
        post("toggleStudent", id=1)
        post("student", number="2026-0001", full_name="Duplicate")
        post("user", username="mgarcia", full_name="Duplicate", role="Admin", password="TestPassword1")
        with s.app.app_context():
            s.g.db = s.connect()
            self.assertEqual(s.one("SELECT COUNT(*) AS n FROM Students")["n"], 5)
            self.assertEqual(s.one("SELECT COUNT(*) AS n FROM Users")["n"], 6)
            tables = s.rows("SHOW TABLES" if s.MYSQL else
                            "SELECT name FROM sqlite_master WHERE type='table'")
            schema = {
                "Users": "user_id username password_hash full_name role is_active",
                "Students": "student_id student_number full_name is_active",
                "Classes": "class_id user_id course_code course_name schedule",
                "ClassRoster": "roster_id class_id student_id",
                "Sessions": "session_id class_id recorded_by_user_id session_date",
                "AttendanceLines": "attendance_id session_id student_id status",
            }
            names = {next(iter(row.values())).lower() for row in tables}
            self.assertEqual(names, {name.lower() for name in schema})
            for name, columns in schema.items():
                query = s.run("SELECT * FROM " + name + " WHERE 1=0")
                self.assertEqual([item[0] for item in query.description],columns.split())
        self.qr_cases(c, post, counts)

    def qr_cases(self, admin, admin_post, counts):
        s.app.config["PUBLIC_URL"] = "http://192.168.10.2:5050"
        self.addCleanup(checkins.activities.clear)
        self.addCleanup(s.app.config.pop, "PUBLIC_URL")

        def client(user=None):
            c = s.app.test_client()
            c.get("/")
            if user:
                submit(c, "/", action="login", username=user, password="SampleOnly42!")
                c.get("/")
            return c

        def submit(c, url, **fields):
            with c.session_transaction() as cookie:
                fields["csrf"] = cookie["csrf"]
            return c.post(url, data=fields, headers={"Accept": "application/json"})

        prof, other, student = client("mgarcia"), client("jcruz"), client()
        query = "?class_id=1"
        def action(name, **values):
            return submit(prof, "/attendance/" + name + query, **values)

        for unauthorized in (other, admin, student):
            self.assertEqual(submit(unauthorized, "/attendance/start"+query).status_code, 403)
        self.assertEqual(prof.post("/attendance/start"+query).status_code, 403)
        self.assertEqual(action("start",minutes=0).status_code,400)
        initial = action("start",minutes=2).get_json()
        self.assertTrue(initial["url"].startswith(s.app.config["PUBLIC_URL"]+"/check-in/"))
        self.assertEqual(action("start").status_code,409)
        self.assertEqual(submit(prof, "/attendance/start?class_id=3").status_code,403)
        self.assertEqual(prof.get(initial["image"]+query).mimetype,"image/png")
        key = initial["key"]
        activity = checkins.activities[1]
        url = urlsplit(initial["url"]).path
        self.assertNotIn(b"Ana Cruz",student.get(url).data)
        def png(draw):
            image = Image.new("RGB",(640,200),"white")
            if draw:
                ImageDraw.Draw(image).line([(10,50),(50,120),(150,10)],fill="black",width=4)
            buf = io.BytesIO()
            image.save(buf,"PNG")
            return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        signed = png(True)
        def scan(c, number="2026-0001", signature=signed, **data):
            return submit(c,url,number=number,signature=signature,**data).status_code

        self.assertEqual(scan(student,signature=png(False)),400)
        self.assertEqual(scan(student,signature="invalid"),400)
        self.assertEqual(scan(student,status="Present"),400)
        self.assertEqual(scan(student,"2026-0004"),403)
        admin_post("toggleStudent", id=1)
        self.assertEqual(scan(student),403)
        admin_post("toggleStudent", id=1)
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(scan,[student,client()])), [200,409])
        self.assertEqual(scan(student),409)
        pic = "/attendance/signature/1"+query+"&key="+key
        self.assertEqual(prof.get(pic).mimetype,"image/png")
        self.assertEqual(other.get(pic).status_code,403)
        self.assertEqual(student.get(pic).status_code,403)
        self.assertEqual(counts(),[2,5])
        activity.until = 0
        self.assertEqual(scan(student,"2026-0002"),410)
        self.assertIn(1,activity.submissions)
        self.assertEqual(activity.submissions[1]["suggested"],"Present")
        activity.cutoff = 0
        renewed = action("regenerate",key=key).get_json()
        self.assertEqual(student.get(url).status_code,410)
        url = urlsplit(renewed["url"]).path
        self.assertEqual(scan(student),409)
        self.assertEqual(scan(student,"2026-0002"),200)
        self.assertEqual(activity.submissions[2]["suggested"],"Late")
        marks = dict(mark_1="Late",mark_2="Absent",mark_3="Present")
        self.assertEqual(action("confirm",key=key,revision=activity.revision,**marks).status_code,409)
        action("close",key=key)
        self.assertEqual(scan(student,"2026-0003"),410)
        self.assertEqual(len(activity.submissions),2)
        self.assertEqual(action("confirm",key=key,revision=activity.revision,**marks).status_code,409)
        for i,decision in [(1,"approved"),(2,"rejected")]:
            self.assertEqual(action("review",key=key,student=i,decision=decision).status_code,200)
        self.assertEqual(action("confirm",key=key,revision=1,**marks).status_code,409)
        revision = activity.revision
        for unauthorized in (admin,other,student):
            self.assertEqual(submit(unauthorized,"/attendance/confirm"+query,
                                    key=key,revision=revision,**marks).status_code,403)
        self.assertEqual(action("confirm",key=key,revision=revision,mark_1="Present").status_code,409)
        invalid = dict(marks,mark_3="Pending")
        self.assertEqual(action("confirm",key=key,revision=revision,**invalid).status_code,400)
        self.assertEqual(counts(),[2,5])
        self.assertEqual(len(activity.submissions),2)
        self.assertEqual(submit(prof,"/"+query,action="save",**marks).status_code,409)
        def finish(c):
            return submit(c,"/attendance/confirm"+query,key=key,revision=revision,**marks).status_code
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(finish,[prof,client("mgarcia")])), [200,409])
        self.assertEqual(finish(prof),409)
        self.assertEqual(counts(),[3,8])
        with s.app.app_context():
            s.g.db = s.connect()
            latest = s.one("SELECT * FROM Sessions ORDER BY session_id DESC LIMIT 1")
            self.assertEqual(latest["recorded_by_user_id"],2)
            self.assertEqual(latest["class_id"],1)
            self.assertEqual(str(latest["session_date"]),s.datetime.now(checkins.MANILA).date().isoformat())
            result = s.rows("SELECT student_id,status FROM AttendanceLines WHERE session_id=?",
                            latest["session_id"])
            self.assertEqual(len(result),3)
            self.assertEqual({f"mark_{r['student_id']}":r["status"] for r in result},marks)
        self.assertEqual(activity.submissions,{})
        self.assertEqual(prof.get(pic).status_code,404)
        self.assertIn(b"Ana Cruz,Late",prof.get("/?class_id=1&csv=1").data)
        new = action("start").get_json()
        url = urlsplit(new["url"]).path
        self.assertEqual(scan(student),200)
        second = checkins.activities[1]
        self.assertEqual(action("cancel",key=new["key"]).status_code,200)
        self.assertEqual(second.submissions,{})
        self.assertEqual(student.get(url).status_code,410)
        self.assertEqual(counts(),[3,8])


if __name__ == "__main__":
    unittest.main()

import os, secrets, sqlite3, argparse
from pathlib import Path
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
import pymysql
import analytics
import checkins
import security_logging as security
import administration
from flask import (
    Flask,
    request,
    session,
    g,
    abort,
    redirect,
    render_template,
    send_from_directory,
    flash,
    Response,
)
from werkzeug.security import generate_password_hash, check_password_hash

ROOT = Path(__file__).resolve().parent
MYSQL = bool(os.getenv("MYSQL_DATABASE"))
PRODUCTION = os.getenv("ATTEND_MODE","classroom")=="production"
if PRODUCTION and len(os.getenv("SECRET_KEY",""))<32:
    raise SystemExit("Set a persistent random SECRET_KEY for production.")
app = Flask(__name__, template_folder=".", static_folder=None)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_NAME="attendtrack_session",
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=PRODUCTION,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_REFRESH_EACH_REQUEST=False,
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=max(1,int(os.getenv("ATTEND_SESSION_MINUTES","240")))),
    MAX_CONTENT_LENGTH=1024 * 1024,
)
STATUS = ("Present", "Late", "Absent")
UNIVERSITY = "Polytechnic University of the Philippines"
CAMPUS = "Parañaque City Campus"
LOCATION = "Parañaque City, Philippines"
app.jinja_env.globals.update(university=UNIVERSITY, campus=CAMPUS, location_label=LOCATION)


@app.template_filter("long_date")
def long_date(value):
    day = date.fromisoformat(str(value))
    return day.strftime("%A, %B ") + str(day.day) + day.strftime(", %Y")


def connect():
    if MYSQL:
        db = pymysql.connect(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.environ["MYSQL_USER"],
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.environ["MYSQL_DATABASE"],
            unix_socket=os.getenv("MYSQL_SOCKET"),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
        )
        db.cursor().execute("SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        return db
    db = sqlite3.connect(os.getenv("ATTEND_DB", ROOT / "attendtrack.db"))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def run(sql, *args):
    c = g.db.cursor()
    c.execute(sql.replace("?", "%s") if MYSQL else sql, args)
    return c


def rows(sql, *args):
    return [dict(r) for r in run(sql, *args).fetchall()]


def one(sql, *args):
    return next(iter(rows(sql, *args)), None)


def init(demo):
    g.db = connect()
    ddl = (ROOT / "schema.sql").read_text()
    if not MYSQL:
        ddl = (
            ddl.replace("INT AUTO_INCREMENT PRIMARY KEY", "INTEGER PRIMARY KEY")
            .replace(" ENGINE=InnoDB DEFAULT CHARSET=utf8mb4", "")
            .replace(" COLLATE utf8mb4_bin", "")
        )
        for field in ["username VARCHAR(50)", "student_number VARCHAR(30)"]:
            ddl = ddl.replace(field, field + " COLLATE NOCASE")
    for statement in ddl.split(";"):
        if statement.strip():
            run(statement)
    if not one("SELECT user_id FROM Users LIMIT 1"):
        password = "SampleOnly42!" if demo else os.getenv("ADMIN_PASSWORD")
        if not password or not security.strong(password):
            raise SystemExit(
                "Set ADMIN_PASSWORD (12-128 characters, three character types) or use --demo for fictional data."
            )
        accounts = [("areyes", "Alex Reyes", "Admin")]
        if demo:
            accounts += [
                (u, n, "Professor")
                for u, n in [
                    ("mgarcia", "Maria Garcia"),
                    ("jcruz", "Jose Cruz"),
                    ("lsantos", "Liza Santos"),
                    ("rnavarro", "Ramon Navarro"),
                ]
            ]
        ids = [
            run(
                "INSERT INTO Users(username,full_name,role,password_hash) VALUES(?,?,?,?)",
                u,
                n,
                r,
                generate_password_hash(password),
            ).lastrowid
            for u, n, r in accounts
        ]
        if demo:
            students = [
                run(
                    "INSERT INTO Students(student_number,full_name) VALUES(?,?)",
                    f"2026-{i:04}",
                    n,
                ).lastrowid
                for i, n in enumerate(
                    [
                        "Ana Cruz",
                        "Ben Santos",
                        "Cara Dela Pena",
                        "Daniel Reyes",
                        "Ella Garcia",
                    ],
                    1,
                )
            ]
            classes = [
                run(
                    "INSERT INTO Classes(user_id,course_code,course_name,schedule) VALUES(?,?,?,?)",
                    ids[p],
                    f"IT20{i}",
                    n,
                    t,
                ).lastrowid
                for i, (p, n, t) in enumerate(
                    [
                        (1, "Database Administration", "Monday 8:00–10:00 AM"),
                        (1, "Systems Analysis and Design", "Tuesday 10 AM–12 PM"),
                        (2, "Web Development", "Wednesday 1–3 PM"),
                        (3, "Networking 1", "Thursday 8–10 AM"),
                        (4, "Human Computer Interaction", "Friday 1–3 PM"),
                    ],
                    1,
                )
            ]
            for s, c in zip(students, [0, 0, 0, 1, 2]):
                run(
                    "INSERT INTO ClassRoster(class_id,student_id) VALUES(?,?)",
                    classes[c],
                    s,
                )
    g.db.commit()


@app.teardown_appcontext
def close(error):
    if "db" in g:
        g.db.close()


@app.get("/assets/<name>")
def asset(name):
    if name not in ("style.css", "script.js", "jsQR.js", "icon.svg", "chart.js", "analytics.js", "analytics.css","management.css"):
        abort(404)
    return send_from_directory(ROOT, name)


@app.after_request
def headers(response):
    if response.status_code in (401,403):
        security.audit("Access","Denied "+(request.endpoint or "unknown"),"Denied",session.get("uid"))
    response.headers["Permissions-Policy"]="camera=(self), microphone=(), geolocation=()"
    response.headers["X-Frame-Options"]="DENY"
    if PRODUCTION:
        response.headers["Strict-Transport-Security"]="max-age=31536000"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; media-src 'self' blob:; img-src 'self' blob:; "
        "frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    )
    return response


def field(key, length=120):
    v = request.form[key].strip()
    if not v or len(v) > length:
        abort(400)
    return v


def roster(cid):
    return rows(
        """SELECT s.* FROM Students s JOIN ClassRoster r ON s.student_id=r.student_id
                   WHERE r.class_id=? AND s.is_active=1 ORDER BY s.full_name""",
        cid,
    )


def admin_action(a, cid):
    f = request.form
    if a == "user":
        if not security.strong(f["password"]) or f["role"] not in ("Admin", "Professor"):
            abort(400)
        run(
            "INSERT INTO Users(username,full_name,password_hash,role) VALUES(?,?,?,?)",
            field("username", 50),
            field("full_name"),
            generate_password_hash(f["password"]),
            f["role"],
        )
    elif a == "student":
        run(
            "INSERT INTO Students(student_number,full_name) VALUES(?,?)",
            field("number", 30),
            field("full_name"),
        )
    elif a == "class":
        if not one(
            "SELECT user_id FROM Users WHERE user_id=? AND role='Professor' AND is_active=1",
            int(f["prof"]),
        ):
            abort(400)
        cid = run(
            "INSERT INTO Classes(user_id,course_code,course_name,schedule) VALUES(?,?,?,?)",
            int(f["prof"]),
            field("code", 20),
            field("name"),
            f["schedule"].strip()[:120],
        ).lastrowid
    elif a == "toggleUser" and int(f["id"]) != session["uid"]:
        if not one("SELECT user_id FROM Users WHERE user_id=?",int(f["id"])):
            abort(404)
        run("UPDATE Users SET is_active=1-is_active WHERE user_id=?", int(f["id"]))
    elif a == "toggleStudent":
        run(
            "UPDATE Students SET is_active=1-is_active WHERE student_id=?", int(f["id"])
        )
    elif a == "enroll" and cid:
        sid = int(f["id"])
        if not one(
            "SELECT student_id FROM Students WHERE student_id=? AND is_active=1", sid
        ):
            abort(400)
        run("INSERT INTO ClassRoster(class_id,student_id) VALUES(?,?)", cid, sid)
    elif a == "remove" and cid:
        run(
            "DELETE FROM ClassRoster WHERE class_id=? AND student_id=?",
            cid,
            int(f["id"]),
        )
    else:
        abort(403)
    return cid


def save(cid, today):
    sid = int(request.form.get("session_id", 0))
    if sid:
        people = rows(
            """SELECT student_id FROM AttendanceLines JOIN Sessions USING(session_id)
                       WHERE class_id=? AND session_id=? AND recorded_by_user_id=?""",
            cid,
            sid,
            session["uid"],
        )
    else:
        people = roster(cid)
    required = {f"mark_{p['student_id']}" for p in people}
    if not required or required != {k for k in request.form if k.startswith("mark_")}:
        abort(409, "Roster changed or incomplete. Reload the class.")
    if not sid:
        new_id = run(
            "INSERT INTO Sessions(class_id,recorded_by_user_id,session_date) VALUES(?,?,?)",
            cid,
            session["uid"],
            today,
        ).lastrowid
    for p in people:
        student = p["student_id"]
        marks = request.form.getlist(f"mark_{student}")
        if len(marks) != 1 or marks[0] not in STATUS:
            abort(400)
        if sid:
            run(
                "UPDATE AttendanceLines SET status=? WHERE session_id=? AND student_id=?",
                marks[0],
                sid,
                student,
            )
        else:
            run(
                "INSERT INTO AttendanceLines(session_id,student_id,status) VALUES(?,?,?)",
                new_id,
                student,
                marks[0],
            )


@app.errorhandler(ValueError)
def invalid(error):
    from werkzeug.exceptions import BadRequest
    return app.handle_http_exception(BadRequest("Invalid number or date."))


checkins.install(app, connect, one, roster, save, MYSQL)
administration.install(app,connect,one,rows,run,MYSQL,PRODUCTION)


@app.before_request
def validate_ticket():
    if session.get("uid") and not security.valid(session):
        session.clear()
        if request.method=="POST":
            abort(403,"Session expired. Sign in again.")


@app.errorhandler(sqlite3.DatabaseError)
@app.errorhandler(pymysql.MySQLError)
def database_error(error):
    security.audit("Database","Database operation","Failed",session.get("uid"))
    return "Unable to verify database connection or operation. Contact your administrator.",503


@app.get("/scan")
def scan():
    return render_template("index.html", page="scan", user=None)


@app.get("/login")
def login():
    session.setdefault("csrf", secrets.token_hex(24))
    return render_template("index.html", page="login", user=None)


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        with checkins.lock:
            return dashboard()
    return dashboard()


def dashboard():
    csrf = session.setdefault("csrf", secrets.token_hex(24))
    post = request.method == "POST"
    if post and request.form.get("csrf") != csrf:
        abort(403)
    action = request.form.get("action") if post else None
    if action == "logout":
        security.audit("Authentication","Logout",actor=session.get("uid"))
        with security.guard:
            security.sessions.pop(session.get("ticket"),None)
        session.clear()
        return redirect("/")
    g.db = connect()
    if post and not MYSQL:
        run("BEGIN IMMEDIATE")
    if action == "login":
        username=field("username",50)
        if not security.login_allowed(request.remote_addr,username):
            security.audit("Authentication","Login cooldown","Denied")
            return render_template("index.html",page="error",user=None,message="Too many attempts. Wait for the login cooldown and try again."),429
        account = one(
            "SELECT * FROM Users WHERE username=? AND is_active=1",
            username,
        )
        if account and check_password_hash(
            account["password_hash"], request.form["password"]
        ):
            security.login_allowed(request.remote_addr,username,success=True)
            security.issue(session,account["user_id"])
            security.audit("Authentication","Login",actor=session["uid"])
        else:
            security.login_allowed(request.remote_addr,username,failed=True)
            security.audit("Authentication","Login","Failed")
            flash(
                "Check your credentials or ask your administrator about account access."
            )
            return redirect("/login")
        return redirect("/")
    user = one(
        "SELECT user_id,full_name,role FROM Users WHERE user_id=? AND is_active=1",
        session.get("uid"),
    )
    if not user:
        if session.get("uid"):
            security.revoke(session["uid"])
            session.clear()
        if post or any(k in request.args for k in ("csv","xlsx","student","scope","kind")):
            abort(403)
        return render_template("index.html", page="home", user=None)
    admin = user["role"] == "Admin"
    classes = rows(
        "SELECT c.*,u.full_name FROM Classes c JOIN Users u USING(user_id) WHERE ?=1 OR c.user_id=? ORDER BY course_code",
        int(admin),
        user["user_id"],
    )
    cid = int(request.args.get("class_id", classes[0]["class_id"] if classes else 0))
    course = next((c for c in classes if c["class_id"] == cid), None)
    if cid and not course:
        abort(403)
    today = datetime.now(ZoneInfo("Asia/Manila")).date().isoformat()
    if post:
        try:
            if admin:
                cid = admin_action(action, cid)
                event={"user":"Create staff","student":"Create student","class":"Create class",
                       "enroll":"Enroll student","remove":"Remove enrollment","toggleStudent":"Student activation"}.get(action,action)
                record=int(request.form["id"]) if action in ("enroll","remove","toggleStudent","toggleUser") else (cid if action=="class" else None)
                if action=="toggleUser":
                    event="Activate account" if one("SELECT is_active FROM Users WHERE user_id=?",record)["is_active"] else "Deactivate account"
            elif action == "save" and course:
                if cid in checkins.activities and not int(request.form.get("session_id", 0)):
                    abort(409, "Finish the QR register or cancel it before saving a new manual session.")
                save(cid, today)
                record=int(request.form.get("session_id") or 0)
                event="Correction" if record else "Manual finalization"
                record=record or cid
            else:
                abort(403)
            g.db.commit()
            if action=="toggleUser":
                security.revoke(record)
            security.audit("Directory" if admin else "Attendance",event,actor=user["user_id"],record=record)
            flash("Changes saved.")
        except (sqlite3.IntegrityError, pymysql.IntegrityError):
            g.db.rollback()
            flash("That entry already exists or conflicts with another record.")
        return redirect("/?class_id=" + str(cid) if cid else "/")
    analysis = analytics.build(rows, classes, admin, request.args, today, cid)
    if "csv" in request.args or "xlsx" in request.args:
        return analytics.download(analysis, user["full_name"], (UNIVERSITY,CAMPUS,LOCATION),
                                  datetime.now(checkins.MANILA), "xlsx" in request.args)
    history = analysis["history"]
    users = (
        rows(
            "SELECT user_id,username,full_name,role,is_active FROM Users ORDER BY full_name"
        )
        if admin
        else []
    )
    students = (
        rows(
            """SELECT s.*,r.roster_id FROM Students s LEFT JOIN ClassRoster r
                     ON r.student_id=s.student_id AND r.class_id=? ORDER BY full_name""",
            cid,
        )
        if admin
        else []
    )
    return render_template(
        "index.html", **locals(), statuses=STATUS, people=roster(cid),
        page="dashboard", public_url=app.config.get("PUBLIC_URL")
    )


def main(argv=None):
    import sys
    import threading
    from contextlib import closing
    import classroom
    from waitress import create_server

    args = sys.argv[1:] if argv is None else argv
    automatic = not args and not PRODUCTION
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=5051)
    parser.add_argument("--skip-init", action="store_true")
    parser.add_argument("--lan", action="store_true", help="Listen on the classroom network")
    parser.add_argument("--base-url", default=os.getenv("ATTEND_BASE_URL"),
                        help="Student-facing origin, e.g. http://192.168.1.10:5051")
    options = parser.parse_args(args)
    if not 1 <= options.port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    if automatic:
        options.skip_init = True
        address = classroom.private_address(classroom.adapters())
        options.lan = bool(address)
        if options.lan and not options.base_url:
            options.base_url = f"http://{address}:{options.port}"
        elif not options.lan:
            options.base_url = None
    if PRODUCTION and options.demo:
        parser.error("Demo initialization is disabled in production mode.")
    app.config.pop("PUBLIC_URL", None)
    if options.lan or options.base_url:
        try:
            app.config["PUBLIC_URL"] = checkins.network_url(options.base_url, options.port)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    with classroom.listener(options.port, options.lan) as sock:
        if not options.skip_init:
            with app.app_context():
                init(options.demo)
        if not MYSQL and not security.db_path().is_file():
            parser.error("Existing SQLite database missing. Check ATTEND_DB before starting.")
        try:
            with closing(connect()) as db:
                with closing(db.cursor()) as cur:
                    cur.execute("SELECT user_id FROM Users LIMIT 1")
                    if cur.fetchone() is None:
                        parser.error("No initialized staff accounts. Check the database configuration.")
                    cur.execute("SELECT VERSION() AS version" if MYSQL else "SELECT sqlite_version() AS version")
                    engine = ("MySQL " if MYSQL else "SQLite ") + cur.fetchone()["version"]
        except (sqlite3.Error, pymysql.MySQLError, KeyError):
            parser.error("Cannot open the initialized AttendTrack database. Check your database settings.")
        app.debug = False
        server = create_server(app, sockets=[sock], threads=8, max_request_body_size=1024 * 1024)
        public = app.config.get("PUBLIC_URL")
        print(f"""
==========================================
ATTENDTRACK
{UNIVERSITY}
{CAMPUS}
==========================================

Server Status: Running
Local URL: http://127.0.0.1:{options.port}
Smartphone URL: {public or 'Unavailable'}
QR Attendance: {'Available' if public else 'Unavailable'}
Database: {engine}
Network Mode: {'LAN' if options.lan else 'Localhost only'}
""", flush=True)
        if automatic and not public:
            print("No private Wi-Fi or Ethernet address detected. Manual attendance works offline. "
                  "Reconnect and restart to enable smartphone QR scanning.")
        print("Press CTRL+C to stop the server.", flush=True)
        if automatic:
            threading.Thread(target=classroom.open_when_ready, args=(options.port,), daemon=True).start()
        server.run()


if __name__ == "__main__":
    main()

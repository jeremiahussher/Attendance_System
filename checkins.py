"""Ephemeral QR check-ins. Run one process with multiple threads."""
import base64
import binascii
import io
import ipaddress
import secrets
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from functools import wraps
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import qrcode
from security_logging import audit
from flask import Response, abort, g, jsonify, render_template, request, session
from PIL import Image, UnidentifiedImageError
from werkzeug.exceptions import HTTPException

MANILA = ZoneInfo("Asia/Manila")
lock = threading.RLock()
activities = {}


def network_url(address, port):
    """Never infer the published URL from the incoming Host header."""
    if not address:
        candidates = {ipaddress.ip_address(r[4][0]) for r in
                      socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
        usable = [a for a in candidates if a.is_private and not (
            a.is_loopback or a.is_link_local or a.is_unspecified)]
        if len(usable) != 1:
            raise ValueError("Specify --base-url http://YOUR-WIFI-IP:PORT")
        address = f"http://{usable[0]}:{port}"
    parts = urlsplit(address)
    host = (parts.hostname or "").rstrip(".").lower()
    if (parts.scheme not in ("http", "https") or not host or parts.username is not None
            or parts.path not in ("", "/") or parts.query or parts.fragment
            or host == "localhost" or host.endswith(".localhost")
            or any(c.isspace() or c == "\\" for c in address)):
        raise ValueError("Use the LAN or HTTPS origin only, without a path.")
    addresses = socket.getaddrinfo(host, parts.port or 80, type=socket.SOCK_STREAM)
    for result in addresses:
        ip = ipaddress.ip_address(result[4][0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if ip.is_loopback or ip.is_unspecified or ip.is_link_local or ip.is_multicast:
            raise ValueError("Choose a network address accessible to student phones.")
    return address.rstrip("/")


@dataclass
class Activity:
    owner: int
    key: str = field(default_factory=lambda: secrets.token_urlsafe(18))
    late_after: int = 5
    cutoff: float = 0
    token: str = ""
    until: float = 0
    state: str = "closed"
    submissions: dict = field(default_factory=dict)
    attempts: dict = field(default_factory=dict)
    revision: int = 0

    def rotate(self, minutes):
        self.token = secrets.token_urlsafe(32)
        self.attempts.clear()
        self.until = time.monotonic() + minutes * 60
        self.state = "open"
        self.revision += 1

    def check_rate(self, address):
        now = time.monotonic()
        recent = self.attempts.setdefault(address, deque())
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= 30:
            abort(429, "Too many attempts. Wait a minute before retrying.")
        recent.append(now)

    def refresh(self):
        if self.state == "open" and time.monotonic() >= self.until:
            self.state = "expired"
            self.revision += 1
        return self.state == "open"

    def snapshot(self, origin):
        opened = self.refresh()
        return dict(late_after=self.late_after, date=datetime.now(MANILA).date().isoformat(), key=self.key, revision=self.revision, state=self.state,
                    remaining=max(0, self.until - time.monotonic()) if opened else 0,
                    url=f"{origin}/check-in/{self.token}" if opened else "",
                    image=f"/attendance/qr/{self.token}" if opened else "",
                    entries={str(i): {k: v for k, v in record.items() if k != "png"}
                             for i, record in self.submissions.items()})


def signature_png(data):
    prefix = "data:image/png;base64,"
    if not data.startswith(prefix) or len(data) > 90000:
        abort(400, "Provide a handwritten signature.")
    try:
        raw = base64.b64decode(data[len(prefix):], validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
            if image.size != (640, 200) or getattr(image, "is_animated", False):
                raise ValueError
            rgba = image.convert("RGBA")
            clean = Image.new("RGB", image.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            ink = clean.convert("L").point(lambda x: 255 if x < 160 else 0)
            bounds = ink.getbbox()
            if (not bounds or bounds[2]-bounds[0] < 16 or bounds[3]-bounds[1] < 6
                    or not 70 <= ink.histogram()[255] <= 50000):
                raise ValueError
            buf = io.BytesIO()
            clean.save(buf, "PNG")
            if buf.tell() > 65536:
                raise ValueError
            return buf.getvalue()
    except (ValueError, OSError, UnidentifiedImageError, binascii.Error,
            Image.DecompressionBombError, SyntaxError):
        abort(400, "Clear the signature box and sign again.")


def install(app, connect, one, roster, save, mysql):
    def origin():
        return app.config.get("PUBLIC_URL", "")

    def open_db(write=False):
        g.db = connect()
        if write and not mysql:
            g.db.execute("BEGIN IMMEDIATE")

    def csrf():
        expected = session.get("csrf")
        if not expected or request.form.get("csrf") != expected:
            abort(403, "Refresh the page and try again.")

    def teacher(fn):
        @wraps(fn)
        def checked(*args, **kwargs):
            if request.method == "POST":
                csrf()
            cid = int(request.args["class_id"])
            uid = session.get("uid")
            with lock:
                open_db(fn.__name__ == "confirm")
                if not one("""SELECT class_id FROM Classes JOIN Users USING(user_id)
                              WHERE class_id=? AND user_id=? AND role='Professor'
                              AND is_active=1""", cid, uid):
                    abort(403, "Sign in as the assigned professor.")
                activity = activities.get(cid)
                if activity and activity.owner != uid:
                    abort(403)
                if request.method == "POST" and fn.__name__ != "start":
                    if not activity or request.form.get("key") != activity.key:
                        abort(409, "This activity has ended. Reload the register.")
                    activity.refresh()
                response=fn(cid, activity, *args, **kwargs)
                if request.method=="POST":
                    audit("QR",kwargs.get("action",fn.__name__),actor=uid,record=cid)
                return response
        return checked

    def duration():
        minutes = int(request.form.get("minutes", "5"))
        if not 1 <= minutes <= 120:
            abort(400, "Choose a duration between 1 and 120 minutes.")
        return minutes

    @app.get("/attendance/pending")
    @teacher
    def pending(cid, activity):
        return jsonify(activity.snapshot(origin()) if activity else None)

    @app.post("/attendance/start")
    @teacher
    def start(cid, activity):
        if not origin():
            abort(409, "Restart AttendTrack in LAN mode to enable QR check-in.")
        if activity:
            abort(409, "A register is already open. Reload to resume it.")
        if not roster(cid):
            abort(409, "Enroll active students first.")
        minutes = int(request.form.get("late_after", "5"))
        if not 0 <= minutes <= 1440:
            abort(400, "Set a late cutoff between 0 and 1440 minutes.")
        activity = Activity(session["uid"], late_after=minutes,
                            cutoff=time.monotonic() + minutes * 60)
        activity.rotate(duration())
        activities[cid] = activity
        return jsonify(activity.snapshot(origin()))

    @app.get("/attendance/qr/<token>")
    @teacher
    def qr(cid, activity, token):
        if not activity or not activity.refresh() or token != activity.token:
            abort(410)
        url = activity.snapshot(origin())["url"]
        if not url:
            abort(410)
        buf = io.BytesIO()
        qrcode.make(url, box_size=7, border=4).save(buf, format="PNG")
        return Response(buf.getvalue(), mimetype="image/png")

    @app.post("/attendance/<any(close,regenerate,cancel):action>")
    @teacher
    def change(cid, activity, action):
        if action == "cancel":
            activity.submissions.clear()
            del activities[cid]
            return jsonify(None)
        if action == "regenerate":
            activity.rotate(duration())
        else:
            activity.state = "closed"
            activity.revision += 1
        return jsonify(activity.snapshot(origin()))

    @app.get("/attendance/signature/<int:student>")
    @teacher
    def signature(cid, activity, student):
        if not activity or activity.key != request.args.get("key"):
            abort(404)
        item = activity.submissions.get(student)
        if not item:
            abort(404)
        return Response(item["png"], mimetype="image/png")

    @app.post("/attendance/review")
    @teacher
    def review(cid, activity):
        record = activity.submissions.get(int(request.form["student"]))
        decision = request.form["decision"]
        if not record or decision not in ("approved", "rejected"):
            abort(400)
        record["decision"] = decision
        activity.revision += 1
        return jsonify(activity.snapshot(origin()))

    @app.post("/attendance/confirm")
    @teacher
    def confirm(cid, activity):
        if activity.refresh() or request.form.get("session_id", "0") != "0":
            abort(409, "Close scanning before confirming attendance.")
        if int(request.form["revision"]) != activity.revision:
            abort(409, "Submissions changed. Review the latest register.")
        current = {p["student_id"] for p in roster(cid)}
        if any(r["decision"] == "pending" for sid, r in activity.submissions.items()
               if sid in current):
            abort(409, "Approve or reject all current submissions first.")
        save(cid, datetime.now(MANILA).date().isoformat())
        g.db.commit()
        activity.submissions.clear()
        del activities[cid]
        return jsonify(saved=True)

    @app.route("/check-in/<token>", methods=["GET", "POST"])
    def student(token):
        if request.method == "POST":
            csrf()
        else:
            session.setdefault("csrf", secrets.token_hex(24))
        with lock:
            for cid, activity in activities.items():
                if activity.token == token and activity.refresh():
                    break
            else:
                abort(410, "This QR code has closed or expired. Ask your professor for a new code.")
            if request.method == "POST":
                activity.check_rate(request.remote_addr)
            open_db()
            course = one("""SELECT course_code,course_name,full_name FROM Classes
                            JOIN Users USING(user_id) WHERE class_id=? AND user_id=?
                            AND is_active=1 AND role='Professor'""", cid, activity.owner)
            if not course:
                abort(410, "This check-in is no longer available.")
            if request.method == "GET":
                return render_template("index.html", page="sign", course=course, user=None)
            if any(k.startswith("mark_") or k in ("status", "decision", "session_id")
                   for k in request.form):
                abort(400, "Only the professor may mark attendance.")
            number = request.form["number"].strip()
            person = one("""SELECT s.student_id FROM Students s JOIN ClassRoster r
                            USING(student_id) WHERE class_id=? AND s.is_active=1
                            AND student_number=?""", cid, number) if 0 < len(number) <= 30 else None
            if not person:
                abort(403, "Check your student number and class enrollment.")
            sid = person["student_id"]
            if sid in activity.submissions:
                abort(409, "Already submitted. Ask your professor to review your entry.")
            if request.form.get("verify") == "1":
                return jsonify(enrolled=True)
            arrival = time.monotonic()
            png = signature_png(request.form.get("signature", ""))
            if not activity.refresh():
                abort(410, "The QR code has expired.")
            activity.submissions[sid] = dict(png=png, decision="pending",
                suggested="Late" if arrival >= activity.cutoff else "Present",
                submitted=datetime.now(MANILA).strftime("%I:%M:%S %p"))
            activity.revision += 1
            return jsonify(received=True)

    @app.errorhandler(HTTPException)
    def problem(error):
        if request.path.startswith("/attendance/") or request.accept_mimetypes.best == "application/json":
            return jsonify(error=error.description), error.code
        return render_template("index.html", page="error", user=None,
                               message=error.description), error.code

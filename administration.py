"""Staff settings and fixed, administrator-only operations."""
import os
from flask import abort, flash, g, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
import backup_manager as backups
import database_health as health
import security_logging as security
import checkins

TABS={"overview":"Database Overview","backup":"Backup Management","checks":"Integrity Checks",
      "security":"Security Monitoring","maintenance":"Maintenance","recovery":"Recovery Information"}


def install(app,connect,one,rows,run,mysql,production):
    def authorize(admin=True,write=False):
        if not security.valid(session):
            abort(403)
        if request.method=="POST" and (not session.get("csrf") or session["csrf"]!=request.form.get("csrf")):
            abort(403)
        g.db=connect()
        if write and not mysql:
            g.db.execute("BEGIN IMMEDIATE")
        user=one("SELECT user_id,full_name,role FROM Users WHERE user_id=? AND is_active=1",session["uid"])
        if not user or (admin and user["role"]!="Admin"):
            abort(403)
        return user

    def page(user,name,**values):
        return render_template("index.html",user=user,admin=user["role"]=="Admin",
                               page="management",section=name,production=production,**values)

    @app.route("/settings",methods=["GET","POST"])
    def settings():
        with checkins.lock:
            user=authorize(False,request.method=="POST")
            uid=user["user_id"]
            if request.method=="GET":
                staff=rows("SELECT user_id,username FROM Users WHERE user_id<>? ORDER BY username",uid) if user["role"]=="Admin" else []
                return page(user,"Settings",staff=staff)
            form=request.form
            reset=form.get("action")=="reset"
            if reset and user["role"]!="Admin":
                abort(403)
            if form.get("action") not in ("change","reset"):
                abort(400)
            target=int(form["target"]) if reset else uid
            if reset and (target==uid or form.get("confirmed")!="yes"):
                abort(400,"Confirm the staff reset first.")
            current=one("SELECT password_hash FROM Users WHERE user_id=?",uid)
            target_user=one("SELECT password_hash FROM Users WHERE user_id=?",target)
            if not target_user:
                abort(404)
            key="settings-"+str(uid)
            if not security.login_allowed(request.remote_addr,key):
                abort(429)
            if not check_password_hash(current["password_hash"],form["current"]):
                security.login_allowed(request.remote_addr,key,failed=True)
                security.audit("Authentication","Password verification","Failed",uid)
                flash("Current password did not match.")
                return redirect("/settings")
            new=form["new"]
            if not security.strong(new) or new!=form["confirm"] or check_password_hash(target_user["password_hash"],new):
                flash("Choose a different strong password and confirm it exactly.")
                return redirect("/settings")
            run("UPDATE Users SET password_hash=? WHERE user_id=?",generate_password_hash(new),target)
            g.db.commit()
            security.revoke(target)
            security.audit("Authentication","Password reset" if reset else "Password change",actor=uid,record=target)
            if not reset:
                session.clear()
            flash("Password updated. The affected account must sign in again.")
            return redirect("/settings" if reset else "/login")

    @app.get("/activity")
    def activity():
        user=authorize()
        items=security.events()
        categories=sorted({e["category"] for e in items})
        category=request.args.get("category")
        search=request.args.get("search","").casefold()
        filtered=[e for e in items if (not category or e["category"]==category)
                  and search in " ".join(str(v) for v in e.values()).casefold()]
        pages=max(1,(len(filtered)+19)//20)
        n=min(pages,max(1,int(request.args.get("n",1))))
        return page(user,"Activity Logs",items=filtered[(n-1)*20:n*20],categories=categories,n=n,pages=pages)

    @app.route("/database",methods=["GET","POST"])
    def database():
        user=authorize()
        uid=user["user_id"]
        tab=request.args.get("tab","overview")
        if tab not in TABS:
            abort(404)
        g.db.rollback()
        if request.method=="POST":
            action=request.form["action"]
            if action not in ("create","verify","check","maintenance"):
                abort(400)
            try:
                if action=="create":
                    backups.create(actor=uid)
                    flash("Backup created and verified.")
                elif action=="verify":
                    backups.verify(request.form["name"],uid)
                    flash("Backup checksum and contents verified.")
                else:
                    result=health.inspect(g.db)
                    security.audit("Maintenance" if action=="maintenance" else "Integrity",
                                   "Read-only review",result["status"],uid)
                    flash("Read-only review completed. "+result["status"])
            except Exception:
                security.audit("Database",action,"Failed",uid)
                flash("Unable to verify operation. Check the protected storage, database access and backup configuration.")
            return redirect("/database?tab="+tab)
        result=health.inspect(g.db)
        if tab in ("overview","checks"):
            security.audit("Integrity","Health check",result["status"],uid)
        items=security.events()
        def latest(category):
            return next((e["timestamp"] for e in items if e["category"]==category and e["result"] in ("Success","Healthy","Warning")),None)
        history=backups.history()
        days=max(1,int(os.getenv("ATTEND_RETENTION_DAYS","30")))
        verified=[m for m in history if m["status"]=="Verified"]
        return page(user,"Database Management",tabs=TABS,tab=tab,health=result,backups=history,
                    last_backup=verified[0]["created"] if verified else None,
                    last_verified=max((m.get("verified","") for m in verified),default=None),
                    last_check=latest("Integrity"),last_review=latest("Maintenance"),
                    alerts=[e for e in items if e["result"] in ("Failed","Denied","Critical","Unable to verify")][:10],
                    retention=backups.preview(days),days=days)


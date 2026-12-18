"""Read-only analytics for the authorized class set supplied by the staff route."""
import csv
import io
import os
from collections import defaultdict
from datetime import date, timedelta
from flask import Response, abort

TITLES = dict(lines="Attendance register", daily="Daily attendance report",
              weekly="Weekly attendance report", monthly="Monthly attendance report",
              individual="Individual student attendance report", summary="Class attendance summary",
              frequent="Frequent absentee report", late="Late arrival report",
              risk="Attendance risk report", matrix="Attendance matrix")
RISKS = ["Good standing", "Warning", "High risk", "Insufficient data"]
MARKS = ["Present", "Late", "Absent"]


def thresholds():
    minimum = int(os.getenv("ATTEND_MIN_SESSIONS", "5"))
    warning = float(os.getenv("ATTEND_WARNING", "10"))
    high = float(os.getenv("ATTEND_HIGH", "20"))
    if minimum < 1 or not 0 < warning < high <= 100:
        raise ValueError("Invalid attendance thresholds")
    return minimum, warning, high


def risk(n, absent, limits):
    minimum, warning, high = limits
    if n < minimum:
        return RISKS[3]
    rate = 100 * absent / n
    return RISKS[2 if rate >= high else 1 if rate >= warning else 0]


def pct(count, n):
    return f"{100 * count / n:.2f}%" if n else "N/A"


def totals(entries):
    values = [r["status"] for r in entries]
    counts = [values.count(m) for m in MARKS]
    return [len(values), *counts, *(pct(v, len(values)) for v in counts)]


def period(day, mode):
    if mode == "monthly":
        return day[:7]
    if mode == "weekly":
        d = date.fromisoformat(day)
        return str(d - timedelta(days=d.weekday()))
    return day


def build(rows, classes, admin, q, today, cid):
    limits = thresholds()
    kind = q.get("kind", "lines")
    scope = int(q.get("scope", cid if "class_id" in q or "csv" in q or "xlsx" in q else 0))
    prof = int(q.get("professor") or 0)
    student = int(q.get("student") or 0)
    if kind not in TITLES or (q.get("status") and q["status"] not in MARKS):
        abort(400)
    if (prof and not admin) or (scope and not any(c["class_id"] == scope for c in classes)):
        abort(403)
    code = q.get("code","").strip().casefold()
    allowed = {c["class_id"]: c for c in classes if (not scope or scope == c["class_id"])
               and (not prof or c["user_id"] == prof) and code in c["course_code"].casefold()}
    start, end = q.get("start",""), q.get("end","")
    month = q.get("month","")
    if month:
        first = date.fromisoformat(month + "-01")
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        start, end = max(start,str(first)), min(end or str(last),str(last))
    if start and end and start > end:
        abort(400,"Choose overlapping dates and month.")
    for day in (start,end):
        if day:
            date.fromisoformat(day)
    keys = ",".join("?" for _ in allowed) or "NULL"
    people = {}
    def ensure(r):
        key = r["class_id"], r["student_id"]
        if key not in people:
            c = allowed[key[0]]
            people[key] = dict(id=key[1], cid=key[0], name=r["full_name"],
                number=r["student_number"], code=c["course_code"], course=c["course_name"],
                teacher=c["full_name"], entries=[], schedule=c["schedule"])
        return people[key]

    for r in rows(f"""SELECT r.class_id,s.student_id,s.full_name,s.student_number
                       FROM ClassRoster r JOIN Students s USING(student_id)
                       WHERE r.class_id IN ({keys})""",*allowed):
        ensure(r)
    sql = f"""SELECT t.class_id,t.session_date,t.session_id,a.status,s.student_id,
              s.full_name,s.student_number,u.full_name AS recorder
              FROM Sessions t JOIN AttendanceLines a USING(session_id)
              JOIN Students s USING(student_id) JOIN Users u ON u.user_id=t.recorded_by_user_id
              WHERE t.class_id IN ({keys})"""
    args = list(allowed)
    for op,value in [('>=',start),('<=',end)]:
        if value:
            sql += ' AND t.session_date '+op+' ?'
            args.append(value)
    sessions = {}
    history = {}
    for r in rows(sql+" ORDER BY t.session_date,t.session_id,s.full_name",*args):
        day, sid = str(r["session_date"]), r["session_id"]
        sessions[sid] = (day,r["class_id"])
        if r["class_id"] == cid:
            history.setdefault(sid, []).append(r)
        ensure(r)["entries"].append(dict(day=day,sid=sid,status=r["status"],recorder=r["recorder"]))
    if student and (scope,student) not in people:
        abort(403)
    group = []
    for p in people.values():
        if student and p["id"] != student:
            continue
        if any(q.get(k,"").strip().casefold() not in p[k].casefold() for k in ("name","number")):
            continue
        if q.get("search","").strip().casefold() not in " ".join(p[k] for k in ("name","number","course","code","teacher")).casefold():
            continue
        entries = p["entries"]
        n, present, late, absent, pr, lr, ar = totals(entries)
        level = risk(n,absent,limits)
        if q.get("risk") and level != q["risk"]:
            continue
        if q.get("status") and not any(e["status"] == q["status"] for e in entries):
            continue
        if (kind=="frequent" and absent<2) or (kind=="late" and not late):
            continue
        flags = []
        marks = [e["status"] for e in entries]
        if absent >= 2: flags.append("Frequent absences")
        if late >= 2: flags.append("Frequent late arrivals")
        if marks[-2:] == ["Absent","Absent"]: flags.append("Consecutive absences")
        if n>=4 and marks[-2:].count("Present") < marks[-4:-2].count("Present"):
            flags.append("Declining attendance")
        if level in RISKS[1:3]: flags.append("Professor attention")
        if q.get("flag") and q["flag"] not in flags:
            continue
        p.update(n=n,p=present,l=late,a=absent,pr=pr,lr=lr,ar=ar,risk=level,
                 color=RISKS.index(level),flags=flags)
        group.append(p)
    sort = q.get("sort","name")
    def order(p):
        if sort in ("pr","ar","lr"):
            return p[sort[0]]/p["n"] if p["n"] else -1
        return p.get(sort) if sort in ("name","number","code","course","n","p","a","l","color") else p["name"]
    group.sort(key=order,reverse=q.get("direction")=="desc")
    choices = [(p["cid"],p["id"],p["name"],p["number"],p["code"]) for p in group]
    if kind=="individual" and group and not student:
        group = group[:1]
        student = group[0]["id"]
        allowed = {group[0]["cid"]:allowed[group[0]["cid"]]}
    entries = [dict(e,code=p["code"],name=p["name"],number=p["number"],cid=p["cid"],
                    teacher=p["teacher"],course=p["course"],risk=p["risk"]) for p in group for e in p["entries"]]
    if not q.get("sort") or sort=="date":
        entries.sort(key=lambda r:(r["day"],r["sid"]),reverse=q.get("direction","desc")=="desc")
    visible = [e for e in entries if not q.get("status") or e["status"]==q["status"]]
    stats = totals(entries)
    attention = len({p["id"] for p in group if "Professor attention" in p["flags"]})
    students = len({p["id"] for p in group})
    if admin and not scope and not any(q.get(k) for k in ("professor","code","student","name","number","search","risk","status","flag")) and kind not in ("frequent","late"):
        students = rows("SELECT COUNT(*) AS n FROM Students")[0]["n"]
    sessions_count = len({e["sid"] for e in entries})
    daily = totals([e for e in entries if e["day"]==today])
    cards = [('Students',students,'user','students'),('Classes',len(allowed),'book','classes'),
        ('Completed sessions',sessions_count,'grid','calendar'),('Present rate',stats[4],'chart','distribution'),
        ('Present',stats[1],'check','distribution'),('Absent',stats[3],'cross','distribution'),
        ('Late',stats[2],'clock','distribution'),('Require attention',attention,'alert','monitoring'),
        ('Today · present / marks',f"{daily[1]} / {daily[0]}",'clock','calendar')]
    metrics = ["Records","Present","Late","Absent","Present %","Late %","Absent %"]
    columns = ["Course","Session","Date","Professor","Student number","Name","Status","Course name","Risk"]
    data = [[e[k] for k in ("code","sid","day","recorder","number","name","status","course","risk")] for e in visible]
    periods = defaultdict(list)
    byclass = defaultdict(list)
    for e in entries:
        periods[(e["cid"],period(e["day"],kind))].append(e)
        byclass[e["cid"]].append(e)
    if kind in ("daily","weekly","monthly","summary"):
        columns = ["Course","Course name","Professor", "Week starting" if kind=="weekly" else "Period", *metrics]
        data = []
        for (key,label),items in sorted(periods.items()) if kind!="summary" else [((k,"All"),byclass[k]) for k in allowed]:
            c = allowed[key]
            data.append([c["course_code"],c["course_name"],c["full_name"],label,*totals(items)])
    elif kind in ("frequent","late","risk"):
        columns = ["Student number","Name","Course","Course name","Professor",*metrics,"Risk"]
        data = [[p["number"],p["name"],p["code"],p["course"],p["teacher"],*totals(p["entries"]),p["risk"]] for p in group]
    elif kind=="matrix":
        columns = ["Name","Student number","Course",*[f"{v[0]} #{k}" for k,v in sessions.items()],"P","L","A","Present %"]
        data = []
        for p in group:
            codes = {e["sid"]:e["status"][0] for e in p["entries"]}
            data.append([p["name"],p["number"],p["code"],*[codes.get(k,"—") for k in sessions],
                         p["p"],p["l"],p["a"],p["pr"]])
    charts = dict(entries=[[e["day"],e["sid"],e["status"],e["code"]] for e in entries],
        classes=[[c["course_code"]+" #"+str(k),totals(byclass[k])[4]] for k,c in allowed.items()],
        absent=[[p["name"]+" · "+p["code"],p["a"]] for p in sorted(group,key=lambda x:-x["a"])[:10] if p["a"]],
        counts=stats[1:4],today=today)
    summary = f"{sessions_count} sessions · {stats[0]} records · Present {stats[1]} ({stats[4]}) · Late {stats[2]} · Absent {stats[3]}"
    return dict(cards=cards, group=group, charts=charts, limits=limits, risks=RISKS, titles=TITLES,
                choices=choices,history=dict(reversed(list(history.items()))),
                kind=kind,title=TITLES[kind],columns=columns,data=data,stats=stats,summary=summary,
                period=(start or 'First session')+' through '+(end or 'latest session'),
                courses=list(allowed.values()),scope=scope,profile=group[0] if student and group else None,
                profs={c["user_id"]:c["full_name"] for c in classes},student=student)


def safe(x):
    if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")):
        return "'"+x
    return x


def download(a, staff, branding, now, excel):
    university,campus,location = branding
    meta = [university,campus,"AttendTrack · "+a["title"],a["period"],
            now.strftime("%A, %B %d, %Y · %I:%M:%S %p PHT")+" · "+location,
            a["summary"],"Prepared by "+staff]
    meta += [f"{c['course_code']} · {c['course_name']} · {c['full_name']}" for c in a["courses"]]
    if a["profile"]:
        p=a["profile"]
        meta.append(f"{p['number']} · {p['name']} · {p['risk']}")
    if not excel:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([*map(safe,a["columns"]),"University","Campus","Report","Period","Generated","Summary","Prepared by","Classes"])
        for row in a["data"]:
            writer.writerow(map(safe,[*row,*meta[:7]," | ".join(meta[7:])]))
        return Response(buf.getvalue().encode("utf-8-sig"),mimetype="text/csv",
                        headers={"Content-Disposition":"attachment; filename=attendance.csv"})
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    sheet.title = a["title"][:31]
    cols = a["columns"]
    for label in meta:
        sheet.append([safe(label)])
        sheet.merge_cells(start_row=sheet.max_row,end_row=sheet.max_row,start_column=1,end_column=len(cols))
        sheet.row_dimensions[sheet.max_row].height=30
        sheet.cell(sheet.max_row,1).alignment=Alignment(wrap_text=True,vertical="center")
    sheet.append(list(map(safe,cols)))
    header = sheet.max_row
    for i,name in enumerate(cols,1):
        sheet.column_dimensions[get_column_letter(i)].width = 30 if name in ("Name","Course name","Professor","Risk") else max(14,len(name)+4)
    for row in a["data"]:
        sheet.append(list(map(safe,row)))
    for row in (1,2,header):
        for cell in sheet[row]:
            cell.fill=PatternFill("solid",fgColor="730E29")
            cell.font=Font(bold=True,color="F3C860" if row==2 else "FFFFFF")
    colors={"Present":"D3F3E3","Late":"FFF1C2","Absent":"FFE2E6"}
    for row in sheet.iter_rows(min_row=header+1):
        for cell in row:
            cell.border=Border(bottom=Side(style="thin",color="DED4D6"))
            cell.alignment=Alignment(vertical="center",wrap_text=True)
            if cols[cell.column-1].endswith("%") and str(cell.value).endswith("%"):
                cell.value=float(cell.value[:-1])/100
                cell.number_format="0.00%"
            for mark,color in colors.items():
                if cell.value in (mark,mark[0]):
                    cell.fill=PatternFill("solid",fgColor=color)
    sheet.append(["Signature ________________________"])
    sheet.freeze_panes=("C" if a["kind"]=="matrix" else "A")+str(header+1)
    sheet.print_title_rows=f"1:{header}"
    sheet.print_title_cols="A:B" if a["kind"]=="matrix" else "A:A"
    sheet.page_setup.orientation="landscape"
    sheet.oddFooter.center.text=campus+" · Page &P"
    binary=io.BytesIO()
    book.save(binary)
    return Response(binary.getvalue(),mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition":"attachment; filename=attendance.xlsx"})

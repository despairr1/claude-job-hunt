"""Job Tracker: a small local app for applications.md, seen-jobs.md and the job folders.

    pythonw tracker.py              # start (or reuse) the app and open it in the browser; the desktop shortcut runs this
    python tracker.py --root DIR    # run against another copy of the job-hunt folder (used by tests)
    python tracker.py --no-open     # start without opening a browser
    python tracker.py --selftest

applications.md stays the source of truth: status changes and added applications are written back to its table.
Extras the markdown has no column for (timeline notes, next step, contact, dismissed leads) live in tracker-data.json.
The server listens on 127.0.0.1 only, needs a per-run token for every change, and stops after 20 idle minutes.
"""

import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE
PORTS = range(47615, 47625)
IDLE_SECONDS = 20 * 60
MAX_BODY = 100_000
DOCS = {"resume.md": "Resume sent", "cover-letter.md": "Cover letter sent", "answers.md": "Form answers sent"}
OPENABLE = {".docx", ".pdf", ".md", ".txt"}

# (label, status word written to applications.md, keywords that mean it, board column). First match wins.
STATUSES = [
    ("Withdrawn", "withdrawn", ("withdr", "declined offer", "offer declined"), "Closed"),
    ("Rejected", "rejected", ("reject", "not selected", "not moving forward", "position filled"), "Closed"),
    ("Offer", "offer", ("offer",), "Offer"),
    ("Interviewing", "interviewing", ("interview", "phone screen", "screening call", "assessment"), "Interviewing"),
    ("No response", "no response", ("no response", "ghost"), "Closed"),
    ("Skipped", "skipped", ("skip",), "Closed"),
    ("Applied", "applied", ("applied", "submitted"), "Applied"),
    ("In progress", "in progress", ("in progress", "draft", "filling", "started"), "In progress"),
]
LABELS = {s[0]: s for s in STATUSES}


# ---------- markdown table ----------

def split_cells(line):
    inner = line.strip()[1:-1] if line.strip().endswith("|") else line.strip()[1:]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def cell(s):
    return " ".join(str(s or "").replace("|", "\\|").split()) or "-"


def read_table(path):
    """(text lines, newline, header, [(line index, row dict)]) for the first markdown table in path."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    idx = [i for i, l in enumerate(lines) if l.strip().startswith("|")]
    if len(idx) < 2:
        return lines, nl, [], []
    first = idx[0]
    block = [first]
    for i in idx[1:]:  # only the first contiguous table
        if i != block[-1] + 1:
            break
        block.append(i)
    head = split_cells(lines[block[0]])
    rows = [(i, dict(zip(head, split_cells(lines[i])))) for i in block[2:]]
    return lines, nl, head, rows


def atomic_write(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def write_lines(path, lines, nl):
    atomic_write(path, nl.join(lines) + nl)


def row_line(head, row):
    return "| " + " | ".join(cell(row.get(h, "")) for h in head) + " |"


def app_id(row):
    return f"{row.get('Date', '')}|{row.get('Company', '')}|{row.get('Role', '')}"


def status_of(raw):
    low = (raw or "").lower().split("; was:")[0]  # ignore the previous status kept for history
    for label, _word, keys, _col in STATUSES:
        if any(k in low for k in keys):
            return label
    return "In progress"


# ---------- sidecar ----------

def data_path():
    return ROOT / "tracker-data.json"


def load_extra():
    try:
        d = json.loads(data_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        d = {}
    d.setdefault("apps", {})
    d.setdefault("leads", {})
    d.setdefault("creds", {})
    return d


def save_extra(d):
    atomic_write(data_path(), json.dumps(d, indent=2, ensure_ascii=False) + "\n")


def add_event(extra, aid, text):
    extra["apps"].setdefault(aid, {}).setdefault("events", []).append(
        {"at": datetime.now().isoformat(timespec="minutes"), "text": text})


# ---------- reads ----------

def rel(p):
    return p.relative_to(ROOT).as_posix()


def app_payload(row, extra):
    aid = app_id(row)
    files, docs, folder = [], [], None
    fname = row.get("Files", "-")
    f = (ROOT / fname).resolve() if fname not in ("", "-") else None
    if f and f.is_dir() and ROOT in f.parents:
        folder = rel(f)
        files = [{"name": p.name, "path": rel(p)} for p in sorted(f.glob("*.docx")) + sorted(f.glob("*.pdf"))]
        docs = [{"title": t, "name": n, "path": rel(f / n), "text": (f / n).read_text(encoding="utf-8")}
                for n, t in DOCS.items() if (f / n).exists()]
    return {
        "id": aid, "date": row.get("Date", ""), "company": row.get("Company", ""), "role": row.get("Role", ""),
        "link": row.get("Link", ""), "status_raw": row.get("Status", ""), "status": status_of(row.get("Status")),
        "notes": row.get("Notes", ""), "folder": folder, "files": files, "docs": docs,
        "extra": extra["apps"].get(aid, {}),
    }


def lead_payload(row, extra, apps):
    link = row.get("Link", "")
    score_raw = row.get("Score", "")
    m = re.match(r"\s*(\d+)", score_raw)
    company, title = row.get("Company", ""), row.get("Title", "")
    applied = any((link not in ("", "-") and a["link"] == link) or (a["company"].lower() == company.lower() and
                  a["role"].lower().split(" (")[0] == title.lower().split(" (")[0]) for a in apps)
    return {
        "date": row.get("Date shown", ""), "company": company, "title": title, "link": link,
        "score": int(m.group(1)) if m else None, "score_raw": score_raw, "applied": applied,
        "dismissed": bool(extra["leads"].get(link or f"{company}|{title}", {}).get("dismissed")),
        "key": link or f"{company}|{title}",
    }


CRED_COLS = {"Credential": "name", "Provider": "provider", "Cost": "cost", "Time (est.)": "time", "Jobs": "jobs",
             "Helps with": "helps", "Gaps closed": "gaps", "Value": "value", "Link": "link"}


def get_creds():
    """Every credential ever listed in credentials.md: the file holds the latest search, tracker-data.json keeps
    the history, so a course dropped from a later search stays visible and a changed one shows what changed."""
    _, _, _, rows = read_table(ROOT / "credentials.md")
    rank = {r["Credential"].strip(): r.get("Rank", "") for _, r in rows if r.get("Credential", "").strip()}
    today = date.today().isoformat()
    with WRITE_LOCK:
        extra, dirty = load_extra(), False
        for _, r in rows:
            name = r.get("Credential", "").strip()
            if not name:
                continue
            row = {v: r.get(k, "") for k, v in CRED_COLS.items()}  # Rank left out: it shifts every run
            e = extra["creds"].setdefault(name, {})
            old = e.get("row")
            if old is None:
                e.update(row=row, first_seen=today)
            elif old != row:
                e.update(row=row, updated=today, previous={k: old.get(k, "") for k in row if row[k] != old.get(k, "")})
            else:
                continue
            dirty = True
        if dirty:
            save_extra(extra)
    creds = [{**e["row"], "rank": rank.get(n, ""), "current": n in rank, "status": e.get("status", "Not started"),
              "first_seen": e.get("first_seen", ""), "updated": e.get("updated", ""), "previous": e.get("previous", {})}
             for n, e in extra["creds"].items() if "row" in e]
    creds.sort(key=lambda c: (not c["current"], int(c["rank"]) if c["rank"].isdigit() else 999, c["name"]))
    return creds


def get_data():
    extra = load_extra()
    _, _, _, rows = read_table(ROOT / "applications.md")
    apps = [app_payload(r, extra) for _, r in rows]
    _, _, _, seen = read_table(ROOT / "seen-jobs.md")
    leads = [lead_payload(r, extra, apps) for _, r in seen]
    creds = get_creds()
    return {"apps": apps, "leads": leads, "creds": creds, "cred_statuses": CRED_STATUSES, "today": date.today().isoformat(),
            "statuses": [{"label": s[0], "column": s[3]} for s in STATUSES]}


# ---------- writes ----------

class Bad(Exception):
    pass


def find_row(aid):
    path = ROOT / "applications.md"
    lines, nl, head, rows = read_table(path)
    for i, r in rows:
        if app_id(r) == aid:
            return path, lines, nl, head, i, r
    raise Bad("That application is no longer in applications.md. Refresh and try again.")


def set_status(aid, label):
    if label not in LABELS:
        raise Bad(f"Unknown status: {label}")
    path, lines, nl, head, i, r = find_row(aid)
    old = r.get("Status", "")
    if status_of(old) == label:
        return
    r["Status"] = f"{LABELS[label][1]} (set in tracker {date.today().isoformat()}; was: {old})"
    lines[i] = row_line(head, r)
    write_lines(path, lines, nl)
    extra = load_extra()
    add_event(extra, aid, f"Status: {status_of(old)} -> {label}")
    save_extra(extra)


def add_note(aid, text):
    text = (text or "").strip()
    if not text:
        raise Bad("Note is empty.")
    find_row(aid)
    extra = load_extra()
    add_event(extra, aid, text[:2000])
    save_extra(extra)


def set_extra(aid, fields):
    find_row(aid)
    extra = load_extra()
    e = extra["apps"].setdefault(aid, {})
    for k in ("next_date", "next_step", "contact"):
        if k in fields:
            v = str(fields[k] or "").strip()[:300]
            if k == "next_date" and v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                raise Bad("Date must be YYYY-MM-DD.")
            e[k] = v
    save_extra(extra)


def add_app(f):
    company, role = (f.get("company") or "").strip(), (f.get("role") or "").strip()
    if not company or not role:
        raise Bad("Company and role are required.")
    label = f.get("status") or "Applied"
    if label not in LABELS:
        raise Bad(f"Unknown status: {label}")
    path = ROOT / "applications.md"
    lines, nl, head, rows = read_table(path)
    if not head:
        raise Bad("applications.md has no table to add to.")
    norm = lambda v: " ".join(str(v or "").split()) or "-"
    row = {"Date": date.today().isoformat(), "Company": norm(company), "Role": norm(role), "Link": norm(f.get("link")),
           "Status": f"{LABELS[label][1]} (added in tracker)", "Files": "-", "Notes": norm(f.get("notes"))}
    if any(app_id(r) == app_id(row) for _, r in rows):
        raise Bad("That application is already listed for today.")
    at = (rows[-1][0] if rows else next(i for i, l in enumerate(lines) if l.strip().startswith("|")) + 1) + 1
    lines.insert(at, row_line(head, row))
    write_lines(path, lines, nl)


CRED_STATUSES = ["Not started", "Planned", "In progress", "Earned", "Skip"]


def set_cred(name, status):
    if not str(name or "").strip() or status not in CRED_STATUSES:
        raise Bad("Unknown credential status.")
    extra = load_extra()
    extra["creds"].setdefault(str(name), {})["status"] = status
    save_extra(extra)


def set_lead(key, dismissed):
    extra = load_extra()
    extra["leads"].setdefault(str(key), {})["dismissed"] = bool(dismissed)
    save_extra(extra)


def safe_path(relpath):
    p = (ROOT / str(relpath or "")).resolve()
    if p != ROOT and ROOT not in p.parents:
        raise Bad("That file is outside the job-hunt folder.")
    if not p.exists():
        raise Bad("File not found.")
    if p.is_file() and p.suffix.lower() not in OPENABLE:
        raise Bad("Only Word, PDF and text files can be opened.")
    return p


def open_path(relpath):
    os.startfile(safe_path(relpath))  # Windows: opens in Word / Explorer


# ---------- server ----------

TOKEN = secrets.token_urlsafe(24)
LAST_SEEN = [time.time()]
ACTIONS = {
    "/api/status": lambda b: set_status(b.get("id"), b.get("status")),
    "/api/note": lambda b: add_note(b.get("id"), b.get("text")),
    "/api/extra": lambda b: set_extra(b.get("id"), b),
    "/api/add": add_app,
    "/api/lead": lambda b: set_lead(b.get("key"), b.get("dismissed")),
    "/api/cred": lambda b: set_cred(b.get("name"), b.get("status")),
    "/api/open": lambda b: open_path(b.get("path")),
}
WRITE_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # pythonw has no console
        pass

    def host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        LAST_SEEN[0] = time.time()
        if not self.host_ok():  # blocks DNS-rebinding pages
            return self.send(403, {"error": "bad host"})
        if self.path == "/":
            html = (HERE / "tracker-ui.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)
            return self.send(200, html.encode(), "text/html; charset=utf-8")
        if self.path == "/api/ping":
            return self.send(200, {"app": "job-tracker", "root": str(ROOT)})
        if self.path == "/api/data":
            if self.headers.get("X-Token") != TOKEN:
                return self.send(403, {"error": "bad token"})
            return self.send(200, get_data())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        LAST_SEEN[0] = time.time()
        if not self.host_ok() or self.headers.get("X-Token") != TOKEN:  # other sites can't read the token
            return self.send(403, {"error": "forbidden"})
        action = ACTIONS.get(self.path)
        if not action:
            return self.send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self.send(413, {"error": "too large"})
        try:
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                raise Bad("Request was not valid JSON.")
            if not isinstance(body, dict):
                raise Bad("Expected a JSON object.")
            with WRITE_LOCK:
                action(body)
            self.send(200, {"ok": True})
        except Bad as e:
            self.send(400, {"error": str(e)})
        except Exception as e:  # keep the app alive; report instead of crashing
            self.send(500, {"error": f"{type(e).__name__}: {e}"})


def existing_instance():
    for port in PORTS:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.5) as r:
                info = json.loads(r.read())
            if info.get("app") == "job-tracker" and info.get("root") == str(ROOT):
                return port
        except Exception:
            continue
    return None


def serve(open_browser=True):
    port = existing_instance()
    if port:
        if open_browser:
            webbrowser.open(f"http://127.0.0.1:{port}/")
        return
    for port in PORTS:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    else:
        raise SystemExit("No free port for the tracker.")

    def watchdog():
        while time.time() - LAST_SEEN[0] < IDLE_SECONDS:
            time.sleep(30)
        server.shutdown()

    threading.Thread(target=watchdog, daemon=True).start()
    if open_browser:
        webbrowser.open(f"http://127.0.0.1:{port}/")
    print(f"Job Tracker on http://127.0.0.1:{port}/", flush=True)
    server.serve_forever()


# ---------- self-test ----------

def selftest():
    global ROOT
    old = ROOT
    with tempfile.TemporaryDirectory() as d:
        ROOT = Path(d).resolve()
        (ROOT / "job-a").mkdir()
        (ROOT / "job-a" / "resume.md").write_text("# Resume", encoding="utf-8")
        (ROOT / "job-a" / "r.docx").write_bytes(b"x")
        (ROOT / "secret.exe").write_bytes(b"x")
        apps_md = ("# Applications\n\nintro\n\n| Date | Company | Role | Link | Status | Files | Notes |\n"
                   "|---|---|---|---|---|---|---|\n"
                   "| 2026-12-01 | Acme | AI Eng (Remote) | https://a | applied (seen) | job-a | uses a \\| pipe |\n"
                   "| 2026-12-02 | Beta | FDE | https://b | skipped | - | - |\n\nfooter text\n")
        (ROOT / "applications.md").write_text(apps_md, encoding="utf-8")
        (ROOT / "seen-jobs.md").write_text("| Date shown | Company | Title | Link | Score |\n|---|---|---|---|---|\n"
                                           "| 2026-12-01 | Acme | AI Eng | https://a | 8 |\n"
                                           "| 2026-12-01 | Gamma | Dev | https://g | filtered: clearance |\n",
                                           encoding="utf-8")

        cases = {"applied (confirmation seen)": "Applied", "Applied - phone screen next week": "Interviewing",
                 "no response after 3 weeks": "No response", "withdrew": "Withdrawn", "not selected": "Rejected",
                 "offer declined": "Withdrawn", "offer received": "Offer", "drafted": "In progress",
                 "applied (submitted by Claude on the user's OK)": "Applied", "": "In progress"}
        for raw, want in cases.items():
            assert status_of(raw) == want, (raw, status_of(raw), want)

        data = get_data()
        a = data["apps"][0]
        assert a["notes"] == "uses a | pipe", a["notes"]
        assert a["folder"] == "job-a" and a["files"][0]["name"] == "r.docx" and a["docs"][0]["title"] == "Resume sent"
        assert [l["applied"] for l in data["leads"]] == [True, False]
        assert data["leads"][1]["score"] is None

        set_status(a["id"], "Interviewing")
        text = (ROOT / "applications.md").read_text(encoding="utf-8")
        assert "interviewing (set in tracker" in text and "was: applied (seen)" in text
        assert text.startswith("# Applications\n\nintro\n") and text.endswith("\n\nfooter text\n")
        assert "uses a \\| pipe" in text, "escaped pipe must survive a rewrite"
        assert get_data()["apps"][0]["status"] == "Interviewing"
        set_status(a["id"], "Offer")
        set_status(a["id"], "Applied")  # history text "was: offer..." must not win
        assert get_data()["apps"][0]["status"] == "Applied"
        set_status(a["id"], "Interviewing")
        assert [e["text"] for e in load_extra()["apps"][a["id"]]["events"]][0] == "Status: Applied -> Interviewing"

        add_note(a["id"], "Recruiter called")
        set_extra(a["id"], {"next_date": "2026-12-12", "next_step": "Interview", "contact": "Pat"})
        for bad in (lambda: set_extra(a["id"], {"next_date": "Friday"}), lambda: add_note(a["id"], " "),
                    lambda: set_status("nope", "Applied"), lambda: set_status(a["id"], "Hired!"),
                    lambda: add_app({"company": "", "role": "x"}), lambda: safe_path("../outside.docx"),
                    lambda: safe_path("secret.exe"), lambda: safe_path("missing.docx")):
            try:
                bad()
                raise AssertionError("should have failed")
            except Bad:
                pass
        assert safe_path("job-a/r.docx").name == "r.docx" and safe_path("job-a").is_dir()

        add_app({"company": "Delta | Co", "role": "Agent Eng", "link": "https://d", "status": "Applied"})
        text = (ROOT / "applications.md").read_text(encoding="utf-8")
        rows = read_table(ROOT / "applications.md")[3]
        assert len(rows) == 3 and rows[2][1]["Company"] == "Delta | Co", rows
        assert text.endswith("\n\nfooter text\n"), "new row goes inside the table"
        try:
            add_app({"company": "Delta | Co", "role": "Agent Eng"})
            raise AssertionError("duplicate should fail")
        except Bad:
            pass

        set_lead("https://g", True)
        assert get_data()["leads"][1]["dismissed"] is True

        assert get_data()["creds"] == [], "missing credentials.md is fine"
        (ROOT / "credentials.md").write_text("# C\n\n| Rank | Credential | Cost | Link |\n|---|---|---|---|\n"
                                             "| 1 | AWS \\| AI | $100 | https://a |\n", encoding="utf-8")
        c = get_data()["creds"][0]
        assert c["name"] == "AWS | AI" and c["cost"] == "$100" and c["status"] == "Not started", c
        set_cred("AWS | AI", "Earned")
        assert get_data()["creds"][0]["status"] == "Earned"
        try:
            set_cred("AWS | AI", "bogus")
            raise AssertionError("bad status should fail")
        except Bad:
            pass
        # a later search changes the price, adds a course and drops the old one: history keeps all three facts
        (ROOT / "credentials.md").write_text("| Rank | Credential | Cost | Link |\n|---|---|---|---|\n"
                                             "| 1 | PCEP | $59 | https://p |\n| 2 | AWS \\| AI | $120 | https://a |\n",
                                             encoding="utf-8")
        cs = get_data()["creds"]
        assert [c["name"] for c in cs] == ["PCEP", "AWS | AI"], cs
        aws = cs[1]
        assert aws["status"] == "Earned" and aws["cost"] == "$120" and aws["previous"] == {"cost": "$100"}, aws
        assert aws["updated"] == date.today().isoformat() and cs[0]["first_seen"] == date.today().isoformat()
        (ROOT / "credentials.md").write_text("| Rank | Credential | Cost | Link |\n|---|---|---|---|\n"
                                             "| 1 | PCEP | $59 | https://p |\n", encoding="utf-8")
        cs = get_data()["creds"]
        assert [(c["name"], c["current"]) for c in cs] == [("PCEP", True), ("AWS | AI", False)], cs
        assert cs[1]["cost"] == "$120" and cs[1]["status"] == "Earned", "dropped course keeps its last info"
    ROOT = old
    print("selftest ok")


if __name__ == "__main__":
    args = sys.argv[1:]
    if sys.stderr is None:  # pythonw: keep a log instead of crashing on writes to a missing console
        sys.stderr = sys.stdout = open(HERE / "tracker.log", "a", encoding="utf-8")
    if "--root" in args:
        ROOT = Path(args[args.index("--root") + 1]).resolve()
    if "--selftest" in args:
        selftest()
    else:
        serve(open_browser="--no-open" not in args)

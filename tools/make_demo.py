"""Build docs/index.html: the tracker UI with made-up sample data, for the public GitHub Pages demo.

    python tools/make_demo.py                          # sample data -> docs/index.html
    python tools/make_demo.py --from ~/job-hunt out.html  # your real tracker, as a read-only snapshot page

Runs the real tracker.get_data() on a throwaway folder of fake applications, then bakes the result into the page
and swaps fetch() for an in-page stub. Re-run after changing tracker-ui.html or tracker.py.
"""
import json
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "job-hunt"))
import tracker  # noqa: E402

d = lambda n: (date.today() - timedelta(days=n)).isoformat()
APPS = [  # date, company, role, link, status, folder, notes (all fictional)
    (d(1), "Northwind Labs", "AI Solutions Engineer (Remote)", "https://example.com/jobs/1", "drafting", "northwind-ai-solutions-engineer", "Greenhouse; 2 essays"),
    (d(3), "Bluefin Health", "Applied AI Engineer (Remote)", "https://example.com/jobs/2", "applied (confirmation seen)", "bluefin-applied-ai-engineer", "$120k-$150k"),
    (d(6), "Quarry Analytics", "Forward Deployed Engineer", "https://example.com/jobs/3", "applied", "-", "Indeed Easy Apply"),
    (d(9), "Lumen Robotics", "LLM Engineer", "https://example.com/jobs/4", "Applied - phone screen next week", "-", "Recruiter: Sam"),
    (d(12), "Harbor Logistics", "AI Automation Engineer", "https://example.com/jobs/5", "applied", "-", ""),
    (d(15), "Cobalt Retail", "Generative AI Engineer", "https://example.com/jobs/6", "not selected", "-", ""),
    (d(20), "Tidewater Bank", "AI Developer (contract)", "https://example.com/jobs/7", "offer received", "-", "$70/hr, 12 months"),
    (d(22), "Granite Cloud", "Solutions Engineer, AI", "https://example.com/jobs/8", "no response after 3 weeks", "-", ""),
    (d(25), "Pinecrest Media", "AI Engineer", "https://example.com/jobs/9", "skipped", "-", "Requires 5+ yrs Python"),
]
SEEN = [(d(1), "Summit Insurance", "AI Engineer", "https://example.com/jobs/10", "7"),
        (d(1), "Brightline Software", "Applied AI Engineer", "https://example.com/jobs/11", "8"),
        (d(2), "Oakridge Systems", "AI Solutions Consultant", "https://example.com/jobs/12", "6"),
        (d(2), "Redwood Data", "ML Engineer", "https://example.com/jobs/13", "filtered: PhD required")]
CREDS = [("1", "Claude courses (Anthropic Academy)", "Anthropic", "Free", "4-8 h", "6", "Northwind, Bluefin", "Claude API, agents", "High: names the tools postings ask for", "https://example.com/c/1"),
         ("2", "RAG and evaluation short courses", "DeepLearning.AI", "Free", "6 h", "5", "Lumen, Harbor", "RAG, evals", "Medium", "https://example.com/c/2"),
         ("3", "AWS Certified AI Practitioner", "AWS", "$100", "2-4 weeks", "4", "Quarry, Granite", "AWS, Bedrock", "Medium: entry level", "https://example.com/c/3")]

row = lambda cells: "| " + " | ".join(cells) + " |"
REAL = sys.argv[1:2] == ["--from"]
if REAL:  # snapshot of a real job-hunt folder; phone numbers and emails are masked in case it gets passed around
    tracker.ROOT = Path(sys.argv[2]).expanduser().resolve()
    data = tracker.get_data()
    mask = lambda t: re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", re.sub(r"\(?\d{3}\)?[ .-]?\d{3}[ .-]\d{4}", "[phone]", t))
    for a in data["apps"]:
        for doc in a["docs"]:
            doc["text"] = mask(doc["text"])
        a["notes"] = mask(a["notes"])
    assert str(tracker.ROOT) not in json.dumps(data), "local paths would leak"
    BANNER = f"Read-only snapshot of a job search, {data['today']}. Changes here aren't saved."
    out = Path(sys.argv[3]).resolve()
else:
    BANNER = ('Demo with made-up sample data. Get the real thing at '
              '<a href="https://github.com/despairr1/claude-job-hunt">github.com/despairr1/claude-job-hunt</a>.')
    out = REPO / "docs" / "index.html"
with tempfile.TemporaryDirectory() as tmp:
  if not REAL:
      root = Path(tmp)
      (root / "applications.md").write_text("# Applications\n\n| Date | Company | Role | Link | Status | Files | Notes |\n|---|---|---|---|---|---|---|\n"
                                            + "\n".join(row(a) for a in APPS) + "\n", encoding="utf-8")
      (root / "seen-jobs.md").write_text("# Seen\n\n| Date shown | Company | Title | Link | Score |\n|---|---|---|---|---|\n"
                                         + "\n".join(row(s) for s in SEEN) + "\n", encoding="utf-8")
      (root / "credentials.md").write_text("# Credentials\n\n| Rank | Credential | Provider | Cost | Time (est.) | Jobs | Helps with | Gaps closed | Value | Link |\n"
                                           "|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(row(c) for c in CREDS) + "\n", encoding="utf-8")
      for a in APPS:
          if a[5] != "-":
              (root / a[5]).mkdir()
              (root / a[5] / "resume.md").write_text("# Resume", encoding="utf-8")
      tracker.ROOT = root
      data = tracker.get_data()

assert data["apps"] and data["leads"] and data["creds"], "demo data came out empty"
stub = """<script>
// Demo build: no server. Data is baked in; changes last until the page is reloaded.
const DEMO = %s;
window.fetch = async (path, opt) => {
  const b = opt && opt.body ? JSON.parse(opt.body) : null;
  if (path === "/api/status") DEMO.apps.find(a => a.id === b.id).status = b.status;
  if (path === "/api/cred") DEMO.creds.find(c => c.name === b.name).status = b.status;
  if (path === "/api/open") return new Response(JSON.stringify({ error: "Opening files works in the local app only" }), { status: 400 });
  return new Response(JSON.stringify(b ? { ok: true } : DEMO));
};
addEventListener("DOMContentLoaded", () => document.body.insertAdjacentHTML("afterbegin",
  '<div style="background:#fff8c5;color:#3b2300;padding:6px 20px;font-size:13px">' + %s + '</div>'));
</script>
""" % (json.dumps(data).replace("</", "<\\/"), json.dumps(BANNER).replace("</", "<\\/"))
html = (REPO / "job-hunt" / "tracker-ui.html").read_text(encoding="utf-8")
assert html.count("<script>") == 1
out.parent.mkdir(exist_ok=True)
META = ('<meta name="claude:search" content="A job application tracker: a kanban board of applications by stage '
        '(in progress, applied, interviewing, offer, closed), a list of job leads and a ranked list of courses and certifications. '
        'Click a card to see its notes and the resume and cover letter sent.">')
html = html.replace("</title>", "</title>\n" + META, 1)
out.write_text(html.replace("__TOKEN__", "demo").replace("<script>", stub + "<script>", 1), encoding="utf-8")
print("wrote", out, {k: len(v) for k, v in data.items() if isinstance(v, list)})

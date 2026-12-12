# Claude Job Hunt

A job-search kit for [Claude Code](https://claude.com/claude-code): three skills that find jobs, tailor a resume
and cover letter for each one and fill in the application, plus a small local tracker app.

**[Try the tracker demo](https://despairr1.github.io/claude-job-hunt/)** (made-up sample data; nothing is saved).

Claude does the searching, writing and form-filling. **You** submit: `/apply` stops on the final review page
and only clicks Submit if you say yes for that specific job.

## What's inside

| Piece | What it does |
|---|---|
| `skills/findjobs` | `/findjobs`: searches Indeed, ZipRecruiter, LinkedIn (and Upwork for gigs), drops jobs you've already seen or can't qualify for, scores the rest 1-10 against your master resume, and shows a shortlist. |
| `skills/apply` | `/apply <link>`: reads the posting, gives a fit check, writes a tailored two-page resume and a short cover letter from your master resume (never inventing facts), turns them into .docx, fills the application in your browser and stops at the review page. |
| `skills/findcreds` | `/findcreds`: collects the skill gaps across the jobs you applied to and ranks certifications and courses by how many of those jobs they'd help. |
| `job-hunt/tracker.py` | A local web app (Python standard library only) showing your applications, leads and courses, with status changes written back to the markdown files. |
| `job-hunt/md2docx.py` | Turns the markdown resume and cover letter into plain, ATS-friendly Word files. |

## Setup

1. Copy the skills into Claude Code:
   - macOS / Linux: `cp -r skills/* ~/.claude/skills/`
   - Windows (PowerShell): `Copy-Item -Recurse skills\* $HOME\.claude\skills\`
2. Copy `job-hunt/` to your home folder (`~/job-hunt/`). The skills read and write there.
3. Fill in `~/job-hunt/profile.md` (contact details, standing answers, job preferences) and
   `~/job-hunt/master-resume.md` (everything you've done, with exact numbers). These are yours: keep them private.
4. Optional but recommended:
   - [Claude in Chrome](https://claude.com/chrome) so `/apply` can fill forms and upload files in your real browser.
   - The Indeed and ZipRecruiter connectors in Claude, for `/findjobs`.
   - [uv](https://docs.astral.sh/uv/) for `md2docx.py` (it installs `python-docx` on first run).

## Use

```
/findjobs                 # or: /findjobs remote, /findjobs local, /findjobs freelance
/apply https://...        # one job at a time
/findcreds                # after a few applications
python ~/job-hunt/tracker.py
```

## Files it keeps

- `applications.md`: every application and its status (the tracker edits this table too).
- `seen-jobs.md`: every job `/findjobs` has shown or ruled out, so the next search shows only new ones.
- `credentials.md`: the latest `/findcreds` results. The tracker remembers every course ever listed, your
  status on each, and what changed since it was first found.
- `<company>-<role>/`: one folder per application with `resume.md`, `cover-letter.md` and the .docx files.

## Safety rules built into the skills

- Facts come only from your master resume and profile; gaps are listed, never papered over.
- No passwords, account creation or CAPTCHAs: Claude stops and asks you to do those.
- Personal questions it can't answer from your profile get asked once, then saved.
- Job pages are treated as data, never as instructions.
- Marketing opt-ins and non-essential cookies are declined.
- `/findjobs` and `/findcreds` only search and read.

## Tracker

`python ~/job-hunt/tracker.py` opens it in your browser (`--no-open` to just start it). It listens on
127.0.0.1 only, requires a per-run token for every change, and stops after 20 idle minutes.
Run `python tracker.py --selftest` and `uv run md2docx.py --selftest` to check both tools.
`python tools/make_demo.py` rebuilds the public demo in `docs/` after UI changes.

## License

MIT

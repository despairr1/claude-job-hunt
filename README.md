# Claude Job Hunt

A job-search kit for [Claude Code](https://claude.com/claude-code): four skills that set you up, find jobs, tailor a resume
and cover letter for each one and fill in the application, plus a small local tracker app.

**[Try the tracker demo](https://despairr1.github.io/claude-job-hunt/)** (made-up sample data; nothing is saved).

Claude does the searching, writing and form-filling. **You** submit: `/apply` stops on the final review page
and only clicks Submit if you say yes for that specific job.

## What's inside

| Piece | What it does |
|---|---|
| `skills/jobsetup` | `/jobsetup`: checks the files, tools, Claude in Chrome, job connectors and job-site sign-ins, helps you connect what's missing, and builds your profile and master resume with you. |
| `skills/findjobs` | `/findjobs`: searches Indeed, ZipRecruiter, LinkedIn (and Upwork for gigs), drops jobs you've already seen or can't qualify for, scores the rest 1-10 against your master resume, and shows a shortlist. |
| `skills/apply` | `/apply <link>`: reads the posting, gives a fit check, writes a tailored two-page resume and a short cover letter from your master resume (never inventing facts), turns them into .docx, fills the application in your browser and stops at the review page. |
| `skills/findcreds` | `/findcreds`: collects the skill gaps across the jobs you applied to and ranks certifications and courses by how many of those jobs they'd help. |
| `job-hunt/tracker.py` | A local web app (Python standard library only) showing your applications, leads and courses, with status changes written back to the markdown files. |
| `job-hunt/md2docx.py` | Turns the markdown resume and cover letter into plain, ATS-friendly Word files. |

## Install

You need a Claude account. Then clone the repo and run the installer from its folder:

```powershell
git clone https://github.com/despairr1/claude-job-hunt; cd claude-job-hunt
powershell -ExecutionPolicy Bypass -File install.ps1
```

```bash
git clone https://github.com/despairr1/claude-job-hunt && cd claude-job-hunt
./install.sh
```

The installer:
1. Checks for Python 3.10+, [uv](https://docs.astral.sh/uv/) and Claude Code, and offers to install whatever is
   missing (winget or Homebrew for Python, the official installers for uv and Claude Code).
2. Copies the four skills into `~/.claude/skills/` and the tools into `~/job-hunt/`. Your profile, resume and
   tracking files are created only if missing, so re-running it to update never overwrites your data.
3. Runs both tools' self-tests and puts a **Job Tracker** shortcut on your desktop.
4. Opens the two pages where you connect your accounts (you sign in; Claude never types your passwords):
   - [Claude in Chrome](https://claude.com/chrome), so `/apply` can fill applications in your own Chrome.
   - [claude.ai Settings > Connectors](https://claude.ai/settings/connectors): connect **Indeed** and
     **ZipRecruiter** (and Upwork for gigs) for `/findjobs`.

Then open Claude Code (run `claude` in a terminal, or the Code tab of the Claude desktop app) and type
**`/jobsetup`**. It checks every piece, walks you through anything not connected, and fills in
`~/job-hunt/profile.md` and `master-resume.md` with you from your current resume. Keep those two files private.

Options: `-Yes` / `--yes` answers yes to the tool installs (but never installs Claude Code on its own),
`-NoOpen` / `--no-open` skips opening the account pages.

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
`python tools/make_demo.py` rebuilds the public demo in `docs/` after UI changes, and
`python tools/make_demo.py --from ~/job-hunt out.html` makes a read-only snapshot page of your own tracker to
share (phone numbers and emails in it are masked).

## License

MIT

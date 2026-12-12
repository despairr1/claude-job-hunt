#!/usr/bin/env bash
# Claude Job Hunt installer for macOS and Linux.
#   ./install.sh [--yes] [--no-open]      (from the cloned repo folder)
# Re-run any time to update: your profile, resume and tracking files are never overwritten.
# TARGET=/some/dir ./install.sh installs somewhere other than $HOME (used by tests).
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
TARGET="${TARGET:-$HOME}"
YES=0; OPEN=1
for a in "$@"; do case "$a" in --yes) YES=1 ;; --no-open) OPEN=0 ;; *) echo "unknown option $a"; exit 2 ;; esac; done
ask() { [ "$YES" = 1 ] && return 0; read -r -p "$1 [Y/n] " r; [[ ! "$r" =~ ^[[:space:]]*[nN] ]]; }
have() { command -v "$1" >/dev/null 2>&1; }
step() { printf '\n== %s\n' "$1"; }
py_ok() { have python3 && python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; }

step "1/5 Tools"
if ! py_ok; then
  if have brew && ask "Python 3.10+ is missing. Install it with Homebrew?"; then brew install python; fi
  py_ok || { echo "Python 3.10+ is required: install it (https://www.python.org/downloads/ or your package manager), then run this again."; exit 1; }
fi
echo "Python: $(python3 --version)"
if ! have uv && ask "uv (makes the .docx resumes) is missing. Install it with the official installer (astral.sh/uv)?"; then
  curl -LsSf https://astral.sh/uv/install.sh | sh; export PATH="$HOME/.local/bin:$PATH"
fi
have uv && echo "uv: $(uv --version)" || echo "WARNING: uv not installed; /apply can't make .docx files until you install it (https://docs.astral.sh/uv/)."
# --yes never installs this one: the Claude desktop app's Code tab works too
if ! have claude && [ "$YES" = 0 ] && ask "Claude Code (terminal) not found. Install it with the official installer (claude.ai/install.sh)? Skip if you use the Claude desktop app"; then
  curl -fsSL https://claude.ai/install.sh | bash; export PATH="$HOME/.local/bin:$PATH"
fi
have claude && echo "Claude Code: $(claude --version)" || echo "Claude Code terminal not found: use the Code tab in the Claude desktop app, or get it at https://claude.com/claude-code"

step "2/5 Skills and files"
SKILLS="$TARGET/.claude/skills"; JH="$TARGET/job-hunt"
mkdir -p "$SKILLS" "$JH"
for d in "$REPO"/skills/*/; do n=$(basename "$d"); rm -rf "${SKILLS:?}/$n"; cp -R "$d" "$SKILLS/$n"; echo "skill /$n"; done
for f in tracker.py tracker-ui.html md2docx.py; do cp "$REPO/job-hunt/$f" "$JH/"; done   # program files: always updated
for f in profile.md master-resume.md applications.md seen-jobs.md credentials.md; do      # your data: only if missing
  if [ -e "$JH/$f" ]; then echo "kept your $f"; else cp "$REPO/job-hunt/$f" "$JH/"; echo "created $f"; fi
done

step "3/5 Self-tests"
python3 "$JH/tracker.py" --selftest
if have uv; then (cd "$JH" && uv run --quiet md2docx.py --selftest); fi

step "4/5 Desktop shortcut"
if [ "$(uname)" = Darwin ]; then
  mkdir -p "$TARGET/Desktop"; SC="$TARGET/Desktop/Job Tracker.command"
  printf '#!/bin/sh\nexec python3 "%s/tracker.py"\n' "$JH" > "$SC"; chmod +x "$SC"
else
  mkdir -p "$TARGET/.local/share/applications"; SC="$TARGET/.local/share/applications/job-tracker.desktop"
  printf '[Desktop Entry]\nType=Application\nName=Job Tracker\nExec=python3 "%s/tracker.py"\nIcon=office-calendar\nTerminal=false\n' "$JH" > "$SC"
  chmod +x "$SC"; [ -d "$TARGET/Desktop" ] && cp "$SC" "$TARGET/Desktop/"
fi
echo "Job Tracker shortcut: $SC"

step "5/5 Accounts (you do these; Claude never types your passwords)"
cat <<'EOF'
 a. Claude in Chrome: install the extension and sign in with your Claude account.  https://claude.com/chrome
    /apply uses it to fill applications and upload your resume in your own Chrome.
 b. Job connectors: on claude.ai open Settings > Connectors and connect Indeed and ZipRecruiter
    (Upwork too if you want gigs).  https://claude.ai/settings/connectors
    They show up in Claude Code when you sign in to it with the same Claude account.
 c. In Chrome, sign in to LinkedIn, Indeed and ZipRecruiter so applications go under your accounts.
 d. In Claude Code (terminal: run  claude , or the Code tab of the Claude desktop app) type:  /jobsetup
    It checks every connection, fixes what it can, and fills in your profile and master resume with you.
EOF
if [ "$OPEN" = 1 ]; then
  opener=$(have open && echo open || echo xdg-open)
  have "$opener" && { "$opener" https://claude.com/chrome; "$opener" https://claude.ai/settings/connectors; } >/dev/null 2>&1 || true
fi
printf '\nDone.\n'

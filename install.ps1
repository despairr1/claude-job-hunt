# Claude Job Hunt installer for Windows.
#   powershell -ExecutionPolicy Bypass -File install.ps1          (from the cloned repo folder)
# Re-run any time to update: your profile, resume and tracking files are never overwritten.
param(
    [string]$Target = $HOME,  # where .claude\skills and job-hunt\ go (tests point this at a temp folder)
    [switch]$Yes,             # answer yes to every install prompt
    [switch]$NoOpen           # don't open the account pages in the browser
)
$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
function Ask($q) { if ($Yes) { return $true }; (Read-Host "$q [Y/n]") -notmatch '^\s*n' }
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function RefreshPath { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') }
function PythonOk {  # the Microsoft Store "python" stub prints nothing, so check the answer, not the exit code
    try { (& python -c "import sys; print(sys.version_info >= (3, 10))" 2>$null) -eq 'True' } catch { $false }
}
function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }

Step "1/5 Tools"
if (-not (PythonOk)) {
    if ((Have winget) -and (Ask "Python 3.10+ is missing. Install Python 3.12 with winget?")) {
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements; RefreshPath
    }
    if (-not (PythonOk)) { throw "Python 3.10+ is required. Install it from https://www.python.org/downloads/ (tick 'Add to PATH'), then run this again." }
}
Write-Host "Python: $(& python --version)"
if (-not (Have uv)) {
    if ((Have winget) -and (Ask "uv (makes the .docx resumes) is missing. Install it with winget?")) {
        winget install -e --id astral-sh.uv --accept-source-agreements --accept-package-agreements; RefreshPath
    }
}
if (Have uv) { Write-Host "uv: $(& uv --version)" } else { Write-Warning "uv not installed: /apply can't make .docx files until you install it (https://docs.astral.sh/uv/)." }
if (-not (Have claude)) {  # -Yes never installs this one: the Claude desktop app's Code tab works too
    if (-not $Yes -and (Ask "Claude Code (terminal) not found. Install it with the official installer (claude.ai/install.ps1)? Skip if you use the Claude desktop app")) {
        & ([scriptblock]::Create((Invoke-RestMethod https://claude.ai/install.ps1))); RefreshPath
        $env:Path += ";$HOME\.local\bin"
    }
}
if (Have claude) { Write-Host "Claude Code: $(& claude --version)" } else { Write-Host "Claude Code terminal not found: use the Code tab in the Claude desktop app, or get it at https://claude.com/claude-code" }

Step "2/5 Skills and files"
$skills = Join-Path $Target '.claude\skills'
New-Item -ItemType Directory -Force $skills | Out-Null
Get-ChildItem "$repo\skills" -Directory | ForEach-Object {
    Copy-Item -Recurse -Force $_.FullName $skills; Write-Host "skill /$($_.Name)"
}
$jh = Join-Path $Target 'job-hunt'
New-Item -ItemType Directory -Force $jh | Out-Null
foreach ($f in 'tracker.py', 'tracker-ui.html', 'md2docx.py') { Copy-Item -Force "$repo\job-hunt\$f" $jh }  # program files: always updated
foreach ($f in 'profile.md', 'master-resume.md', 'applications.md', 'seen-jobs.md', 'credentials.md') {  # your data: only if missing
    if (Test-Path "$jh\$f") { Write-Host "kept your $f" } else { Copy-Item "$repo\job-hunt\$f" $jh; Write-Host "created $f" }
}

Step "3/5 Self-tests"
& python "$jh\tracker.py" --selftest
if ($LASTEXITCODE) { throw "tracker self-test failed" }
if (Have uv) { Push-Location $jh; & uv run --quiet md2docx.py --selftest; $code = $LASTEXITCODE; Pop-Location; if ($code) { throw "md2docx self-test failed" } }

Step "4/5 Desktop shortcut"
$desktop = if ($Target -eq $HOME) { [Environment]::GetFolderPath('Desktop') } else { Join-Path $Target 'Desktop' }
New-Item -ItemType Directory -Force $desktop | Out-Null
$pyw = Join-Path (Split-Path (& python -c "import sys; print(sys.executable)")) 'pythonw.exe'
$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut("$desktop\Job Tracker.lnk")
$lnk.TargetPath = $pyw; $lnk.Arguments = "`"$jh\tracker.py`""; $lnk.WorkingDirectory = $jh
$lnk.IconLocation = "$env:SystemRoot\System32\imageres.dll,109"; $lnk.Save()
Write-Host "Job Tracker shortcut on $desktop"

Step "5/5 Accounts (you do these; Claude never types your passwords)"
Write-Host @"
 a. Claude in Chrome: install the extension and sign in with your Claude account.  https://claude.com/chrome
    /apply uses it to fill applications and upload your resume in your own Chrome.
 b. Job connectors: on claude.ai open Settings > Connectors and connect Indeed and ZipRecruiter
    (Upwork too if you want gigs).  https://claude.ai/settings/connectors
    They show up in Claude Code when you sign in to it with the same Claude account.
 c. In Chrome, sign in to LinkedIn, Indeed and ZipRecruiter so applications go under your accounts.
 d. In Claude Code (terminal: run  claude , or the Code tab of the Claude desktop app) type:  /jobsetup
    It checks every connection, fixes what it can, and fills in your profile and master resume with you.
"@
if (-not $NoOpen) { Start-Process 'https://claude.com/chrome'; Start-Process 'https://claude.ai/settings/connectors' }
Write-Host "`nDone." -ForegroundColor Green

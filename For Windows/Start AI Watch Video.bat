@echo off
rem Opens the AI Watch Video menu. Run the "Install" file for this PC once first.
rem Auto-updates from GitHub each time you open it (takes ~1 second if nothing changed).
rem The program itself lives in the shared "tool" folder next to this one.
cd /d "%~dp0.."
if not exist "tool\.venv\Scripts\python.exe" (
  echo AI Watch Video is not installed yet. Double-click the "Install" file for this PC first.
  pause
  exit /b 1
)

rem --- Auto-update (silent, skipped if git isn't set up yet) ---
where git >nul 2>&1 && if exist ".git" (
  echo Checking for updates...
  git fetch origin main -q 2>nul
  if not errorlevel 1 (
    rem Match GitHub exactly. Your own results (watched, experts) and settings are never touched.
    git reset --hard -q origin/main 2>nul
    cd /d "%~dp0..\tool"
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt -q 2>nul
    cd /d "%~dp0.."
  )
)

cd /d "%~dp0..\tool"
".venv\Scripts\python.exe" menu.py
pause

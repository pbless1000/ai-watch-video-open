@echo off
rem Opens AI Watch Video in your web browser.
rem Run the "Install" file for this PC once first.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo AI Watch Video is not installed yet.
  echo Double-click the "Install" file for this PC first.
  pause
  exit /b 1
)

rem Install Flask if it's not there yet (one-time, takes a few seconds)
".venv\Scripts\python.exe" -c "import flask" 2>nul || (
  echo Installing the browser interface ^(one-time^)...
  ".venv\Scripts\pip.exe" install -q flask
)

echo.
echo   AI Watch Video is starting in your browser.
echo   Leave this window open while you use it.
echo   Press Ctrl+C or close this window to stop.
echo.

".venv\Scripts\python.exe" web.py
pause

@echo off
rem AI Watch Video - sync your PC with the latest version from GitHub.
rem Double-click this any time. It downloads only what changed, so it's fast.
rem Your own results (watched, experts) and settings (menu_settings.json) are never touched.
cd /d "%~dp0..\tool"
set "ROOT=%~dp0.."
cd /d "%ROOT%"
echo.
echo === AI Watch Video updater ===
echo.

rem --- Check if git is installed ---
where git >nul 2>&1
if not errorlevel 1 goto havegit

echo Git is not installed yet. Installing it now...
where winget >nul 2>&1
if errorlevel 1 goto nogit_nowinget
winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements
if errorlevel 1 goto nogit_nowinget

rem Refresh PATH so we can use git right away
set "PATH=%PATH%;%PROGRAMFILES%\Git\cmd"
where git >nul 2>&1
if errorlevel 1 (
  echo.
  echo Git was installed but needs a restart to work.
  echo Please close this window, then double-click this updater again.
  pause
  exit /b 0
)
goto havegit

:nogit_nowinget
echo.
echo Can't install git automatically on this PC.
echo Please install git from: https://git-scm.com/download/win
echo Then double-click this updater again.
pause
exit /b 1

:havegit

rem --- If this folder isn't a git repo yet, set it up ---
if exist ".git" goto ready
echo Setting up sync for the first time...
echo   (this converts your folder into a synced copy)
git init
git remote add origin https://github.com/pbless1000/ai-watch-video-open.git
git fetch origin main
if errorlevel 1 goto netfail

rem Reset to match GitHub without deleting any local files
git reset origin/main
git checkout -- .
echo   Sync set up.
echo.

:ready
rem --- Pull the latest changes ---
echo Checking for updates...
git fetch origin main
if errorlevel 1 goto netfail
rem Match GitHub exactly. Your own results (watched, experts) and settings are never touched.
git reset --hard origin/main
if errorlevel 1 goto syncfail
echo.

rem --- Run the installer in case new packages are needed ---
echo Checking if any new packages are needed...
cd /d "%ROOT%\tool"
if not exist ".venv\Scripts\python.exe" (
  echo   The tool isn't installed yet. Run the installer first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q 2>nul
echo   Done.
echo.
echo === Your AI Watch Video is up to date. ===
pause
exit /b 0

:syncfail
echo.
echo The update was downloaded but couldn't be applied. Close AI Watch Video if it is open, then try again.
pause
exit /b 1

:netfail
echo.
echo Couldn't reach GitHub. Check the internet connection and try again.
pause
exit /b 1

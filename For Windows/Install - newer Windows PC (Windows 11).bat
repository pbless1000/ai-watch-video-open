@echo off
rem AI Watch Video - one-time installer for NEWER Windows PCs: Windows 11, or an up-to-date
rem Windows 10 (64-bit) that has Windows' own app installer (winget).
rem Double-click this file. It installs Python 3.12, ffmpeg and Deno with Windows' own
rem installer (winget), then the tool's parts and speech models into a private folder
rem (.venv) in the "tool" folder. Takes about 10-20 minutes the first time. Re-running
rem skips anything already installed, so updates are fast.
rem The program itself lives in the shared "tool" folder next to this one.
cd /d "%~dp0..\tool"
echo.
echo === AI Watch Video installer (newer Windows PC) ===
echo.
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 (
  echo This is 32-bit Windows. AI Watch Video needs 64-bit Windows 10 or 11.
  pause
  exit /b 1
)
where winget >nul 2>&1
if errorlevel 1 (
  echo This PC doesn't have Windows' own app installer ^(winget^), which older PCs often lack.
  echo Double-click "Install - older Windows PC (Windows 10).bat" instead.
  pause
  exit /b 1
)
echo Step 1 of 4: Python, ffmpeg and Deno...
echo   (winget skips anything already installed)
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
winget install -e --id DenoLand.Deno --accept-source-agreements --accept-package-agreements
echo.
echo Step 2 of 4: creating the private Python folder...
if exist ".venv\Scripts\python.exe" (
  echo   Already exists. Skipping.
  goto havevenv
)
py -3.12 -m venv .venv
if errorlevel 1 (
  echo Python was just installed. Please close this window and double-click this installer again.
  pause
  exit /b 1
)
:havevenv
echo.
echo Step 3 of 4: installing the tool's parts ^(skips if already up to date^)...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cpu -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
echo   Done.
echo.
echo Step 4 of 4: speech models ^(skips if already downloaded^)...
".venv\Scripts\python.exe" -c "from faster_whisper import WhisperModel; WhisperModel('medium', device='cpu', compute_type='int8')" 2>nul
if not errorlevel 1 (
  echo   Already downloaded. Skipping.
  goto havemodels
)
echo   Downloading speech models ^(about 2.3 GB, once^)...
".venv\Scripts\python.exe" download_models.py
if errorlevel 1 (
  echo.
  echo Something couldn't be downloaded. Check the internet connection, then double-click this installer again.
  pause
  exit /b 1
)
:havemodels
echo.
echo === Done. Double-click "Start AI Watch Video.bat" to begin. ===
pause

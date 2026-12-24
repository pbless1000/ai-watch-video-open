@echo off
rem AI Watch Video - one-time installer for OLDER Windows PCs (64-bit Windows 10, also works on 11).
rem Doesn't need Windows' own app installer (winget): it downloads Python from python.org
rem (installed just for you, no admin needed), then the tool's parts, ffmpeg and Deno (into
rem "tool\bin") and all speech models. Takes about 15-40 minutes the first time. Re-running
rem skips anything already installed, so updates are fast.
rem The program itself lives in the shared "tool" folder next to this one.
cd /d "%~dp0..\tool"
echo.
echo === AI Watch Video installer (older Windows PC) ===
echo.
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 (
  echo This is 32-bit Windows. AI Watch Video needs 64-bit Windows 10 or 11.
  pause
  exit /b 1
)
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
echo Step 1 of 5: Python 3.12...
if exist "%PY%" (
  echo   Already installed. Skipping.
  goto havepython
)
echo   Downloading Python from python.org ^(about 27 MB^)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile ($env:TEMP + '\aiwv-python.exe')"
if errorlevel 1 goto netfail
echo   Installing Python just for you ^(no admin needed; takes a minute^)...
start "" /wait "%TEMP%\aiwv-python.exe" /quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0
if not exist "%PY%" (
  echo Python didn't install. Please double-click this installer again.
  pause
  exit /b 1
)
:havepython
echo.
echo Step 2 of 5: creating the private Python folder...
if exist ".venv\Scripts\python.exe" (
  echo   Already exists. Skipping.
  goto havevenv
)
"%PY%" -m venv .venv
if errorlevel 1 (
  echo Couldn't create it. Please double-click this installer again.
  pause
  exit /b 1
)
:havevenv
echo.
echo Step 3 of 5: installing the tool's parts ^(skips if already up to date^)...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cpu -q
if errorlevel 1 goto netfail
".venv\Scripts\python.exe" -m pip install -r requirements.txt imageio-ffmpeg -q
if errorlevel 1 goto netfail
echo   Done.
echo.
echo Step 4 of 5: helper programs ^(ffmpeg, and Deno for YouTube links^)...
if exist "bin\ffmpeg.exe" if exist "bin\deno.exe" (
  echo   Already installed. Skipping.
  goto havehelpers
)
".venv\Scripts\python.exe" install_helpers.py
:havehelpers
echo.
echo Step 5 of 5: speech models ^(skips if already downloaded^)...
".venv\Scripts\python.exe" -c "from faster_whisper import WhisperModel; WhisperModel('medium', device='cpu', compute_type='int8')" 2>nul
if not errorlevel 1 (
  echo   Already downloaded. Skipping.
  goto havemodels
)
echo   Downloading speech models ^(about 2.3 GB, once^)...
".venv\Scripts\python.exe" download_models.py
if errorlevel 1 goto netfail
:havemodels
echo.
echo === Done. Double-click "Start AI Watch Video.bat" to begin. ===
pause
exit /b 0
:netfail
echo.
echo Something couldn't be downloaded. Check the internet connection, then double-click this installer again.
pause
exit /b 1

#!/bin/bash
# AI Watch Video - one-time installer for OLDER Macs: any Mac with an Intel
# processor (most Macs from 2020 and earlier), on macOS 10.15 Catalina or newer.
# Double-click this file (if the Mac refuses: right-click it > Open > Open).
# Installs Python 3.11 from python.org, exact package versions that still
# support Intel Macs and Catalina, ffmpeg and Deno (in "tool/bin"),
# and all speech models. Takes about 15-40 minutes; needs about 6 GB.
# The program itself lives in the shared "tool" folder next to this one.
cd "$(dirname "$0")/../tool" || exit 1
echo "=== AI Watch Video installer ==="
fail() { echo; echo "$1"; read -r -p "Press Enter to close..."; exit 1; }

OSV=$(sw_vers -productVersion); OSMAJ=${OSV%%.*}
if [ "$OSMAJ" = "10" ]; then OSMIN=$(echo "$OSV" | cut -d. -f2); else OSMIN=0; fi
if [ "$OSMAJ" = "10" ] && [ "$OSMIN" -lt 15 ]; then
  fail "This Mac has macOS $OSV. AI Watch Video needs macOS 10.15 (Catalina) or newer."
fi
mkdir -p bin
IS_ARM=0; { [ "$(uname -m)" = "arm64" ] || sysctl -n sysctl.proc_translated 2>/dev/null | grep -q 1; } && IS_ARM=1
if [ "$IS_ARM" = 1 ]; then
  fail "This is a newer Mac (Apple M-series chip). Double-click \"Install - newer Mac (Apple M1 chip or later).command\" instead."
fi
# ---------------- Intel Mac ----------------
echo "Intel Mac with macOS $OSV found."
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11
echo "Step 1 of 5: Python 3.11..."
if [ ! -x "$PY" ]; then
  echo "  Downloading the official Python installer (about 45 MB)..."
  curl -fL# -o /tmp/python-3.11.9.pkg https://www.python.org/ftp/python/3.11.9/python-3.11.9-macos11.pkg \
    || fail "Couldn't download Python. Check the internet connection and try again."
  open /tmp/python-3.11.9.pkg
  echo
  echo "  A Python installer window has opened. Click Continue / Agree / Install,"
  echo "  type your Mac password when asked, and wait until it says the installation"
  echo "  was successful. Then close that window and come back here."
  read -r -p "  Press Enter here when the Python installer has finished..."
  [ -x "$PY" ] || fail "Python 3.11 isn't installed yet. Double-click this installer again to retry."
fi
echo "Step 2 of 5: creating the private Python folder..."
"$PY" -m venv .venv || fail "Couldn't create it."
echo "Step 3 of 5: installing the tool's parts (the biggest step)..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install --only-binary=:all: -r requirements-mac-intel.txt \
  || fail "Installing the tool's parts failed. Check the internet connection and try again."
echo "Step 4 of 5: helper programs (ffmpeg, and Deno for YouTube links)..."
cp "$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" bin/ffmpeg
chmod +x bin/ffmpeg
# Deno 2.8.3 is the last version that runs on macOS 10.15 and 11.
if [ "$OSMAJ" = "10" ] || [ "$OSMAJ" = "11" ]; then
  DENO_URL=https://github.com/denoland/deno/releases/download/v2.8.3/deno-x86_64-apple-darwin.zip
else
  DENO_URL=https://github.com/denoland/deno/releases/latest/download/deno-x86_64-apple-darwin.zip
fi
curl -fL# -o /tmp/deno.zip "$DENO_URL" && unzip -oq /tmp/deno.zip -d bin && chmod +x bin/deno
if ! bin/deno --version >/dev/null 2>&1; then
  rm -f bin/deno
  echo "  Note: Deno didn't run on this Mac. YouTube links may not work;"
  echo "  video files and most other sites still do."
fi

echo "Step 5 of 5: downloading the speech models (about 2.3 GB, once)..."
.venv/bin/python download_models.py || fail "The speech models didn't download. Check the internet connection and try again."
chmod +x "../For Mac/Start AI Watch Video.command"
echo
echo "=== Done. Double-click \"Start AI Watch Video.command\" to begin. ==="
read -r -p "Press Enter to close..."

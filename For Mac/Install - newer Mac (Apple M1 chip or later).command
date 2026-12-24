#!/bin/bash
# AI Watch Video - one-time installer for NEWER Macs: Apple M1, M2, M3, M4 or later
# (most Macs from late 2020 onward). Uses Homebrew for Python, ffmpeg and Deno.
# Double-click this file (if the Mac refuses: right-click it > Open > Open).
# Installs the tool's parts and all speech models into a private folder (.venv)
# in the "tool" folder. Takes about 10-20 minutes; needs about 6 GB.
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
if [ "$IS_ARM" = 0 ]; then
  fail "This Mac has an Intel processor. Double-click \"Install - older Mac (Intel processor).command\" instead."
fi
# ---------------- Apple Silicon Mac ----------------
if ! command -v brew >/dev/null 2>&1; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
fi
if ! command -v brew >/dev/null 2>&1; then
  echo
  echo "First, this Mac needs Homebrew (a free, widely used installer for Mac tools)."
  echo "1. Open https://brew.sh in your browser and copy the one-line install command shown there."
  echo "2. Paste it into this window's Terminal (or a new Terminal window), press Enter,"
  echo "   and type your Mac password when asked (nothing appears while you type)."
  echo "3. When it finishes, double-click this installer again."
  open "https://brew.sh"
  read -r -p "Press Enter to close..."
  exit 1
fi
echo "Step 1 of 5: Python, ffmpeg and Deno..."
brew install python@3.12 python-tk@3.12 ffmpeg deno
PY="$(brew --prefix)/bin/python3.12"
echo "Step 2 of 5: creating the private Python folder..."
"$PY" -m venv .venv || fail "Couldn't create it."
echo "Step 3 of 5: installing the tool's parts (the biggest step)..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install torch
.venv/bin/python -m pip install -r requirements.txt \
  || fail "Installing the tool's parts failed. Check the internet connection and try again."
echo "Step 4 of 5: helper programs are already installed by Homebrew."

echo "Step 5 of 5: downloading the speech models (about 2.3 GB, once)..."
.venv/bin/python download_models.py || fail "The speech models didn't download. Check the internet connection and try again."
chmod +x "../For Mac/Start AI Watch Video.command"
echo
echo "=== Done. Double-click \"Start AI Watch Video.command\" to begin. ==="
read -r -p "Press Enter to close..."

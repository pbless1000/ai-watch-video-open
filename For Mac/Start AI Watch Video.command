#!/bin/bash
# Opens the AI Watch Video menu. Run the "Install" file for your Mac once first.
cd "$(dirname "$0")/../tool" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "AI Watch Video is not installed yet. Double-click the "Install" file for your Mac first."
  read -r -p "Press Enter to close..."
  exit 1
fi
.venv/bin/python menu.py

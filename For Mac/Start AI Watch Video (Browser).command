#!/bin/bash
# Opens AI Watch Video in your web browser.
# Run the "Install" file for your Mac once first.
cd "$(dirname "$0")/../tool" || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "AI Watch Video is not installed yet. Double-click the \"Install\" file for your Mac first."
  read -r -p "Press Enter to close..."
  exit 1
fi

# Install Flask if it's not there yet (one-time, takes a few seconds)
.venv/bin/python -c "import flask" 2>/dev/null || {
  echo "Installing the browser interface (one-time)..."
  .venv/bin/pip install -q flask
}

echo ""
echo "  AI Watch Video is starting in your browser."
echo "  Leave this window open while you use it."
echo "  Press Ctrl+C or close this window to stop."
echo ""

.venv/bin/python web.py

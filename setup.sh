#!/bin/bash
# Setup script for WeChat Chat Archive Tool
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== WeChat Chat Archive Tool Setup ==="
echo

# 1. Check Python 3
echo "[1/4] Checking Python 3..."
if ! command -v python3 &>/dev/null; then
    echo "Error: python3 not found. Please install Python 3."
    exit 1
fi
PYTHON_VERSION=$(python3 --version)
echo "  Found: $PYTHON_VERSION"

# 2. Install Python dependencies
echo
echo "[2/4] Installing Python dependencies..."
pip3 install --user pyautogui pyperclip 2>&1 | tail -5
echo "  Done."

# 3. Compile Swift OCR helper
echo
echo "[3/4] Compiling Swift OCR helper..."
if [ -f "$SCRIPT_DIR/ocr_helper_bin" ]; then
    echo "  Binary already exists, recompiling..."
fi
swiftc -O -o "$SCRIPT_DIR/ocr_helper_bin" "$SCRIPT_DIR/ocr_helper.swift"
echo "  Compiled: ocr_helper_bin"

# 4. Create data directories
echo
echo "[4/4] Creating data directories..."
mkdir -p "$SCRIPT_DIR/data/screenshots"
echo "  Done."

# Summary
echo
echo "=== Setup Complete ==="
echo
echo "Quick start:"
echo "  1. Open WeChat desktop and log in"
echo "  2. python3 main.py calibrate        # Calibrate screen regions"
echo "  3. python3 main.py chatlist          # Extract chat list"
echo "  4. python3 main.py messages <name>   # Extract messages"
echo
echo "Note: Grant 'Screen Recording' and 'Accessibility' permissions"
echo "      to Terminal/iTerm in System Settings > Privacy & Security"

"""Clipboard operations using pbcopy/pbpaste."""

import subprocess
import logging

logger = logging.getLogger(__name__)


def get_clipboard() -> str:
    """Get current clipboard content."""
    result = subprocess.run(
        ["pbpaste"],
        capture_output=True, text=True, timeout=5
    )
    return result.stdout


def set_clipboard(text: str):
    """Set clipboard content."""
    process = subprocess.Popen(
        ["pbcopy"],
        stdin=subprocess.PIPE
    )
    process.communicate(text.encode("utf-8"))


def clear_clipboard():
    """Clear the clipboard."""
    set_clipboard("")

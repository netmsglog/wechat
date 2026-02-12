"""Screenshot capture using macOS screencapture command."""

import os
import subprocess
import time
import logging
from typing import Tuple, Optional

from config import SCREENSHOT_DIR, SCREENSHOT_FORMAT, RETINA_SCALE

logger = logging.getLogger(__name__)


def ensure_screenshot_dir():
    """Create screenshot directory if it doesn't exist."""
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)


def capture_region(region: Tuple[int, int, int, int],
                   filename: Optional[str] = None) -> str:
    """Capture a screen region and save to file.

    Args:
        region: (x, y, width, height) in screen coordinates
        filename: Optional filename. Auto-generated if not provided.

    Returns:
        Path to the saved screenshot file.
    """
    ensure_screenshot_dir()
    x, y, w, h = region

    if filename is None:
        filename = f"capture_{int(time.time() * 1000)}.{SCREENSHOT_FORMAT}"

    filepath = os.path.join(SCREENSHOT_DIR, filename)

    # macOS screencapture with region: -R x,y,w,h
    # -x: no sound, -o: no shadow
    result = subprocess.run(
        ["screencapture", "-x", "-o", "-R", f"{x},{y},{w},{h}", filepath],
        capture_output=True, text=True, timeout=10
    )

    if result.returncode != 0:
        raise RuntimeError(f"screencapture failed: {result.stderr.strip()}")

    if not os.path.exists(filepath):
        raise RuntimeError(f"Screenshot file not created: {filepath}")

    logger.debug("Captured region (%d,%d,%d,%d) -> %s", x, y, w, h, filepath)
    return filepath


def capture_full_screen(filename: Optional[str] = None) -> str:
    """Capture the full screen."""
    ensure_screenshot_dir()
    if filename is None:
        filename = f"fullscreen_{int(time.time() * 1000)}.{SCREENSHOT_FORMAT}"

    filepath = os.path.join(SCREENSHOT_DIR, filename)
    subprocess.run(
        ["screencapture", "-x", "-o", filepath],
        capture_output=True, text=True, timeout=10
    )
    return filepath


def compare_screenshots(path1: str, path2: str) -> bool:
    """Compare two screenshot files for pixel-level equality.

    Returns True if screenshots are identical (no new content after scroll).
    """
    if not os.path.exists(path1) or not os.path.exists(path2):
        return False

    with open(path1, "rb") as f1, open(path2, "rb") as f2:
        return f1.read() == f2.read()


def cleanup_screenshots(max_age_seconds: int = 3600):
    """Remove old screenshot files."""
    if not os.path.exists(SCREENSHOT_DIR):
        return

    now = time.time()
    removed = 0
    for fname in os.listdir(SCREENSHOT_DIR):
        fpath = os.path.join(SCREENSHOT_DIR, fname)
        if os.path.isfile(fpath) and (now - os.path.getmtime(fpath)) > max_age_seconds:
            os.remove(fpath)
            removed += 1

    if removed > 0:
        logger.debug("Cleaned up %d old screenshots", removed)

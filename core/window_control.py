"""AppleScript-based window control for WeChat."""

import subprocess
import json
import logging
import os
from typing import Optional, Tuple

from config import (
    WECHAT_APP_NAME, CALIBRATION_FILE, DATA_DIR,
    ACTION_PAUSE
)
from utils.retry import retry

logger = logging.getLogger(__name__)


def run_applescript(script: str) -> str:
    """Execute an AppleScript and return stdout."""
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=10
    )
    if result.returncode != 0:
        raise RuntimeError(f"AppleScript failed: {result.stderr.strip()}")
    return result.stdout.strip()


@retry(max_retries=2)
def activate_wechat():
    """Bring WeChat to the foreground."""
    run_applescript(f'''
        tell application "{WECHAT_APP_NAME}"
            activate
        end tell
    ''')
    import time
    time.sleep(ACTION_PAUSE)


def is_wechat_running() -> bool:
    """Check if WeChat is running."""
    try:
        result = run_applescript(f'''
            tell application "System Events"
                return (name of processes) contains "{WECHAT_APP_NAME}"
            end tell
        ''')
        return result == "true"
    except Exception:
        return False


def get_window_bounds() -> Optional[Tuple[int, int, int, int]]:
    """Get WeChat main window bounds as (x, y, width, height)."""
    try:
        result = run_applescript(f'''
            tell application "System Events"
                tell process "{WECHAT_APP_NAME}"
                    set frontWindow to front window
                    set winPos to position of frontWindow
                    set winSize to size of frontWindow
                    set x to item 1 of winPos
                    set y to item 2 of winPos
                    set w to item 1 of winSize
                    set h to item 2 of winSize
                    return (x as text) & "|" & (y as text) & "|" & (w as text) & "|" & (h as text)
                end tell
            end tell
        ''')
        parts = [int(p.strip()) for p in result.split("|")]
        return tuple(parts)
    except Exception as e:
        logger.error("Failed to get window bounds: %s", e)
        return None


def get_sidebar_region(window_bounds: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    """Estimate sidebar region from window bounds.

    WeChat sidebar is typically the left ~280px of the window,
    with the top ~60px being the search bar area.
    """
    x, y, w, h = window_bounds
    sidebar_width = min(280, w // 3)
    top_offset = 60  # Skip search bar
    return (x, y + top_offset, sidebar_width, h - top_offset)


def get_chat_area_region(window_bounds: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    """Estimate chat message area from window bounds.

    Chat area is to the right of the sidebar, below the top bar.
    """
    x, y, w, h = window_bounds
    sidebar_width = min(280, w // 3)
    top_offset = 60  # Skip chat header
    bottom_offset = 60  # Skip input area
    return (x + sidebar_width, y + top_offset,
            w - sidebar_width, h - top_offset - bottom_offset)


def save_calibration(sidebar: Tuple[int, int, int, int],
                     chat_area: Tuple[int, int, int, int]):
    """Save calibrated regions to file."""
    os.makedirs(DATA_DIR, exist_ok=True)
    data = {
        "sidebar": list(sidebar),
        "chat_area": list(chat_area),
    }
    with open(CALIBRATION_FILE, "w") as f:
        json.dump(data, f, indent=2)
    logger.info("Calibration saved to %s", CALIBRATION_FILE)


def load_calibration() -> Optional[dict]:
    """Load calibrated regions from file."""
    if not os.path.exists(CALIBRATION_FILE):
        return None
    with open(CALIBRATION_FILE, "r") as f:
        data = json.load(f)
    return {
        "sidebar": tuple(data["sidebar"]),
        "chat_area": tuple(data["chat_area"]),
    }


def get_regions() -> dict:
    """Get screen regions, from calibration file or auto-detected."""
    cal = load_calibration()
    if cal:
        logger.info("Using calibrated regions")
        return cal

    logger.info("Auto-detecting regions from window bounds")
    activate_wechat()
    bounds = get_window_bounds()
    if not bounds:
        raise RuntimeError("Cannot detect WeChat window. Is WeChat running and visible?")

    sidebar = get_sidebar_region(bounds)
    chat_area = get_chat_area_region(bounds)
    return {"sidebar": sidebar, "chat_area": chat_area}


def resize_window(width: int, height: int):
    """Resize WeChat window to specific dimensions."""
    run_applescript(f'''
        tell application "System Events"
            tell process "{WECHAT_APP_NAME}"
                set size of front window to {{{width}, {height}}}
            end tell
        end tell
    ''')


def move_window(x: int, y: int):
    """Move WeChat window to specific position."""
    run_applescript(f'''
        tell application "System Events"
            tell process "{WECHAT_APP_NAME}"
                set position of front window to {{{x}, {y}}}
            end tell
        end tell
    ''')

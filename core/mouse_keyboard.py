"""Mouse and keyboard simulation using pyautogui."""

import time
import logging

import pyautogui

from config import ACTION_PAUSE, SCROLL_AMOUNT, SCROLL_PAUSE

logger = logging.getLogger(__name__)

# Safety settings
pyautogui.FAILSAFE = True  # Move mouse to corner to abort
pyautogui.PAUSE = 0.1  # Small pause between pyautogui actions


def click(x: int, y: int, clicks: int = 1):
    """Click at screen coordinates."""
    logger.debug("Click at (%d, %d)", x, y)
    pyautogui.click(x, y, clicks=clicks)
    time.sleep(ACTION_PAUSE)


def double_click(x: int, y: int):
    """Double-click at screen coordinates."""
    logger.debug("Double-click at (%d, %d)", x, y)
    pyautogui.doubleClick(x, y)
    time.sleep(ACTION_PAUSE)


def right_click(x: int, y: int):
    """Right-click at screen coordinates."""
    logger.debug("Right-click at (%d, %d)", x, y)
    pyautogui.rightClick(x, y)
    time.sleep(ACTION_PAUSE)


def scroll_up(x: int, y: int, amount: int = SCROLL_AMOUNT):
    """Scroll up at position. Positive amount scrolls up."""
    logger.debug("Scroll up %d at (%d, %d)", amount, x, y)
    pyautogui.moveTo(x, y)
    time.sleep(0.1)
    pyautogui.scroll(amount)
    time.sleep(SCROLL_PAUSE)


def scroll_down(x: int, y: int, amount: int = SCROLL_AMOUNT):
    """Scroll down at position. Scrolls down by given amount."""
    logger.debug("Scroll down %d at (%d, %d)", amount, x, y)
    pyautogui.moveTo(x, y)
    time.sleep(0.1)
    pyautogui.scroll(-amount)
    time.sleep(SCROLL_PAUSE)


def move_to(x: int, y: int):
    """Move mouse to position."""
    pyautogui.moveTo(x, y)


def hotkey(*keys):
    """Press a keyboard shortcut."""
    logger.debug("Hotkey: %s", "+".join(keys))
    pyautogui.hotkey(*keys)
    time.sleep(ACTION_PAUSE)


def type_text(text: str, interval: float = 0.05):
    """Type text character by character."""
    pyautogui.typewrite(text, interval=interval)
    time.sleep(ACTION_PAUSE)


def press_key(key: str):
    """Press a single key."""
    pyautogui.press(key)
    time.sleep(ACTION_PAUSE)


def select_all_and_copy():
    """Select all text in current focus and copy to clipboard."""
    hotkey("command", "a")
    time.sleep(0.2)
    hotkey("command", "c")
    time.sleep(0.2)

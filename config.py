"""Configuration constants for WeChat automation."""

import os

# Project root
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "wechat_archive.db")
SCREENSHOT_DIR = os.path.join(DATA_DIR, "screenshots")
OCR_BINARY = os.path.join(PROJECT_ROOT, "ocr_helper_bin")

# WeChat app name
WECHAT_APP_NAME = "WeChat"
WECHAT_BUNDLE_ID = "com.tencent.xinWeChat"

# Screen regions (will be calibrated at runtime)
# Format: (x, y, width, height) in screen coordinates
# These are defaults for a typical layout; use `calibrate` to adjust.
SIDEBAR_REGION = None  # Set by calibration
CHAT_AREA_REGION = None  # Set by calibration
CALIBRATION_FILE = os.path.join(DATA_DIR, "calibration.json")

# OCR settings
OCR_LANGUAGES = ["zh-Hans", "en"]  # Simplified Chinese + English
OCR_MIN_CONFIDENCE = 0.3

# Scroll settings
SCROLL_AMOUNT = 5  # Number of scroll "clicks"
SCROLL_PAUSE = 0.8  # Seconds to wait after scrolling
ACTION_PAUSE = 0.3  # Seconds between UI actions

# Retry settings
MAX_RETRIES = 3
RETRY_DELAY = 1.0  # Seconds

# Message extraction
MAX_SCROLL_ATTEMPTS = 20  # Max scrolls when loading history
DUPLICATE_THRESHOLD = 3  # Stop after N consecutive duplicates in incremental mode

# Scheduler
DEFAULT_INTERVAL_MINUTES = 30

# Screenshot settings
SCREENSHOT_FORMAT = "png"
# Retina display scale factor (2x for 4K Retina)
RETINA_SCALE = 2

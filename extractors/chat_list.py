"""Chat list extraction from WeChat sidebar."""

import logging
import re
import time
from typing import List

from core.window_control import activate_wechat, get_regions
from core.screenshot import capture_region, compare_screenshots
from core.ocr_engine import run_ocr, group_blocks_by_line, OCRBlock
from core.mouse_keyboard import scroll_down, scroll_up, click
from storage.models import ChatEntry
from utils.text_processing import is_message_preview, clean_chat_name, normalize_chat_name_key
from config import RETINA_SCALE

logger = logging.getLogger(__name__)


def extract_chat_list(max_scrolls: int = 20) -> List[ChatEntry]:
    """Extract the full chat list from the WeChat sidebar.

    Scrolls through the sidebar, capturing and OCR-ing each screenful.
    Deduplicates by chat name.

    Returns:
        List of ChatEntry objects.
    """
    activate_wechat()
    regions = get_regions()
    sidebar = regions["sidebar"]

    all_chats: dict = {}  # name -> ChatEntry (for dedup)
    prev_screenshot = None

    # Click on the sidebar first to ensure it has focus
    sx, sy, sw, sh = sidebar
    click(sx + sw // 2, sy + sh // 2)
    time.sleep(0.3)

    # Scroll to top of chat list before starting
    logger.info("Scrolling sidebar to top...")
    for _ in range(5):
        scroll_up(sx + sw // 2, sy + sh // 2, amount=50)
    time.sleep(0.3)

    for scroll_idx in range(max_scrolls + 1):
        # Capture sidebar
        screenshot_path = capture_region(sidebar, f"sidebar_{scroll_idx}.png")

        # Check if screenshot is same as previous (no more content)
        if prev_screenshot and compare_screenshots(prev_screenshot, screenshot_path):
            logger.info("Sidebar scroll reached end at scroll %d", scroll_idx)
            break

        # OCR the sidebar
        blocks = run_ocr(screenshot_path)
        chats = _parse_sidebar_blocks(blocks, sidebar)

        new_count = 0
        for chat in chats:
            if not chat.name:
                continue
            key = normalize_chat_name_key(chat.name)
            if key not in all_chats:
                all_chats[key] = chat
                new_count += 1
            else:
                # Keep the longer/cleaner name variant
                existing = all_chats[key]
                if len(chat.name) > len(existing.name):
                    chat.sidebar_y = chat.sidebar_y or existing.sidebar_y
                    all_chats[key] = chat

        logger.info("Scroll %d: found %d chats (%d new)", scroll_idx, len(chats), new_count)

        if new_count == 0 and scroll_idx > 0:
            logger.info("No new chats found, stopping scroll")
            break

        prev_screenshot = screenshot_path

        # Scroll down for more chats
        if scroll_idx < max_scrolls:
            scroll_down(sx + sw // 2, sy + sh // 2, amount=50)

    result = list(all_chats.values())
    logger.info("Total unique chats extracted: %d", len(result))
    return result


def _parse_sidebar_blocks(blocks: List[OCRBlock],
                          sidebar_region: tuple) -> List[ChatEntry]:
    """Parse OCR blocks from sidebar into ChatEntry objects.

    WeChat sidebar layout per chat row:
    - Left side: avatar (non-text, ignored)
    - Next to avatar: contact name (larger font, main text)
    - Below name: last message preview (smaller font, gray)
    - Right side: timestamp (small text, right-aligned)

    Strategy: group by Y position into "rows", then analyze each row.
    """
    if not blocks:
        return []

    sx, sy, sw, sh = sidebar_region
    img_sidebar_width = sw * RETINA_SCALE

    # Avatar area cutoff: OCR blocks fully within this X range are likely
    # avatar letters, unread badges, or other non-name artifacts.
    avatar_x_cutoff = img_sidebar_width * 0.18

    # Filter out blocks entirely within the avatar region
    filtered_blocks = [b for b in blocks if b.right > avatar_x_cutoff]

    # Group blocks into lines
    lines = group_blocks_by_line(filtered_blocks, y_tolerance=15)

    chats = []
    i = 0
    while i < len(lines):
        line = lines[i]
        line_text = " ".join(b.text for b in line)

        # Skip very short text (likely UI elements)
        if len(line_text.strip()) < 2:
            i += 1
            continue

        # Determine if this is a chat name line
        # Chat names are typically larger font (taller bounding boxes)
        avg_height = sum(b.height for b in line) / len(line)

        # Look for timestamp on the right side of this line
        timestamp = ""
        name_blocks = []
        for b in line:
            # Timestamp is typically right-aligned
            if b.right > (img_sidebar_width * 0.7) and _looks_like_time(b.text):
                timestamp = b.text
            else:
                name_blocks.append(b)

        name = " ".join(b.text for b in name_blocks).strip()

        # Cleaning pipeline
        name = _strip_leading_noise(name)
        name = clean_chat_name(name)

        # Check next line for message preview
        last_message = ""
        if i + 1 < len(lines):
            next_line = lines[i + 1]
            next_y = next_line[0].center_y
            current_y = line[0].center_y
            # If next line is close (within same row group)
            if (next_y - current_y) < avg_height * 2.5:
                last_message = " ".join(b.text for b in next_line).strip()
                i += 1  # Skip the preview line

        # Filter out too-short names, message previews, and UI elements
        if (name and len(name) >= 2
                and not is_message_preview(name)
                and name != '折叠的聊天'):
            # Calculate screen Y for clicking (convert from image coords)
            screen_y = sy + line[0].center_y / RETINA_SCALE
            chat = ChatEntry(
                name=name,
                last_message=last_message,
                timestamp=timestamp,
                sidebar_y=screen_y
            )
            chats.append(chat)

        i += 1

    return chats


def _strip_leading_noise(name: str) -> str:
    """Remove leading noise from a chat name caused by OCR picking up avatars/badges.

    Examples:
        "3 OpenClaw 实践者社..." → "OpenClaw 实践者社..."
        "SC Crimson美国家长2群" → "Crimson美国家长2群"
        "聖腦 尔湾科技投资同学会" → "尔湾科技投资同学会"
        "約： 尔湾 万能4群" → "尔湾 万能4群"
        "~ 服务号" → "服务号"
    """
    # Leading punctuation/symbols/SIP CJK: "~ 服务号", "◎ text", "𠃍3瀚海"
    m = re.match(r'^[~～◎※•\-\u2022\u25cb\u25cf\U00020000-\U0002ffff]+\s*(.{2,})$', name)
    if m:
        candidate = m.group(1)
        if re.search(r'[\u4e00-\u9fffA-Za-z]', candidate):
            return _strip_leading_noise(candidate)  # recurse to strip further noise
    # Leading digit(s) + optional space: "3 家有双女", "3瀚海业主之"
    m = re.match(r'^\d+\s*([\u4e00-\u9fff].{2,})$', name)
    if m:
        return m.group(1)
    m = re.match(r'^\d+\s+([A-Za-z].{2,})$', name)
    if m:
        return m.group(1)
    # Leading 1-2 uppercase letters + space: avatar initials, e.g. "C Crimson..."
    m = re.match(r'^[A-Z]{1,2}\s+(.{3,})$', name)
    if m:
        return m.group(1)
    # Leading 1-2 CJK chars + space + continuation: "聖腦 尔湾...", "翻 3瀚海...", "室 UMich"
    m = re.match(r'^[\u4e00-\u9fff]{1,2}[：:]*\s+([\u4e00-\u9fffA-Za-z\d].{3,})$', name)
    if m:
        return _strip_leading_noise(m.group(1))
    # Leading 1-2 CJK chars + digit(s) + CJK: "翻口3瀚海" (digit as delimiter)
    m = re.match(r'^[\u4e00-\u9fff]{1,2}\d+([\u4e00-\u9fff].{2,})$', name)
    if m:
        return m.group(1)
    return name


def _looks_like_time(text: str) -> bool:
    """Check if text looks like a sidebar timestamp.

    Handles OCR artifacts: full-width colons (：), truncated digits (16:4),
    and trailing noise characters.
    """
    text = text.strip()
    # Normalize full-width colon → half-width
    text = text.replace('：', ':')
    # Strip trailing noise (parentheses, spaces, dots)
    text = re.sub(r'[（()）\.\s]+$', '', text)
    patterns = [
        r'^\d{1,2}:\d{0,2}$',              # 16:42, 16:4, 07:, 12:
        r'^昨天(\s*\d{1,2}:\d{0,2})?$',    # 昨天, 昨天 19:
        r'^前天(\s*\d{1,2}:\d{0,2})?$',
        r'^星期[一二三四五六日天]?$',        # 星期三, 星期
        r'^\d{1,2}月\d{1,2}日$',
        r'^\d+/\d+$',
    ]
    return any(re.match(p, text) for p in patterns)


def click_chat(chat: ChatEntry, sidebar_region: tuple, max_scrolls: int = 15):
    """Find and click on a chat in the sidebar.

    Scrolls the sidebar from top to locate the chat by name,
    then clicks at its current screen position.
    """
    sx, sy, sw, sh = sidebar_region
    target_key = normalize_chat_name_key(chat.name)

    # Scroll sidebar to top first
    click(sx + sw // 2, sy + sh // 2)
    time.sleep(0.2)
    for _ in range(5):
        scroll_up(sx + sw // 2, sy + sh // 2, amount=50)
    time.sleep(0.3)

    # Scan each screenful for the target chat
    prev_screenshot = None
    for scroll_idx in range(max_scrolls + 1):
        screenshot_path = capture_region(sidebar_region, f"sidebar_find_{scroll_idx}.png")

        if prev_screenshot and compare_screenshots(prev_screenshot, screenshot_path):
            break

        blocks = run_ocr(screenshot_path)
        chats = _parse_sidebar_blocks(blocks, sidebar_region)

        for c in chats:
            if normalize_chat_name_key(c.name) == target_key:
                screen_y = c.sidebar_y
                logger.info("Found chat '%s' at y=%d, clicking", chat.name, screen_y)
                click(sx + sw // 2, int(screen_y))
                return True

        prev_screenshot = screenshot_path
        if scroll_idx < max_scrolls:
            scroll_down(sx + sw // 2, sy + sh // 2, amount=50)

    logger.warning("Chat '%s' not found in sidebar after scrolling", chat.name)
    return False

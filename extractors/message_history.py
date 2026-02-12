"""Message history extraction with scrolling support."""

import logging
import time
from typing import List, Tuple

from core.window_control import activate_wechat, get_regions
from core.screenshot import capture_region, compare_screenshots
from core.ocr_engine import run_ocr
from core.mouse_keyboard import scroll_up, click
from extractors.chat_list import click_chat
from extractors.message_parser import parse_chat_messages
from storage.models import Message, ChatEntry, ExtractionStats
from storage.database import (
    get_connection, insert_message, has_content_hash, log_extraction
)
from config import MAX_SCROLL_ATTEMPTS, DUPLICATE_THRESHOLD

logger = logging.getLogger(__name__)


def extract_messages(chat: ChatEntry,
                     max_scrolls: int = MAX_SCROLL_ATTEMPTS,
                     incremental: bool = False) -> ExtractionStats:
    """Extract messages from a chat conversation.

    Args:
        chat: The chat to extract messages from.
        max_scrolls: Maximum number of upward scrolls.
        incremental: If True, stop when encountering existing messages.

    Returns:
        ExtractionStats with counts of new/duplicate messages.
    """
    stats = ExtractionStats(chat_name=chat.name)
    conn = get_connection()

    try:
        activate_wechat()
        regions = get_regions()
        chat_area = regions["chat_area"]
        sidebar = regions["sidebar"]

        # Find and click on the chat in the sidebar
        if not click_chat(chat, sidebar):
            stats.errors.append(f"Chat '{chat.name}' not found in sidebar")
            log_extraction(conn, chat.name, 0, 0, 0, stats.errors[0])
            return stats
        time.sleep(0.5)

        # First, extract visible messages (bottom of conversation)
        all_messages = _extract_visible_messages(chat.name, chat_area)
        new, dup = _store_messages(conn, all_messages)
        stats.new_messages += new
        stats.duplicate_messages += dup

        if incremental and dup >= DUPLICATE_THRESHOLD:
            logger.info("Incremental mode: found %d duplicates, stopping", dup)
            log_extraction(conn, chat.name, stats.new_messages,
                           stats.duplicate_messages, stats.scroll_count)
            return stats

        # Scroll up to load more history
        prev_screenshot = None
        consecutive_dups = 0

        for scroll_idx in range(max_scrolls):
            # Scroll up in the chat area
            cx, cy, cw, ch = chat_area
            scroll_up(cx + cw // 2, cy + ch // 2, amount=5)
            stats.scroll_count += 1

            # Capture and compare
            screenshot_path = capture_region(chat_area, f"chat_{chat.name}_{scroll_idx}.png")

            if prev_screenshot and compare_screenshots(prev_screenshot, screenshot_path):
                logger.info("Chat '%s': reached top at scroll %d", chat.name, scroll_idx)
                break

            prev_screenshot = screenshot_path

            # OCR and parse
            blocks = run_ocr(screenshot_path)
            messages = parse_chat_messages(blocks, chat.name, chat_area)

            new, dup = _store_messages(conn, messages)
            stats.new_messages += new
            stats.duplicate_messages += dup

            if new == 0:
                consecutive_dups += 1
            else:
                consecutive_dups = 0

            logger.info("Scroll %d: %d new, %d dup (consecutive_no_new=%d)",
                        scroll_idx, new, dup, consecutive_dups)

            # In incremental mode, stop after too many consecutive duplicate screens
            if incremental and consecutive_dups >= 3:
                logger.info("Incremental: %d consecutive screens with no new messages, stopping",
                            consecutive_dups)
                break

    except Exception as e:
        logger.error("Error extracting messages from '%s': %s", chat.name, e)
        stats.errors.append(str(e))
    finally:
        errors_str = "; ".join(stats.errors) if stats.errors else ""
        log_extraction(conn, chat.name, stats.new_messages,
                       stats.duplicate_messages, stats.scroll_count, errors_str)
        conn.close()

    logger.info("Chat '%s' extraction complete: %d new, %d dup, %d scrolls",
                chat.name, stats.new_messages, stats.duplicate_messages, stats.scroll_count)
    return stats


def extract_all_messages(chats: List[ChatEntry],
                         max_scrolls: int = MAX_SCROLL_ATTEMPTS) -> List[ExtractionStats]:
    """Extract messages from all chats."""
    all_stats = []
    for i, chat in enumerate(chats):
        logger.info("Processing chat %d/%d: %s", i + 1, len(chats), chat.name)
        stats = extract_messages(chat, max_scrolls=max_scrolls)
        all_stats.append(stats)
        time.sleep(0.5)
    return all_stats


def _extract_visible_messages(chat_name: str,
                              chat_area: tuple) -> List[Message]:
    """Extract messages currently visible in the chat area."""
    screenshot_path = capture_region(chat_area, f"chat_{chat_name}_visible.png")
    blocks = run_ocr(screenshot_path)
    return parse_chat_messages(blocks, chat_name, chat_area)


def _store_messages(conn, messages: List[Message]) -> Tuple[int, int]:
    """Store messages in database, returning (new_count, dup_count)."""
    new_count = 0
    dup_count = 0
    for msg in messages:
        if insert_message(conn, msg):
            new_count += 1
        else:
            dup_count += 1
    return new_count, dup_count

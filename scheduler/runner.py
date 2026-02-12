"""Scheduler for periodic incremental updates."""

import signal
import time
import logging
from typing import List

from core.window_control import activate_wechat, get_regions, is_wechat_running
from extractors.chat_list import extract_chat_list
from extractors.message_history import extract_messages
from storage.database import (
    get_connection, upsert_chat, get_chat_last_message, get_message_count
)
from storage.models import ChatEntry, ExtractionStats
from config import DEFAULT_INTERVAL_MINUTES

logger = logging.getLogger(__name__)


def incremental_update() -> List[ExtractionStats]:
    """Perform one incremental update cycle.

    1. Extract current chat list from sidebar
    2. Compare with stored last_message to find changed chats
    3. For changed chats, extract new messages (incremental mode)
    """
    if not is_wechat_running():
        logger.warning("WeChat is not running, skipping update")
        return []

    conn = get_connection()
    all_stats = []

    try:
        # Get current chat list
        logger.info("Extracting chat list...")
        chats = extract_chat_list(max_scrolls=5)  # Don't scroll too far for updates

        # Store/update chat entries
        for chat in chats:
            upsert_chat(conn, chat)

        # Find chats with changed last_message
        changed_chats = []
        for chat in chats:
            stored_preview = get_chat_last_message(conn, chat.name)
            if stored_preview is None or stored_preview != chat.last_message:
                changed_chats.append(chat)

        logger.info("Found %d chats with new messages (out of %d total)",
                     len(changed_chats), len(chats))

        # Extract messages from changed chats
        for i, chat in enumerate(changed_chats):
            logger.info("Updating chat %d/%d: %s", i + 1, len(changed_chats), chat.name)
            stats = extract_messages(chat, max_scrolls=30, incremental=True)
            all_stats.append(stats)
            time.sleep(0.5)

    except Exception as e:
        logger.error("Incremental update error: %s", e)
    finally:
        conn.close()

    # Summary
    total_new = sum(s.new_messages for s in all_stats)
    total_dup = sum(s.duplicate_messages for s in all_stats)
    logger.info("Update complete: %d new messages, %d duplicates across %d chats",
                total_new, total_dup, len(all_stats))

    return all_stats


def run_scheduler(interval_minutes: int = DEFAULT_INTERVAL_MINUTES):
    """Run periodic incremental updates.

    Uses signal-based graceful shutdown.
    """
    running = True

    def handle_signal(signum, frame):
        nonlocal running
        logger.info("Received signal %d, stopping scheduler...", signum)
        running = False

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    interval_seconds = interval_minutes * 60
    logger.info("Scheduler started: updating every %d minutes", interval_minutes)
    logger.info("Press Ctrl+C to stop")

    cycle = 0
    while running:
        cycle += 1
        logger.info("=== Update cycle %d ===", cycle)

        try:
            stats = incremental_update()

            conn = get_connection()
            total = get_message_count(conn)
            conn.close()
            logger.info("Total messages in database: %d", total)
        except Exception as e:
            logger.error("Cycle %d failed: %s", cycle, e)

        if not running:
            break

        logger.info("Next update in %d minutes...", interval_minutes)

        # Sleep in small intervals to allow graceful shutdown
        for _ in range(interval_seconds):
            if not running:
                break
            time.sleep(1)

    logger.info("Scheduler stopped")

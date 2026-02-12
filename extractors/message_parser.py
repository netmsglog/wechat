"""Parse OCR blocks from the chat area into structured messages."""

import logging
from typing import List, Tuple

from core.ocr_engine import OCRBlock, group_blocks_by_line
from storage.models import Message
from utils.text_processing import (
    is_timestamp_line, is_system_message, compute_content_hash,
    normalize_text, clean_ocr_artifacts
)
from config import RETINA_SCALE

logger = logging.getLogger(__name__)


def parse_chat_messages(blocks: List[OCRBlock],
                        chat_name: str,
                        chat_area_region: tuple,
                        my_name: str = "我") -> List[Message]:
    """Parse OCR blocks from chat area into Message objects.

    WeChat message layout:
    - Timestamps are centered horizontally, smaller font
    - Sender names appear above message bubbles (in group chats)
    - Messages on the LEFT are from others
    - Messages on the RIGHT are from me
    - System messages are centered, small gray text
    """
    if not blocks:
        return []

    cx, cy, cw, ch = chat_area_region
    # Image width in pixels (retina)
    img_width = cw * RETINA_SCALE
    center_x = img_width / 2

    messages = []
    current_timestamp = ""

    # Group blocks into lines
    lines = group_blocks_by_line(blocks, y_tolerance=8)

    i = 0
    while i < len(lines):
        line = lines[i]
        line_text = " ".join(b.text for b in line).strip()
        line_text = clean_ocr_artifacts(line_text)

        if not line_text:
            i += 1
            continue

        # Check if this is a timestamp line (centered)
        if is_timestamp_line(line_text) and _is_centered(line, center_x, img_width):
            current_timestamp = line_text
            i += 1
            continue

        # Check if this is a system message (centered, specific patterns)
        if is_system_message(line_text) and _is_roughly_centered(line, center_x, img_width):
            msg = Message(
                chat_name=chat_name,
                sender="system",
                content=line_text,
                timestamp=current_timestamp,
                msg_type="system",
                bbox_y=line[0].y
            )
            msg.content_hash = compute_content_hash(chat_name, "system", line_text)
            messages.append(msg)
            i += 1
            continue

        # Determine sender based on horizontal position
        avg_x = sum(b.center_x for b in line) / len(line)
        sender = _determine_sender(avg_x, center_x, img_width, my_name)

        # Collect multi-line message content
        # Look ahead for continuation lines at similar X position
        content_lines = [line_text]
        while i + 1 < len(lines):
            next_line = lines[i + 1]
            next_text = " ".join(b.text for b in next_line).strip()
            next_text = clean_ocr_artifacts(next_text)

            if not next_text:
                i += 1
                continue

            # Stop if next line is a timestamp or system message
            if is_timestamp_line(next_text):
                break
            if is_system_message(next_text):
                break

            # Check if next line is a continuation (similar X position)
            next_avg_x = sum(b.center_x for b in next_line) / len(next_line)
            next_sender = _determine_sender(next_avg_x, center_x, img_width, my_name)

            # Continuation: same side and close Y distance
            y_gap = next_line[0].y - line[-1].bottom
            if next_sender == sender and y_gap < line[0].height * 3:
                content_lines.append(next_text)
                line = next_line
                i += 1
            else:
                break

        content = "\n".join(content_lines)
        if content:
            msg = Message(
                chat_name=chat_name,
                sender=sender,
                content=content,
                timestamp=current_timestamp,
                msg_type="text",
                bbox_y=lines[i][0].y if i < len(lines) else 0
            )
            msg.content_hash = compute_content_hash(chat_name, sender, content)
            messages.append(msg)

        i += 1

    return messages


def _is_centered(line: List[OCRBlock], center_x: float, img_width: float) -> bool:
    """Check if a line of text is centered horizontally."""
    if not line:
        return False
    line_center = sum(b.center_x for b in line) / len(line)
    # Allow 15% tolerance from center
    return abs(line_center - center_x) < img_width * 0.15


def _is_roughly_centered(line: List[OCRBlock], center_x: float, img_width: float) -> bool:
    """Check if a line is roughly centered (more lenient)."""
    if not line:
        return False
    line_center = sum(b.center_x for b in line) / len(line)
    return abs(line_center - center_x) < img_width * 0.25


def _determine_sender(avg_x: float, center_x: float, img_width: float,
                      my_name: str) -> str:
    """Determine message sender based on horizontal position.

    Left side = other person, Right side = me.
    """
    # Messages clearly on the right side (>60% of width) are mine
    if avg_x > img_width * 0.6:
        return my_name
    # Messages clearly on the left side (<40% of width) are from others
    elif avg_x < img_width * 0.4:
        return "对方"
    # Messages in the middle could be system or ambiguous
    else:
        return "对方"

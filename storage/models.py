"""Data models for WeChat message storage."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ChatEntry:
    """A chat (conversation) in the sidebar list."""
    name: str
    last_message: str = ""
    timestamp: str = ""
    # Position in sidebar (for clicking)
    sidebar_y: Optional[float] = None

    def __repr__(self):
        return f"ChatEntry(name={self.name!r}, last={self.last_message[:20]!r}, time={self.timestamp!r})"


@dataclass
class Message:
    """A single message in a conversation."""
    chat_name: str
    sender: str  # "me", contact name, or "system"
    content: str
    timestamp: str = ""  # e.g. "14:32", "昨天 09:15", "2024-01-15"
    msg_type: str = "text"  # text, image, system, file, etc.
    content_hash: str = ""  # SHA256 for dedup
    # OCR metadata
    bbox_y: Optional[float] = None  # Y position on screen (for ordering)

    def __repr__(self):
        return f"Message(chat={self.chat_name!r}, sender={self.sender!r}, content={self.content[:30]!r})"


@dataclass
class ExtractionStats:
    """Statistics for a single extraction run."""
    chat_name: str = ""
    new_messages: int = 0
    duplicate_messages: int = 0
    scroll_count: int = 0
    errors: list = field(default_factory=list)

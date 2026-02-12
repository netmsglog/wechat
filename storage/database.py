"""SQLite database operations for message storage."""

import sqlite3
import os
from typing import List, Optional, Tuple

from config import DB_PATH, DATA_DIR
from storage.models import ChatEntry, Message


def get_connection() -> sqlite3.Connection:
    """Get a database connection, creating DB and tables if needed."""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _create_tables(conn)
    return conn


def _create_tables(conn: sqlite3.Connection):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            last_message TEXT DEFAULT '',
            last_timestamp TEXT DEFAULT '',
            last_updated TEXT DEFAULT (datetime('now', 'localtime')),
            message_count INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_name TEXT NOT NULL,
            sender TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TEXT DEFAULT '',
            msg_type TEXT DEFAULT 'text',
            content_hash TEXT NOT NULL,
            extracted_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(content_hash)
        );

        CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_name);
        CREATE INDEX IF NOT EXISTS idx_messages_hash ON messages(content_hash);
        CREATE INDEX IF NOT EXISTS idx_messages_chat_time ON messages(chat_name, extracted_at);

        CREATE TABLE IF NOT EXISTS extraction_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_name TEXT,
            new_messages INTEGER DEFAULT 0,
            duplicate_messages INTEGER DEFAULT 0,
            scroll_count INTEGER DEFAULT 0,
            errors TEXT DEFAULT '',
            run_at TEXT DEFAULT (datetime('now', 'localtime'))
        );
    """)
    conn.commit()


def upsert_chat(conn: sqlite3.Connection, chat: ChatEntry):
    """Insert or update a chat entry."""
    conn.execute("""
        INSERT INTO chats (name, last_message, last_timestamp, last_updated)
        VALUES (?, ?, ?, datetime('now', 'localtime'))
        ON CONFLICT(name) DO UPDATE SET
            last_message = excluded.last_message,
            last_timestamp = excluded.last_timestamp,
            last_updated = datetime('now', 'localtime')
    """, (chat.name, chat.last_message, chat.timestamp))
    conn.commit()


def insert_message(conn: sqlite3.Connection, msg: Message) -> bool:
    """Insert a message. Returns True if inserted (new), False if duplicate."""
    try:
        conn.execute("""
            INSERT INTO messages (chat_name, sender, content, timestamp, msg_type, content_hash)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (msg.chat_name, msg.sender, msg.content, msg.timestamp,
              msg.msg_type, msg.content_hash))
        conn.commit()
        # Update message count
        conn.execute("""
            UPDATE chats SET message_count = (
                SELECT COUNT(*) FROM messages WHERE chat_name = ?
            ) WHERE name = ?
        """, (msg.chat_name, msg.chat_name))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def insert_messages_batch(conn: sqlite3.Connection, messages: List[Message]) -> Tuple[int, int]:
    """Insert multiple messages. Returns (new_count, duplicate_count)."""
    new_count = 0
    dup_count = 0
    for msg in messages:
        if insert_message(conn, msg):
            new_count += 1
        else:
            dup_count += 1
    return new_count, dup_count


def get_chat_list(conn: sqlite3.Connection) -> List[ChatEntry]:
    """Get all chats from the database."""
    cursor = conn.execute(
        "SELECT name, last_message, last_timestamp FROM chats ORDER BY last_updated DESC"
    )
    return [ChatEntry(name=row[0], last_message=row[1], timestamp=row[2])
            for row in cursor.fetchall()]


def get_messages(conn: sqlite3.Connection, chat_name: str,
                 limit: int = 0, offset: int = 0) -> List[Message]:
    """Get messages for a chat, ordered by extraction time."""
    sql = "SELECT chat_name, sender, content, timestamp, msg_type, content_hash FROM messages WHERE chat_name = ? ORDER BY id ASC"
    params: list = [chat_name]
    if limit > 0:
        sql += " LIMIT ? OFFSET ?"
        params.extend([limit, offset])
    cursor = conn.execute(sql, params)
    return [Message(chat_name=r[0], sender=r[1], content=r[2],
                    timestamp=r[3], msg_type=r[4], content_hash=r[5])
            for r in cursor.fetchall()]


def has_content_hash(conn: sqlite3.Connection, content_hash: str) -> bool:
    """Check if a content_hash already exists."""
    cursor = conn.execute(
        "SELECT 1 FROM messages WHERE content_hash = ? LIMIT 1", (content_hash,)
    )
    return cursor.fetchone() is not None


def get_chat_last_message(conn: sqlite3.Connection, chat_name: str) -> Optional[str]:
    """Get the last_message preview for a chat."""
    cursor = conn.execute(
        "SELECT last_message FROM chats WHERE name = ?", (chat_name,)
    )
    row = cursor.fetchone()
    return row[0] if row else None


def log_extraction(conn: sqlite3.Connection, chat_name: str,
                   new_msgs: int, dup_msgs: int, scrolls: int, errors: str = ""):
    """Log an extraction run."""
    conn.execute("""
        INSERT INTO extraction_log (chat_name, new_messages, duplicate_messages, scroll_count, errors)
        VALUES (?, ?, ?, ?, ?)
    """, (chat_name, new_msgs, dup_msgs, scrolls, errors))
    conn.commit()


def get_message_count(conn: sqlite3.Connection, chat_name: str = "") -> int:
    """Get total message count, optionally filtered by chat."""
    if chat_name:
        cursor = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE chat_name = ?", (chat_name,)
        )
    else:
        cursor = conn.execute("SELECT COUNT(*) FROM messages")
    return cursor.fetchone()[0]


def get_all_chat_names(conn: sqlite3.Connection) -> List[str]:
    """Get all chat names from the database."""
    cursor = conn.execute("SELECT name FROM chats ORDER BY last_updated DESC")
    return [row[0] for row in cursor.fetchall()]

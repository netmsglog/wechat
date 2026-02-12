"""Text processing utilities for deduplication and normalization."""

import hashlib
import re
import unicodedata


def normalize_text(text: str) -> str:
    """Normalize text for consistent comparison.

    - Strip whitespace
    - Normalize unicode (NFC)
    - Collapse multiple spaces/newlines
    """
    text = text.strip()
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r'\s+', ' ', text)
    return text


def compute_content_hash(chat_name: str, sender: str, content: str) -> str:
    """Compute SHA256 hash for message deduplication.

    Hash = SHA256(chat_name | sender | normalized_content)
    """
    normalized = normalize_text(content)
    raw = f"{chat_name}|{sender}|{normalized}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_timestamp_line(text: str) -> bool:
    """Check if text looks like a WeChat timestamp line.

    Examples: "14:32", "昨天 09:15", "星期三 14:00", "2024年1月15日 09:30"
    """
    text = text.strip()
    # Time pattern: HH:MM
    if re.match(r'^\d{1,2}:\d{2}$', text):
        return True
    # Relative day + time
    if re.match(r'^(昨天|前天|星期[一二三四五六日天])\s*\d{1,2}:\d{2}$', text):
        return True
    # Full date
    if re.match(r'^\d{4}年\d{1,2}月\d{1,2}日\s*\d{1,2}:\d{2}$', text):
        return True
    # Date with slashes or dashes
    if re.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}$', text):
        return True
    # "上午/下午 HH:MM"
    if re.match(r'^(上午|下午)\s*\d{1,2}:\d{2}$', text):
        return True
    # Relative + 上午/下午
    if re.match(r'^(昨天|前天|星期[一二三四五六日天])\s*(上午|下午)?\s*\d{1,2}:\d{2}$', text):
        return True
    return False


def is_system_message(text: str) -> bool:
    """Check if text looks like a WeChat system message."""
    system_patterns = [
        r'撤回了一条消息',
        r'你已添加了',
        r'以上是打招呼的内容',
        r'成为了朋友',
        r'开启了朋友验证',
        r'拍了拍',
        r'邀请.+加入了群聊',
        r'修改群名为',
        r'发起了群收款',
        r'收到红包',
        r'领取了.*红包',
    ]
    for pattern in system_patterns:
        if re.search(pattern, text):
            return True
    return False


def clean_ocr_artifacts(text: str) -> str:
    """Remove common OCR artifacts from text."""
    # Remove isolated single characters that are likely noise
    # Keep the text mostly as-is since Vision OCR is quite accurate
    text = text.strip()
    # Remove null bytes
    text = text.replace('\x00', '')
    return text


def is_message_preview(text: str) -> bool:
    """Check if text looks like a WeChat message preview rather than a chat name.

    Catches media tags like [图片], sender:[图片] formats, short noise fragments,
    pure timestamp lines, group mentions, and known garbage.
    """
    text = text.strip()
    # Media/count tags: [图片], ［视频］, [3条], ［@所有人] etc.
    if re.match(r'^[\[［]', text):
        return True
    # Sender: [media] format, e.g. "A-Lisa：［图片］"
    if re.match(r'^.{1,20}[：:]\s*[\[［]', text):
        return True
    # Short noise fragments (len <= 3, no Chinese characters)
    if len(text) <= 3 and not re.search(r'[\u4e00-\u9fff]', text):
        return True
    # Pure timestamp that survived cleaning: "昨天", "前天", etc.
    clean = text.replace('：', ':').strip()
    clean = re.sub(r'[（()）\.\s]+$', '', clean)
    if re.match(r'^(昨天|前天|星期[一二三四五六日天]?)(\s*\d{1,2}:\d{0,2})?$', clean):
        return True
    if re.match(r'^\d{1,2}:\d{0,2}$', clean):
        return True
    # Sender：message patterns from group chats, e.g. "深圳-agent应用-算法：唯"
    if re.match(r'^.{2,20}[：:][^\[［].{0,3}$', text):
        return True
    # Service notification lines: "腾讯理财通：今日盘中行情提醒"
    if re.match(r'^.{2,10}[：:][\u4e00-\u9fff]{4,}', text):
        return True
    # Text with Chinese sentence punctuation is likely message content, not a chat name
    if re.search(r'[，。！？、；]', text) and len(text) > 5:
        return True
    # Quoted text: system messages like "Leslie BZ"邀请"Jack H..."
    if re.match(r'^["\u201c\u201d]', text):
        return True
    # No CJK and no common Latin chat-name patterns — likely garbage
    if not re.search(r'[\u4e00-\u9fff]', text) and not re.search(r'[A-Za-z]{3,}', text):
        return True
    return False


def clean_chat_name(text: str) -> str:
    """Remove trailing truncation markers and timestamp fragments from a chat name.

    Strips: ... ⋯ ⋯.• .. … and similar trailing artifacts.
    Also strips trailing timestamps that OCR appended to the name.
    """
    text = text.strip()
    # Remove trailing "...昨天" or ".•昨天18：" patterns (OCR artifact)
    text = re.sub(
        r'[\.\u2026\u22ef\u00b7\u2022•]*(昨天|前天)(\s*\d{1,2}[：:]\d{0,2})?[（()）\s]*$',
        '', text)
    # Remove trailing timestamp fragments: "16:4", "07:", "昨天 21：（", "星期"
    text = re.sub(
        r'\s+(昨天|前天|星期[一二三四五六日天]?)(\s*\d{1,2}[：:]\d{0,2})?[（()）\s]*$',
        '', text)
    text = re.sub(r'\s+\d{1,2}[：:]\d{0,2}[（()）\s]*$', '', text)
    # Remove trailing truncation patterns (dots, ellipsis, middle dots)
    text = re.sub(r'[\.\u2026\u22ef\u00b7\u2022•]+$', '', text)
    return text.strip()


def normalize_chat_name_key(name: str) -> str:
    """Produce a normalized key for fuzzy chat name deduplication.

    "尔湾 万能4群" and "尔湾万能4群" will produce the same key.
    Also normalizes punctuation so "助教-妍妍 ◎赋范空间" and
    "助教-妍妍 @赋范空间" produce the same key.
    """
    name = clean_chat_name(name)
    name = unicodedata.normalize("NFC", name)
    # Keep only word characters (CJK, letters, digits, underscore)
    name = re.sub(r'[^\w]', '', name, flags=re.UNICODE)
    name = name.lower()
    # Normalize common OCR confusable pairs: l↔I (after lowering, I→i but l stays l)
    name = name.replace('l', 'i')
    return name

"""CLI entry point for WeChat chat archive tool."""

import argparse
import json
import csv
import sys
import os
import logging
import time

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import DATA_DIR, DB_PATH
from core.window_control import (
    activate_wechat, get_window_bounds, get_sidebar_region,
    get_chat_area_region, save_calibration, load_calibration, is_wechat_running
)
from core.ocr_engine import ensure_ocr_binary
from core.screenshot import capture_region, cleanup_screenshots
from storage.database import (
    get_connection, upsert_chat, get_messages, get_chat_list,
    get_message_count, get_all_chat_names
)
from storage.models import ChatEntry
from extractors.chat_list import extract_chat_list
from utils.text_processing import normalize_chat_name_key
from extractors.message_history import extract_messages, extract_all_messages
from scheduler.runner import incremental_update, run_scheduler


def setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    )


def cmd_calibrate(args):
    """Interactive calibration of screen regions."""
    print("=== WeChat Screen Region Calibration ===")
    print()

    if not is_wechat_running():
        print("Error: WeChat is not running. Please start WeChat first.")
        return 1

    print("Activating WeChat window...")
    activate_wechat()
    time.sleep(0.5)

    bounds = get_window_bounds()
    if not bounds:
        print("Error: Cannot detect WeChat window.")
        return 1

    x, y, w, h = bounds
    print(f"Window detected: position=({x}, {y}), size=({w}x{h})")

    sidebar = get_sidebar_region(bounds)
    chat_area = get_chat_area_region(bounds)

    print(f"\nAuto-detected regions:")
    print(f"  Sidebar:   x={sidebar[0]}, y={sidebar[1]}, w={sidebar[2]}, h={sidebar[3]}")
    print(f"  Chat area: x={chat_area[0]}, y={chat_area[1]}, w={chat_area[2]}, h={chat_area[3]}")

    # Take test screenshots
    print("\nCapturing test screenshots...")
    ensure_ocr_binary()
    sidebar_img = capture_region(sidebar, "calibration_sidebar.png")
    chat_img = capture_region(chat_area, "calibration_chat.png")
    print(f"  Sidebar screenshot: {sidebar_img}")
    print(f"  Chat area screenshot: {chat_img}")

    # Quick OCR test
    from core.ocr_engine import run_ocr
    blocks = run_ocr(sidebar_img)
    print(f"\nOCR test on sidebar: found {len(blocks)} text blocks")
    if blocks:
        for b in blocks[:5]:
            print(f"  [{b.confidence:.2f}] {b.text}")
        if len(blocks) > 5:
            print(f"  ... and {len(blocks) - 5} more")

    # Ask to save
    print()
    answer = input("Save these regions? [Y/n] ").strip().lower()
    if answer in ("", "y", "yes"):
        save_calibration(sidebar, chat_area)
        print("Calibration saved!")
    else:
        print("Calibration not saved. You can adjust manually by editing data/calibration.json")

    return 0


def cmd_chatlist(args):
    """Extract and display the chat list."""
    print("Extracting chat list from WeChat sidebar...")
    ensure_ocr_binary()
    chats = extract_chat_list(max_scrolls=args.max_scrolls)

    # Store in database
    conn = get_connection()
    for chat in chats:
        upsert_chat(conn, chat)
    conn.close()

    # Display
    print(f"\nFound {len(chats)} chats:")
    print("-" * 60)
    for i, chat in enumerate(chats, 1):
        ts = f" [{chat.timestamp}]" if chat.timestamp else ""
        preview = f" - {chat.last_message[:40]}" if chat.last_message else ""
        print(f"  {i:3d}. {chat.name}{ts}{preview}")

    return 0


def cmd_messages(args):
    """Extract messages from a chat or all chats."""
    ensure_ocr_binary()

    if args.all:
        # Extract from all chats
        print("Extracting chat list first...")
        chats = extract_chat_list(max_scrolls=5)
        if not chats:
            print("No chats found.")
            return 1

        print(f"Found {len(chats)} chats. Extracting messages from all...")
        all_stats = extract_all_messages(chats, max_scrolls=args.max_scrolls)

        print("\n=== Summary ===")
        for stats in all_stats:
            print(f"  {stats.chat_name}: {stats.new_messages} new, "
                  f"{stats.duplicate_messages} dup, {stats.scroll_count} scrolls")
            if stats.errors:
                print(f"    Errors: {'; '.join(stats.errors)}")
    else:
        # Extract from a specific chat
        chat_name = args.chat_name
        if not chat_name:
            print("Error: Please specify a chat name or use --all")
            return 1

        print(f"Extracting messages from '{chat_name}'...")

        # Find the chat in sidebar
        chats = extract_chat_list(max_scrolls=3)
        target = None
        target_key = normalize_chat_name_key(chat_name)
        for c in chats:
            if (c.name == chat_name
                    or chat_name in c.name
                    or normalize_chat_name_key(c.name) == target_key):
                target = c
                break

        if not target:
            print(f"Error: Chat '{chat_name}' not found in sidebar.")
            print("Available chats:")
            for c in chats[:20]:
                print(f"  - {c.name}")
            return 1

        stats = extract_messages(target, max_scrolls=args.max_scrolls)
        print(f"\nDone: {stats.new_messages} new messages, "
              f"{stats.duplicate_messages} duplicates, {stats.scroll_count} scrolls")

        # Auto-export to txt file
        if stats.new_messages > 0 or stats.duplicate_messages > 0:
            conn = get_connection()
            messages = get_messages(conn, target.name)
            conn.close()
            if messages:
                output_file = os.path.join(DATA_DIR, f"{target.name}_messages.txt")
                lines = []
                for m in messages:
                    ts = f"[{m.timestamp}] " if m.timestamp else ""
                    lines.append(f"{ts}{m.sender}: {m.content}")
                with open(output_file, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines))
                print(f"Exported {len(messages)} messages to {output_file}")

    return 0


def cmd_update(args):
    """Perform a single incremental update."""
    print("Running incremental update...")
    ensure_ocr_binary()
    stats_list = incremental_update()

    if not stats_list:
        print("No chats needed updating.")
    else:
        print(f"\nUpdated {len(stats_list)} chats:")
        for stats in stats_list:
            print(f"  {stats.chat_name}: {stats.new_messages} new, "
                  f"{stats.duplicate_messages} dup")

    conn = get_connection()
    total = get_message_count(conn)
    conn.close()
    print(f"\nTotal messages in database: {total}")
    return 0


def cmd_schedule(args):
    """Run periodic incremental updates."""
    print(f"Starting scheduler (interval: {args.interval} minutes)")
    print("Press Ctrl+C to stop")
    ensure_ocr_binary()
    run_scheduler(interval_minutes=args.interval)
    return 0


def cmd_export(args):
    """Export messages for a chat."""
    conn = get_connection()
    chat_name = args.chat_name

    # If no specific chat, list available
    if not chat_name:
        names = get_all_chat_names(conn)
        print("Available chats in database:")
        for name in names:
            count = get_message_count(conn, name)
            print(f"  - {name} ({count} messages)")
        conn.close()
        return 0

    messages = get_messages(conn, chat_name)
    conn.close()

    if not messages:
        print(f"No messages found for '{chat_name}'")
        return 1

    fmt = args.format
    output_file = args.output

    if fmt == "json":
        data = [
            {
                "chat": m.chat_name,
                "sender": m.sender,
                "content": m.content,
                "timestamp": m.timestamp,
                "type": m.msg_type,
            }
            for m in messages
        ]
        text = json.dumps(data, ensure_ascii=False, indent=2)
        if output_file:
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"Exported {len(messages)} messages to {output_file}")
        else:
            print(text)

    elif fmt == "csv":
        output = output_file or f"{chat_name}_messages.csv"
        with open(output, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "sender", "content", "type"])
            for m in messages:
                writer.writerow([m.timestamp, m.sender, m.content, m.msg_type])
        print(f"Exported {len(messages)} messages to {output}")

    elif fmt == "txt":
        lines = []
        for m in messages:
            ts = f"[{m.timestamp}] " if m.timestamp else ""
            lines.append(f"{ts}{m.sender}: {m.content}")
        text = "\n".join(lines)
        if output_file:
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"Exported {len(messages)} messages to {output_file}")
        else:
            print(text)

    return 0


def cmd_stats(args):
    """Show database statistics."""
    conn = get_connection()

    total = get_message_count(conn)
    chats = get_chat_list(conn)

    print(f"Database: {DB_PATH}")
    print(f"Total messages: {total}")
    print(f"Total chats: {len(chats)}")
    print()

    if chats:
        print("Chats:")
        for chat in chats:
            count = get_message_count(conn, chat.name)
            print(f"  {chat.name}: {count} messages (last: {chat.timestamp})")

    conn.close()
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="WeChat Desktop Chat Archive Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 main.py calibrate                       # Calibrate screen regions
  python3 main.py chatlist                         # Extract chat list
  python3 main.py messages 张三                     # Extract messages from a chat
  python3 main.py messages --all                   # Extract all chats
  python3 main.py update                           # Incremental update
  python3 main.py schedule --interval 30           # Auto-update every 30 min
  python3 main.py export 张三 --format json         # Export as JSON
  python3 main.py stats                            # Show database stats
        """
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # calibrate
    subparsers.add_parser("calibrate", help="Calibrate screen regions")

    # chatlist
    p_chatlist = subparsers.add_parser("chatlist", help="Extract chat list")
    p_chatlist.add_argument("--max-scrolls", type=int, default=20,
                            help="Max sidebar scrolls (default: 20)")

    # messages
    p_messages = subparsers.add_parser("messages", help="Extract messages")
    p_messages.add_argument("chat_name", nargs="?", help="Chat name to extract")
    p_messages.add_argument("--all", action="store_true", help="Extract all chats")
    p_messages.add_argument("--max-scrolls", type=int, default=20,
                            help="Max scrolls per chat (default: 20)")

    # update
    subparsers.add_parser("update", help="Incremental update")

    # schedule
    p_schedule = subparsers.add_parser("schedule", help="Periodic auto-update")
    p_schedule.add_argument("--interval", type=int, default=30,
                            help="Update interval in minutes (default: 30)")

    # export
    p_export = subparsers.add_parser("export", help="Export messages")
    p_export.add_argument("chat_name", nargs="?", help="Chat name to export")
    p_export.add_argument("--format", choices=["json", "csv", "txt"], default="json",
                          help="Export format (default: json)")
    p_export.add_argument("--output", "-o", help="Output file path")

    # stats
    subparsers.add_parser("stats", help="Show database statistics")

    args = parser.parse_args()
    setup_logging(args.verbose)

    if not args.command:
        parser.print_help()
        return 0

    commands = {
        "calibrate": cmd_calibrate,
        "chatlist": cmd_chatlist,
        "messages": cmd_messages,
        "update": cmd_update,
        "schedule": cmd_schedule,
        "export": cmd_export,
        "stats": cmd_stats,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main() or 0)

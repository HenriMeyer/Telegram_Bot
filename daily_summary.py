"""Send the top headlines of yesterday (or another day) to Telegram.

    python daily_summary.py               # yesterday, this is what cron runs
    python daily_summary.py --today       # today so far, good for testing
    python daily_summary.py --date 2026-12-15
    python daily_summary.py --dry-run     # only print, do not send
"""

import argparse
from datetime import date, datetime, timedelta

import config
from collect import load_day
from summarize import build_message
from telegram import TelegramError, send_message


def main():
    parser = argparse.ArgumentParser(description="Tägliche Nachrichten-Zusammenfassung an Telegram schicken")
    parser.add_argument("--today", action="store_true", help="heute statt gestern")
    parser.add_argument("--date", type=date.fromisoformat, help="bestimmter Tag, z.B. 2026-12-15")
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nicht schicken")
    args = parser.parse_args()

    today = datetime.now(config.TIMEZONE).date()
    day = args.date or (today if args.today else today - timedelta(days=1))

    message = build_message(day, load_day(day), config.HEADLINES_PER_REGION)

    if args.dry_run:
        print(message)
        return

    config.require_telegram()
    try:
        send_message(config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID, message)
    except TelegramError as e:
        raise SystemExit(f"Senden fehlgeschlagen: {e}")
    print(f"{datetime.now(config.TIMEZONE):%Y-%m-%d %H:%M} Zusammenfassung für {day} geschickt")


if __name__ == "__main__":
    main()

"""Settings from the .env file and the project paths."""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "wohnungen.db"
ENV_FILE = BASE_DIR / ".env"
WOHNUNGEN_FILE = BASE_DIR / "wohnungen.toml"

load_dotenv(ENV_FILE)

# news bot
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
# apartment bot, a second bot with its own token
WOHNUNG_TELEGRAM_TOKEN = os.getenv("WOHNUNG_TELEGRAM_TOKEN", "").strip()
WOHNUNG_TELEGRAM_CHAT_ID = os.getenv("WOHNUNG_TELEGRAM_CHAT_ID", "").strip()

HEADLINES_PER_REGION = int(os.getenv("HEADLINES_PER_REGION") or 5)
TIMEZONE = ZoneInfo(os.getenv("TIMEZONE") or "Europe/Berlin")

# data files older than this are deleted by collect.py
KEEP_DAYS = 30


def require_telegram():
    """Stop with a helpful message if the news bot is not set up yet."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        raise SystemExit("TELEGRAM_TOKEN oder TELEGRAM_CHAT_ID fehlt in .env – bitte ./setup.sh ausführen.")


def require_wohnung_telegram():
    """Stop with a helpful message if the apartment bot is not set up yet."""
    if not WOHNUNG_TELEGRAM_TOKEN or not WOHNUNG_TELEGRAM_CHAT_ID:
        raise SystemExit("WOHNUNG_TELEGRAM_TOKEN oder WOHNUNG_TELEGRAM_CHAT_ID fehlt in .env – bitte ./setup.sh ausführen.")

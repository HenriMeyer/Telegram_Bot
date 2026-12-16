"""Small wrapper around the Telegram Bot API (https://core.telegram.org/bots/api)."""

import requests

API_URL = "https://api.telegram.org/bot{token}/{method}"
# Telegram allows 4096 characters per message, keep some room
MAX_LENGTH = 4000


class TelegramError(Exception):
    pass


def call(token, method, http_timeout=40, **params):
    """Call an API method and return its "result", raise TelegramError on failure."""
    params = {key: value for key, value in params.items() if value is not None}
    try:
        res = requests.post(API_URL.format(token=token, method=method), json=params, timeout=http_timeout)
    except requests.RequestException as e:
        raise TelegramError(f"Keine Verbindung zu Telegram: {e}") from e
    try:
        data = res.json()
    except ValueError as e:
        raise TelegramError(f"Unerwartete Antwort von Telegram (HTTP {res.status_code})") from e

    if not data.get("ok"):
        raise TelegramError(data.get("description", "unbekannter Fehler"))
    return data["result"]


def split_message(text, limit=MAX_LENGTH):
    """Split a long text at line breaks into parts that fit into one message."""
    parts, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) + 1 > limit:
            parts.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts


def send_message(token, chat_id, text):
    """Send an HTML formatted text, split into several messages if needed."""
    for part in split_message(text):
        call(
            token,
            "sendMessage",
            chat_id=chat_id,
            text=part,
            parse_mode="HTML",
            link_preview_options={"is_disabled": True},
        )

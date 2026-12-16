"""Interactive part of setup.sh: create a bot, find the chat ID, write .env.

    python setup_bot.py news       # news bot
    python setup_bot.py wohnung    # apartment bot (a second, separate bot)

Can be run again at any time, existing values are offered as default.
"""

import os
import re
import sys
import time

from dotenv import dotenv_values

import config
from telegram import TelegramError, call, send_message

TOKEN_PATTERN = re.compile(r"^\d+:[A-Za-z0-9_-]{30,}$")
WAIT_SECONDS = 120

BOTS = {
    "news": {
        "label": "News-Bot",
        "token_key": "TELEGRAM_TOKEN",
        "chat_key": "TELEGRAM_CHAT_ID",
        "example": ("Mein News Bot", "henri_news_bot"),
        "test": "Der News-Bot ist eingerichtet. Ab morgen kommt hier jeden Morgen der Rückblick.",
    },
    "wohnung": {
        "label": "Wohnungs-Bot",
        "token_key": "WOHNUNG_TELEGRAM_TOKEN",
        "chat_key": "WOHNUNG_TELEGRAM_CHAT_ID",
        "example": ("Meine Wohnungssuche", "henri_wohnung_bot"),
        "test": "Der Wohnungs-Bot ist eingerichtet. Neue passende Wohnungen kommen ab jetzt hierher.",
    },
}


def ask_yes(question, default=True):
    hint = "[J/n]" if default else "[j/N]"
    answer = input(f"{question} {hint} ").strip().lower()
    return default if not answer else answer in ("j", "ja", "y", "yes")


def ask_token(current, info, other_tokens):
    """Ask for the bot token; tokens of the other bot are refused, every bot needs its own."""
    if current and current not in other_tokens:
        try:
            bot = call(current, "getMe")
            if ask_yes(f"Vorhandenen {info['label']} @{bot['username']} weiter verwenden?"):
                return current, bot
        except TelegramError:
            print("Der gespeicherte Token funktioniert nicht mehr.")

    name, username = info["example"]
    print(f"""
So erstellst du den {info['label']}:
  1. In Telegram @BotFather öffnen: https://t.me/BotFather
  2. /newbot schicken
  3. Einen Namen eingeben, z.B. "{name}"
  4. Einen Benutzernamen eingeben, der auf "bot" endet, z.B. "{username}"
  5. BotFather antwortet mit einem Token wie 123456789:AAH...xyz
Hinweis: News und Wohnungen sind zwei getrennte Bots, jeder braucht seinen eigenen Token.
Nimm auch keinen Bot, der schon in einem anderen Skript läuft.
""")
    while True:
        token = input("Token hier einfügen: ").strip()
        if not TOKEN_PATTERN.match(token):
            print("Das sieht nicht wie ein Token aus (Zahl, Doppelpunkt, langer Code). Nochmal versuchen.")
            continue
        if token in other_tokens:
            print("Das ist der Token des anderen Bots. Bitte bei @BotFather einen zweiten Bot anlegen.")
            continue
        try:
            bot = call(token, "getMe")
        except TelegramError as e:
            print(f"Telegram lehnt den Token ab: {e}. Nochmal versuchen.")
            continue
        print(f"OK: Token gültig, Bot heißt @{bot['username']}")
        return token, bot


def chats_from_updates(updates):
    """All chats in which someone wrote to the bot or added it, as {id: name}."""
    chats = {}
    for update in updates:
        for key in ("message", "channel_post", "my_chat_member"):
            if key in update:
                chat = update[key]["chat"]
                name = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")]))
                chats[chat["id"]] = f"{name} ({chat['type']})"
    return chats


def ask_chat_id(token, bot, current):
    if current and ask_yes(f"Vorhandene Chat-ID {current} weiter verwenden?"):
        return current

    print(f"""
Jetzt braucht der Bot die Chat-ID, also wohin er schreiben soll:
  • Für dich allein: https://t.me/{bot['username']} öffnen, auf "Start" tippen und "hallo" schicken.
  • Für eine Gruppe: den Bot zur Gruppe hinzufügen und dort /start schicken.
Ich warte bis zu {WAIT_SECONDS // 60} Minuten auf deine Nachricht ...""")

    offset = None
    deadline = time.time() + WAIT_SECONDS
    chats = {}
    while time.time() < deadline and not chats:
        try:
            # long polling: Telegram answers as soon as a message arrives
            updates = call(token, "getUpdates", http_timeout=40, offset=offset, timeout=30)
        except TelegramError as e:
            if "Conflict" in str(e):
                raise SystemExit("Dieser Bot läuft gerade in einem anderen Skript. Bitte das Skript stoppen "
                                 "(der Befehls-Dienst: systemctl --user stop telegram-bot) oder einen neuen Bot anlegen.")
            print(f"Fehler: {e}, versuche es weiter ...")
            time.sleep(3)
            continue
        chats.update(chats_from_updates(updates))
        if updates:
            offset = updates[-1]["update_id"] + 1

    if not chats:
        print("Keine Nachricht angekommen.")
        manual = input("Chat-ID von Hand eingeben (Enter = abbrechen): ").strip()
        if not manual:
            raise SystemExit("Abgebrochen. Einfach ./setup.sh nochmal starten.")
        return manual

    options = list(chats.items())
    if len(options) == 1:
        chat_id, name = options[0]
        print(f"OK: Chat gefunden: {name}, ID {chat_id}")
        return str(chat_id)

    print("Mehrere Chats gefunden:")
    for n, (chat_id, name) in enumerate(options, 1):
        print(f"  {n}) {name}, ID {chat_id}")
    while True:
        choice = input("Welcher Chat? Nummer eingeben: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return str(options[int(choice) - 1][0])


def write_env(values):
    """Write .env readable only by the owner, keep a backup of the old one."""
    if config.ENV_FILE.exists():
        backup = config.ENV_FILE.with_name(".env.bak")
        os.replace(config.ENV_FILE, backup)
        os.chmod(backup, 0o600)
    content = "".join(f"{key}={value}\n" for key, value in values.items())
    fd = os.open(config.ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(content)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in BOTS:
        raise SystemExit(f"Aufruf: python setup_bot.py {'|'.join(BOTS)}")
    info = BOTS[sys.argv[1]]
    old = dotenv_values(config.ENV_FILE) if config.ENV_FILE.exists() else {}
    other_tokens = {old.get(b["token_key"]) for b in BOTS.values() if b is not info} - {None, ""}

    token, bot = ask_token(old.get(info["token_key"]), info, other_tokens)
    # a new bot cannot write to the old chat before someone pressed "Start", so ask again then
    same_bot = token == old.get(info["token_key"])
    chat_id = ask_chat_id(token, bot, old.get(info["chat_key"]) if same_bot else None)

    # keep everything else in .env (the other bot, settings added by hand)
    values = {k: v for k, v in old.items() if v is not None}
    values[info["token_key"]] = token
    values[info["chat_key"]] = chat_id
    values.setdefault("HEADLINES_PER_REGION", "5")
    values.setdefault("TIMEZONE", "Europe/Berlin")
    write_env(values)
    print("OK: Einstellungen in .env gespeichert")

    try:
        send_message(token, chat_id, info["test"])
        print("OK: Testnachricht geschickt, schau in Telegram nach.")
    except TelegramError as e:
        raise SystemExit(f"Testnachricht fehlgeschlagen: {e}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nAbgebrochen.")

"""Answer commands like /help in Telegram, for the news bot and the apartment bot.

Runs permanently as systemd service "telegram-bot" (set up by setup.sh):
    systemctl --user status telegram-bot     # is it running?
    tail -f logs/bot_listener.log            # live log

Only the chat IDs from .env get answers, messages from anyone else are ignored.
Commands that change the search write to wohnungen.toml, so the cron job uses them too.
"""

import threading
import time
import traceback
from datetime import datetime, timedelta

import collect
import config
import wohnungen
from portale import PORTALE
from summarize import build_message as news_message
from telegram import TelegramError, call, send_message

# shown in the "/" menu of Telegram and in /help
NEWS_COMMANDS = [
    ("news", "Schlagzeilen von heute bisher"),
    ("gestern", "Rückblick von gestern"),
    ("help", "Alle Befehle"),
]
WOHNUNG_COMMANDS = [
    ("aktuell", "Alle gerade passenden Wohnungen"),
    ("filter", "Aktuellen Filter zeigen"),
    ("miete", "Maximale Warmmiete ändern, z.B. /miete 1100"),
    ("zimmer", "Mindestzahl Zimmer ändern, z.B. /zimmer 2"),
    ("flaeche", "Mindestfläche in m² ändern, z.B. /flaeche 50"),
    ("portale", "Portale zeigen, an/aus z.B. /portale immowelt aus"),
    ("status", "Letzter Lauf und Fehler je Portal"),
    ("pause", "Benachrichtigungen pausieren"),
    ("weiter", "Benachrichtigungen wieder einschalten"),
    ("help", "Alle Befehle"),
]


# both bot threads write to the log, the lock keeps their lines apart
log_lock = threading.Lock()


def log(text):
    with log_lock:
        print(f"{datetime.now(config.TIMEZONE):%Y-%m-%d %H:%M:%S} {text}", flush=True)


def help_text(title, commands, extra=""):
    lines = [f"<b>{title}</b>", ""] + [f"/{command} – {description}" for command, description in commands]
    if extra:
        lines += ["", extra]
    return "\n".join(lines)


class Bot:
    """Long-polls one bot and calls handler(bot, args) for each command."""

    def __init__(self, name, token, chat_id, commands, handlers):
        self.name = name
        self.token = token
        self.chat_id = str(chat_id)
        self.commands = commands
        self.handlers = handlers

    def reply(self, text):
        send_message(self.token, self.chat_id, text)

    def handle(self, text):
        if not text.startswith("/"):
            self.reply("Ich verstehe nur Befehle. /help zeigt alle.")
            return
        command, *args = text.split()
        # in groups commands look like /miete@mein_bot
        command = command[1:].split("@")[0].lower()
        handler = self.handlers.get(command)
        if not handler:
            self.reply(f"Den Befehl /{command} kenne ich nicht. /help zeigt alle.")
            return
        log(f"{self.name}: /{command} {' '.join(args)}")
        try:
            answer = handler(self, args)
        except SystemExit as e:  # e.g. wohnungen.toml is missing
            answer = str(e)
        except Exception as e:
            traceback.print_exc()
            answer = f"Da ist etwas schiefgegangen: {e}"
        if answer:
            self.reply(answer)

    def run(self):
        try:
            call(self.token, "setMyCommands", commands=[{"command": c, "description": d} for c, d in self.commands])
        except TelegramError as e:
            log(f"{self.name}: Befehlsmenü konnte nicht gesetzt werden: {e}")
        log(f"{self.name}: bereit")

        offset = None
        while True:
            try:
                updates = call(self.token, "getUpdates", http_timeout=60, offset=offset, timeout=50,
                               allowed_updates=["message"])
            except TelegramError as e:
                # "Conflict" means another script polls this bot right now, e.g. setup_bot.py
                log(f"{self.name}: {e}")
                time.sleep(30 if "Conflict" in str(e) else 5)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                if str(message.get("chat", {}).get("id")) != self.chat_id:
                    continue  # not our chat
                try:
                    self.handle(message.get("text", "").strip())
                except TelegramError as e:
                    log(f"{self.name}: Antwort fehlgeschlagen: {e}")


# ---------- news bot ----------

def news_help(bot, args):
    return help_text("News-Bot", NEWS_COMMANDS, "Jeden Morgen um 7 Uhr kommt automatisch der Rückblick auf gestern.")


def news_today(bot, args):
    bot.reply("Moment, ich hole die neuesten Meldungen ...")
    collect.main()
    today = datetime.now(config.TIMEZONE).date()
    return news_message(today, collect.load_day(today), config.HEADLINES_PER_REGION)


def news_yesterday(bot, args):
    yesterday = datetime.now(config.TIMEZONE).date() - timedelta(days=1)
    return news_message(yesterday, collect.load_day(yesterday), config.HEADLINES_PER_REGION)


# ---------- apartment bot ----------

def wohnung_help(bot, args):
    return help_text("Wohnungs-Bot", WOHNUNG_COMMANDS,
                     "Neue passende Wohnungen kommen automatisch, geprüft wird alle 10 Minuten.")


def show_filter(bot, args):
    settings = wohnungen.load_settings()
    portale = settings.get("portale", {})
    status = [f"{p.NAME} {'an' if portale.get(k, {}).get('aktiv') else 'aus'}" for k, p in PORTALE.items()]
    lines = [
        "<b>Dein Filter</b>",
        wohnungen.filter_text(settings),
        "Portale: " + ", ".join(status),
    ]
    if settings.get("pausiert"):
        lines.append("Benachrichtigungen sind pausiert, /weiter schaltet sie wieder ein.")
    return "\n".join(lines)


def set_filter(command, key, cast, low, high, label, unit, example):
    """Handler that changes one filter value, e.g. /miete 1100."""
    def handler(bot, args):
        try:
            value = cast(args[0].replace(",", "."))
        except (IndexError, ValueError):
            return f"Bitte mit Zahl schicken, z.B. /{command} {example}"
        if not low <= value <= high:
            return f"Bitte eine Zahl zwischen {low} und {high}."
        settings = wohnungen.load_settings()
        settings["filter"][key] = value
        wohnungen.save_settings(settings)
        return f"OK: {label} ist jetzt {wohnungen.number(value)}{unit}.\nFilter: {wohnungen.filter_text(settings)}"
    return handler


def simple_name(text):
    """"WG-Gesucht", "wg_gesucht" and "wggesucht" all become "wggesucht"."""
    return "".join(c for c in text.lower().replace(".net", "") if c.isalnum())


def portals(bot, args):
    settings = wohnungen.load_settings()
    if not args:
        lines = ["<b>Portale</b>"]
        for key, portal in PORTALE.items():
            state = "an" if settings["portale"].get(key, {}).get("aktiv") else "aus"
            lines.append(f"{portal.NAME}: {state}")
        lines.append("\nAn- oder ausschalten z.B. mit /portale immowelt aus")
        return "\n".join(lines)

    names = {simple_name(key): key for key in PORTALE} | {simple_name(p.NAME): k for k, p in PORTALE.items()}
    key = names.get(simple_name(args[0]))
    if not key or len(args) < 2 or args[1].lower() not in ("an", "aus"):
        return "So geht's: /portale immowelt aus  oder  /portale kleinanzeigen an"
    if key not in settings["portale"] or not settings["portale"][key].get("url"):
        return f"Für {PORTALE[key].NAME} ist keine Such-URL eingetragen. Bitte ./setup.sh ausführen."
    settings["portale"][key]["aktiv"] = args[1].lower() == "an"
    wohnungen.save_settings(settings)
    return f"OK: {PORTALE[key].NAME} ist jetzt {args[1].lower()}."


def current(bot, args):
    settings = wohnungen.load_settings()
    count = len(wohnungen.active_portals(settings))
    bot.reply(f"Moment, ich schaue auf {count} Portalen nach ...")
    found, errors = wohnungen.current_matches(settings)
    lines = [f"<b>Gerade passen {len(found)} Anzeigen</b>", f"Filter: {wohnungen.filter_text(settings)}"]
    lines += wohnungen.listing_lines(found, settings)
    for name, error in errors:
        lines.append(f"\n{name}: {error}")
    return "\n".join(lines)


def status(bot, args):
    settings = wohnungen.load_settings()
    state = wohnungen.load_state()
    lines = ["<b>Status</b>"]
    if settings.get("pausiert"):
        lines.append("Benachrichtigungen: pausiert (/weiter)")
    for key, portal, url in wohnungen.active_portals(settings):
        s = state.get(key)
        if not s:
            lines.append(f"{portal.NAME}: noch nicht gelaufen")
            continue
        last = datetime.fromisoformat(s["last_run"]).strftime("%d.%m. %H:%M")
        result = f"Fehler: {s['last_error']}" if s["last_error"] else "OK"
        lines.append(f"{portal.NAME}: {result} (zuletzt {last}, {s['known']} Anzeigen bekannt, {s['sent']} geschickt)")
    return "\n".join(lines)


def set_paused(paused):
    def handler(bot, args):
        settings = wohnungen.load_settings()
        settings["pausiert"] = paused
        wohnungen.save_settings(settings)
        if paused:
            return "OK: pausiert. Ich suche weiter, schicke aber nichts. /weiter schaltet es wieder ein."
        return "OK: Benachrichtigungen sind wieder an."
    return handler


def main():
    bots = []
    if config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID:
        bots.append(Bot("News-Bot", config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID, NEWS_COMMANDS, {
            "start": news_help,
            "help": news_help,
            "news": news_today,
            "gestern": news_yesterday,
        }))
    if config.WOHNUNG_TELEGRAM_TOKEN and config.WOHNUNG_TELEGRAM_CHAT_ID:
        bots.append(Bot("Wohnungs-Bot", config.WOHNUNG_TELEGRAM_TOKEN, config.WOHNUNG_TELEGRAM_CHAT_ID, WOHNUNG_COMMANDS, {
            "start": wohnung_help,
            "help": wohnung_help,
            "filter": show_filter,
            "miete": set_filter("miete", "max_warmmiete", int, 100, 10000, "Maximale Warmmiete", " €", 1100),
            "zimmer": set_filter("zimmer", "min_zimmer", float, 1, 10, "Mindestzahl Zimmer", "", 2),
            "flaeche": set_filter("flaeche", "min_flaeche", int, 0, 500, "Mindestfläche", " m²", 50),
            "portale": portals,
            "aktuell": current,
            "status": status,
            "pause": set_paused(True),
            "weiter": set_paused(False),
        }))
    if not bots:
        raise SystemExit("Kein Bot in .env eingerichtet – bitte ./setup.sh ausführen.")

    # one thread per bot, each waits for its own messages
    threads = [threading.Thread(target=bot.run, name=bot.name) for bot in bots]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()

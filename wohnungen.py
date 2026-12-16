"""Check the apartment portals and send new listings to the apartment bot.

    python wohnungen.py            # what cron runs every 10 minutes
    python wohnungen.py --dry-run  # print matches, send nothing, remember nothing

Settings (filter and portals) are in wohnungen.toml, see wohnungen.example.toml.
The database remembers every listing and whether it was sent. On the first run
per portal all current listings are only remembered, after that only new ones are sent.
"""

import argparse
import html
import json
import os
import random
import re
import time
import tomllib
from datetime import datetime, timedelta

import requests

import config
import datenbank
from portale import PORTALE
from telegram import TelegramError, send_message

# forget listings that were not online for this many days, so the database does not grow forever
FORGET_DAYS = 60
# after this many failed runs in a row (10 min each) the bot sends one warning
FAILS_BEFORE_WARNING = 6
# how many listings are shown in a list (start message, /aktuell)
MAX_LIST_LISTINGS = 15

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}

# typical phrases of fake listings, see e.g. the warnings of the Verbraucherzentrale
SCAM_PHRASES = [
    "airbnb", "western union", "moneygram", "im ausland", "ins ausland", "beruflich in",
    "schlüssel per post", "schlüsselübergabe per", "kaution vorab", "vorab überweisen",
    "whatsapp", "nur per e-mail", "nur per email", "deposit",
]


# ---------- settings and state ----------

def load_settings():
    if not config.WOHNUNGEN_FILE.exists():
        raise SystemExit("wohnungen.toml fehlt – bitte ./setup.sh ausführen.")
    with open(config.WOHNUNGEN_FILE, "rb") as f:
        return tomllib.load(f)


def save_settings(settings):
    """Write wohnungen.toml by hand, tomllib can only read."""
    lines = [
        "# Erstellt von setup.sh / dem Wohnungs-Bot, kann von Hand geändert werden (siehe wohnungen.example.toml)",
        "",
        f"pausiert = {json.dumps(settings.get('pausiert', False))}",
        "",
        "[filter]",
    ]
    for key, value in settings["filter"].items():
        lines.append(f"{key} = {json.dumps(value)}")
    for key, values in settings["portale"].items():
        lines += ["", f"[portale.{key}]", f"aktiv = {json.dumps(values['aktiv'])}", f"url = {json.dumps(values['url'])}"]
    tmp = config.WOHNUNGEN_FILE.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, config.WOHNUNGEN_FILE)


def load_state():
    """{portal key: last run, errors and number of listings}, for /status."""
    with datenbank.connect() as db:
        rows = db.execute("""
            SELECT portals.*, COUNT(listings.id) AS known, COUNT(listings.sent_at) AS sent
            FROM portals LEFT JOIN listings ON listings.portal = portals.portal
            GROUP BY portals.portal""")
        return {row["portal"]: dict(row) for row in rows}


def load_known(key):
    """{listing id: status} of all listings of a portal seen so far."""
    with datenbank.connect() as db:
        return {row["id"]: row["status"] for row in db.execute("SELECT id, status FROM listings WHERE portal = ?", (key,))}


def save_listing(key, listing, status, now):
    with datenbank.connect() as db:
        db.execute("INSERT OR REPLACE INTO listings (portal, id, title, url, status, last_seen, sent_at) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (key, listing["id"], listing["title"], listing["url"], status, now, now if status == "sent" else None))


def save_run(key, now, error=""):
    """Remember the result of a portal check, return the number of failed runs in a row."""
    with datenbank.connect() as db:
        db.execute("""
            INSERT INTO portals (portal, last_run, fails, last_error) VALUES (:key, :now, :failed, :error)
            ON CONFLICT (portal) DO UPDATE SET last_run = :now, last_error = :error,
                fails = CASE WHEN :failed THEN fails + 1 ELSE 0 END""",
                   {"key": key, "now": now, "failed": int(bool(error)), "error": error})
        return db.execute("SELECT fails FROM portals WHERE portal = ?", (key,)).fetchone()["fails"]


def active_portals(settings):
    """[(key, module, url)] of the portals switched on in wohnungen.toml."""
    portale = settings.get("portale", {})
    return [(k, p, portale[k]["url"]) for k, p in PORTALE.items() if portale.get(k, {}).get("aktiv")]


# ---------- fetching and filtering ----------

def fetch(url):
    """Download a search page, raise RuntimeError with a readable reason on failure."""
    try:
        res = requests.get(url, headers=HEADERS, timeout=25)
    except requests.RequestException as e:
        raise RuntimeError(f"keine Verbindung ({e.__class__.__name__})") from e
    if res.status_code in (401, 403, 429):
        raise RuntimeError(f"Seite blockiert die Abfrage (HTTP {res.status_code})")
    if res.status_code != 200:
        raise RuntimeError(f"HTTP {res.status_code}")
    return res.text


def load_listings(portal, url):
    """All listings on the search page, raise RuntimeError if there are none."""
    page = fetch(url)
    listings = portal.parse(page)
    if not listings:
        # normal pages may contain the word "captcha" (e.g. in a contact form), so only check when nothing was found
        if re.search(r"captcha|kein Roboter|Bot check", page, re.I):
            raise RuntimeError("Seite blockiert die Abfrage (Captcha)")
        raise RuntimeError("keine Anzeigen gefunden, vielleicht hat sich die Seite geändert")
    return listings


def warm_rent(listing, settings):
    """Warm rent, estimated from cold rent + Nebenkosten per m² if needed."""
    price = listing["price"]
    if price is None:
        return None
    if listing["price_type"] == "kalt" and listing["area"]:
        return price + listing["area"] * settings["filter"].get("nebenkosten_pro_qm", 3.0)
    return price


def matches(listing, settings):
    """True if the listing fits the filter. Missing values never exclude a listing."""
    f = settings["filter"]
    warm = warm_rent(listing, settings)
    if warm is not None and f.get("max_warmmiete") and warm > f["max_warmmiete"]:
        return False
    if listing["rooms"] is not None and listing["rooms"] < f.get("min_zimmer", 0):
        return False
    if listing["area"] is not None and listing["area"] < f.get("min_flaeche", 0):
        return False
    if listing["temporary"] and not f.get("zwischenmiete", False):
        return False
    if "tausch" in listing["title"].lower() and not f.get("tauschwohnung", False):
        return False
    return True


def scam_hints(listing, settings):
    """Reasons why a listing might be fake, empty list if nothing is suspicious."""
    hints = []
    text = f"{listing['title']} {listing['text']}".lower()
    found = [p for p in SCAM_PHRASES if p in text]
    if found:
        hints.append("enthält " + ", ".join(f'"{p}"' for p in found))
    warm = warm_rent(listing, settings)
    if warm and listing["area"] and listing["area"] >= 20 and warm / listing["area"] < 8:
        hints.append(f"sehr günstig ({warm / listing['area']:.0f} €/m²)")
    return hints


def current_matches(settings):
    """Fetch all active portals now. Returns ([(portal name, listing)], [(portal name, error)])."""
    found, errors = [], []
    for n, (key, portal, url) in enumerate(active_portals(settings)):
        if n:
            time.sleep(random.uniform(2, 5))  # do not hit all portals at the same moment
        try:
            found += [(portal.NAME, l) for l in load_listings(portal, url) if matches(l, settings)]
        except RuntimeError as e:
            errors.append((portal.NAME, str(e)))
    return found, errors


# ---------- messages ----------

def euro(value):
    return f"{value:,.0f} €".replace(",", ".")


def number(value):
    """German decimal comma: 59.2 -> "59,2" """
    return f"{value:g}".replace(".", ",")


def filter_text(settings):
    f = settings["filter"]
    text = f"bis {euro(f['max_warmmiete'])} warm, ab {number(f['min_zimmer'])} Zimmer, ab {number(f['min_flaeche'])} m²"
    if f.get("zwischenmiete"):
        text += ", auch befristet"
    if f.get("tauschwohnung"):
        text += ", auch Tausch"
    return text


def build_message(portal_name, listing, settings):
    lines = [f"<b>Neue Wohnung bei {html.escape(portal_name)}</b>"]
    lines.append(f'<a href="{html.escape(listing["url"], quote=True)}">{html.escape(listing["title"])}</a>')

    price = listing["price"]
    if price is None:
        lines.append("Preis: nicht angegeben")
    elif listing["price_type"] == "kalt":
        warm = warm_rent(listing, settings)
        estimate = f", ca. {euro(warm)} warm" if warm != price else ""
        lines.append(f"{euro(price)} kalt{estimate}")
    elif listing["price_type"] == "warm":
        lines.append(f"{euro(price)} warm")
    else:
        lines.append(f"{euro(price)} (kalt oder warm steht nicht dabei)")

    facts = []
    if listing["rooms"]:
        facts.append(f"{number(listing['rooms'])} Zimmer")
    if listing["area"]:
        facts.append(f"{number(listing['area'])} m²")
    if listing["temporary"]:
        facts.append("befristet")
    if facts:
        lines.append(", ".join(facts))
    if listing["location"]:
        lines.append(html.escape(listing["location"]))

    hints = scam_hints(listing, settings)
    if hints:
        lines.append(f"\n<b>Vorsicht, mögliche Betrugsanzeige:</b> {html.escape('; '.join(hints))}")
    return "\n".join(lines)


def listing_lines(found, settings):
    """Short one-line entries for a list of (portal name, listing)."""
    lines = []
    for name, l in found[:MAX_LIST_LISTINGS]:
        warm = warm_rent(l, settings)
        price = f"ca. {euro(warm)} warm" if l["price_type"] == "kalt" and warm else euro(warm) if warm else "Preis ?"
        facts = ", ".join(x for x in [
            price,
            f"{number(l['rooms'])} Zi." if l["rooms"] else "",
            f"{number(l['area'])} m²" if l["area"] else "",
            name,
        ] if x)
        lines.append(f'• <a href="{html.escape(l["url"], quote=True)}">{html.escape(l["title"][:60])}</a> ({html.escape(facts)})')
    if len(found) > MAX_LIST_LISTINGS:
        lines.append(f"… und {len(found) - MAX_LIST_LISTINGS} weitere")
    return lines


def start_message(first_runs, settings):
    """Message after the first run of one or more portals: filter, portals and current matches."""
    lines = [
        "<b>Wohnungssuche gestartet</b>",
        f"Filter: {filter_text(settings)}",
        "Portale: " + ", ".join(name for name, _ in first_runs),
        "Ab jetzt schicke ich jede neue passende Anzeige, geprüft wird alle 10 Minuten.",
        "Alle Befehle: /help",
    ]
    found = [(name, l) for name, listings in first_runs for l in listings]
    if found:
        lines.append(f"\n<b>Schon jetzt passen {len(found)} Anzeigen:</b>")
        lines += listing_lines(found, settings)
    else:
        lines.append("\nIm Moment passt keine der vorhandenen Anzeigen zu deinem Filter.")
    return "\n".join(lines)


# ---------- the cron run ----------

def notify(text):
    """Send a message, return True if that worked."""
    try:
        send_message(config.WOHNUNG_TELEGRAM_TOKEN, config.WOHNUNG_TELEGRAM_CHAT_ID, text)
    except TelegramError as e:
        print(f"  Senden fehlgeschlagen: {e}")
        return False
    return True


def check_portal(key, portal, url, settings):
    """Send new matching listings. On the first run of a portal return the current matches instead."""
    now = datetime.now(config.TIMEZONE).isoformat(timespec="minutes")
    try:
        listings = load_listings(portal, url)
    except RuntimeError as e:
        print(f"  {portal.NAME}: {e}")
        if save_run(key, now, str(e)) == FAILS_BEFORE_WARNING:
            notify(f"<b>{portal.NAME} funktioniert gerade nicht:</b> {html.escape(str(e))}\n"
                   f"Die anderen Portale laufen weiter.")
        return None
    save_run(key, now)

    known = load_known(key)
    first_run = not known
    paused = settings.get("pausiert", False)
    sent = 0
    first_matches = []
    for listing in listings:
        # "new" means that sending failed last time, so try again
        if known.get(listing["id"], "new") != "new":
            continue
        if not matches(listing, settings):
            status = "filtered"
        elif first_run:
            first_matches.append(listing)
            status = "known"
        elif paused:
            # also remember listings while paused, so /weiter does not send a flood of old ones
            status = "paused"
        elif notify(build_message(portal.NAME, listing, settings)):
            sent += 1
            status = "sent"
        else:
            status = "new"
        # save after every message, so nothing is sent twice if the script stops halfway
        save_listing(key, listing, status, now)

    with datenbank.connect() as db:
        db.executemany("UPDATE listings SET last_seen = ? WHERE portal = ? AND id = ?",
                       [(now, key, listing["id"]) for listing in listings])

    if first_run:
        print(f"  {portal.NAME}: erster Lauf, {len(listings)} vorhandene Anzeigen gemerkt, {len(first_matches)} passen")
        return first_matches
    print(f"  {portal.NAME}: {len(listings)} Anzeigen, {sent} neue passende geschickt" + (" (pausiert)" if paused else ""))
    return None


def forget_old():
    limit = (datetime.now(config.TIMEZONE) - timedelta(days=FORGET_DAYS)).isoformat()
    with datenbank.connect() as db:
        db.execute("DELETE FROM listings WHERE last_seen < ?", (limit,))


def main():
    parser = argparse.ArgumentParser(description="Neue Wohnungsanzeigen an Telegram schicken")
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schicken oder merken")
    args = parser.parse_args()

    settings = load_settings()
    print(f"{datetime.now(config.TIMEZONE):%Y-%m-%d %H:%M} Wohnungssuche")
    if args.dry_run:
        # every matching listing, whether it was sent before or not
        found, errors = current_matches(settings)
        for name, listing in found:
            print(build_message(name, listing, settings), "\n")
        for name, error in errors:
            print(f"  {name}: {error}")
        return

    config.require_wohnung_telegram()
    first_runs = []
    for n, (key, portal, url) in enumerate(active_portals(settings)):
        if n:
            time.sleep(random.uniform(2, 5))  # do not hit all portals at the same moment
        first_matches = check_portal(key, portal, url, settings)
        if first_matches is not None:
            first_runs.append((portal.NAME, first_matches))
    if first_runs and not settings.get("pausiert", False):
        notify(start_message(first_runs, settings))
    forget_old()


if __name__ == "__main__":
    main()

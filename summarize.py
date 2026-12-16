"""Pick the most important headlines of a day and build the Telegram message.

Without an LLM, "important" is estimated like this:
1. coverage: how many *other* outlets report a similar story
   (similar = at least MIN_SHARED keywords in the title/teaser)
2. rank: how far up the story was in its feed (editors put big stories on top)
Stories that are too similar to an already chosen one are skipped.
"""

import html
import re

from feeds import REGIONS

MIN_SHARED = 2
WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

STOPWORDS = {
    "aber", "alle", "als", "auch", "beim", "bereits", "bis", "dabei", "damit", "dann", "dass", "dem",
    "den", "der", "des", "die", "dies", "diese", "diesem", "diesen", "dieser", "doch", "durch", "eine",
    "einem", "einen", "einer", "eines", "erste", "ersten", "etwa", "gegen", "gestern", "haben", "hat",
    "heute", "ihre", "ihren", "immer", "jahr", "jahre", "jahren", "jetzt", "kann", "kein", "keine",
    "liveblog", "mehr", "muss", "nach", "neue", "neuen", "neuer", "nicht", "noch", "nun", "oder", "ohne",
    "schon", "sein", "seine", "seit", "sich", "sind", "soll", "sollen", "sowie", "ticker", "über", "unter",
    "viele", "vom", "von", "vor", "wegen", "weil", "weiter", "wenn", "werden", "wieder", "will", "wird",
    "wurde", "wurden", "zwei", "drei", "zum", "zur", "zwischen",
}


def keywords(item):
    """Set of significant word stems of title and teaser."""
    words = re.findall(r"[a-zäöüß]+", f"{item['title']} {item['summary']}".lower())
    # cut words to 6 letters so "Ukraine" and "ukrainische" match
    return {w[:6] for w in words if len(w) >= 4 and w not in STOPWORDS}


def add_coverage(items):
    """Store in each item how many other outlets report a similar story."""
    for item in items:
        item["_words"] = keywords(item)
    for item in items:
        sources = {
            other["source"]
            for other in items
            if other["source"] != item["source"] and len(item["_words"] & other["_words"]) >= MIN_SHARED
        }
        item["_coverage"] = len(sources)


def region_of(item):
    """Region to show an item in; Global items can move to a region via its "match" pattern."""
    if item["region"] == "world":
        for region, info in REGIONS.items():
            if info.get("match") and re.search(info["match"], item["title"]):
                return region
    return item["region"]


def pick_headlines(items, per_region):
    """Return {region: [items]} with the top stories per region, without duplicates."""
    add_coverage(items)
    chosen_all = []
    result = {}
    # regions in the order of feeds.py, so a story shown under "EU" is not repeated under "Global"
    for region in REGIONS:
        candidates = sorted(
            (i for i in items if region_of(i) == region),
            key=lambda i: (-i["_coverage"], i["rank"]),
        )
        chosen = []
        for item in candidates:
            if len(chosen) >= per_region:
                break
            if any(len(item["_words"] & c["_words"]) >= MIN_SHARED or item["link"] == c["link"] for c in chosen_all):
                continue
            chosen.append(item)
            chosen_all.append(item)
        result[region] = chosen
    return result


def build_message(day, items, per_region):
    """HTML message for Telegram with the top headlines of the given day."""
    heading = f"<b>Nachrichten vom {WEEKDAYS[day.weekday()]}, {day:%d.%m.%Y}</b>"
    if not items:
        return f"{heading}\n\nFür diesen Tag wurden keine Meldungen gesammelt. Läuft collect.py per cron?"

    lines = [heading]
    for region, chosen in pick_headlines(items, per_region).items():
        if not chosen:
            continue
        lines.append(f"\n<b>{REGIONS[region]['title']}</b>")
        for item in chosen:
            title = html.escape(item["title"])
            link = html.escape(item["link"], quote=True)
            lines.append(f'• <a href="{link}">{title}</a> <i>({html.escape(item["source"])})</i>')

    sources = len({i["source"] for i in items})
    lines.append(f"\n<i>Ausgewählt aus {len(items)} Meldungen von {sources} Quellen.</i>")
    return "\n".join(lines)

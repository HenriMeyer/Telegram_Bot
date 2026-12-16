"""wg-gesucht.de, category "Wohnungen" (prices are total rent)."""

import re

from bs4 import BeautifulSoup

from .common import find, make_listing, parse_number

NAME = "WG-Gesucht"
SEARCH_HINT = "https://www.wg-gesucht.de → Stadt wählen, Kategorie 'Wohnungen', suchen"
HAMBURG_URL = "https://www.wg-gesucht.de/wohnungen-in-Hamburg.55.2.1.0.html"
BASE = "https://www.wg-gesucht.de"

# icon names that show up as text in the card
ICONS = {"favorite", "straighten", "apartment", "map", "location_on", "calendar_today", "update"}


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    listings = []
    for card in soup.select(".offer_list_item[data-id]"):
        href = card.get("href") or ""
        if not href:
            link = card.find("a", href=True)
            href = link["href"] if link else ""
        if not href:
            continue
        parts = [p for p in card.stripped_strings if p not in ICONS]

        price = find(r"^\d[\d.]*\s*€$", parts)
        area = find(r"^\d+\s*m²$", parts)
        rooms = find(r"([\d,]+)-Zimmer", parts)
        # "05.01.2027 - 05.03.2027" means the flat is only available for a limited time
        dates = find(r"\d{2}\.\d{2}\.\d{4}", parts)
        temporary = bool(dates and re.search(r"-\s*\d{2}\.\d{2}\.\d{4}", " ".join(parts)))

        # location is between the "map" and "calendar_today" icons: city, district, street
        strings = list(card.stripped_strings)
        location = ""
        if "map" in strings:
            start = strings.index("map") + 1
            end = strings.index("calendar_today") if "calendar_today" in strings else start + 4
            location = ", ".join(s for s in strings[start:end] if s not in ICONS)

        listings.append(make_listing(
            id=card["data-id"],
            url=href if href.startswith("http") else BASE + href,
            title=card.get("aria-label") or "Wohnung",
            price=parse_number(price.string) if price else None,
            price_type="warm",
            rooms=parse_number(rooms.group(1)) if rooms else None,
            area=parse_number(area.string) if area else None,
            location=location,
            text=" ".join(parts),
            temporary=temporary,
        ))
    return listings

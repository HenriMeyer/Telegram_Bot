"""ohne-makler.net, private landlords only."""

import re

from bs4 import BeautifulSoup

from .common import find, make_listing, parse_number

NAME = "ohne-makler.net"
SEARCH_HINT = "https://www.ohne-makler.net/immobilien/wohnung-mieten/ → Ort eingeben, suchen"
HAMBURG_URL = "https://www.ohne-makler.net/immobilien/wohnung-mieten/hamburg/"
BASE = "https://www.ohne-makler.net"


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    listings = []
    for card in soup.select("a[data-om-id]"):
        if card.get("data-om-type") not in (None, "RENT"):
            continue
        parts = list(card.stripped_strings)
        title = card.find(["h4", "h3", "h2"])
        price = find(r"^[\d.,]+\s*€$", parts)
        rooms = card.find(title="Zimmer")
        area = card.find(title="Wohnfläche")
        location = find(r"\d{5}\s", parts)

        listings.append(make_listing(
            id=card["data-om-id"],
            url=BASE + card["href"],
            title=title.get_text(" ", strip=True) if title else "Wohnung",
            price=parse_number(price.string) if price else None,
            rooms=parse_number(rooms.get_text()) if rooms else None,
            area=parse_number(area.get_text()) if area else None,
            location=re.sub(r"\s+", " ", location.string) if location else "",
            text=" ".join(parts),
        ))
    return listings

"""immowelt.de (also covers Immonet, which now redirects here)."""

import re

from bs4 import BeautifulSoup

from .common import find, make_listing, parse_number

NAME = "Immowelt"
SEARCH_HINT = "https://www.immowelt.de → Mieten, Wohnung, Ort eingeben, suchen"
HAMBURG_URL = "https://www.immowelt.de/suche/mieten/wohnung/hamburg/hamburg-20095/ad08de1113"


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    listings = []
    for card in soup.select('[data-testid="serp-core-classified-card-testid"]'):
        link = card.find("a", href=re.compile(r"/expose/"))
        if not link:
            continue
        url = link["href"].split("?")[0]
        parts = list(card.stripped_strings)

        price, price_type = None, "unklar"
        for i, part in enumerate(parts):
            if re.match(r"^[\d.,]+\s*€$", part):
                price = parse_number(part)
                # the label below the price says "Kaltmiete" or "Warmmiete"
                label = parts[i + 1] if i + 1 < len(parts) else ""
                price_type = "kalt" if "Kalt" in label else "warm" if "Warm" in label else "unklar"
                break

        rooms = find(r"([\d,]+)\s*Zimmer", parts)
        area = find(r"([\d.,]+)\s*m²", parts)
        location = find(r"\(\d{5}\)$", parts)
        # the cards have no headline, use the type like "Wohnung zur Miete - Erstbezug"
        title = find(r"zur Miete", parts)

        listings.append(make_listing(
            id=url.rstrip("/").rsplit("/", 1)[-1],
            url=url,
            title=title.string if title else "Wohnung zur Miete",
            price=price,
            price_type=price_type,
            rooms=parse_number(rooms.group(1)) if rooms else None,
            area=parse_number(area.group(1)) if area else None,
            location=location.string if location else "",
            text=" ".join(parts),
        ))
    return listings

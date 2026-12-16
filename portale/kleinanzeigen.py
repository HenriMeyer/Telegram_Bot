"""kleinanzeigen.de, category "Mietwohnungen"."""

import re

from bs4 import BeautifulSoup

from .common import find, make_listing, parse_number

NAME = "Kleinanzeigen"
SEARCH_HINT = "https://www.kleinanzeigen.de/s-wohnung-mieten/c203 → Ort eingeben, suchen"
HAMBURG_URL = "https://www.kleinanzeigen.de/s-wohnung-mieten/hamburg/c203l9409"
BASE = "https://www.kleinanzeigen.de"


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    listings = []
    for article in soup.select("article[data-adid]"):
        for script in article.find_all("script"):
            script.decompose()
        href = article.get("data-href")
        if not href:
            continue
        # the first link is the picture with the photo count, the title is the link with real text
        titles = [a.get_text(" ", strip=True) for a in article.find_all("a", href=re.compile(r"/s-anzeige/"))]
        title = next((t for t in titles if len(t) > 3), "Wohnung")
        parts = list(article.stripped_strings)

        price = find(r"^[\d.]+\s*€", parts)
        # facts look like "25 m² · 1 Zi.", anchored so "ca. 100 m²" in the description does not match
        area = find(r"^([\d.,]+)\s*m²", parts)
        rooms = find(r"([\d,]+)\s*Zi\.", parts)
        location = find(r"^\d{5}\s", parts)

        listings.append(make_listing(
            id=article["data-adid"],
            url=BASE + href,
            title=title,
            price=parse_number(price.string) if price else None,
            rooms=parse_number(rooms.group(1)) if rooms else None,
            # Kleinanzeigen shows "0 m²" if the seller left the field empty, "or None" turns 0 into None
            area=(parse_number(area.group(1)) or None) if area else None,
            location=location.string if location else "",
            text=" ".join(parts),
        ))
    return listings

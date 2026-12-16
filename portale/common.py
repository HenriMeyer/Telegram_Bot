"""Helpers shared by the portal parsers."""

import re


def parse_number(text):
    """German number to float: "1.234,5" -> 1234.5, None if there is no number."""
    if not text:
        return None
    match = re.search(r"\d[\d.]*(?:,\d+)?", text)
    if not match:
        return None
    return float(match.group(0).replace(".", "").replace(",", "."))


def find(pattern, parts):
    """First regex match in a list of strings, as match object or None."""
    for part in parts:
        match = re.search(pattern, part)
        if match:
            return match
    return None


def make_listing(id, url, title, price=None, price_type="unklar", rooms=None, area=None,
                 location="", text="", temporary=False):
    """One listing as a plain dict, so it can be stored as JSON.

    price_type: "kalt", "warm" or "unklar" (the portal does not say)
    temporary:  True for sublets with an end date (Zwischenmiete)
    text:       all visible text of the card, used for the scam check
    """
    return {
        "id": str(id),
        "url": url,
        "title": " ".join(title.split()),
        "price": price,
        "price_type": price_type,
        "rooms": rooms,
        "area": area,
        "location": " ".join(location.split()),
        "text": " ".join(text.split()),
        "temporary": temporary,
    }

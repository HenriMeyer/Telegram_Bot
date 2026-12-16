"""Parsers for the apartment portals.

Every portal module has:
    NAME          name shown in messages
    SEARCH_HINT   where to start a search in the browser (for setup)
    HAMBURG_URL   ready-made search URL for Hamburg
    parse(html)   returns a list of listing dicts (see make_listing)

To add a portal, write a module like the others and add it to PORTALE.
"""

from . import immowelt, kleinanzeigen, ohne_makler, wg_gesucht

PORTALE = {
    "immowelt": immowelt,
    "kleinanzeigen": kleinanzeigen,
    "wg_gesucht": wg_gesucht,
    "ohne_makler": ohne_makler,
}

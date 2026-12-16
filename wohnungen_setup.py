"""Interactive part of setup.sh: write wohnungen.toml (filter and portals).

Can be run again at any time, the current values are offered as default.
"""

import tomllib

import config
from portale import PORTALE
from wohnungen import save_settings

DEFAULT_FILTER = {
    "max_warmmiete": 1200,
    "min_zimmer": 2,
    "min_flaeche": 40,
    "nebenkosten_pro_qm": 3.0,
    "zwischenmiete": False,
    "tauschwohnung": False,
}


def ask_number(question, default, cast=float):
    while True:
        answer = input(f"{question} [{default:g}]: ").strip().replace(",", ".")
        if not answer:
            return default
        try:
            return cast(answer)
        except ValueError:
            print("Bitte eine Zahl eingeben.")


def ask_yes(question, default):
    hint = "[J/n]" if default else "[j/N]"
    answer = input(f"{question} {hint} ").strip().lower()
    return default if not answer else answer in ("j", "ja", "y", "yes")


def ask_url(portal, current):
    print(f"  Such-URL: {portal.SEARCH_HINT}")
    print("  dann die URL aus dem Browser hier einfügen.")
    while True:
        prompt = f"  URL [{current}]: " if current else "  URL: "
        answer = input(prompt).strip()
        if not answer and current:
            return current
        if answer.startswith("http"):
            return answer
        print("  Bitte eine URL einfügen, die mit http beginnt.")


def main():
    old = {}
    if config.WOHNUNGEN_FILE.exists():
        with open(config.WOHNUNGEN_FILE, "rb") as f:
            old = tomllib.load(f)
    old_filter = {**DEFAULT_FILTER, **old.get("filter", {})}
    old_portale = old.get("portale", {})

    print("Suchfilter (Enter = Wert in Klammern übernehmen)")
    filter_values = {
        "max_warmmiete": ask_number("Maximale Warmmiete in Euro", old_filter["max_warmmiete"], int),
        "min_zimmer": ask_number("Mindestens wie viele Zimmer", old_filter["min_zimmer"]),
        "min_flaeche": ask_number("Mindestens wie viele m²", old_filter["min_flaeche"], int),
        "nebenkosten_pro_qm": old_filter["nebenkosten_pro_qm"],
        "zwischenmiete": ask_yes("Auch befristete Wohnungen (Zwischenmiete)?", old_filter["zwischenmiete"]),
        "tauschwohnung": ask_yes("Auch Wohnungstausch-Angebote?", old_filter["tauschwohnung"]),
    }
    print(f"Hinweis: Bei reiner Kaltmiete wird die Warmmiete mit {old_filter['nebenkosten_pro_qm']:g} €/m² "
          "Nebenkosten geschätzt (änderbar in wohnungen.toml).")

    hamburg = not old_portale and ask_yes("\nSuchst du in Hamburg? (dann sind die Such-URLs schon fertig)", True)

    portale = {}
    for key, portal in PORTALE.items():
        current = old_portale.get(key, {})
        print(f"\n{portal.NAME}")
        aktiv = ask_yes(f"  {portal.NAME} durchsuchen?", current.get("aktiv", True))
        url = current.get("url") or (portal.HAMBURG_URL if hamburg else "")
        if aktiv and not (hamburg and not current):
            url = ask_url(portal, url)
        portale[key] = {"aktiv": aktiv, "url": url}

    save_settings({"pausiert": old.get("pausiert", False), "filter": filter_values, "portale": portale})
    print("\nOK: Einstellungen in wohnungen.toml gespeichert")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nAbgebrochen.")

# Telegram_Bot

Zwei Telegram-Bots für den Raspberry Pi:

- **News-Bot:** schickt jeden Morgen die wichtigsten Schlagzeilen von gestern, aufgeteilt nach Deutschland, EU, USA und Global.
- **Wohnungs-Bot:** durchsucht alle 10 Minuten Wohnungsportale und schickt neue Wohnungen, die zu deinem Filter passen
  (Warmmiete, Zimmer, Fläche).

Die beiden Bots sind getrennt: Jeder hat seinen eigenen Token und kann einzeln eingerichtet werden.
Die automatischen Nachrichten werden per `cron` gestartet. Dazu kommt ein kleiner Dienst (`bot_listener.py`),
der auf Befehle wie `/help` oder `/miete 1100` antwortet.

## News-Bot

```
Nachrichten vom Dienstag, 15.12.2026

Deutschland
• Bundesgerichtshof: Teilerfolg für Bund im Corona-Maskenstreit (Tagesschau)
• …
EU
• EU-Parlament stimmt ab: Mehr Zeit für den Abschied vom Verbrenner? (Tagesschau)
• …
USA / Global
• …
```

```
 alle 3 Stunden                      jeden Morgen 07:00
┌────────────┐   data/YYYY-MM-DD.json   ┌──────────────────┐
│ collect.py │ ──────────────────────> │ daily_summary.py │ ─────────> Telegram
└────────────┘                          └──────────────────┘
```

- **`collect.py`** ruft RSS-Feeds ab (Tagesschau, Spiegel, Zeit, Liste in `feeds.py`) und speichert neue Meldungen
  in einer Datei pro Tag. Weil mehrmals am Tag gesammelt wird, gehen auch bei vollen Feeds keine Meldungen verloren.
- **`daily_summary.py`** wählt pro Region die wichtigsten Meldungen von gestern aus und schickt sie.

Wie „wichtig“ ohne LLM bestimmt wird (`summarize.py`): Über wie viele andere Medien berichten ähnlich
(mindestens 2 gemeinsame Stichwörter), und wie weit oben stand die Meldung im Feed? Ähnliche Meldungen
werden nur einmal gezeigt. Meldungen aus den Global-Feeds mit z.B. „Trump“ oder „Brüssel“ im Titel
landen bei USA bzw. EU (`match` in `feeds.py`).

## Wohnungs-Bot

```
Neue Wohnung bei Immowelt
Wohnung zur Miete
790 € kalt, ca. 955 € warm
2 Zimmer, 55 m²
Rugenbarg 66, Osdorf, Hamburg (22549)
```

`wohnungen.py` läuft alle 10 Minuten, ruft pro Portal eine Suchseite ab und schickt jede **neue** Anzeige,
die zum Filter in `wohnungen.toml` passt. Beim ersten Lauf werden die vorhandenen Anzeigen nur gemerkt.

**Datenbank:** Was schon geschickt wurde, steht in `data/wohnungen.db` (SQLite, wird automatisch angelegt). So kommt
jede Anzeige genau einmal. Klappt das Senden nicht, versucht es der nächste Lauf nochmal.

| Status | Bedeutung |
|---|---|
| `sent` | geschickt, die Uhrzeit steht in `sent_at` |
| `new` | noch nicht geschickt, der nächste Lauf versucht es |
| `filtered` | passt nicht zum Filter |
| `known` | war beim ersten Lauf schon da |
| `paused` | kam während `/pause` |

| Portal | Preisangabe | Hinweis |
|---|---|---|
| Immowelt (inkl. Immonet) | Kaltmiete | viele Hausverwaltungen und Makler |
| Kleinanzeigen | unklar, ob kalt oder warm | viele Privatangebote, aber auch die meisten Betrugsfälle |
| WG-Gesucht | Gesamtmiete | viele befristete Zwischenmieten |
| ohne-makler.net | unklar | nur Privatvermieter, wenig Angebote |

**Nicht dabei:** ImmoScout24 und SAGA blockieren automatische Abfragen mit einer Bot-Sperre. Die wird bewusst nicht
umgangen. Für ImmoScout24 kann man dort selbst einen Suchauftrag per E-Mail anlegen.

**Warmmiete:** Zeigt ein Portal nur die Kaltmiete, wird die Warmmiete geschätzt:
Kaltmiete + Fläche x `nebenkosten_pro_qm` (Standard 3 €/m²). Anzeigen ohne Preis, Zimmer- oder
Flächenangabe werden nicht aussortiert, sondern mitgeschickt.

**Betrugswarnung:** Enthält eine Anzeige typische Sätze von Fake-Angeboten („Schlüssel per Post“, „Airbnb“,
„im Ausland“ …) oder ist sie auffällig günstig (unter 8 €/m² warm), steht ein Warnhinweis dabei.
Grundsätzlich gilt: Nie vor einer Besichtigung Geld überweisen.

**Fehler:** Liefert ein Portal eine Stunde lang nichts (gesperrt oder Seite umgebaut), schickt der Bot
einmal eine Warnung. Die anderen Portale laufen weiter.

**Seiten schonen:** Mehr als eine Seite pro Portal alle 10 Minuten wird nicht abgerufen. Die Nutzungsbedingungen
der Portale verbieten automatisches Auslesen meist. Der Bot ist nur für den privaten Gebrauch gedacht,
die Daten dürfen nicht weiterverbreitet werden.

## Befehle

Beide Bots zeigen ihre Befehle im „/“-Menü von Telegram an, `/help` listet sie ebenfalls auf.

| Wohnungs-Bot | | News-Bot | |
|---|---|---|---|
| `/aktuell` | alle gerade passenden Wohnungen | `/news` | Schlagzeilen von heute bisher |
| `/filter` | aktuellen Filter zeigen | `/gestern` | Rückblick von gestern nochmal |
| `/miete 1100` | max. Warmmiete ändern | `/help` | alle Befehle |
| `/zimmer 2` | Mindestzahl Zimmer ändern | | |
| `/flaeche 50` | Mindestfläche ändern | | |
| `/portale` | Portale zeigen, `/portale immowelt aus` schaltet eins ab | | |
| `/status` | letzter Lauf und Fehler je Portal | | |
| `/pause`, `/weiter` | Benachrichtigungen pausieren und wieder einschalten | | |
| `/help` | alle Befehle | | |

- Die Bots antworten nur im eingerichteten Chat, Nachrichten von anderen werden ignoriert.
- Änderungen per Befehl werden in `wohnungen.toml` gespeichert und gelten sofort auch für den Cron-Job.
- Während `/pause` sucht der Bot weiter und merkt sich die Anzeigen. Nach `/weiter` kommen also keine alten Anzeigen hinterher.

Der Dienst heißt `telegram-bot` und läuft als systemd-Benutzerdienst (ca. 35 MB RAM):

```bash
systemctl --user status telegram-bot     # läuft er?
systemctl --user restart telegram-bot    # neu starten, z.B. nach Änderungen am Code
tail -f logs/bot_listener.log            # was passiert gerade?
```

Damit er auch nach dem Ausloggen und nach einem Neustart läuft, braucht es einmalig
`sudo loginctl enable-linger $USER`. `setup.sh` fragt danach.

## Projektstruktur

```
Telegram_Bot/
├── setup.sh               # Einrichtung: venv, beide Bots, Suchfilter, cron
├── setup_bot.py           # Bot-Token und Chat-ID abfragen (news oder wohnung)
├── wohnungen_setup.py     # Suchfilter und Portale abfragen → wohnungen.toml
│
├── collect.py             # News: Feeds abrufen → data/
├── daily_summary.py       # News: gestern auswählen → Telegram
├── summarize.py           # News: Schlagzeilen bewerten, Nachricht bauen
├── feeds.py               # News: RSS-Feeds pro Region
│
├── wohnungen.py           # Wohnungen: Portale prüfen → Telegram
├── portale/               # Wohnungen: ein Parser pro Portal
├── wohnungen.example.toml # Vorlage für wohnungen.toml
│
├── datenbank.py           # Wohnungen: merkt sich, was schon geschickt wurde (SQLite)
├── bot_listener.py        # Dienst: beantwortet Befehle beider Bots
├── telegram.py            # Nachrichten an Telegram schicken
├── config.py              # liest .env
├── requirements.txt
├── .env.example           # Vorlage für .env
├── data/                  # gesammelte Meldungen, gesehene Wohnungen (nicht im Git)
└── logs/                  # Ausgaben der Cron-Jobs (nicht im Git)
```

## Einrichten auf dem eigenen Pi

```bash
git clone git@github.com:HenriMeyer/Telegram_Bot.git
cd Telegram_Bot
./setup.sh
```

`setup.sh` führt Schritt für Schritt durch. Jeder Schritt kann übersprungen werden:

1. **Python-Umgebung:** legt `.venv` an und installiert die Pakete.
2. **News-Bot:** erklärt, wie man bei [@BotFather](https://t.me/BotFather) einen Bot anlegt (`/newbot`),
   und prüft den Token. Danach schickst du dem Bot „hallo“, und die Chat-ID wird automatisch ausgelesen.
3. **Wohnungs-Bot:** dasselbe für den zweiten Bot. Den Token des News-Bots lehnt das Skript hier ab.
   Danach fragt es die Suchfilter ab: maximale Warmmiete, Zimmer, Fläche, Zwischenmiete ja/nein,
   Tauschwohnungen ja/nein, und welche Portale durchsucht werden sollen. Für Hamburg sind die Such-URLs
   schon fertig, für andere Städte erklärt das Skript, wo man die URL herbekommt.
4. **Cron-Jobs:** trägt die Jobs für die eingerichteten Bots ein, aber nur nach Rückfrage.
   Andere Einträge in der crontab bleiben unverändert.
5. **Befehle:** richtet den Dienst `telegram-bot` ein, der auf `/help` usw. antwortet, und fragt nach `enable-linger`.
6. **Erster Test:** schickt auf Wunsch die News von heute und merkt sich die aktuellen Wohnungsanzeigen.

Das Skript kann man gefahrlos mehrmals ausführen, z.B. um den Suchfilter zu ändern. Vorhandene Werte
werden jeweils als Vorschlag angeboten. Den Filter kann man auch direkt in `wohnungen.toml` ändern,
der nächste Lauf liest die Datei neu.

**Zeitzone:** Cron startet nach der Systemzeit des Pi. Steht sie nicht auf deutscher Zeit, kommt die
News-Nachricht zur falschen Uhrzeit. Ändern mit `sudo timedatectl set-timezone Europe/Berlin`.

### Von Hand testen

```bash
.venv/bin/python collect.py                            # Feeds jetzt abrufen
.venv/bin/python daily_summary.py --today --dry-run    # News von heute nur anzeigen
.venv/bin/python daily_summary.py --today              # ... und schicken
.venv/bin/python wohnungen.py --dry-run                # alle aktuellen passenden Wohnungen anzeigen, nichts schicken
.venv/bin/python wohnungen.py                          # wie der Cron-Job
```

Die Ausgaben stehen in `logs/collect.log`, `logs/summary.log`, `logs/wohnungen.log` und `logs/bot_listener.log`.

### `.env`

```
TELEGRAM_TOKEN=123456:ABC...          # News-Bot, von @BotFather
TELEGRAM_CHAT_ID=123456789            # ermittelt setup.sh
WOHNUNG_TELEGRAM_TOKEN=654321:XYZ...  # Wohnungs-Bot, ein zweiter Bot
WOHNUNG_TELEGRAM_CHAT_ID=123456789    # ermittelt setup.sh
HEADLINES_PER_REGION=5
TIMEZONE=Europe/Berlin
```

Jeder hat seine **eigenen Bots**. `.env` und `wohnungen.toml` werden nie committet.

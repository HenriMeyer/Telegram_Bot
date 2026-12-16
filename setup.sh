#!/usr/bin/env bash
# Einrichtung von News-Bot und Wohnungs-Bot. Kann gefahrlos mehrmals ausgeführt werden.
set -euo pipefail

cd "$(dirname "$0")"
DIR="$(pwd)"
PY="$DIR/.venv/bin/python"

step() { echo; echo "=== $1 ==="; }
ask_yes() {
    local answer
    read -r -p "$1 [J/n] " answer
    [[ -z "$answer" || "$answer" =~ ^[JjYy] ]]
}
# true if KEY has a value in .env
has_env() { [ -f .env ] && grep -q "^$1=..*" .env; }

SERVICE="telegram-bot"
SERVICE_FILE="$HOME/.config/systemd/user/$SERVICE.service"

# 1) Python-Umgebung
step "1/6 Python-Umgebung"
if [ ! -x "$PY" ]; then
    if ! python3 -m venv .venv; then
        echo "venv konnte nicht angelegt werden. Bitte installieren mit:"
        echo "    sudo apt install python3-venv"
        exit 1
    fi
fi
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r requirements.txt
mkdir -p data logs
echo "OK: .venv bereit"

# Der Befehls-Dienst darf nicht gleichzeitig mit setup_bot.py Nachrichten abholen
systemctl --user stop "$SERVICE" 2>/dev/null || true

# 2) News-Bot
step "2/6 News-Bot (tägliche Schlagzeilen)"
if ask_yes "News-Bot einrichten oder prüfen?"; then
    "$PY" setup_bot.py news
else
    echo "Übersprungen."
fi

# 3) Wohnungs-Bot und Suchfilter
step "3/6 Wohnungs-Bot (neue Wohnungsanzeigen)"
if ask_yes "Wohnungs-Bot einrichten oder prüfen? Das ist ein zweiter, eigener Bot."; then
    "$PY" setup_bot.py wohnung
    echo
    "$PY" wohnungen_setup.py
else
    echo "Übersprungen."
fi

# 4) Cron-Jobs
step "4/6 Automatisch starten (cron)"
TZ_SYSTEM="$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo unbekannt)"
if [ "$TZ_SYSTEM" != "Europe/Berlin" ]; then
    echo "Hinweis: Die Systemzeit des Pi steht auf '$TZ_SYSTEM'. Cron startet nach dieser Zeit."
    echo "Für deutsche Zeit:  sudo timedatectl set-timezone Europe/Berlin"
fi

# Jede Zeile bekommt diese Markierung, damit nur unsere eigenen Einträge ersetzt werden
MARK="# telegram_bot:$DIR"
CRON_LINES=()
if has_env TELEGRAM_TOKEN && has_env TELEGRAM_CHAT_ID; then
    echo "News-Bot: alle 3 Stunden Nachrichten sammeln, jeden Morgen um 7:00 die Zusammenfassung schicken"
    CRON_LINES+=("0 */3 * * * cd '$DIR' && .venv/bin/python collect.py >> logs/collect.log 2>&1 $MARK")
    CRON_LINES+=("0 7 * * * cd '$DIR' && .venv/bin/python daily_summary.py >> logs/summary.log 2>&1 $MARK")
fi
if has_env WOHNUNG_TELEGRAM_TOKEN && has_env WOHNUNG_TELEGRAM_CHAT_ID && [ -f wohnungen.toml ]; then
    echo "Wohnungs-Bot: alle 10 Minuten nach neuen Wohnungen suchen"
    CRON_LINES+=("*/10 * * * * cd '$DIR' && .venv/bin/python wohnungen.py >> logs/wohnungen.log 2>&1 $MARK")
fi

if [ ${#CRON_LINES[@]} -eq 0 ]; then
    echo "Noch kein Bot eingerichtet, es werden keine Cron-Jobs eingetragen."
else
    echo "Diese Einträge kommen in deine crontab:"
    printf '  %s\n' "${CRON_LINES[@]}"
    if ask_yes "Eintragen?"; then
        CURRENT="$(crontab -l 2>/dev/null || true)"
        {
            printf '%s\n' "$CURRENT" | grep -vF "$MARK" | sed '/./,$!d' || true
            printf '%s\n' "${CRON_LINES[@]}"
        } | crontab -
        echo "OK: Cron-Jobs eingetragen (andere Einträge bleiben unverändert)"
    else
        echo "Übersprungen. Du kannst ./setup.sh später nochmal starten."
    fi
fi

# 5) Dienst für Befehle wie /help
step "5/6 Befehle (/help, /filter, /miete ...)"
if ! has_env TELEGRAM_TOKEN && ! has_env WOHNUNG_TELEGRAM_TOKEN; then
    echo "Noch kein Bot eingerichtet, übersprungen."
elif ask_yes "Dienst einrichten, damit die Bots auf Befehle antworten? (läuft dauerhaft, ca. 25 MB RAM)"; then
    mkdir -p "$(dirname "$SERVICE_FILE")"
    cat > "$SERVICE_FILE" <<UNIT
[Unit]
Description=Telegram_Bot: Befehle für News- und Wohnungs-Bot
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=$DIR
ExecStart=$PY -u bot_listener.py
Restart=always
RestartSec=10
StandardOutput=append:$DIR/logs/bot_listener.log
StandardError=inherit

[Install]
WantedBy=default.target
UNIT
    if systemctl --user daemon-reload && systemctl --user enable "$SERVICE" >/dev/null 2>&1 \
            && systemctl --user restart "$SERVICE"; then
        echo "OK: Dienst '$SERVICE' läuft"
        echo "    Status:  systemctl --user status $SERVICE"
        echo "    Log:     tail -f $DIR/logs/bot_listener.log"
    else
        echo "Dienst konnte nicht gestartet werden. Von Hand testen mit:  $PY bot_listener.py"
    fi
    # Ohne "linger" laufen Benutzer-Dienste nur, solange man eingeloggt ist
    if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
        echo "Damit der Dienst auch nach dem Ausloggen und nach einem Neustart läuft, braucht es einmalig sudo:"
        echo "    sudo loginctl enable-linger $USER"
        if ask_yes "Jetzt ausführen?"; then
            sudo loginctl enable-linger "$USER" && echo "OK: linger aktiviert"
        fi
    fi
else
    echo "Übersprungen. Die automatischen Nachrichten kommen trotzdem."
fi

# 6) Erster Lauf
step "6/6 Erster Test"
if has_env TELEGRAM_TOKEN; then
    "$PY" collect.py
    if ask_yes "Jetzt eine Beispiel-Zusammenfassung der Nachrichten von heute schicken?"; then
        "$PY" daily_summary.py --today
    fi
fi
if has_env WOHNUNG_TELEGRAM_TOKEN && [ -f wohnungen.toml ]; then
    echo "Wohnungssuche: Beim ersten Lauf werden die vorhandenen Anzeigen nur gemerkt,"
    echo "danach kommen nur neue, passende Wohnungen."
    "$PY" wohnungen.py
fi

echo
echo "Fertig! Logs findest du in $DIR/logs/"
echo "Suchfilter ändern: ./setup.sh nochmal starten oder wohnungen.toml bearbeiten."

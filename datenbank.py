"""Small SQLite database (data/wohnungen.db) of the apartment bot, remembers what was already sent.

listings  one row per apartment listing, status: new (sending failed, try again), sent, known
          (already online on the first run), filtered (does not match), paused (found during /pause)
portals   last run and errors per portal, for /status

Have a look with:  sqlite3 data/wohnungen.db "SELECT status, count(*) FROM listings GROUP BY status"
"""

import sqlite3
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    portal    TEXT NOT NULL,
    id        TEXT NOT NULL,
    title     TEXT NOT NULL,
    url       TEXT NOT NULL,
    status    TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    sent_at   TEXT,
    PRIMARY KEY (portal, id)
);
CREATE TABLE IF NOT EXISTS portals (
    portal     TEXT PRIMARY KEY,
    last_run   TEXT NOT NULL,
    fails      INTEGER NOT NULL,
    last_error TEXT NOT NULL
);
"""


@contextmanager
def connect():
    """Open the database, commit at the end or roll back on errors."""
    config.DATA_DIR.mkdir(exist_ok=True)
    # the cron job and the listener may use it at the same moment, so wait for each other
    db = sqlite3.connect(config.DB_FILE, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()

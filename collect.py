"""Fetch all RSS feeds and store new items in data/YYYY-MM-DD.json.

Items are stored by the day they were published, so an article from
yesterday evening that is fetched after midnight still ends up in
yesterday's file. Run this several times a day (cron, every 3 hours).
"""

import calendar
import html
import json
import os
import re
from datetime import date, datetime, timedelta

import feedparser
import requests

import config
from feeds import REGIONS

# items older than this are ignored (some feeds keep pinned articles for months)
MAX_AGE_DAYS = 2


def fetch_feed(url):
    """Download a feed and return its entries, an empty list on errors."""
    try:
        res = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (Telegram_Bot)"})
        res.raise_for_status()
    except requests.RequestException as e:
        print(f"  Fehler bei {url}: {e}")
        return []
    return feedparser.parse(res.content).entries


def published_at(entry, now):
    """Publication time of an entry in the configured timezone, now if unknown."""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return now
    # feedparser gives the time as UTC struct_time
    return datetime.fromtimestamp(calendar.timegm(parsed), config.TIMEZONE)


def clean_text(text):
    """Strip HTML tags and entities from a feed summary."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def load_day(day):
    path = config.DATA_DIR / f"{day.isoformat()}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return []


def save_day(day, items):
    path = config.DATA_DIR / f"{day.isoformat()}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)  # write the whole file or nothing


def delete_old_files(today):
    for path in config.DATA_DIR.glob("*.json"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if (today - day).days > config.KEEP_DAYS:
            path.unlink()


def main():
    config.DATA_DIR.mkdir(exist_ok=True)
    now = datetime.now(config.TIMEZONE)
    oldest = now.date() - timedelta(days=MAX_AGE_DAYS)

    days = {}  # date -> items of that day
    new_count = 0

    for region, info in REGIONS.items():
        for source, url in info["feeds"]:
            entries = fetch_feed(url)
            for pos, entry in enumerate(entries):
                link = entry.get("link")
                title = entry.get("title", "").strip()
                if not link or not title:
                    continue

                published = published_at(entry, now)
                day = published.date()
                if day < oldest:
                    continue

                if day not in days:
                    days[day] = {item["link"]: item for item in load_day(day)}
                items = days[day]

                # position in the feed, 0 = top; editors put important stories first
                rank = pos / max(len(entries), 1)
                if link in items:
                    items[link]["rank"] = min(items[link]["rank"], rank)
                    continue

                items[link] = {
                    "region": region,
                    "source": source,
                    "title": title,
                    "summary": clean_text(entry.get("summary"))[:300],
                    "link": link,
                    "published": published.isoformat(timespec="minutes"),
                    "rank": round(rank, 3),
                }
                new_count += 1

    for day, items in days.items():
        save_day(day, list(items.values()))

    delete_old_files(now.date())
    print(f"{now:%Y-%m-%d %H:%M} {new_count} neue Meldungen gespeichert")


if __name__ == "__main__":
    main()

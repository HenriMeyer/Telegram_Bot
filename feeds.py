"""RSS feeds per region.

To add a source, put a (name, url) pair into the "feeds" list of a region.
The name is shown in the message and is used to see how many outlets
report the same story, so use the same name for all feeds of one outlet.

"match" is optional: headlines from the Global feeds whose title matches
this pattern are shown under that region instead (e.g. "G20-Gipfel in den USA").
"""

REGIONS = {
    "de": {
        "title": "Deutschland",
        "feeds": [
            ("Tagesschau", "https://www.tagesschau.de/inland/index~rss2.xml"),
            ("Spiegel", "https://www.spiegel.de/politik/deutschland/index.rss"),
            ("Zeit", "https://newsfeed.zeit.de/politik/deutschland/index"),
        ],
    },
    "eu": {
        "title": "EU",
        "match": r"\b(EU|EU-\w+|Brüssel|Europ\w*|Von der Leyen)\b",
        "feeds": [
            ("Tagesschau", "https://www.tagesschau.de/ausland/europa/index~rss2.xml"),
        ],
    },
    "us": {
        "title": "USA",
        "match": r"\b(USA|US-\w+|Trump\w*|Washington|Weiße[ns]? Haus\w*|Vance|Rubio|Pentagon|ICE|Republikaner\w*)\b",
        "feeds": [
            ("Tagesschau", "https://www.tagesschau.de/ausland/amerika/index~rss2.xml"),
        ],
    },
    "world": {
        "title": "Global",
        "feeds": [
            ("Tagesschau", "https://www.tagesschau.de/ausland/index~rss2.xml"),
            ("Spiegel", "https://www.spiegel.de/ausland/index.rss"),
            ("Zeit", "https://newsfeed.zeit.de/politik/ausland/index"),
        ],
    },
}

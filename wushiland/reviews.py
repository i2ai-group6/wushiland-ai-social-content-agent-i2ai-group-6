"""Staff records of videos they have watched.

A trend's filming format counts as confirmed only when staff saw the same
format in at least three of its videos.
"""
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

FORMATS = ("routine", "pour", "choice", "pov", "checklist", "other")
NEEDED = 3


def reviews_path():
    default = Path(__file__).resolve().parent.parent / "runtime" / "video_reviews.json"
    return Path(os.getenv("WUSHILAND_REVIEWS", str(default)))


def load_reviews():
    try:
        data = json.loads(reviews_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Without a readable record, nothing counts as reviewed.
        return {}
    return data if isinstance(data, dict) else {}


def add_review(url, observed_format, reviewer):
    if observed_format not in FORMATS:
        raise ValueError("Choose one of the listed formats.")
    if not str(reviewer).strip():
        raise ValueError("Enter the name of the person who watched the video.")
    data = load_reviews()
    data[url] = {"format": observed_format, "reviewer": str(reviewer).strip()[:80],
                 "reviewed_at": datetime.now(timezone.utc).isoformat()}
    path = reviews_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)


def reviewed_format(data, urls):
    """The format staff saw in at least three of these videos, or None."""
    seen = Counter(data[url].get("format") for url in urls
                   if url in data and isinstance(data[url], dict))
    for name, times in seen.most_common():
        if times >= NEEDED and name != "other":
            return name
    return None

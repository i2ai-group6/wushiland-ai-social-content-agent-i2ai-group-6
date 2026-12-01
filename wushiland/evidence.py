"""Small checks shared by the saved evidence loaders."""
import re
from datetime import datetime
from urllib.parse import urlsplit


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Missing export timestamp.")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Expected a timestamp with timezone.")
    return parsed


def public_video(url):
    if not isinstance(url, str):
        return False
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc in
            {"www.tiktok.com", "www.instagram.com", "tiktok.com", "instagram.com"}
            and not parsed.query and not parsed.fragment
            and ("/video/" in parsed.path or parsed.path.startswith("/reel/")))


# Tags added to reach viewers, or found on nearly every tea video. They never name a topic.
GENERAL_TAGS = {
    "boba", "bubbletea", "milktea", "bubble", "tea", "drink", "drinks",
    "food", "foodie", "foodtok", "tiktokfood", "vlog", "challenge", "relatable", "rant", "yapping", "son",
    "blackfriday", "creatorsearchinsights", "dontletthisflop", "blowthisup", "explore", "tiktok", "tiktoktrend",
    "trend", "capcut", "xyzbca", "video", "fy", "4u", "meme", "memes", "funny", "humor", "music", "dance",
    "dances", "global", "party"}
# Spellings such as fyp, fyppp, foryoupage, viralvideo and trending.
REACH_TAG = re.compile(r"(fy+p+|foryou|viral|trending)\w*")


def general_tag(tag):
    tag = str(tag).lower()
    return tag in GENERAL_TAGS or REACH_TAG.fullmatch(tag) is not None

"""Small checks shared by the saved evidence loaders."""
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

"""Collect recent TikTok videos and Instagram reels through Apify.

Show the plan and its estimated cost:   python -m wushiland.ingest.apify
Actually collect (spends Apify credit): python -m wushiland.ingest.apify --confirm
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://api.apify.com/v2"
# Kinds of drink on the menu. Five terms of 9 results keep the volume at 45 for each platform.
DEFAULT_TAGS = ("bubbletea", "milktea", "fruittea", "matcha", "yakult")
DEFAULT_PER_TAG = 9
# These appear on nearly every tea video, so they never name a topic. Drink terms can.
GENERAL_TAGS = {"boba", "bubbletea", "milktea"}
DEFAULT_MONTHLY_CAP = 5.00
# Instagram hashtag results are not sorted by date, so older reels are kept as inspiration.
# The trend loader still blocks anything older than seven days from counting as current.
WINDOW_DAYS = {"tiktok": 7, "instagram": 30}
MAX_SECONDS = 180

# Free plan list prices in US dollars, used for estimates only.
# "cap" is the most Apify may charge for one run. TikTok requires at least 0.50.
PLATFORMS = {
    # A result, plus the date filter, the US location and the sort order.
    "tiktok": {"actor": "clockworks~tiktok-scraper", "per_item": 0.0037 + 0.0013 * 3, "start": 0.006, "cap": 0.50},
    "instagram": {"actor": "apify~instagram-hashtag-scraper", "per_item": 0.0026, "start": 0.0, "cap": 0.20},
}


# Tags that appear on all kinds of video, so they never name a topic.
GENERIC = {"fyp", "foryou", "foryoupage", "viral", "trending", "trend", "tiktok", "xyzbca", "capcut", "video", "fy",
           "fyp\u30b7", "meme", "memes", "funny", "humor", "music", "dance", "dances", "global", "4u", "party",
           "tiktoktrend"}


def date(value):
    """A time with a timezone, in UTC, or None."""
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else None


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def number(value):
    """A finite number of zero or more, or None."""
    if isinstance(value, bool):
        return None
    try:
        result = float(str(value).replace(",", ""))
    except (ValueError, TypeError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


class ApifyError(ValueError):
    """Collection failed. Saved data is left untouched."""


def actor_input(platform, tags, per_tag):
    if platform == "instagram":
        return {"hashtags": list(tags), "resultsType": "reels", "resultsLimit": per_tag}
    # Paid extras such as downloads, transcripts and comments stay off.
    return {"searchQueries": list(tags), "searchSection": "/video", "videoSearchDateFilter": "PAST_WEEK",
            "videoSearchSorting": "MOST_LIKED",
            "resultsPerPage": per_tag, "shouldDownloadVideos": False, "shouldDownloadCovers": False,
            "shouldDownloadSlideshowImages": False, "shouldDownloadAvatars": False,
            "shouldDownloadMusicCovers": False, "downloadSubtitlesOptions": "NEVER_DOWNLOAD_SUBTITLES",
            "commentsPerPost": 0, "maxFollowersPerProfile": 0, "maxFollowingPerProfile": 0,
            "aiVideoDescription": False, "aiVideoSummary": False,
            # Search from the United States, so results are ones viewers there are shown.
            "proxyCountryCode": "US"}


def estimate(platform, items):
    settings = PLATFORMS[platform]
    return settings["start"] + settings["per_item"] * items


def monthly_cap():
    try:
        cap = float(os.getenv("WUSHILAND_APIFY_MONTHLY_CAP_USD", str(DEFAULT_MONTHLY_CAP)))
    except ValueError:
        raise ApifyError("WUSHILAND_APIFY_MONTHLY_CAP_USD must be a number.") from None
    if not 0 <= cap < float("inf"):
        raise ApifyError("WUSHILAND_APIFY_MONTHLY_CAP_USD must be zero or more.")
    return cap


def read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # A damaged record must not reset the cap or start a second paid run.
        raise ApifyError(f"{path.name} is unreadable. Check it before collecting again.") from None


class Client:
    def __init__(self, token):
        if not token or not token.strip():
            raise ApifyError("APIFY_TOKEN is missing.")
        self.token = token.strip()

    def request(self, method, path, params=None, body=None):
        url = BASE + path + ("?" + urlencode(params) if params else "")
        data = None if body is None else json.dumps(body).encode("utf-8")
        # The token travels in a header so it never appears in an address.
        request = Request(url, data=data, method=method,
                          headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=90) as response:
                return json.load(response)
        except HTTPError as error:
            try:
                detail = str(json.load(error)["error"]["message"]).replace(self.token, "[redacted]")[:300]
            except (ValueError, KeyError, TypeError, AttributeError):
                detail = "No error detail returned."
            failure = ApifyError(f"Apify HTTP {error.code}: {detail}")
            failure.http_status = error.code
            raise failure from None
        except (URLError, TimeoutError, ValueError):
            # A POST is never retried: the run may already have started.
            raise ApifyError("Apify connection failed. Check the Apify console before trying again.") from None


def collect_rows(client, platform, tags, per_tag, state_folder, name=None):
    """Start one run, or resume the one already started, and return its rows."""
    settings = PLATFORMS[platform]
    pending_path = state_folder / f"pending-{name or platform}.json"
    pending = read_json(pending_path, None)
    if pending is None:
        ledger_path = state_folder / "spend.json"
        ledger = read_json(ledger_path, {})
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        spent = ledger.get(month, 0.0)
        # Reserve the full run limit, because that is the most it could cost.
        if spent + settings["cap"] > monthly_cap():
            raise ApifyError(f"Apify cap reached: ${spent:.2f} of ${monthly_cap():.2f} used. No run was started.")
        params = {"maxTotalChargeUsd": settings["cap"], "timeout": 600}
        # Count the cost before the request. If the outcome is unclear, it stays counted.
        ledger[month] = spent + settings["cap"]
        save(ledger_path, ledger)
        try:
            reply = client.request("POST", f"/actors/{settings['actor']}/runs", params,
                                   actor_input(platform, tags, per_tag))
        except ApifyError as error:
            if 400 <= getattr(error, "http_status", 0) < 500:
                # The request was refused, so nothing was started.
                ledger[month] = spent
                save(ledger_path, ledger)
            raise
        run = reply.get("data") or {}
        if not re.fullmatch(r"[A-Za-z0-9]+", str(run.get("id", ""))):
            raise ApifyError("Apify did not return a run ID. Check the Apify console.")
        pending = {"run_id": run["id"], "month": month, "reserved": settings["cap"]}
        save(pending_path, pending)

    run = {}
    # Each request waits up to 60 seconds for the run to finish.
    for _ in range(12):
        run = client.request("GET", f"/actor-runs/{pending['run_id']}", {"waitForFinish": 60}).get("data") or {}
        if run.get("status") not in ("READY", "RUNNING", "TIMING-OUT", "ABORTING"):
            break
    status = run.get("status")
    if status in ("READY", "RUNNING", "TIMING-OUT", "ABORTING"):
        raise ApifyError("The Apify run is still working. Run this command again to resume it.")
    if status != "SUCCEEDED":
        charged = number(run.get("usageTotalUsd"))
        if charged is not None:
            settle(state_folder, pending, min(charged, pending["reserved"]))
        pending_path.unlink()
        message = str(run.get("statusMessage") or "no message")[:300]
        raise ApifyError(f"The Apify run {pending['run_id']} ended as {status}: {message}")
    dataset = str(run.get("defaultDatasetId", ""))
    if not re.fullmatch(r"[A-Za-z0-9]+", dataset):
        raise ApifyError("The Apify run has no dataset.")
    limit = len(tags) * per_tag
    rows = client.request("GET", f"/datasets/{dataset}/items", {"format": "json", "clean": 1, "limit": limit})
    if not isinstance(rows, list):
        raise ApifyError("Apify returned an unexpected dataset.")
    # Replace the reserved amount with an estimate based on what came back.
    settle(state_folder, pending, min(estimate(platform, len(rows)), pending["reserved"]))
    pending_path.unlink()
    return rows


def settle(state_folder, pending, actual):
    """Swap a run's reserved amount for what it cost."""
    ledger_path = state_folder / "spend.json"
    ledger = read_json(ledger_path, {})
    month = pending["month"]
    ledger[month] = max(0.0, ledger.get(month, 0.0) - pending["reserved"] + actual)
    save(ledger_path, ledger)


def field(row, dotted):
    """Read a value from nested objects, or from a flat key with dots."""
    if dotted in row:
        return row[dotted]
    value = row
    for part in dotted.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def count(value):
    # Instagram uses -1 for a hidden count, which becomes unknown.
    return number(value)


def normalize_row(platform, row, observed):
    """One evidence record, or None if the row is not a usable recent short video."""
    if not isinstance(row, dict) or row.get("error") or row.get("errorCode"):
        return None
    if platform == "tiktok":
        if row.get("isAd") or row.get("isSponsored") or row.get("isSlideshow"):
            return None
        match = re.fullmatch(r"https://(?:www\.)?tiktok\.com/(@[\w.\-]+)/video/(\d+)/?(?:\?.*)?",
                             str(row.get("webVideoUrl", "")))
        if not match:
            return None
        url = f"https://www.tiktok.com/{match.group(1)}/video/{match.group(2)}/"
        published = date(row.get("createTimeISO"))
        creator = field(row, "authorMeta.name")
        duration = number(field(row, "videoMeta.duration"))
        caption = str(row.get("text") or "")
        metrics = {"plays": count(row.get("playCount")), "likes": count(row.get("diggCount")),
                   "comments": count(row.get("commentCount")), "shares": count(row.get("shareCount")),
                   "saves": count(row.get("collectCount"))}
        music = field(row, "musicMeta.musicId")
        language, country = row.get("textLanguage"), row.get("locationCreated")
    else:
        code = str(row.get("shortCode", ""))
        if row.get("productType") != "clips" or not re.fullmatch(r"[\w\-]+", code):
            return None
        url = f"https://www.instagram.com/reel/{code}/"
        published = date(row.get("timestamp"))
        creator = row.get("ownerUsername")
        duration = number(row.get("videoDuration"))
        caption = str(row.get("caption") or "")
        metrics = {"plays": count(row.get("videoPlayCount")), "likes": count(row.get("likesCount")),
                   "comments": count(row.get("commentsCount")), "shares": count(row.get("sharesCount"))}
        music = None
        # The Instagram tool reports neither.
        language, country = None, None
    if not creator or published is None:
        return None
    # Instagram often omits the length of a reel. It stays unknown.
    if duration is None and platform == "tiktok":
        return None
    if duration is not None and not 0 < duration <= MAX_SECONDS:
        return None
    if not observed - timedelta(days=WINDOW_DAYS[platform]) <= published <= observed:
        return None
    tags = {tag.lower() for tag in re.findall(r"#(\w+)", caption)}
    return {"platform": platform, "provider": "apify", "is_fixture": False, "source_url": url,
            "creator": str(creator), "title": caption[:100] or "Short video", "description": caption,
            "published_at": published.isoformat(), "observed_at": observed.isoformat(),
            "duration_seconds": duration, "metrics": metrics, "hashtags": sorted(tags),
            "music_id": str(music) if music else None,
            "language": str(language)[:10] if language else None,
            "country": str(country)[:5] if country else None}


def build_candidates(evidence):
    """Group videos by shared hashtag or sound, separately for each platform."""
    groups = {}
    for video in evidence:
        for tag in video["hashtags"]:
            if tag not in GENERIC and re.fullmatch(r"\w{2,80}", tag):
                groups.setdefault((video["platform"], "hashtag", tag), []).append(video)
        if video["music_id"]:
            groups.setdefault((video["platform"], "audio_id", video["music_id"]), []).append(video)
    candidates = []
    for (platform, kind, label), videos in groups.items():
        # General tea tags appear on nearly everything, so they say nothing about a trend.
        if len(videos) < 2 or kind == "hashtag" and label in GENERAL_TAGS:
            continue
        creators = len({video["creator"].lower() for video in videos})
        plays = [video["metrics"]["plays"] for video in videos if video["metrics"]["plays"] is not None]
        supported = (len(videos) >= 3 and creators >= 3
                     and sum(value >= 10000 for value in plays) >= 2 and sum(plays) >= 100000)
        videos = sorted(videos, key=lambda video: video["metrics"]["plays"] or 0, reverse=True)
        candidates.append({
            "id": hashlib.sha256(f"{platform}|{kind}|{label}".encode()).hexdigest()[:16],
            "platform": platform, "kind": kind, "label": label,
            "evidence_status": "recent_multi_creator_candidate" if supported else "watchlist_insufficient_evidence",
            "distinct_creators": creators, "total_sample_plays": sum(plays) if plays else None,
            "evidence_urls": [video["source_url"] for video in videos],
            "content_format": None, "content_format_requires_video_review": True,
            "platform_wide_trend_verified": False, "growth_verified_in_sample": False,
            "commercial_audio_rights": "not_verified"})
    candidates.sort(key=lambda item: (item["evidence_status"] == "recent_multi_creator_candidate",
                                      item["distinct_creators"], item["total_sample_plays"] or 0), reverse=True)
    return candidates


def earlier_videos(runtime, now):
    """Recent videos from the last Apify snapshot, with their original observation dates."""
    snapshots = sorted(Path(runtime).glob("capture-apify-*/trends.json"))
    if not snapshots:
        return {}
    kept = {}
    for video in read_json(snapshots[-1], {}).get("evidence", []):
        # TikTok records without a language field came from searches that were not run from the US.
        if video["platform"] == "tiktok" and "language" not in video:
            continue
        published = date(video.get("published_at"))
        if published and now - timedelta(days=WINDOW_DAYS[video["platform"]]) <= published:
            kept[video["source_url"]] = video
    return kept


def video_available(url):
    """True or False from the public video page, or None when it cannot be told."""
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US"})
    try:
        with urlopen(request, timeout=15) as response:
            page = response.read(2_000_000).decode("utf-8", "replace")
    except (HTTPError, URLError, TimeoutError, OSError):
        return None
    status = re.search(r'"webapp\.video-detail":\{.*?"statusCode":(\d+)', page)
    return None if status is None else status.group(1) == "0"


def drop_unavailable(evidence):
    """Remove TikTok videos that are gone. Return how many were removed and left unchecked."""
    removed = unchecked = 0
    for url, video in list(evidence.items()):
        if video["platform"] != "tiktok":
            continue
        # Stop asking if the site is not answering this computer.
        result = None if unchecked >= 8 and removed == 0 else video_available(url)
        if result is False:
            del evidence[url]
            removed += 1
        elif result is None:
            unchecked += 1
    return removed, unchecked


def collect(runtime, tags=DEFAULT_TAGS, per_tag=DEFAULT_PER_TAG, platforms=tuple(PLATFORMS), client=None):
    """Collect, save a snapshot and return (folder, bundle, problems)."""
    runtime = Path(runtime)
    client = client or Client(os.getenv("APIFY_TOKEN"))
    state = runtime / "apify"
    observed = datetime.now(timezone.utc)
    # A new collection adds to recent results, so one search never hides another.
    evidence = earlier_videos(runtime, observed)
    new_videos = 0
    problems = []
    # The TikTok tool returned results for only one term when given several,
    # so each TikTok term gets its own run. Instagram takes them together.
    batches = [(platform, [term], f"{platform}-{term}") for platform in platforms if platform == "tiktok"
               for term in tags]
    batches += [(platform, list(tags), platform) for platform in platforms if platform != "tiktok"]
    for platform, terms, name in batches:
        try:
            rows = collect_rows(client, platform, terms, per_tag, state, name)
        except ApifyError as error:
            # One run failing must not lose the others.
            problems.append(f"{name}: {error}")
            continue
        save(state / f"raw-{name}.json", rows)
        usable = 0
        for row in rows:
            video = normalize_row(platform, row, observed)
            if video:
                evidence[video["source_url"]] = video
                usable += 1
        new_videos += usable
        if not usable:
            problems.append(f"{name}: {len(rows)} rows returned, none usable.")
    if not new_videos:
        raise ApifyError("No usable videos were collected. " + " ".join(problems))
    removed, unchecked = drop_unavailable(evidence)
    if unchecked:
        problems.append(f"Could not confirm that {unchecked} TikTok videos are still available.")
    videos = list(evidence.values())
    bundle = {"mode": "live", "generated_at": observed.isoformat(), "source_kind": "apify",
              "discovery_method": "Apify search of a few tea-related terms on TikTok and Instagram",
              "sampling_limitations": ["A small search sample, not a trending chart.",
                                       "Includes recent videos from earlier searches.",
                                       "TikTok searches run from the US. Videos can still come from other countries or languages.",
                                       f"{removed} unavailable videos removed. Instagram availability is not checked."],
              "evidence": videos, "candidates": build_candidates(videos),
              "collection_problems": problems}
    folder = runtime / ("capture-apify-" + observed.strftime("%Y%m%dT%H%M%SZ"))
    save(folder / "trends.json", bundle)
    # The local app reads this pointer to reuse the newest collection.
    save(runtime / "latest.json", {"capture_dir": str(folder.resolve())})
    return folder, bundle, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", action="store_true", help="Start paid runs")
    parser.add_argument("--per-tag", type=int, default=DEFAULT_PER_TAG)
    parser.add_argument("--tag", action="append", help="Search term, up to 5")
    parser.add_argument("--platform", choices=list(PLATFORMS), action="append")
    parser.add_argument("--runtime", default=str(ROOT / "runtime"))
    args = parser.parse_args(argv)
    tags = args.tag or list(DEFAULT_TAGS)
    platforms = args.platform or list(PLATFORMS)
    if not 1 <= args.per_tag <= 50 or not 1 <= len(tags) <= 5 or not all(re.fullmatch(r"\w{2,40}", t) for t in tags):
        parser.error("Use 1 to 5 single-word terms and 1 to 50 results per term.")
    for platform in platforms:
        items = len(tags) * args.per_tag
        runs = len(tags) if platform == "tiktok" else 1
        total = estimate(platform, items) + PLATFORMS[platform]["start"] * (runs - 1)
        print(f"{platform}: up to {items} items in {runs} run(s), estimated ${total:.2f}, "
              f"limit ${PLATFORMS[platform]['cap']:.2f} per run")
    if not args.confirm:
        print("Nothing was started. Add --confirm to collect.")
        return 0
    try:
        folder, bundle, problems = collect(args.runtime, tags, args.per_tag, platforms)
    except ApifyError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    supported = sum(c["evidence_status"] == "recent_multi_creator_candidate" for c in bundle["candidates"])
    print(f"Saved {folder}: {len(bundle['evidence'])} videos, {len(bundle['candidates'])} groups, "
          f"{supported} with multi-creator evidence.")
    for problem in problems:
        print("Warning:", problem)
    return 0


if __name__ == "__main__":
    sys.exit(main())

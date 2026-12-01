"""Write a SIMULATED video dataset for demonstrations when real data is unavailable.

All creators, links and numbers are invented. The app reads it only when
WUSHILAND_SAMPLE_DATA=1, and labels every topic SIMULATED.
Run with: python scripts/make_sample_data.py
"""
import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# name, creators, lowest plays, highest plays. The last topic is deliberately too weak.
TOPICS = (("pick-between-two-cups", 4, 40000, 90000),
          ("slow-pour-closeup", 4, 30000, 70000),
          ("one-creator-skit", 1, 8000, 15000))


def build(now, seed=7):
    numbers = random.Random(seed)
    evidence, candidates = [], []
    for topic, creators, low, high in TOPICS:
        urls = []
        for index in range(4):
            url = f"https://example.com/simulated/{topic}/{index}"
            published = now - timedelta(days=numbers.randint(1, 5), hours=numbers.randint(0, 20))
            plays = numbers.randint(low, high)
            evidence.append({"platform": "tiktok", "provider": "simulated", "is_fixture": True,
                             "source_url": url, "creator": f"sample-creator-{topic}-{index % creators}",
                             "title": f"SIMULATED {topic}", "description": f"SIMULATED caption about {topic}.",
                             "published_at": published.isoformat(), "observed_at": now.isoformat(),
                             "duration_seconds": numbers.randint(8, 45),
                             "metrics": {"plays": plays, "likes": plays // 12}})
            urls.append(url)
        plays = [v["metrics"]["plays"] for v in evidence[-4:]]
        enough = creators >= 3 and sum(p >= 10000 for p in plays) >= 2 and sum(plays) >= 100000
        candidates.append({"id": f"sample-{topic}", "kind": "supplied_topic", "label": topic,
                           "evidence_status": "recent_multi_creator_candidate" if enough
                           else "watchlist_insufficient_evidence",
                           "distinct_creators": creators, "total_sample_plays": sum(plays),
                           "evidence_urls": urls, "content_format_requires_video_review": True})
    return {"mode": "simulated", "generated_at": now.isoformat(), "source_kind": "simulated",
            "discovery_method": "SIMULATED sample data, invented for demonstration",
            "sampling_limitations": ["SIMULATED data. No real video, creator or metric is represented."],
            "evidence": evidence, "candidates": candidates}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "runtime" / "sample"))
    args = parser.parse_args(argv)
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "trends.json").write_text(json.dumps(build(datetime.now(timezone.utc)), indent=2), encoding="utf-8")
    print(f"Wrote SIMULATED data to {folder}. Set WUSHILAND_SAMPLE_DATA=1 to use it.")


if __name__ == "__main__":
    main()

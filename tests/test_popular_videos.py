import json
import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wushiland.agent import load
from wushiland.evidence import general_tag
from wushiland.language import counts
from wushiland.trend_review import assess_trends, drink_idea, load_trend_evidence

# All records below are invented for tests.
DAY = date(2026, 12, 7)
STAMP = "2026-12-06T12:00:00+00:00"


def video(name, likes, views, language="en", country="US"):
    return {"platform": "tiktok", "provider": "apify", "is_fixture": False,
            "source_url": f"https://www.tiktok.com/@{name}/video/1/", "creator": name,
            "published_at": STAMP, "observed_at": STAMP, "language": language, "country": country,
            "metrics": {"likes": likes, "plays": views}}


def topic(name, videos):
    return {"id": name, "label": name, "kind": "hashtag", "evidence_urls": [item["source_url"] for item in videos]}


def load_packet(topics):
    videos = [item for _, group in topics for item in group]
    data = {"mode": "live", "generated_at": STAMP, "evidence": videos,
            "candidates": [topic(name, group) for name, group in topics]}
    with TemporaryDirectory() as folder, patch.dict(os.environ, {"WUSHILAND_EVIDENCE_DIR": folder}):
        Path(folder, "trends.json").write_text(json.dumps(data), encoding="utf-8")
        return load_trend_evidence(DAY, [])


def names(candidate):
    return [item["creator"] for item in candidate["evidence"]]


class PopularVideoTests(unittest.TestCase):
    def test_either_number_is_enough_and_hidden_counts_do_not_pass(self):
        group = [video("liked", 1000, 50), video("viewed", 3, 10000), video("quiet", 999, 9999),
                 video("hidden", None, None)]
        self.assertEqual(names(load_packet([("a", group)])["candidates"][0]), ["liked", "viewed"])

    def test_popular_english_videos_come_first(self):
        group = [video("foreign", 90000, 900000, "es", "MX"), video("british", 5000, 20000, country="GB"),
                 video("small", 2000, 5000), video("big", 8000, 30000), video("weak", 50, 400)]
        candidate = load_packet([("a", group)])["candidates"][0]
        self.assertEqual(names(candidate), ["big", "small", "british", "foreign"])
        self.assertEqual(candidate["english_videos"], 3)

    def test_empty_topics_are_dropped_and_english_topics_lead(self):
        topics = [("quiet", [video("q", 5, 50)]), ("abroad", [video("m", 90000, 900000, "es", "MX")]),
                  ("local", [video("e", 1500, 4000)])]
        self.assertEqual([c["label"] for c in load_packet(topics)["candidates"]], ["local", "abroad"])

    def test_a_topic_repeating_the_same_videos_goes_last(self):
        shared = [video("one", 9000, 30000), video("two", 8000, 30000), video("three", 7000, 30000)]
        topics = [("matcha", shared), ("matchatok", shared[:2]), ("fruit", [video("four", 2000, 5000)])]
        self.assertEqual([c["label"] for c in load_packet(topics)["candidates"]], ["matcha", "fruit", "matchatok"])

    def test_general_tags_never_name_a_topic(self):
        for tag in ("viralvideo", "DontLetThisFlop", "fyppppp", "foryoupage", "creatorsearchinsights", "tea"):
            self.assertTrue(general_tag(tag), tag)
        for tag in ("matcha", "matchalatte", "fruittea", "yakult", "poppingboba"):
            self.assertFalse(general_tag(tag), tag)
        videos = [video("one", 9000, 30000)]
        packet = load_packet([("dontletthisflop", videos), ("matcha", videos)])
        self.assertEqual([c["label"] for c in packet["candidates"]], ["matcha"])

    def test_cited_links_keep_the_display_order(self):
        packet = load_packet([("a", [video("big", 8000, 30000), video("small", 2000, 5000)])])
        candidate = packet["candidates"][0]
        proposal = {"candidate_id": "a", "decision": "watch", "reason": "Small sample.", "next_step": "Watch it.",
                    "product": "Matcha Latte", "adaptation_concept": "Show the matcha.",
                    "evidence_urls": candidate["evidence_urls"][::-1],
                    "creative_draft": {"source_basis": "Caption only.", "hook": "Green break",
                                       "script": ["a", "b", "c"], "shots": ["d", "e", "f"]}}
        review = assess_trends(packet, load("products"), lambda _: [proposal], [])[0]
        self.assertEqual(review["evidence_urls"], candidate["evidence_urls"])
        self.assertEqual(drink_idea(review), "Closest menu drink: Matcha Latte. Idea (unreviewed): Show the matcha.")

    def test_unknown_counts_are_said_plainly(self):
        self.assertEqual(counts({"metrics": {"likes": None}}), "Likes hidden, views unknown.")
        self.assertEqual(drink_idea({"product": "Matcha Latte"}), "")


if __name__ == "__main__":
    unittest.main()

import json
import os
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from support import ScriptedClaude, reply, tool_call

from wushiland import daily, reviews
from wushiland.agent import generate
from wushiland.chat import ChatSession
from wushiland.trend_review import load_trend_evidence

DAY = date(2026, 11, 13)


class Case(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        # Twelve invented videos from different creators, with high plays so topics qualify.
        data = json.loads((Path(__file__).parent / "fixtures" / "trends.json").read_text())
        for video in data["evidence"]:
            video["metrics"]["plays"] = 60000
        urls = [video["source_url"] for video in data["evidence"][:4]]
        data["candidates"] = [{"id": "syn", "label": "synthetic-topic", "kind": "hashtag",
                               "evidence_status": "recent_multi_creator_candidate", "evidence_urls": urls,
                               "distinct_creators": 4, "total_sample_plays": 240000,
                               "content_format_requires_video_review": True}]
        (self.folder / "trends.json").write_text(json.dumps(data))
        self.urls = urls
        env = patch.dict(os.environ, {"ANTHROPIC_API_KEY": "TEST_ONLY",
                                      "WUSHILAND_BRIGHTDATA_DIR": str(self.folder),
                                      "WUSHILAND_REVIEWS": str(self.folder / "reviews.json"),
                                      "WUSHILAND_LEDGER": str(self.folder / "spend.json")})
        env.start()
        self.addCleanup(env.stop)


class ReviewTests(Case):
    def test_three_staff_reviews_unlock_adapt(self):
        for count, url in enumerate(self.urls[:3], 1):
            reviews.add_review(url, "pour", "Test reviewer")
            allowed = load_trend_evidence(DAY, [])["candidates"][0]["allowed_decisions"]
            self.assertEqual("adapt" in allowed, count == 3)

    def test_mixed_formats_do_not_count_and_name_is_required(self):
        for url, name in zip(self.urls, ("pour", "pov", "choice")):
            reviews.add_review(url, name, "Test reviewer")
        self.assertNotIn("adapt", load_trend_evidence(DAY, [])["candidates"][0]["allowed_decisions"])
        with self.assertRaises(ValueError):
            reviews.add_review(self.urls[0], "pour", " ")


class DailyTests(Case):
    def judge(self, candidates):
        return [{"candidate_id": c["id"], "worth_a_look": True, "reason": "r", "idea": "Pour shot"}
                for c in candidates]

    def test_no_alert_during_warm_up(self):
        alerts, summary = daily.check(self.folder, DAY, self.judge)
        self.assertEqual(alerts, [])
        self.assertTrue(summary["warming_up"])

    def test_new_topic_alerts_once_after_warm_up(self):
        (self.folder / "alerts.json").write_text(json.dumps(
            {"first_run": str(DAY - timedelta(days=10)), "seen": [], "alerts": []}))
        self.assertEqual(len(daily.check(self.folder, DAY, self.judge)[0]), 1)
        self.assertEqual(daily.check(self.folder, DAY, self.judge)[0], [])


class ChatTests(Case):
    def test_answer_uses_read_only_tools_and_reports_them(self):
        session = ChatSession(generate(DAY, as_of=DAY))
        claude = ScriptedClaude(
            reply([tool_call("a", "get_menu_products"), tool_call("b", "submit_briefs", briefs=[])], "tool_use"),
            reply([{"type": "text", "text": "Four teas are listed."}], "end_turn"))
        with patch("wushiland.llm.urlopen", claude):
            answer = session.ask("What can we feature?")
        self.assertEqual(answer["answer"], "Four teas are listed.")
        self.assertNotIn("submit_briefs", [t["name"] for t in claude.requests[0]["tools"]])
        self.assertIn("not available", claude.requests[1]["messages"][-1]["content"][1]["content"])

    def test_failed_turn_is_removed(self):
        session = ChatSession(generate(DAY, as_of=DAY))
        with patch("wushiland.llm.urlopen", ScriptedClaude(reply([], "refusal"))):
            with self.assertRaises(ValueError):
                session.ask("Hello")
        self.assertEqual(session.messages, [])


if __name__ == "__main__":
    unittest.main()

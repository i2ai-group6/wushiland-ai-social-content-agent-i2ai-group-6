import io
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wushiland import language
from wushiland.ingest import apify

# All records below are invented for tests.
ENGLISH = {"language": "en", "country": "US", "caption": "Test only"}
ABROAD = {"language": "es", "country": "MX", "caption": "Solo prueba"}


def video(url):
    return {"platform": "tiktok", "source_url": url}


class LanguageTests(unittest.TestCase):
    def test_english_us_videos_come_first(self):
        british = {"language": "en", "country": "GB"}
        unclear = {"language": "un", "country": "US", "caption": "#boba"}
        script = {"language": "un", "country": "US", "caption": "\u1019\u102d\u102f\u1037"}
        ordered = sorted([ABROAD, script, unclear, british, ENGLISH], key=language.rank)
        self.assertEqual(ordered, [ENGLISH, british, unclear, script, ABROAD])

    def test_warning_only_when_needed(self):
        self.assertEqual(language.note([ENGLISH, ENGLISH]), "")
        text = language.note([ENGLISH, ABROAD])
        self.assertIn("Confirmed English captions: 1. Language not reported: 0.", text)
        # One English video from abroad is not worth a warning on its own.
        self.assertEqual(language.note([ENGLISH, {**ENGLISH, "country": "GB"}]), "")
        self.assertIn("Spoken words are not translated", text)

    def test_only_other_languages_are_sent_for_translation(self):
        reply = {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
            {"translations": [{"number": 0, "english": "Just a test"}, {"number": 7, "english": "ignored"}]})}]}
        videos = [dict(ENGLISH), dict(ABROAD)]
        with patch("wushiland.language.llm.send", return_value=reply) as send:
            language.translate(videos)
        self.assertNotIn("Test only", send.call_args.args[0]["messages"][0]["content"])
        self.assertEqual(videos[1]["translation"], "Just a test")
        self.assertNotIn("translation", videos[0])
        with patch("wushiland.language.llm.send") as send:
            language.translate([dict(ENGLISH)])
        send.assert_not_called()


class AvailabilityTests(unittest.TestCase):
    def test_page_status(self):
        for code, expected in (("0", True), ("10204", False)):
            page = f'"webapp.video-detail":{{"itemInfo":{{}},"statusCode":{code}}}'.encode()
            with patch("wushiland.ingest.apify.urlopen", return_value=io.BytesIO(page)):
                self.assertIs(apify.video_available("https://www.tiktok.com/@a/video/1/"), expected)
        for broken in ({"return_value": io.BytesIO(b"blocked")}, {"side_effect": TimeoutError}):
            with patch("wushiland.ingest.apify.urlopen", **broken):
                self.assertIsNone(apify.video_available("https://www.tiktok.com/@a/video/1/"))

    def test_gone_videos_are_removed_and_unknown_ones_kept(self):
        evidence = {url: video(url) for url in ("a", "b", "c")}
        with patch("wushiland.ingest.apify.video_available", side_effect=[True, False, None]):
            self.assertEqual(apify.drop_unavailable(evidence), (1, 1))
        self.assertEqual(sorted(evidence), ["a", "c"])
        many = {str(i): video(str(i)) for i in range(20)}
        with patch("wushiland.ingest.apify.video_available", return_value=None) as check:
            self.assertEqual(apify.drop_unavailable(many), (0, 20))
        self.assertEqual(check.call_count, 8)

    def test_searches_run_from_the_us_and_old_records_are_dropped(self):
        self.assertEqual(apify.actor_input("tiktok", ["boba"], 5)["proxyCountryCode"], "US")
        now = datetime.now(timezone.utc)
        with TemporaryDirectory() as folder:
            old = {"platform": "tiktok", "source_url": "old", "published_at": now.isoformat()}
            new = {**old, "source_url": "new", "language": None}
            apify.save(Path(folder) / "capture-apify-1" / "trends.json", {"evidence": [old, new]})
            self.assertEqual(list(apify.earlier_videos(folder, now)), ["new"])


if __name__ == "__main__":
    unittest.main()

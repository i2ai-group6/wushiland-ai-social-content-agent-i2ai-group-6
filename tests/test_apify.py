import io
import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wushiland.ingest import apify
from wushiland.trend_review import load_trend_evidence

# All records below are invented for tests.
RECENT = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()


def tiktok(i, **changes):
    row = {"webVideoUrl": f"https://www.tiktok.com/@synthetic{i}/video/{1000 + i}",
           "text": "Test only #boba #sharedtag", "createTimeISO": RECENT,
           "authorMeta": {"name": f"synthetic{i}"}, "videoMeta": {"duration": 20},
           "playCount": 60000, "diggCount": 10, "commentCount": 1, "shareCount": 1}
    row.update(changes)
    return row


def reel(i, **changes):
    row = {"productType": "clips", "shortCode": f"SYN{i}", "caption": "Test only #reeltag",
           "timestamp": RECENT, "ownerUsername": f"synthetic{i}", "videoDuration": 12.5,
           "videoPlayCount": 500, "likesCount": -1}
    row.update(changes)
    return row


class FakeApify:
    def __init__(self, rows, status="SUCCEEDED"):
        self.rows = rows
        self.status = status
        self.calls = []

    def request(self, method, path, params=None, body=None):
        self.calls.append((method, path, params, body))
        if method == "POST":
            return {"data": {"id": "RUN1"}}
        if path.startswith("/actor-runs/"):
            return {"data": {"status": self.status, "defaultDatasetId": "DATA1"}}
        return self.rows


class ApifyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        env = patch.dict(os.environ, {"APIFY_TOKEN": "", "WUSHILAND_APIFY_MONTHLY_CAP_USD": "5"})
        env.start()
        self.addCleanup(env.stop)
        # Tests never open real video pages.
        page = patch("wushiland.ingest.apify.video_available", return_value=True)
        page.start()
        self.addCleanup(page.stop)

    def test_collection_reaches_the_trend_loader(self):
        client = FakeApify([tiktok(i) for i in range(3)])
        folder, bundle, problems = apify.collect(self.folder, platforms=["tiktok"], client=client)
        self.assertEqual(problems, [])
        self.assertEqual([c["label"] for c in bundle["candidates"]], ["sharedtag"])
        with patch.dict(os.environ, {"WUSHILAND_EVIDENCE_DIR": str(folder)}):
            packet = load_trend_evidence(date.today() + timedelta(days=1), [])
        self.assertEqual(packet["status"], "loaded")
        self.assertEqual(packet["candidates"][0]["evidence_level"], "multi_creator_sample")
        # Unreviewed video still cannot be adopted.
        self.assertNotIn("adapt", packet["candidates"][0]["allowed_decisions"])
        start = client.calls[0]
        self.assertEqual(start[2]["maxTotalChargeUsd"], 0.5)
        self.assertFalse(start[3]["shouldDownloadVideos"])

    def test_reels_get_reel_addresses_and_hidden_counts_stay_unknown(self):
        now = datetime.now(timezone.utc)
        video = apify.normalize_row("instagram", reel(1), now)
        self.assertEqual(video["source_url"], "https://www.instagram.com/reel/SYN1/")
        self.assertIsNone(video["metrics"]["likes"])
        self.assertIsNone(apify.normalize_row("instagram", reel(1, productType="feed"), now))

    def test_unusable_rows_are_dropped(self):
        now = datetime.now(timezone.utc)
        for change in ({"isAd": True}, {"error": "x"}, {"createTimeISO": "2020-01-01T00:00:00Z"},
                       {"videoMeta": {"duration": 900}}, {"webVideoUrl": "https://example.com/video/1"}):
            self.assertIsNone(apify.normalize_row("tiktok", tiktok(1, **change), now), change)
        flat = tiktok(2)
        del flat["authorMeta"], flat["videoMeta"]
        flat.update({"authorMeta.name": "synthetic2", "videoMeta.duration": 9})
        self.assertIsNotNone(apify.normalize_row("tiktok", flat, now))

    def test_monthly_cap_blocks_before_starting(self):
        os.environ["WUSHILAND_APIFY_MONTHLY_CAP_USD"] = "0.1"
        client = FakeApify([])
        with self.assertRaisesRegex(apify.ApifyError, "cap reached"):
            apify.collect(self.folder, platforms=["tiktok"], client=client)
        self.assertEqual(client.calls, [])

    def test_unclear_start_stays_counted_but_refusal_does_not(self):
        for status, expected in ((None, 0.5), (403, 0.0)):
            class Broken(FakeApify):
                def request(self, *args, **kwargs):
                    error = apify.ApifyError("failed")
                    if status:
                        error.http_status = status
                    raise error
            folder = self.folder / str(status)
            with self.assertRaises(apify.ApifyError):
                apify.collect(folder, tags=["boba"], platforms=["tiktok"], client=Broken([]))
            spend = json.loads((folder / "apify" / "spend.json").read_text())
            self.assertEqual(sum(spend.values()), expected)

    def test_unfinished_run_is_resumed_not_restarted(self):
        slow = FakeApify([], status="RUNNING")
        with self.assertRaises(apify.ApifyError):
            apify.collect(self.folder, tags=["boba"], platforms=["tiktok"], client=slow)
        done = FakeApify([tiktok(1)])
        apify.collect(self.folder, tags=["boba"], platforms=["tiktok"], client=done)
        self.assertNotIn("POST", [call[0] for call in done.calls])
        spend = json.loads((self.folder / "apify" / "spend.json").read_text())
        self.assertLess(sum(spend.values()), 0.02)

    def test_each_tiktok_term_gets_its_own_run(self):
        client = FakeApify([tiktok(1)])
        apify.collect(self.folder, platforms=["tiktok"], client=client)
        searches = [call[3]["searchQueries"] for call in client.calls if call[0] == "POST"]
        self.assertEqual(searches, [["bubbletea"], ["milktea"], ["fruittea"], ["matcha"], ["yakult"]])

    def test_drink_terms_can_be_topics_and_general_tea_words_cannot(self):
        rows = [tiktok(i, text="Test only #matcha #boba #bubbletea") for i in range(3)]
        _, bundle, _ = apify.collect(self.folder, platforms=["tiktok"], client=FakeApify(rows))
        self.assertEqual([c["label"] for c in bundle["candidates"]], ["matcha"])

    def test_search_asks_for_the_most_liked_of_the_past_week_at_the_same_volume(self):
        search = apify.actor_input("tiktok", ["matcha"], apify.DEFAULT_PER_TAG)
        self.assertEqual((search["videoSearchSorting"], search["videoSearchDateFilter"]), ("MOST_LIKED", "PAST_WEEK"))
        self.assertEqual(len(apify.DEFAULT_TAGS) * apify.DEFAULT_PER_TAG, 45)

    def test_a_later_collection_keeps_earlier_videos(self):
        apify.collect(self.folder, platforms=["tiktok"], client=FakeApify([tiktok(1)]))
        first = next(self.folder.glob("capture-apify-*"))
        first.rename(self.folder / "capture-apify-20000101T000000Z")
        _, bundle, _ = apify.collect(self.folder, platforms=["instagram"], client=FakeApify([reel(2)]))
        self.assertEqual({v["platform"] for v in bundle["evidence"]}, {"tiktok", "instagram"})

    def test_one_platform_failing_keeps_the_other(self):
        class Half(FakeApify):
            def request(self, method, path, params=None, body=None):
                if "instagram" in path:
                    raise apify.ApifyError("blocked")
                return super().request(method, path, params, body)
        _, bundle, problems = apify.collect(self.folder, client=Half([tiktok(1)]))
        self.assertEqual(len(bundle["evidence"]), 1)
        self.assertIn("instagram", problems[0])

    def test_token_stays_out_of_the_address_and_dry_run_calls_nothing(self):
        with patch("wushiland.ingest.apify.urlopen", return_value=io.BytesIO(b"{}")) as send:
            apify.Client("SECRET").request("GET", "/actor-runs/x")
        request = send.call_args.args[0]
        self.assertNotIn("SECRET", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer SECRET")
        with patch("wushiland.ingest.apify.urlopen") as send, patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(apify.main(["--runtime", str(self.folder)]), 0)
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()

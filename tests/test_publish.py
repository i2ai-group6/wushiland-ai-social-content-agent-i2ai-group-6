import io
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wushiland import publish
from wushiland.chat import latest_result
from wushiland.ingest.apify import DEFAULT_TAGS
from wushiland.snapshot import saved_data


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


class PublishTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.shared = self.root / "shared"
        env = patch.dict(os.environ, {})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("WUSHILAND_EVIDENCE_DIR", None)

    def test_state_travels_to_a_fresh_machine(self):
        first, second = self.root / "first", self.root / "second"
        write(first / "alerts.json", {"seen": ["a"]})
        write(first / "apify" / "spend.json", {"2026-11": 1.0})
        write(first / "capture-apify-20261126T000000Z" / "trends.json", {"mode": "live", "generated_at": "b"})
        write(first / "reports" / "week-2026-11-30.json", {"start": "2026-11-30"})
        publish.save(first, self.shared)
        publish.restore(second, self.shared)
        self.assertEqual(json.loads((second / "apify" / "spend.json").read_text())["2026-11"], 1.0)
        self.assertTrue((second / publish.OLDEST / "trends.json").exists())
        self.assertEqual(latest_result(second, self.shared)["start"], "2026-11-30")

    def test_finished_runs_do_not_stay_pending(self):
        write(self.shared / "apify" / "pending-instagram.json", {})
        publish.save(self.root / "empty", self.shared)
        self.assertFalse((self.shared / "apify" / "pending-instagram.json").exists())

    def test_unfinished_runs_travel_for_every_search_term(self):
        first, second = self.root / "first", self.root / "second"
        names = [f"pending-tiktok-{term}.json" for term in DEFAULT_TAGS] + ["pending-instagram.json"]
        for name in names:
            write(first / "apify" / name, {"run_id": name, "month": "2026-12", "reserved": 0.5})
        publish.save(first, self.shared)
        publish.restore(second, self.shared)
        for name in names:
            self.assertEqual(json.loads((second / "apify" / name).read_text())["run_id"], name)

    def test_saving_needs_permission(self):
        os.environ.pop("WUSHILAND_ALLOW_PUBLISH", None)
        with patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(publish.main(["save", "--shared", str(self.shared)]), 1)
        self.assertFalse(self.shared.exists())

    def test_newest_data_is_used(self):
        runtime = self.root / "runtime"
        write(runtime / "trends.json", {"mode": "live", "generated_at": "2026-11-01"})
        write(self.shared / "capture" / "trends.json", {"mode": "live", "generated_at": "2026-11-20"})
        with saved_data(runtime, self.shared):
            self.assertEqual(os.environ["WUSHILAND_EVIDENCE_DIR"], str(self.shared))
        self.assertNotIn("WUSHILAND_EVIDENCE_DIR", os.environ)


if __name__ == "__main__":
    unittest.main()

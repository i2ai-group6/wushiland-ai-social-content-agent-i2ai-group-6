import json
import os
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import evaluate
import make_sample_data

from wushiland.agent import generate
from wushiland.trend_review import load_trend_evidence
from wushiland.weekly import trend_section


class EvaluateTests(unittest.TestCase):
    def test_checks_and_scores(self):
        result = generate(date(2026, 12, 14), as_of=date(2026, 12, 14))
        checks = evaluate.check_week(result)
        self.assertTrue(checks["count_3_to_5"])
        self.assertEqual(checks["on_blocked_day"] + checks["failing_content_rules"], 0)
        rows = [{"team_score_brand": "4"}, {"team_score_brand": ""}]
        self.assertEqual(evaluate.summarise(rows)["team_score_brand"]["average"], 4)
        self.assertIsNone(evaluate.summarise(rows)["client_score_brand"]["average"])
        with self.assertRaises(ValueError):
            evaluate.summarise([{"team_score_brand": "9"}])
        self.assertEqual(evaluate.safe_cell("=1+1"), "'=1+1")

    def test_sample_data_needs_a_switch_and_stays_labelled(self):
        now = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
        with TemporaryDirectory() as folder:
            Path(folder, "trends.json").write_text(json.dumps(make_sample_data.build(now)))
            env = {"WUSHILAND_BRIGHTDATA_DIR": folder, "WUSHILAND_REVIEWS": str(Path(folder, "none.json"))}
            with patch.dict(os.environ, {**env, "WUSHILAND_SAMPLE_DATA": ""}):
                self.assertEqual(load_trend_evidence(date(2026, 12, 3), [])["candidates"], [])
            with patch.dict(os.environ, {**env, "WUSHILAND_SAMPLE_DATA": "1"}):
                result = generate(date(2026, 12, 3), as_of=date(2026, 12, 3))
        labels = [review["label"] for review in result["trend_reviews"]]
        self.assertEqual(len(labels), 3)
        self.assertTrue(all(label.startswith("SIMULATED") for label in labels))
        self.assertIn("SIMULATED", "\n".join(trend_section(result)))


if __name__ == "__main__":
    unittest.main()

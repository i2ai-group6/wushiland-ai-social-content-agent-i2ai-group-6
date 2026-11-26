import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import evaluate

from wushiland.agent import generate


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


if __name__ == "__main__":
    unittest.main()

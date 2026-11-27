import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from wushiland import guardrails
from wushiland.agent import generate, load, seasonal_catalog
from wushiland.chat import latest_result

from support import brief


class MenuTests(unittest.TestCase):
    def test_names_are_unique_and_pass_the_content_rules(self):
        names = [product["name"] for product in load("products")]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertEqual(guardrails.check_copy({"hook": name}), [], name)

    def test_cold_weeks_leave_out_ice_cream_drinks(self):
        catalog = seasonal_catalog(load("products"), {"fahrenheit": 30})
        for product in catalog:
            self.assertEqual(guardrails.check_copy({"hook": product["name"], "shots": [product["shot"]]}, True),
                             [], product["name"])
        self.assertLess(len(catalog), len(load("products")))

    def test_templates_use_menu_products_all_year(self):
        names = {product["name"] for product in load("products")}
        for start in (date(2027, 1, 4), date(2027, 7, 12)):
            result = generate(start, as_of=start)
            self.assertEqual(len(result["briefs"]), 5)
            self.assertTrue(all(brief["product"] in names for brief in result["briefs"]))

    def test_templates_do_not_pad_a_plan_that_has_enough_agent_briefs(self):
        def planner(evidence, feedback, used):
            return [] if feedback or used else [brief(name) for name in ("routine", "pour", "choice")]

        result = generate(date(2027, 1, 4), as_of=date(2027, 1, 4), planner=planner)
        self.assertEqual((len(result["briefs"]), result["mode"]), (3, "LLM-assisted"))

        def short(evidence, feedback, used):
            return [] if feedback or used else [brief("routine")]

        result = generate(date(2027, 1, 4), as_of=date(2027, 1, 4), planner=short)
        self.assertEqual((len(result["briefs"]), result["mode"]), (5, "Mixed"))

    def test_staff_page_opens_on_the_week_in_progress(self):
        with TemporaryDirectory() as folder:
            reports = Path(folder) / "reports"
            reports.mkdir()
            for week in ("2026-11-23", "2026-11-30", "2026-12-07"):
                (reports / f"week-{week}.json").write_text(json.dumps({"start": week}))
            for today, expected in ((date(2026, 12, 3), "2026-11-30"), (date(2026, 11, 29), "2026-11-23"),
                                    (date(2027, 2, 1), "2026-12-07")):
                self.assertEqual(latest_result(folder, folder, today)["start"], expected)


if __name__ == "__main__":
    unittest.main()

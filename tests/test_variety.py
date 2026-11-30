import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ScriptedClaude, brief, reply, tool_call
from test_agent import DAY, OfflineCase

from wushiland.agent import LIGHT_CATEGORIES, load, seasonal_catalog, week_drinks
from wushiland.agent_loop import AgentPlanner
from wushiland.chat import recent_drinks

FORMATS = ("routine", "pour", "choice", "pov", "checklist")
COLD = {"fahrenheit": 30}


def plan(products):
    return reply([tool_call("a", "submit_briefs", briefs=[
        brief(name, product=product) for name, product in zip(FORMATS, products)])], "tool_use")


class ShortlistTests(unittest.TestCase):
    def test_every_week_gets_a_mixed_list_of_real_drinks(self):
        for catalog in (load("products"), seasonal_catalog(load("products"), COLD)):
            names = {product["name"] for product in catalog}
            for week in range(30):
                start = date(2026, 12, 7) + timedelta(weeks=week)
                picked = week_drinks(start, catalog)
                self.assertEqual(len({item["name"] for item in picked}), 8)
                self.assertTrue({item["name"] for item in picked} <= names)
                categories = [item["category"] for item in picked]
                self.assertLessEqual(max(categories.count(c) for c in categories), 2)
                self.assertTrue(set(categories) & set(LIGHT_CATEGORIES))
                self.assertEqual(picked, week_drinks(start, catalog))

    def test_popular_drinks_lead_but_others_appear(self):
        catalog = seasonal_catalog(load("products"), COLD)
        picked = [item for week in range(100)
                  for item in week_drinks(date(2027, 1, 4) + timedelta(weeks=week), catalog)]
        share = sum(item["popular"] for item in picked) / len(picked)
        popular_in_menu = sum(bool(product.get("popular")) for product in catalog) / len(catalog)
        self.assertGreater(share, popular_in_menu + 0.1)
        self.assertLess(share, 0.85)

    def test_recent_drinks_are_left_out(self):
        catalog = load("products")
        start = date(2026, 12, 7)
        recent = [item["name"] for item in week_drinks(start, catalog)]
        self.assertFalse(set(recent) & {item["name"] for item in week_drinks(start, catalog, recent)})

    def test_recent_drinks_come_from_the_last_three_weeks(self):
        with TemporaryDirectory() as folder:
            reports = Path(folder) / "reports"
            reports.mkdir()
            for number, week in enumerate(("2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07")):
                (reports / f"week-{week}.json").write_text(json.dumps({"briefs": [{"product": f"Drink {number}"}]}))
            self.assertEqual(recent_drinks(date(2026, 12, 7), folder, folder), ["Drink 1", "Drink 2", "Drink 3"])


class VarietyRuleTests(OfflineCase):
    def shortlist(self, recent=()):
        return [item["name"] for item in week_drinks(DAY, seasonal_catalog(load("products"), COLD), recent)]

    def test_a_repeated_or_unlisted_drink_goes_back(self):
        names = self.shortlist(["Black Milk Tea"])
        unlisted = "Black Milk Tea"
        claude = ScriptedClaude(
            plan([names[0], names[0], unlisted, names[3], names[4]]),
            reply([tool_call("b", "submit_briefs", briefs=[brief("pour", product=names[1]),
                                                           brief("choice", product=names[2])])], "tool_use"))
        result, _ = self.run_agent(claude, AgentPlanner(recent_drinks=["Black Milk Tea"]))
        self.assertEqual(sorted(b["product"] for b in result["briefs"]), sorted(names[:5]))
        task = json.loads(claude.requests[0]["messages"][0]["content"])
        self.assertEqual([item["name"] for item in task["this_weeks_drinks"]], names)
        feedback = claude.requests[1]["messages"][-1]["content"][0]["content"]
        self.assertIn("from this week's list", feedback)

    def test_routine_notes_do_not_ask_to_stay_indoors(self):
        claude = ScriptedClaude(plan(["Black Milk Tea"] * 5))
        result, _ = self.run_agent(claude, AgentPlanner("Only milk tea."))
        notes = {b["format"]: " ".join(b["rationale"]) for b in result["briefs"]}
        self.assertNotIn("indoors", notes["routine"])
        self.assertIn("indoors", notes["pour"])

    def test_a_staff_request_replaces_the_rules(self):
        claude = ScriptedClaude(plan(["Black Milk Tea"] * 5))
        result, _ = self.run_agent(claude, AgentPlanner("Only milk tea.", recent_drinks=["Black Milk Tea"]))
        self.assertEqual([b["product"] for b in result["briefs"]], ["Black Milk Tea"] * 5)
        self.assertNotIn("this_weeks_drinks", claude.requests[0]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()

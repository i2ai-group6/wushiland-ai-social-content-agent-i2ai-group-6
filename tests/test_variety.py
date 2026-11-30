import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ScriptedClaude, brief, reply, tool_call
from test_agent import DAY, OfflineCase

from wushiland.agent import load, seasonal_catalog, week_categories
from wushiland.agent_loop import AgentPlanner
from wushiland.chat import recent_drinks

FORMATS = ("routine", "pour", "choice", "pov", "checklist")
COLD = {"fahrenheit": 30}


def drink(category, skip=()):
    return next(p["name"] for p in load("products") if p["category"] == category and p["name"] not in skip)


def plan(products):
    return reply([tool_call("a", "submit_briefs", briefs=[
        brief(name, product=product) for name, product in zip(FORMATS, products)])], "tool_use")


class RotationTests(unittest.TestCase):
    def test_every_category_comes_up_at_least_every_other_week(self):
        for catalog in (load("products"), seasonal_catalog(load("products"), COLD)):
            names = {product["category"] for product in catalog}
            for week in range(12):
                start = date(2026, 12, 7) + timedelta(weeks=week)
                this, following = week_categories(start, catalog), week_categories(start + timedelta(weeks=1), catalog)
                self.assertEqual(len(set(this)), 5)
                self.assertEqual(set(this) | set(following), names)

    def test_recent_drinks_come_from_the_last_three_weeks(self):
        with TemporaryDirectory() as folder:
            reports = Path(folder) / "reports"
            reports.mkdir()
            for number, week in enumerate(("2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07")):
                (reports / f"week-{week}.json").write_text(json.dumps({"briefs": [{"product": f"Drink {number}"}]}))
            self.assertEqual(recent_drinks(date(2026, 12, 7), folder, folder), ["Drink 1", "Drink 2", "Drink 3"])


class VarietyRuleTests(OfflineCase):
    def categories(self):
        return week_categories(DAY, seasonal_catalog(load("products"), COLD))

    def test_repeated_category_goes_back_with_the_free_ones(self):
        names = [drink(category) for category in self.categories()]
        claude = ScriptedClaude(plan([names[0], names[0], *names[2:]]),
                                reply([tool_call("b", "submit_briefs",
                                                 briefs=[brief("pour", product=names[1])])], "tool_use"))
        result, _ = self.run_agent(claude, AgentPlanner())
        self.assertEqual(sorted(b["product"] for b in result["briefs"]), sorted(names))
        task = json.loads(claude.requests[0]["messages"][0]["content"])
        self.assertEqual(task["one_drink_from_each_category"], self.categories())
        self.assertIn(self.categories()[1], claude.requests[1]["messages"][-1]["content"][0]["content"])

    def test_recent_drink_goes_back_with_another(self):
        names = [drink(category) for category in self.categories()]
        other = drink(self.categories()[0], skip=names)
        claude = ScriptedClaude(plan(names), reply([tool_call(
            "b", "submit_briefs", briefs=[brief("routine", product=other)])], "tool_use"))
        result, _ = self.run_agent(claude, AgentPlanner(recent_drinks=[names[0]]))
        self.assertIn(other, [b["product"] for b in result["briefs"]])
        self.assertNotIn(names[0], [b["product"] for b in result["briefs"]])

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
        self.assertNotIn("one_drink_from_each_category", claude.requests[0]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()

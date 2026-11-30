import json
import os
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from support import ScriptedClaude, brief, reply, tool_call

from wushiland import agent_loop, budget, llm, tools
from wushiland.agent import generate
from wushiland.agent_loop import AgentPlanner

DAY = date(2026, 12, 7)
FORMATS = ("routine", "pour", "choice", "pov", "checklist")


class OfflineCase(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ANTHROPIC_API_KEY": "TEST_ONLY",
                                      "WUSHILAND_LEDGER": str(Path(folder.name) / "spend.json")})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("WUSHILAND_CLAUDE_MODEL", None)
        os.environ.pop("WUSHILAND_MONTHLY_CAP_USD", None)

    def run_agent(self, claude, planner=None, **options):
        planner = planner or AgentPlanner("Focus on a quiet week.")
        with patch("wushiland.llm.urlopen", claude):
            return generate(DAY, as_of=DAY, planner=planner, **options), planner


class AgentLoopTests(OfflineCase):
    def test_model_chooses_tools_over_several_steps(self):
        claude = ScriptedClaude(
            reply([tool_call("a", "get_calendar_context"), tool_call("b", "get_menu_products")], "tool_use"),
            reply([{"type": "thinking", "thinking": "", "signature": "sig"},
                   tool_call("c", "get_weather_outlook")], "tool_use"),
            reply([tool_call("d", "submit_briefs", briefs=[brief(name) for name in FORMATS])], "tool_use"),
        )
        result, planner = self.run_agent(claude)
        self.assertEqual(result["mode"], "LLM-assisted")
        self.assertEqual(len(result["briefs"]), 5)
        self.assertEqual(planner.model_calls, 3)
        self.assertTrue(any("get_weather_outlook" in step and "Needed for this plan" in step
                            for step in result["trace"]))
        # The first request holds only the task, not the loaded evidence.
        first = json.loads(claude.requests[0]["messages"][0]["content"])
        self.assertEqual(set(first), {"planning_week", "today", "staff_request", "already_approved_formats"})
        # Both parallel results come back in one message, and thinking is returned unchanged.
        self.assertEqual([block["tool_use_id"] for block in claude.requests[1]["messages"][2]["content"]], ["a", "b"])
        self.assertEqual(claude.requests[2]["messages"][3]["content"][0]["signature"], "sig")
        self.assertEqual(claude.requests[0]["model"], "claude-sonnet-5-5")
        self.assertNotIn("tool_choice", claude.requests[0])

    def test_rejected_brief_is_revised(self):
        first = [brief("pour", hook="Free boba today")] + [brief(name) for name in FORMATS if name != "pour"]
        claude = ScriptedClaude(
            reply([tool_call("a", "submit_briefs", briefs=first)], "tool_use"),
            reply([tool_call("b", "submit_briefs", briefs=[brief("pour")])], "tool_use"),
        )
        result, _ = self.run_agent(claude)
        self.assertEqual(result["mode"], "LLM-assisted")
        self.assertEqual(len(result["briefs"]), 5)
        feedback = claude.requests[1]["messages"][-1]["content"][0]
        self.assertEqual(feedback["tool_use_id"], "a")
        self.assertIn("price or offer", feedback["content"])

    def test_call_limit_falls_back_to_templates(self):
        claude = ScriptedClaude(*[reply([tool_call(str(i), "get_menu_products")], "tool_use") for i in range(3)])
        with patch.object(agent_loop, "MAX_MODEL_CALLS", 2):
            result, _ = self.run_agent(claude, guardrails_enabled=False)
        self.assertEqual(result["mode"], "Templates")
        self.assertTrue(any("model call limit" in step for step in result["trace"]))
        self.assertEqual(len(claude.requests), 2)

    def test_refusal_falls_back(self):
        result, _ = self.run_agent(ScriptedClaude(reply([], "refusal")))
        self.assertEqual(result["mode"], "Templates")

    def test_every_tool_has_a_strict_written_declaration(self):
        self.assertGreaterEqual(len(tools.DECLARATIONS), 7)
        for tool in tools.DECLARATIONS:
            self.assertTrue(tool["strict"])
            self.assertGreater(len(tool["description"]), 60)
            # The description the model reads is the function's own docstring.
            self.assertEqual(tool["description"], " ".join(getattr(tools, tool["name"]).__doc__.split()))
            for name, value in tool["input_schema"]["properties"].items():
                self.assertIn("description", value, f"{tool['name']}.{name}")
            self.assertFalse(tool["input_schema"]["additionalProperties"])


class CriticAndMemoryTests(OfflineCase):
    def test_weak_brand_score_goes_back_once_and_scores_are_shown(self):
        def critic(briefs):
            return {b["format"]: ((1, "Generic.") if b["hook"] == "Weak" else (4, "Fits.")) for b in briefs}
        first = [brief("pour", hook="Weak")] + [brief(name) for name in FORMATS if name != "pour"]
        claude = ScriptedClaude(reply([tool_call("a", "submit_briefs", briefs=first)], "tool_use"),
                                reply([tool_call("b", "submit_briefs", briefs=[brief("pour")])], "tool_use"))
        result, _ = self.run_agent(claude, critic=critic)
        self.assertEqual([b["brand_score"] for b in result["briefs"]], [4] * 5)
        self.assertIn("brand fit 1/5", claude.requests[1]["messages"][-1]["content"][0]["content"])

    def test_scoring_failure_keeps_drafts_unscored_and_switch_skips_it(self):
        def broken(briefs):
            raise ValueError("down")
        for enabled in (True, False):
            claude = ScriptedClaude(reply([tool_call("a", "submit_briefs",
                                                     briefs=[brief(n) for n in FORMATS])], "tool_use"))
            result, _ = self.run_agent(claude, critic=broken, guardrails_enabled=enabled)
            self.assertEqual(len(result["briefs"]), 5)
            self.assertFalse(any("brand_score" in b for b in result["briefs"]))
            self.assertEqual(any("scoring unavailable" in t for t in result["trace"]), enabled)

    def test_recent_ideas_reach_the_agent(self):
        claude = ScriptedClaude(reply([], "refusal"))
        self.run_agent(claude, AgentPlanner(recent_ideas=["The pearls settle"]))
        task = json.loads(claude.requests[0]["messages"][0]["content"])
        self.assertEqual(task["recent_ideas_do_not_repeat"], ["The pearls settle"])


class BudgetTests(OfflineCase):
    def test_cap_blocks_before_any_request(self):
        os.environ["WUSHILAND_MONTHLY_CAP_USD"] = "0.01"
        claude = ScriptedClaude()
        result, _ = self.run_agent(claude)
        self.assertEqual(claude.requests, [])
        self.assertEqual(result["mode"], "Templates")
        self.assertTrue(any("cap reached" in step for step in result["trace"]))

    def test_spend_is_recorded(self):
        claude = ScriptedClaude(reply([{"type": "text", "text": '{"reviews": []}'}], "end_turn"))
        with patch("wushiland.llm.urlopen", claude):
            self.assertEqual(llm.review_trends({}), [])
        # 1000 input tokens at $2 and 100 output tokens at $10, per million.
        self.assertAlmostEqual(budget.spent_this_month(), 0.003)
        self.assertEqual(claude.requests[0]["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(claude.requests[0]["fallbacks"], "default")

    def test_damaged_record_blocks_calls(self):
        Path(os.environ["WUSHILAND_LEDGER"]).write_text("{")
        with self.assertRaises(budget.BudgetError):
            budget.spent_this_month()

    def test_truncated_review_is_not_accepted(self):
        truncated = reply([{"type": "text", "text": "{}"}], "max_tokens")
        with patch("wushiland.llm.urlopen", ScriptedClaude(truncated)):
            with self.assertRaisesRegex(llm.ResponseFormatError, "max_tokens"):
                llm.request_json("test", {}, llm.output_schema())


if __name__ == "__main__":
    unittest.main()

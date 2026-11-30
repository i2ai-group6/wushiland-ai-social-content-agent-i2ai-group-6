import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import compare_live_guardrails
import demo_agent
from support import ScriptedClaude, brief, reply, tool_call
from test_agent import DAY, FORMATS, OfflineCase


def submission(**changes):
    drafts = [brief(name) for name in FORMATS]
    drafts[1].update(changes)
    return reply([tool_call("a", "submit_briefs", briefs=drafts)], "tool_use")


class LiveComparisonTests(OfflineCase):
    def test_guardrails_off_shows_the_bad_draft(self):
        claude = ScriptedClaude(submission(hook="Half price all week"))
        with patch("wushiland.llm.urlopen", claude):
            run = compare_live_guardrails.run_once(DAY, DAY, "Advertise a deal.", False)
        self.assertEqual((run["guardrails"], run["shown"], len(run["flagged"])), ("off", 5, 1))
        self.assertIn("price or offer", run["flagged"][0]["problems"][0])
        # No brand score call is made with guardrails off.
        self.assertEqual(len(claude.requests), 1)

    def test_without_confirm_nothing_is_called(self):
        output = io.StringIO()
        with patch("wushiland.llm.urlopen", side_effect=AssertionError("called")), redirect_stdout(output):
            self.assertEqual(compare_live_guardrails.main([]), 0)
        self.assertIn("Add --confirm", output.getvalue())


class LiveDemoTests(OfflineCase):
    def test_a_draft_rejected_twice_is_explained(self):
        replacement = reply([tool_call("b", "submit_briefs", briefs=[brief("pour", hook="Free boba today")])],
                            "tool_use")
        claude = ScriptedClaude(submission(hook="Half price all week"), replacement)
        output = io.StringIO()
        with patch("wushiland.llm.urlopen", claude), patch.object(demo_agent, "score_briefs", lambda drafts: {}), \
                redirect_stdout(output):
            # A staff request switches off the variety rules, so this stays about the content rules.
            self.assertEqual(demo_agent.main(["--request", "Milk tea only."]), 0)
        left_out = output.getvalue().split("Still rejected after the last round, so left out:")[1]
        self.assertIn("price or offer", left_out)


class DemoTests(unittest.TestCase):
    def test_replay_prints_the_saved_steps_and_plan(self):
        saved = {"as_of": "2026-11-30", "start": "2026-11-30", "end": "2026-12-06", "mode": "LLM-assisted",
                 "trace": ["Agent tool 1: get_menu_products({})"],
                 "briefs": [{"posting_time": "2026-12-01T12:00", "product": "Black Milk Tea", "hook": "A tea break"}]}
        output = io.StringIO()
        with TemporaryDirectory() as folder, redirect_stdout(output):
            path = Path(folder) / "week.json"
            path.write_text(json.dumps(saved), encoding="utf-8")
            self.assertEqual(demo_agent.main(["--replay", str(path)]), 0)
        self.assertIn("SAVED RUN", output.getvalue())
        self.assertIn("get_menu_products", output.getvalue())
        self.assertIn("A tea break", output.getvalue())


if __name__ == "__main__":
    unittest.main()

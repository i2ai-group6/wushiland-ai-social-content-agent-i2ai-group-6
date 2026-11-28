import unittest
from datetime import date

from wushiland import guardrails
from wushiland.agent import posting_window

SCRIPT = ['0-4s. On screen: "A" Voice: none. Action: set the cup down.',
          '4-12s. On screen: "B" Voice: none. Action: turn the cup.',
          '12-16s. On screen: "C" Voice: none. Action: hold still.']
SHOTS = [f"Camera: still. Show: the cup. Length: {n} seconds." for n in (4, 8, 4)]


def brief(**changes):
    return {"hook": "Watch this", "concept": "A wordless close-up, no words.",
            "script": SCRIPT, "shots": SHOTS, **changes}


class FilmingTests(unittest.TestCase):
    def test_consistent_plan_passes(self):
        self.assertEqual(guardrails.check_copy(brief()), [])

    def test_spoken_line_in_wordless_video(self):
        script = SCRIPT[:2] + ['12-16s. On screen: "C" Voice: "Come try it." Action: hold.']
        self.assertIn("spoken lines", guardrails.check_copy(brief(script=script))[0])

    def test_timing_problems(self):
        gap = [SCRIPT[0], SCRIPT[1].replace("4-12s", "5-12s"), SCRIPT[2]]
        self.assertTrue(guardrails.check_copy(brief(script=gap)))
        shots = SHOTS[:2] + ["Camera: still. Show: the cup. Length: 9 seconds."]
        self.assertIn("do not match", guardrails.check_copy(brief(shots=shots))[0])

    def test_time_promises_are_blocked(self):
        for hook in ("Pick your sweetness in 3 seconds", "Order in under a minute",
                     "Your 30-second guide to toppings", "Ready within five mins"):
            self.assertIn("seconds or minutes", " ".join(guardrails.check_copy(brief(hook=hook))), hook)
        spoken = ['0-4s. On screen: "A" Voice: "Done in just 10 seconds." Action: set the cup down.'] + SCRIPT[1:]
        self.assertTrue(guardrails.check_copy(brief(concept="A close-up.", script=spoken)))

    def test_counts_and_camera_timing_pass(self):
        for hook in ("Three steps to order", "The last three seconds before your tea leaves the counter",
                     "Take a minute for tea"):
            self.assertEqual(guardrails.check_copy(brief(hook=hook)), [], hook)
        held = SCRIPT[:2] + ['12-16s. On screen: "C" Voice: none. Action: hold still for 3 seconds, '
                             'then lift in 2 seconds.']
        self.assertEqual(guardrails.check_copy(brief(script=held)), [])

    def test_internal_wording_is_blocked(self):
        self.assertTrue(guardrails.check_copy({"hook": "Slow week? Come by."}))
        self.assertTrue(guardrails.check_copy({"hook": "Off-season treat"}))
        self.assertEqual(guardrails.check_copy({"hook": "A slow pour"}), [])

    def test_posting_days_spread_out(self):
        start, end, taken = date(2027, 1, 4), date(2027, 1, 10), set()
        for attempt in (3, 3, 3):
            window = posting_window(start, end, [], None, start, attempt, taken)
            self.assertNotIn(window.date(), taken)
            taken.add(window.date())


if __name__ == "__main__":
    unittest.main()

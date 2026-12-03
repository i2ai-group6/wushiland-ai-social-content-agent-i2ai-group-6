import unittest
from datetime import date

from wushiland import ui
from wushiland.agent import generate

NBSP = " "


class StoryboardTests(unittest.TestCase):
    def test_script_line_is_split_into_parts(self):
        beat = ui.parse_beat('0-5s. On screen: Earl Grey Milk Tea: Single or Double? '
                             'Voice: "New here?" Action: Staff member sets two cups side by side.')
        self.assertEqual(beat, {"time": "0–5s", "screen": "Earl Grey Milk Tea: Single or Double?",
                                "voice": "New here?", "action": "Staff member sets two cups side by side"})

    def test_no_voice_and_unknown_lines(self):
        beat = ui.parse_beat("5 – 12 s On screen: Single | Double Voice: none Action: Points at each cup.")
        self.assertEqual(beat["time"], "5–12s")
        self.assertIsNone(beat["voice"])
        self.assertIsNone(ui.parse_beat("Staff hold up the cup."))
        self.assertIsNone(ui.parse_shot("A close-up of the cup."))

    def test_shot_line_is_split_into_parts(self):
        shot = ui.parse_shot("Camera: phone on stand, medium, still. Show: two iced cups. Length: 5 seconds.")
        self.assertEqual(shot, {"camera": "phone on stand, medium, still", "show": "two iced cups",
                                "length": "5s"})

    def test_lines_in_another_shape_are_still_shown(self):
        board = ui.storyboard({"script": ["Staff <b>hold</b> the cup."], "shots": ["Close-up"]})
        self.assertIn("Staff &lt;b&gt;hold&lt;/b&gt; the cup.", board)
        self.assertIn("Close-up", board)


class LabelTests(unittest.TestCase):
    def test_week_label(self):
        self.assertEqual(ui.week_label("2026-12-07", "2026-12-13"), f"Dec{NBSP}7 – 13, 2026")
        self.assertEqual(ui.week_label("2026-11-30", "2026-12-06", year=False), f"Nov{NBSP}30 – Dec{NBSP}6")
        self.assertEqual(ui.week_label("2026-12-28", "2027-01-03"),
                         f"Dec{NBSP}28, 2026 – Jan{NBSP}3, 2027")

    def test_platform(self):
        self.assertEqual(ui.platform("https://www.tiktok.com/@shop/video/1"), "TikTok")
        self.assertEqual(ui.platform("https://www.instagram.com/reel/1"), "Instagram")
        self.assertEqual(ui.platform("not a link"), "Video")

    def test_every_icon_has_a_rule_and_unknown_icons_fail(self):
        rules = ui.icon_rules()
        for name in ui.ICONS:
            self.assertIn(f".wl-i--{name}{{", rules.replace(" ", ""))
        with self.assertRaises(KeyError):
            ui.icon("no-such-icon")


class EscapingTests(unittest.TestCase):
    """Model, caption and plan text is shown as text, never as HTML."""

    def test_brief_card_escapes_model_text(self):
        brief = generate(date(2026, 12, 7), as_of=date(2026, 12, 7))["briefs"][0]
        unsafe = {**brief, "hook": "<img src=x onerror=alert(1)>", "concept": "<script>alert(1)</script>",
                  "product": "Tea & <b>Milk</b>"}
        card = ui.brief_card(1, unsafe, "<i>Milk Tea</i>", approved=False)
        for raw in ("<img src=x", "<script>", "<b>Milk</b>", "<i>Milk Tea</i>"):
            self.assertNotIn(raw, card)
        self.assertIn("&lt;script&gt;", card)
        self.assertIn("Tea &amp; &lt;b&gt;Milk&lt;/b&gt;", card)

    def test_alerts_and_run_log_escape_text(self):
        card = ui.alert_card({"date": "<u>today</u>", "label": "<b>tag</b>", "reason": "a < b",
                              "idea": "<script>x</script>"})
        self.assertNotIn("<script>", card)
        self.assertNotIn("<b>tag</b>", card)
        log = ui.trace(['Agent tool 1: get_menu_products({}) Result: "<script>"'])
        self.assertNotIn("<script>", log)
        self.assertIn("1 step, 1 agent tool call.", log)


if __name__ == "__main__":
    unittest.main()

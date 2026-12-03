import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from wushiland import dashboard
from wushiland.agent import generate


class DashboardTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_password(self):
        self.assertTrue(dashboard.password_matches("long-password", "long-password"))
        self.assertFalse(dashboard.password_matches("", ""))
        self.assertFalse(dashboard.password_matches("x", "long-password"))

    def test_daily_limit(self):
        day = date(2026, 12, 3)
        self.assertEqual([dashboard.use_allowance(self.folder, "plans", 2, day) for _ in range(3)],
                         [True, True, False])
        self.assertTrue(dashboard.use_allowance(self.folder, "plans", 2, date(2026, 12, 4)))

    def test_allowance_left_counts_without_using(self):
        day = date(2026, 12, 3)
        self.assertEqual(dashboard.allowance_left(self.folder, "chats", 3, day), 3)
        dashboard.use_allowance(self.folder, "chats", 3, day)
        self.assertEqual([dashboard.allowance_left(self.folder, "chats", 3, day) for _ in range(2)], [2, 2])
        self.assertEqual(dashboard.allowance_left(self.folder, "plans", 3, day), 3)

    def test_edits_are_checked_before_approval(self):
        result = generate(date(2026, 12, 7), as_of=date(2026, 12, 7))
        brief = result["briefs"][0]
        with self.assertRaisesRegex(ValueError, "price or offer"):
            dashboard.approve(self.folder, result, brief, {"hook": "Half price"}, "Tester")
        with self.assertRaisesRegex(ValueError, "name"):
            dashboard.approve(self.folder, result, brief, {}, " ")
        dashboard.approve(self.folder, result, brief, {"hook": "A calm tea break"}, "Tester")
        dashboard.approve(self.folder, result, brief, {"hook": "A quiet tea break"}, "Tester")
        records = dashboard.approvals_for(self.folder, result)
        self.assertEqual(len(records), 1)
        redrafted = {**result, "briefs": [{**brief, "hook": "A different draft"}]}
        self.assertEqual(dashboard.approvals_for(self.folder, redrafted), [])
        self.assertIn("A quiet tea break", dashboard.submission_text(records))


if __name__ == "__main__":
    unittest.main()

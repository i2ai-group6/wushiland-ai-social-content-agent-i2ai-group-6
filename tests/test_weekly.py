import io
import json
import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from wushiland import weekly


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        env = patch.dict(os.environ, {"ANTHROPIC_API_KEY": "", "WUSHILAND_WEBHOOK_URL": "",
                                      "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "",
                                      "WUSHILAND_EMAIL_FROM": "", "WUSHILAND_EMAIL_PASSWORD": "",
                                      "WUSHILAND_EMAIL_TO": "",
                                      "WUSHILAND_LEDGER": str(self.folder / "spend.json")})
        env.start()
        self.addCleanup(env.stop)

    def test_week_starts_on_monday(self):
        self.assertEqual(weekly.week_start(date(2026, 12, 3)), date(2026, 11, 30))
        self.assertEqual(weekly.week_start(date(2026, 11, 30)), date(2026, 11, 30))
        self.assertEqual(weekly.week_start(date(2026, 11, 30), 1), date(2026, 12, 7))

    def test_report_is_saved_and_labelled_without_a_key(self):
        result, path = weekly.run(date(2026, 11, 30), self.folder, date(2026, 11, 30))
        text = path.read_text()
        self.assertEqual(result["mode"], "Templates")
        self.assertIn("TEMPLATE FALLBACK", text)
        self.assertIn("SIMULATED", text)
        self.assertNotIn("How this was produced", weekly.staff_message(text))
        self.assertFalse(weekly.already_done(path))

    def test_main_does_not_print_report_contents(self):
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(weekly.main(["--runtime", str(self.folder)]), 0)
        self.assertIn("Saved", out.getvalue())
        self.assertNotIn("Script:", out.getvalue())

    def test_finished_week_is_not_paid_for_twice(self):
        start = weekly.week_start(date.today())
        with patch("wushiland.weekly.datetime") as clock:
            clock.now.return_value.date.return_value = date.today()
            reports = self.folder / "reports"
            reports.mkdir()
            (reports / f"week-{start}.json").write_text(json.dumps({"mode": "LLM-assisted"}))
            with patch("wushiland.weekly.run") as run:
                self.assertEqual(weekly.main(["--runtime", str(self.folder)]), 0)
                run.assert_not_called()

    def test_email_sends_without_leaking_the_password(self):
        env = {"WUSHILAND_EMAIL_FROM": "app@example.com", "WUSHILAND_EMAIL_PASSWORD": "abcd efgh",
               "WUSHILAND_EMAIL_TO": "one@example.com, two@example.com"}
        with patch.dict(os.environ, env):
            with patch("wushiland.weekly.smtplib.SMTP_SSL") as smtp:
                self.assertTrue(weekly.notify("# Weekly video briefs\n\nBody\n"))
            server = smtp.return_value.__enter__.return_value
            server.login.assert_called_once_with("app@example.com", "abcdefgh")
            sent = server.send_message.call_args.args[0]
            self.assertEqual(sent["Subject"], "Weekly video briefs")
            self.assertEqual(sent["To"], "one@example.com, two@example.com")
            with patch("wushiland.weekly.smtplib.SMTP_SSL", side_effect=OSError("abcdefgh")):
                with self.assertRaises(ValueError) as error:
                    weekly.notify("hello")
            self.assertNotIn("abcd", str(error.exception))
        with patch.dict(os.environ, {**env, "WUSHILAND_EMAIL_TO": ""}):
            with self.assertRaises(ValueError):
                weekly.notify("hello")

    def test_telegram_sends_in_parts_without_leaking_the_token(self):
        env = {"TELEGRAM_BOT_TOKEN": "123:SECRET", "TELEGRAM_CHAT_ID": "-100200"}
        with patch.dict(os.environ, env):
            with patch("wushiland.weekly.urlopen") as send:
                self.assertTrue(weekly.notify("line\n" * 2000))
            self.assertGreater(send.call_count, 1)
            self.assertLessEqual(len(json.loads(send.call_args.args[0].data)["text"]), 3900)
            with patch("wushiland.weekly.urlopen", side_effect=TimeoutError):
                with self.assertRaises(ValueError) as error:
                    weekly.notify("hello")
            self.assertNotIn("SECRET", str(error.exception))
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "123:SECRET", "TELEGRAM_CHAT_ID": ""}):
            with self.assertRaises(ValueError):
                weekly.notify("hello")

    def test_webhook_splits_long_reports_and_rejects_other_hosts(self):
        os.environ["WUSHILAND_WEBHOOK_URL"] = "https://example.com/hook"
        with self.assertRaises(ValueError):
            weekly.notify("hello")
        os.environ["WUSHILAND_WEBHOOK_URL"] = "https://discord.com/api/webhooks/test"
        with patch("wushiland.weekly.urlopen") as send:
            self.assertTrue(weekly.notify("line\n" * 1000))
        self.assertGreater(send.call_count, 1)
        for call in send.call_args_list:
            body = json.loads(call.args[0].data)
            self.assertLessEqual(len(body["content"]), 2000)
            self.assertEqual(body["allowed_mentions"], {"parse": []})


if __name__ == "__main__":
    unittest.main()

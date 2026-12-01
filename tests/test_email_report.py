import os
import unittest
from unittest.mock import patch

from wushiland import weekly
from wushiland.email_report import weekly_email

VIDEO = "https://www.tiktok.com/@shop/video/1"


def sample(mode="LLM-assisted"):
    brief = {"product": "Black Milk Tea", "hook": "New <here>?", "concept": "Show the choices.",
             "script": ["Line one", "Line two", "Line three"], "shots": ["Shot one", "Shot two", "Shot three"],
             "posting_time": "2026-11-30T12:00:00-05:00", "rationale": ["Private reasoning"],
             "sources": ["menu"], "staff_review": "Confirm filming consent before publishing."}
    review = {"label": "bobatea", "decision": "watch", "reason": "Long evidence paragraph",
              "language_note": "Warning: check that this suits local customers.", "evidence_urls": [VIDEO],
              "product": "Matcha Latte", "adaptation_concept": "Similar matcha, without the fruit.",
              "creative_draft": {"hook": "Green break"},
              "evidence": [{"source_url": VIDEO, "language": "es", "country": "BO", "translation": "Hello",
                            "metrics": {"likes": 1234, "plays": 56789}}]}
    skipped = {**review, "label": "rejected-topic", "decision": "reject"}
    return {"start": "2026-11-30", "end": "2026-12-06", "mode": mode, "briefs": [brief],
            "weather": {"condition": "cold", "fahrenheit": 40}, "trace": ["Technical step"],
            "trend_evidence": {"snapshot_at": "2026-11-30T13:00:00+00:00"},
            "trend_reviews": [review, skipped]}


class EmailReportTests(unittest.TestCase):
    def test_both_versions_carry_what_staff_need(self):
        text, html = weekly_email(sample(), 1.5, 20)
        self.assertEqual(text.splitlines()[0], "Weekly video briefs: Nov 30 to Dec 6")
        for version in (text, html):
            for wanted in ("Mon Nov 30, 12:00 PM ET", "Line three", "Shot three", "SIMULATED", VIDEO,
                           "Posted from: Bolivia", "Caption translated by AI: Hello", "filming consent",
                           "check that this suits local customers", "Nothing has been posted", "1,234 likes, 56,789 views",
                           "Closest menu drink: Matcha Latte. Idea (unreviewed): Similar matcha"):
                self.assertIn(wanted, version)
            for unwanted in ("Private reasoning", "Technical step", "Long evidence paragraph",
                             "rejected-topic", "TEMPLATE FALLBACK", "##"):
                self.assertNotIn(unwanted, version)

    def test_outside_text_cannot_add_html(self):
        html = weekly_email(sample(), 0, 20)[1]
        self.assertIn("New &lt;here&gt;?", html)
        self.assertNotIn("<here>", html)

    def test_templates_and_failed_collection_are_flagged(self):
        for version in weekly_email(sample("Templates"), 0, 20, ["Saved data is used."]):
            self.assertIn("TEMPLATE FALLBACK", version)
            self.assertIn("Data warning: Saved data is used.", version)

    def test_email_has_a_plain_and_a_formatted_part(self):
        env = {"WUSHILAND_EMAIL_FROM": "app@example.com", "WUSHILAND_EMAIL_PASSWORD": "abcd",
               "WUSHILAND_EMAIL_TO": "one@example.com", "TELEGRAM_BOT_TOKEN": "",
               "TELEGRAM_CHAT_ID": "", "WUSHILAND_WEBHOOK_URL": ""}
        with patch.dict(os.environ, env), patch("wushiland.weekly.smtplib.SMTP_SSL") as smtp:
            self.assertTrue(weekly.notify(*weekly_email(sample(), 0, 20)))
        sent = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(sent["Subject"], "Weekly video briefs: Nov 30 to Dec 6")
        self.assertEqual([part.get_content_type() for part in sent.iter_parts()], ["text/plain", "text/html"])


if __name__ == "__main__":
    unittest.main()

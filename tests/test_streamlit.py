"""Runs the whole staff page against a saved plan that has trend videos and alerts."""
import json
import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None

from wushiland.agent import generate

PAGE = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")
PASSWORD = "test-password-1"


@unittest.skipIf(AppTest is None, "Streamlit is not installed")
class StaffPageTests(unittest.TestCase):
    def test_every_tab_renders_with_videos_and_alerts(self):
        # All records below are invented for tests.
        video = {"source_url": "https://www.tiktok.com/@synthetic/video/1/", "caption": "Solo prueba",
                 "published_at": "2027-01-03T00:00:00+00:00", "metrics": {"plays": 5},
                 "language": "es", "country": "MX", "translation": "Just a test"}
        result = generate(date(2027, 1, 4), as_of=date(2027, 1, 4))
        result["trend_reviews"] = [{"candidate_id": "c1", "label": "synthetic", "decision": "watch",
                                    "reason": "Test only", "language_note": "Warning: test only",
                                    "evidence": [video], "evidence_urls": [video["source_url"]]}]
        alert = {"date": "2027-01-04", "label": "synthetic", "reason": "Test", "idea": "Test",
                 "links": [video["source_url"]], "language_note": "Warning: test only",
                 "translations": ["Just a test"]}
        with TemporaryDirectory() as folder:
            reports = Path(folder) / "reports"
            reports.mkdir()
            (reports / "week-2099-01-04.json").write_text(json.dumps(result))
            (Path(folder) / "alerts.json").write_text(json.dumps(
                {"alerts": [alert], "last_run": {"date": "2027-01-04", "qualifying": 1, "warming_up": False}}))
            env = {"APP_PASSWORD": PASSWORD, "ANTHROPIC_API_KEY": "", "WUSHILAND_RUNTIME": folder,
                   "WUSHILAND_LEDGER": str(Path(folder) / "spend.json")}
            # A shared report must not replace the invented one.
            with patch.dict(os.environ, env), patch("wushiland.chat.latest_result", return_value=result):
                page = AppTest.from_file(PAGE, default_timeout=60).run()
                page.text_input[0].set_value(PASSWORD)
                page.button[0].click().run()
        self.assertEqual([error.value for error in page.exception], [])
        shown = " ".join(item.value for item in page.text)
        self.assertIn("Not English (es). Posted from: Mexico.", shown)
        self.assertIn("Caption translated by AI: Just a test", shown)

    def test_staff_can_add_a_drink_from_the_menu_tab(self):
        saved = []
        with TemporaryDirectory() as folder:
            env = {"APP_PASSWORD": PASSWORD, "ANTHROPIC_API_KEY": "", "WUSHILAND_RUNTIME": folder,
                   "WUSHILAND_LEDGER": str(Path(folder) / "spend.json"), "GITHUB_MENU_TOKEN": "test-token"}
            with patch.dict(os.environ, env), \
                    patch("wushiland.menu_store.save_local", lambda menu: saved.append(("local", menu))), \
                    patch("wushiland.menu_store.save_github", lambda menu, *args: saved.append(("github", menu))):
                page = AppTest.from_file(PAGE, default_timeout=60).run()
                page.text_input[0].set_value(PASSWORD)
                page.button[0].click().run()
                names = [box for box in page.text_input if box.label == "Drink name"]
                names[0].set_value("Hojicha Latte")
                next(b for b in page.button if b.label == "Add drink").click().run()
        self.assertEqual([error.value for error in page.exception], [])
        self.assertEqual([kind for kind, _ in saved], ["local", "github"])
        self.assertIn("Hojicha Latte", {item["name"] for item in saved[0][1]})


if __name__ == "__main__":
    unittest.main()

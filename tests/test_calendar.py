import io
import json
import unittest
from datetime import date
from unittest.mock import patch

from wushiland import weather
from wushiland.agent import generate


class CalendarTests(unittest.TestCase):
    def test_no_brief_is_posted_on_a_game_day(self):
        for start in (date(2026, 11, 30), date(2026, 12, 14)):
            result = generate(start, as_of=start)
            games = {e["start"] for e in result["events"] if e["kind"] == "avoid"}
            self.assertTrue(games)
            self.assertFalse(games & {b["posting_time"][:10] for b in result["briefs"]})

    def test_finals_are_featured_and_breaks_change_audience(self):
        finals = generate(date(2026, 12, 7), as_of=date(2026, 12, 7))
        self.assertTrue(any("final exams" in b["concept"] for b in finals["briefs"]))
        recess = generate(date(2026, 12, 21), as_of=date(2026, 12, 21))
        self.assertIn("neighbors", recess["weather"]["audience"])

    def test_forecast_is_used_and_failure_stays_simulated(self):
        period = {"isDaytime": True, "startTime": "2026-12-08T06:00:00-05:00", "temperature": 30,
                  "shortForecast": "Snow Showers"}
        replies = [{"properties": {"forecast": "https://api.weather.gov/x"}},
                   {"properties": {"periods": [period]}}]
        base = {"condition": "mild", "fahrenheit": 50}
        with patch("wushiland.weather.urlopen",
                   side_effect=[io.BytesIO(json.dumps(r).encode()) for r in replies]):
            result = weather.apply_forecast(base, date(2026, 12, 7), date(2026, 12, 13))
        self.assertEqual((result["condition"], result["label"]), ("cold", "Forecast"))
        with patch("wushiland.weather.urlopen", side_effect=OSError):
            self.assertEqual(weather.apply_forecast(base, date(2026, 12, 7), date(2026, 12, 13)), base)


if __name__ == "__main__":
    unittest.main()

import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


class ScheduledJobTests(unittest.TestCase):
    def test_a_waiting_job_starts_from_the_newest_saved_data(self):
        for name in ("daily-check.yml", "weekly-report.yml"):
            text = (WORKFLOWS / name).read_text(encoding="utf-8")
            self.assertIn("group: shared-data", text, name)
            # Without this, a queued job reads the files from when it was queued.
            self.assertIn("ref: ${{ github.event.repository.default_branch }}", text, name)


if __name__ == "__main__":
    unittest.main()

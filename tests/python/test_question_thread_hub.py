import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_pages


class QuestionThreadHubTests(unittest.TestCase):
    def test_static_threads_hub_offers_question_builder(self):
        with tempfile.TemporaryDirectory() as tmp:
            thread = {
                "id": "resurrection",
                "title": "Where do the dead go?",
                "question": "How does hope after death develop?",
                "stops": [{"section": "II"}, {"section": "VII"}],
                "sections": {"earliest": "II", "latest": "VII"},
            }
            url = build_pages.thread_hub_page([thread], tmp)
            page = Path(tmp) / "threads" / "index.html"
            html = page.read_text(encoding="utf-8")
            self.assertEqual(url, build_pages.BASE + "/threads/")
            self.assertIn('href="../#/ask"', html)
            self.assertIn('href="../#/my-threads"', html)
            self.assertIn('href="../#/threads"', html)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""The stream card is a clock and a date, not a model.

The same date and hour must print the same titles, the opening lines must be
the library's own words, and a night hour must not be titled as the day.
"""

import json
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "broadcast.py")


def run(*args):
    result = subprocess.run(
        ["python3", TOOL, "--json", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


class BroadcastCardTest(unittest.TestCase):
    def test_same_date_is_the_same_card(self):
        first = run("--date", "2026-11-28", "--hour", "15")
        second = run("--date", "2026-11-28", "--hour", "15")
        self.assertEqual(first, second)
        self.assertEqual(first["mode"], "day")
        self.assertLessEqual(len(first["youtube_title"]), 100)
        self.assertLessEqual(len(first["kick_title"]), 100)
        self.assertLessEqual(len(first["short_title"]), 100)
        self.assertIn("thebookandme.com/stories/#/s/", first["description"])
        self.assertIn("not a claim", first["description"])
        self.assertNotIn("helps you sleep", first["description"].lower())

    def test_night_does_not_pretend_to_be_day(self):
        day = run("--date", "2026-11-28", "--hour", "8")
        night = run("--date", "2026-11-28", "--hour", "22")
        self.assertEqual(day["story_id"], night["story_id"])
        self.assertEqual(day["mode"], "day")
        self.assertEqual(night["mode"], "night")
        self.assertNotEqual(day["youtube_title"], night["youtube_title"])
        self.assertTrue(night["youtube_title"].startswith("Fall asleep to The Book"))
        self.assertIn("Retitle only", night["switch_rule"])

    def test_the_playlist_ending_is_not_a_new_show(self):
        ended = run("--date", "2026-11-28", "--hour", "22", "--because", "ended")
        self.assertEqual(ended["action"], "continue")
        self.assertIn("Song of the Sea", ended["loop_rule"])
        self.assertIn("Never end the stream", ended["loop_rule"])

    def test_opening_lines_are_the_library(self):
        # 2026-01-01's ordinal picks a stable story; whatever it is, the
        # quoted passage has to be a string the work file actually contains.
        card = run("--date", "2026-01-01", "--hour", "12")
        with open(os.path.join(ROOT, "docs", "data", "stories.json"), encoding="utf-8") as handle:
            stories = json.load(handle)
        story = next(item for item in stories["stories"] if item["id"] == card["story_id"])
        quoted = card["description"].split("“", 1)[1].split("”", 1)[0]
        self.assertGreater(len(quoted), 40)
        work_id = story["spans"][0]["work"]
        with open(os.path.join(ROOT, "docs", "data", "works", work_id + ".json"), encoding="utf-8") as handle:
            work = json.load(handle)
        first_sentence = quoted.split(". ", 1)[0]
        self.assertIn(first_sentence, json.dumps(work))

    def test_a_later_verse_range_does_not_open_at_verse_one(self):
        # Noah's vineyard is Genesis 9:18-29. The chapter begins at the
        # blessing. Quoting verse 1 would be a different story.
        card = run("--date", "2026-09-08", "--hour", "12")
        self.assertEqual(card["story_id"], "noah-s-vineyard")
        quoted = card["description"].split("“", 1)[1]
        self.assertTrue(quoted.startswith("The sons of Noah who went out from the ship"))
        self.assertNotIn("God blessed Noah", quoted)

    def test_adjacent_days_are_not_the_same_story_unless_the_shelf_is_one(self):
        first = run("--date", "2026-11-28", "--hour", "12")
        second = run("--date", "2026-11-29", "--hour", "12")
        self.assertNotEqual(first["story_id"], second["story_id"])


if __name__ == "__main__":
    unittest.main()

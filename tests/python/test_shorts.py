#!/usr/bin/env python3
"""The short brief, and the email excerpt it is cut from.

A model asked to "make a short of 1 Enoch 1" will otherwise write a verse
that is not in the book. The brief exists so the quotation it is given is
the chapter, and the brackets Charles used as apparatus are not part of the
sentence a voice reads out.
"""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_pages  # noqa: E402


class CharlesBracketsComeOffTheWordsStay(unittest.TestCase):
    def test_double_and_quadruple_brackets_unwrap(self):
        raw = ("the elect [[[[and]]]] righteous, and the wicked "
               "[[[[and godless]]]] [[and]] the rest")
        self.assertEqual(
            build_pages.unwrap_charles(raw),
            "the elect and righteous, and the wicked and godless and the rest")

    def test_an_unclosed_run_does_not_survive_into_the_sentence(self):
        """1 Enoch 3 opens four brackets and never closes them."""
        self.assertEqual(
            build_pages.unwrap_charles("the trees [[[[seem as though they had withered"),
            "the trees seem as though they had withered")

    def test_a_single_pair_is_his_restoration_and_stays(self):
        self.assertEqual(build_pages.unwrap_charles("he [went] home"), "he [went] home")

    def test_the_weekly_file_does_not_still_carry_them(self):
        path = os.path.join(ROOT, "docs", "data", "weekly.json")
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
        self.assertNotIn("[[", raw, "an email excerpt still contains Charles's brackets")
        data = json.loads(raw)
        self.assertGreater(len(data["chapters"]), 100)
        self.assertTrue(data["chapters"][0]["excerpt"])


class TheAboutPageDoesNotClaimARecordingOfEveryChapter(unittest.TestCase):
    def test_the_sentence_was_replaced(self):
        with open(os.path.join(ROOT, "tools", "build_pages.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("one audio file per chapter", src)
        self.assertIn("Not every chapter has a file yet", src)


class TheRulesLiveInOnePlace(unittest.TestCase):
    def test_the_reader_points_at_the_json_rather_than_restating_them(self):
        with open(os.path.join(ROOT, "docs", "assets", "app.js"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("thebookandme.com/shorts.json", src)
        self.assertIn("Copy a short brief", src)


class TheShortsPageLinksEveryPublishedShort(unittest.TestCase):
    def test_each_listed_short_is_a_link_and_ids_are_well_formed(self):
        import tempfile
        shorts = build_pages.published_shorts()
        self.assertGreater(len(shorts), 20)
        ids = [s["id"] for s in shorts]
        self.assertEqual(len(ids), len(set(ids)), "a Short is listed twice")
        brief = {"title": "t", "section": "s", "quotation": "q", "context": "c",
                 "url": build_pages.BASE + "/read/x/1/"}
        with tempfile.TemporaryDirectory() as tmp:
            build_pages.write_shorts(tmp, [brief])
            with open(os.path.join(tmp, "shorts", "index.html"), encoding="utf-8") as fh:
                page = fh.read()
            with open(os.path.join(tmp, "shorts.json"), encoding="utf-8") as fh:
                payload = json.load(fh)
        for i in ids:
            self.assertIn("https://www.youtube.com/shorts/" + i, page)
        self.assertIn('"@type":"ItemList"', page)
        self.assertIn("Copy the YouTube brief", page)
        self.assertIn("Copy the TikTok post", page)
        self.assertIn("Copy the X post", page)
        self.assertIn("Copy the Pinterest pin", page)
        self.assertIn("Copy the Kick line", page)
        self.assertIn('id="short-week"', page)
        self.assertEqual(payload["channels"],
                         ["youtube", "tiktok", "x", "pinterest", "kick"])


class TheScoreboardIsTheDecemberSixthLine(unittest.TestCase):
    """The numbers to beat on 13 December 2026. Ads stay at zero."""

    def test_every_row_is_present_and_ads_stay_zero(self):
        with open(os.path.join(ROOT, "tools", "scoreboard.json"), encoding="utf-8") as fh:
            board = json.load(fh)
        self.assertEqual(board["as_of"], "2026-12-06")
        self.assertEqual(board["beat_by"], "2026-12-13")
        metrics = board["metrics"]
        self.assertEqual(set(metrics), set(board["sources"]))
        self.assertEqual(metrics["youtube_subscribers"], 64)
        self.assertEqual(metrics["youtube_views_all_time"], 16039)
        self.assertEqual(metrics["sitemap_urls_indexed"], 0)
        self.assertEqual(metrics["sitemap_urls"], 2852)
        self.assertEqual(metrics["search_impressions_7d"], 0)
        self.assertEqual(metrics["site_visits_7d"], 118)
        self.assertEqual(metrics["stripe_revenue_usd"], 0)
        self.assertEqual(metrics["google_ads_spend_usd"], 0)
        self.assertEqual(metrics["x_followers"], 58)
        self.assertEqual(metrics["tiktok_followers"], 0)
        self.assertEqual(metrics["tiktok_videos"], 8)
        self.assertEqual(metrics["kick_followers"], 28)
        self.assertEqual(metrics["pinterest_followers"], 0)


if __name__ == "__main__":
    unittest.main()

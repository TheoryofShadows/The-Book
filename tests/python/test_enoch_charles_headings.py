"""Charles 1917 headings sit above the chapter, not in the verses or the voice."""

from __future__ import annotations

import json
import os
import unittest

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "tools"))

import enoch_charles_headings as headings  # noqa: E402


DATA = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir,
                    "docs", "data", "works")


class ExtractAlts(unittest.TestCase):

    def test_splits_the_invented_label_into_charles_siglum(self):
        verses = [{"v": "2", "t": "Ethiopic text. Greek version: 2. Greek text."}]
        headings.extract_alts(verses)
        self.assertEqual(verses[0]["t"], "Ethiopic text.")
        self.assertEqual(verses[0]["alts"], [{"label": "G^g", "t": "2. Greek text."}])

    def test_accepts_the_siglum_itself(self):
        verses = [{"v": "1", "t": "Ethiopic. G^g 1. Greek."}]
        headings.extract_alts(verses)
        self.assertEqual(verses[0]["t"], "Ethiopic.")
        self.assertEqual(verses[0]["alts"][0]["label"], "G^g")
        self.assertEqual(verses[0]["alts"][0]["t"], "1. Greek.")

    def test_leaves_a_verse_without_a_parallel_alone(self):
        verses = [{"v": "1", "t": "And thence I went."}]
        headings.extract_alts(verses)
        self.assertEqual(verses[0]["t"], "And thence I went.")
        self.assertNotIn("alts", verses[0])


class SearchableText(unittest.TestCase):

    def test_includes_the_greek_words_but_not_the_siglum_or_subtitle(self):
        chapter = {
            "subtitles": ["VI-XI. The Fall of the Angels."],
            "verses": [{
                "v": "2",
                "t": "hollow places",
                "alts": [{"label": "G^g", "t": "a fountain of water"}],
            }],
        }
        blob = headings.searchable_text(chapter)
        self.assertIn("hollow places", blob)
        self.assertIn("fountain of water", blob)
        self.assertNotIn("G^g", blob)
        self.assertNotIn("Fall of the Angels", blob)


class BuiltWork(unittest.TestCase):
    """Against the parsed work files, once tools/parse_book.py has been run."""

    def _chapter(self, work_id, n):
        path = os.path.join(DATA, work_id + ".json")
        if not os.path.exists(path):
            self.skipTest("parsed work files are not in the tree yet")
        work = json.load(open(path, encoding="utf-8"))
        for chapter in work["chapters"]:
            if chapter["n"] == n:
                return chapter
        self.fail("chapter %s missing from %s" % (n, work_id))

    def test_chapter_six_opens_with_charles_heading(self):
        chapter = self._chapter(
            "1-enoch-the-book-of-the-watchers-chapters-1-36", 6)
        self.assertTrue(chapter.get("subtitles"))
        self.assertTrue(chapter["subtitles"][0].startswith(
            "VI-XI. The Fall of the Angels"))
        joined = " ".join(v["t"] for v in chapter["verses"])
        self.assertNotIn("VI-XI", joined)
        self.assertNotIn("The Fall of the Angels", joined)

    def test_greek_parallels_carry_charles_siglum_not_invented_wording(self):
        chapter = self._chapter(
            "1-enoch-the-book-of-the-watchers-chapters-1-36", 22)
        alts = [alt for v in chapter["verses"] for alt in v.get("alts") or []]
        self.assertTrue(alts)
        self.assertTrue(all(alt["label"] == "G^g" for alt in alts))
        blob = " ".join(v["t"] for v in chapter["verses"])
        self.assertNotIn("Greek version", blob)
        self.assertNotIn("G^g", blob)

    def test_the_noachic_heading_is_not_left_in_chapter_fifty_four(self):
        chapter = self._chapter(
            "1-enoch-the-book-of-parables-chapters-37-71", 54)
        joined = " ".join(v["t"] for v in chapter["verses"])
        self.assertNotIn("Noachic Fragment", joined)
        self.assertTrue(any("Noachic Fragment" in s for s in chapter["subtitles"]))

    def test_every_mapped_heading_is_charles_and_sits_on_that_chapter(self):
        self.assertIn(6, headings.SUBTITLES)
        self.assertTrue(headings.SUBTITLES[6][0].startswith("VI-XI."))
        # No heading is stored as a verse number.
        for n, rows in headings.SUBTITLES.items():
            for row in rows:
                self.assertFalse(row[:1].isdigit(), row)


if __name__ == "__main__":
    unittest.main()

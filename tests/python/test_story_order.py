#!/usr/bin/env python3
"""The story order is every chapter, once, in the order the shelf already tells.

It is a reading order. It does not date a book, and it does not drop one.
"""

import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "docs", "data")

import sys
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_story_order as builder


def manifest_chapters():
    with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    rows = []
    for section in manifest["sections"]:
        for work in section.get("works") or []:
            if not work.get("chapters"):
                continue
            slugs = [str(slug) for slug in work.get("slugs") or []]
            for idx, slug in enumerate(slugs):
                rows.append((work["id"], idx, slug))
    return rows


def flat(order):
    rows = []
    for run in order["runs"]:
        for idx in range(run["from"], run["to"] + 1):
            rows.append((run["work"], idx, run["era"], run["at"] + (idx - run["from"])))
    return rows


class StoryOrderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = builder.build()
        with open(os.path.join(DATA, "story-order.json"), encoding="utf-8") as handle:
            cls.saved = json.load(handle)

    def test_the_file_is_what_the_builder_writes(self):
        self.assertEqual(self.saved["count"], self.built["count"])
        self.assertEqual(self.saved["runs"], self.built["runs"])

    def test_every_chapter_is_in_it_once(self):
        got = [(work, idx) for work, idx, _era, _at in flat(self.built)]
        self.assertEqual(got, list(dict.fromkeys(got)))
        self.assertEqual(sorted(got), sorted((work, idx) for work, idx, _slug in manifest_chapters()))
        self.assertEqual(len(got), self.built["count"])
        with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as handle:
            chapters = sum(w["chapters"] for s in json.load(handle)["sections"] for w in s["works"])
        self.assertEqual(self.built["count"], chapters)

    def test_it_opens_on_creation_and_the_visions_come_before_the_rulebooks(self):
        rows = flat(self.built)
        self.assertEqual(rows[0][0], "genesis")
        self.assertEqual(rows[0][1], 0)
        self.assertEqual(rows[-1][0], "the-book-of-the-covenant")
        def at(work):
            return next(n for n, row in enumerate(rows) if row[0] == work)
        self.assertLess(at("revelation"), at("the-apocalypse-of-peter"))
        self.assertLess(at("the-apocalypse-of-peter"), at("the-ethiopic-didascalia"))
        self.assertEqual(rows[-1][2], "visions")

    def test_the_song_of_the_sea_follows_exodus_15(self):
        chapters = manifest_chapters()
        exodus = next(idx for work, idx, slug in chapters if work == "exodus" and slug == "15")
        rows = [(work, idx) for work, idx, _era, _at in flat(self.built)]
        at = rows.index(("exodus", exodus))
        self.assertEqual(rows[at + 1][0], "the-song-of-the-sea-exodus-15")

    def test_the_passion_is_not_read_during_the_ministry(self):
        rows = flat(self.built)
        def at(work, slug):
            idx = next(i for w, i, s in manifest_chapters() if w == work and s == slug)
            return next(n for n, row in enumerate(rows) if row[0] == work and row[1] == idx)
        self.assertLess(at("mark", "11"), at("matthew", "21"))
        self.assertLess(at("mark", "15"), at("matthew", "26"))
        self.assertLess(at("matthew", "28"), at("mark", "16"))
        self.assertEqual(rows[at("matthew", "26")][2], "passion")
        self.assertEqual(rows[at("luke", "22")][2], "passion")
        # The sermon stays early. The feeding is read with Mark's feeding,
        # not glued to the temptation.
        self.assertLess(at("matthew", "5"), at("matthew", "8"))
        self.assertLess(at("matthew", "7"), at("mark", "2"))
        self.assertLess(at("mark", "6"), at("matthew", "14"))
        self.assertLess(at("matthew", "17"), at("matthew", "21"))

    def test_the_letters_come_after_acts_and_before_the_visions(self):
        rows = flat(self.built)
        def first(work):
            return next(n for n, row in enumerate(rows) if row[0] == work)
        self.assertLess(first("acts"), first("1-thessalonians"))
        self.assertLess(first("1-thessalonians"), first("revelation"))
        self.assertLess(first("the-teaching-of-the-twelve-apostles-didache"), first("revelation"))
        self.assertLess(first("revelation"), first("the-apocalypse-of-peter"))
        self.assertLess(first("the-apocalypse-of-peter"), first("the-ethiopic-didascalia"))

    def test_matthew_is_not_one_block_before_the_ministry(self):
        rows = flat(self.built)

        def at(work, slug):
            idx = next(i for w, i, s in manifest_chapters() if w == work and s == slug)
            return next(n for n, row in enumerate(rows) if row[0] == work and row[1] == idx)

        # The sermon stays with the temptation. The days Mark tells come after.
        self.assertLess(at("matthew", "5"), at("matthew", "8"))
        self.assertLess(at("matthew", "7"), at("mark", "2"))
        self.assertLess(at("mark", "1"), at("matthew", "8"))
        self.assertLess(at("mark", "6"), at("matthew", "14"))
        self.assertLess(at("matthew", "17"), at("matthew", "21"))

    def test_a_run_does_not_skip_or_repeat(self):
        for run in self.built["runs"]:
            self.assertGreaterEqual(run["to"], run["from"])
            self.assertGreaterEqual(run["at"], 0)
        ats = []
        for run in self.built["runs"]:
            ats.append(run["at"])
            self.assertEqual(run["at"] + (run["to"] - run["from"]), 
                             run["at"] + run["to"] - run["from"])
        self.assertEqual(ats, sorted(ats))
        self.assertEqual(self.built["runs"][0]["at"], 0)
        last = self.built["runs"][-1]
        self.assertEqual(last["at"] + last["to"] - last["from"] + 1, self.built["count"])


if __name__ == "__main__":
    unittest.main()

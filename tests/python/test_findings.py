#!/usr/bin/env python3
"""The accuracy report, against the library it describes.

docs/data/findings.json is prose, written by hand, and nothing regenerates
it. That is why it went on saying 1 Clement stopped at chapter 59, that
Ignatius to the Smyrnaeans had no chapter 13, and that the Ethiopian books
which are now in the volume were absent — for months after each of those
stopped being true. The audit cannot catch it. The audit checks the text.
This checks the page that tells a reader what the audit found.

A number in one of those sentences has to be the number in the data. A gap
this page says is still open has to still be open. A gap it says was closed
has to not be described, lower down, as open.
"""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from positions import POSITIONS  # noqa: E402


def findings_text():
    with open(os.path.join(ROOT, "docs", "data", "findings.json"),
              encoding="utf-8") as fh:
        data = json.load(fh)
    parts = [data["summary"]]
    for group in data["groups"]:
        parts.append(group["title"])
        parts.append(group["blurb"])
        for item in group["items"]:
            parts.append(item["claim"])
            parts.append(item["detail"])
    return "\n".join(parts)


def totals():
    with open(os.path.join(ROOT, "docs", "data", "manifest.json"),
              encoding="utf-8") as fh:
        return json.load(fh)["totals"]


def place_kinds():
    kinds = {}
    folder = os.path.join(ROOT, "docs", "data", "places")
    for name in os.listdir(folder):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as fh:
            data = json.load(fh)
        for place in data.values():
            if isinstance(place, dict) and place.get("kind"):
                kinds[place["kind"]] = kinds.get(place["kind"], 0) + 1
    return kinds


class TheNumbersMatchTheLibrary(unittest.TestCase):
    def setUp(self):
        self.text = findings_text()
        self.totals = totals()

    def test_the_chapter_count(self):
        self.assertIn(f"across all {self.totals['chapters']:,} chapters", self.text)

    def test_the_word_count(self):
        self.assertIn(f"{self.totals['words']:,} words are public-domain text",
                      self.text)

    def test_the_position_count(self):
        self.assertIn(f"Each of the {len(POSITIONS)} comparisons", self.text)

    def test_the_place_grades(self):
        kinds = place_kinds()
        self.assertIn(
            f"{kinds['point']:,} are identified locations, "
            f"{kinds['approximate']:,} are approximate, "
            f"{kinds['region']:,} are regions rather than points, and "
            f"{kinds['within']:,} are spots inside a larger city",
            self.text)
        self.assertIn(f"{sum(kinds.values()):,} places", self.text)


class ClosedGapsAreNotStillReportedOpen(unittest.TestCase):
    def setUp(self):
        self.text = findings_text()

    def test_clement_is_not_still_cut_off_at_59(self):
        self.assertNotIn("1 to 59", self.text)
        self.assertIn("chapter 65", self.text)

    def test_smyrnaeans_13_is_not_still_missing(self):
        self.assertNotIn("lacks chapter 13", self.text)
        self.assertIn("has chapter 13", self.text)

    def test_enoch_78_and_102_are_not_still_folded_in(self):
        self.assertNotIn("runs on under", self.text)
        self.assertIn("are their own chapters", self.text)


class TheEthiopianAbsencesAreTheCanonsPages(unittest.TestCase):
    """The accuracy report and the canons page have to name the same holes.

    They did not. The report was still listing books that had been added,
    and not listing the four that are actually absent.
    """

    def test_every_absent_book_is_named(self):
        with open(os.path.join(ROOT, "docs", "data", "canon.json"),
                  encoding="utf-8") as fh:
            absent = json.load(fh)["coverage"]["ethiopian"]["absent"]
        text = findings_text()
        for name in absent:
            self.assertIn(name, text, "the canons page says %s is absent and "
                          "the accuracy report does not" % name)

    def test_books_that_are_present_are_not_called_absent(self):
        text = findings_text()
        for name in ("the Ethiopic Didascalia", "the Sinodos",
                     "the Book of the Covenant"):
            # Named as printed, not as missing. The old sentence was
            # "the Ethiopic Didascalia, the Sinodos and the Book of the
            # Covenant are not."
            self.assertNotIn(name + " are not", text)
            self.assertNotIn(name + ", the Sinodos and the Book of the "
                             "Covenant are not", text)


class TheAuditDoesNotClaimToWriteThisPage(unittest.TestCase):
    def test_the_page_says_the_audit_does_not_generate_it(self):
        with open(os.path.join(ROOT, "docs", "assets", "app.js"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("does not generate this page", src)
        self.assertNotIn("reproduces every count on", src)


class TheHomePageDoesNotPromiseAReadingOfEveryChapter(unittest.TestCase):
    def test_the_written_order_lede_does_not_overclaim(self):
        with open(os.path.join(ROOT, "docs", "assets", "app.js"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("every chapter has a recorded reading", src)
        self.assertIn("rest are read by the device", src)


if __name__ == "__main__":
    unittest.main()

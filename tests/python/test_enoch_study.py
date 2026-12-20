#!/usr/bin/env python3
"""The Enoch study pages.

A second URL for every chapter would be a second copy of a text Google
already has. These pages are the part that is only this library: which
section a chapter belongs to, and Genesis 6 set beside the Watchers in the
words this volume already prints. A translation that is not in the library
is named as absent, not invented.
"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_pages  # noqa: E402

DATA = os.path.join(ROOT, "docs", "data")


class TheStudyPagesQuoteOnlyWhatIsPrinted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as fh:
            cls.manifest = json.load(fh)
        cls.tmp = tempfile.mkdtemp()
        cls.urls = build_pages.enoch_pages(cls.manifest, cls.tmp, data=DATA)

    def page(self, slug):
        path = os.path.join(self.tmp, "enoch", slug, "index.html")
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def test_seven_pages_each_with_its_own_canonical(self):
        self.assertEqual(len(self.urls), 8)
        hub = self.page("")
        self.assertIn('rel="canonical" href="https://thebookandme.com/enoch/"', hub)
        watchers = self.page("watchers")
        self.assertIn("https://thebookandme.com/enoch/watchers/", watchers)
        self.assertIn("../../read/1-enoch-the-book-of-the-watchers-chapters-1-36/6/", watchers)

    def test_quoted_page_sets_jude_beside_enoch_and_hedges_parallels(self):
        self.assertEqual(len(self.urls), 8)
        self.assertIn("https://thebookandme.com/enoch/quoted-in-the-bible/", self.urls)
        html = self.page("quoted-in-the-bible")
        self.assertIn('rel="canonical" href="https://thebookandme.com/enoch/quoted-in-the-bible/"', html)
        self.assertIn("About these also Enoch, the seventh from Adam, prophesied", html)
        self.assertIn("He cometh with ten thousands of His holy ones", html)
        self.assertIn("parallels, not word-for-word quotations", html)
        self.assertIn("../../threads/quoting-enoch/", html)
        self.assertIn("../../guide/#enoch", html)
        self.assertIn('href="../quoted-in-the-bible/"', self.page("watchers"))
        self.assertNotIn("[[[[", html)

    def test_quoted_page_and_pauls_journeys_end_with_the_optional_weekly_email_form(self):
        quoted = self.page("quoted-in-the-bible")
        self.assertEqual(quoted.count('<form class="signup" method="post" action="/api/subscribe">'), 1)
        self.assertIn('<input type="hidden" name="from" value="/enoch/quoted-in-the-bible/">', quoted)
        self.assertLess(quoted.index("Everything in the online library stays free forever."),
                        quoted.index('<form class="signup"'))
        for slug in ("watchers", "parables", "and-genesis-6"):
            self.assertNotIn('<form class="signup"', self.page(slug), slug)
        tmp = tempfile.mkdtemp()
        build_pages.load_context(DATA)
        build_pages.place_pages(self.manifest, {}, tmp)
        build_pages.pauls_journeys_page(tmp)
        with open(os.path.join(tmp, "journeys", "paul", "index.html"), encoding="utf-8") as fh:
            paul = fh.read()
        self.assertEqual(paul.count('<form class="signup" method="post" action="/api/subscribe">'), 1)
        self.assertIn('<input type="hidden" name="from" value="/journeys/paul/">', paul)
        self.assertLess(paul.index("This page and the whole library stay free."),
                        paul.index('<form class="signup"'))

    def test_genesis_6_is_the_librarys_own_words(self):
        html = self.page("and-genesis-6")
        self.assertIn("When men began to multiply on the surface of the ground", html)
        self.assertIn("beautiful and comely daughters", html)
        self.assertNotIn("[[[[", html)
        self.assertIn("../../read/genesis/6/", html)
        self.assertIn("../../read/jubilees/5/", html)
        self.assertIn("../../read/jude/1/", html)

    def test_what_is_not_printed_is_said_to_be_absent(self):
        hub = self.page("")
        self.assertIn("Richard Laurence", hub)
        self.assertIn("not in this volume", hub)
        self.assertIn("4Q201", hub)
        self.assertIn("does not mark chapters", hub)
        self.assertIn("Charles, 1917", hub)
        self.assertNotIn("Laurence, 1821, translates", hub)

    def test_enoch_hub_carries_weekly_signup_form(self):
        hub = self.page("")
        self.assertIn('action="/api/subscribe"', hub)
        self.assertIn('name="from" value="/enoch/"', hub)


if __name__ == "__main__":
    unittest.main()

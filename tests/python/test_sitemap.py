#!/usr/bin/env python3
"""The sitemap, and the date on it.

The list of URLs is checked by build_pages itself, which refuses to write a
file with a duplicate in it. What is checked here is the lastmod, because it
is the half that can be wrong while looking right.

A crawler cannot tell a page it read last week from one rewritten since
unless the file says so. On 2,724 pages belonging to a site with no
particular standing, that is the difference between being re-read and being
left alone -- and 2,240 of these pages are known to Google and not indexed.

But a date is only worth having while it is true. Google discounts the whole
file once it catches a site stamping every page with today, and the easy way
to arrive at that is a build that uses its own clock. So the rule these hold
is not "there is a date" but "the date is the day the text last moved, and a
rebuild that changes nothing does not move it".
"""

import datetime
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir, os.pardir, "tools"))

import build_pages                                            # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    os.pardir, os.pardir)
SITEMAP = os.path.join(ROOT, "docs", "sitemap.xml")


def read():
    with open(SITEMAP, encoding="utf-8") as fh:
        return fh.read()


class TheDate(unittest.TestCase):
    """What the lastmod says, and whether it is entitled to say it."""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(SITEMAP):
            raise unittest.SkipTest("no sitemap built yet")
        cls.xml = read()

    def test_every_url_carries_one(self):
        """A date on some pages and not others is worse than none: it invites
        the crawler to read the undated ones as unchanged."""
        locs = len(re.findall(r"<loc>", self.xml))
        mods = len(re.findall(r"<lastmod>", self.xml))
        self.assertEqual(locs, mods,
                         "%d URLs but %d dates" % (locs, mods))
        self.assertGreater(locs, 2000, "suspiciously few URLs")

    def test_it_is_a_date_a_crawler_will_accept(self):
        """W3C date, which is what the sitemap protocol asks for."""
        for stamp in set(re.findall(r"<lastmod>([^<]+)</lastmod>", self.xml)):
            self.assertRegex(stamp, r"^\d{4}-\d{2}-\d{2}$")
            datetime.date.fromisoformat(stamp)          # raises if not real

    def test_it_is_not_today_unless_today_is_true(self):
        """The failure this file exists to prevent.

        A build that stamps its own clock produces a sitemap that says every
        one of 2,724 pages changed this morning, every morning. That is not a
        small inaccuracy -- it is the thing that gets the dates ignored, so
        the honest pages lose the benefit along with the dishonest ones.

        Asserted against what git says about the text rather than against
        "not today", so that it still holds on the day the text really does
        change. Distinct dates are allowed: one corrected book must not
        move the date on every other book.
        """
        pairs = re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", self.xml)
        today = datetime.date.today().isoformat()
        stamps = {stamp for _, stamp in pairs}
        # One stamp, and that stamp is today, on every URL, is the failure
        # this file exists to prevent -- unless the text really did all move
        # today. Distinct dates are the honest case and are not capped at two.
        if stamps == {today}:
            # PAGES_DATE is set by hand when every chapter page changes, so it
            # is a true date even when it is today; the clock never is.
            self.assertIn(today, (build_pages.source_date(), build_pages.PAGES_DATE))

    def test_the_date_comes_from_the_text_not_the_clock(self):
        """source_date() answers with the last commit that touched the text.

        Checked against git directly rather than trusting the function to
        agree with itself.
        """
        got = subprocess.run(
            ["git", "-C", ROOT, "log", "-1", "--format=%cs",
             "--"] + build_pages.source_date_pathspec(),
            capture_output=True, text=True, encoding="utf-8", timeout=20)
        stamp = (got.stdout or "").strip()
        if not stamp:
            self.skipTest("no git history here to check against")
        self.assertEqual(build_pages.source_date(), stamp)

    def test_building_twice_writes_the_same_date(self):
        """Because a date that moves on a build that changed nothing is the
        same lie told slowly."""
        first = build_pages.source_date()
        second = build_pages.source_date()
        self.assertEqual(first, second)


class TheFile(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(SITEMAP):
            raise unittest.SkipTest("no sitemap built yet")
        cls.xml = read()

    def test_it_names_the_live_site(self):
        """A sitemap listing another host is one a crawler discards whole."""
        hosts = set(re.findall(r"<loc>https://([^/]+)/", self.xml))
        self.assertEqual(hosts, {"thebookandme.com"}, sorted(hosts))

    def test_the_offline_copy_is_not_in_it(self):
        """robots.txt disallows the 13 MB single-file build. Listing it in the
        sitemap while disallowing it in robots is the site contradicting
        itself, which is the one thing this project holds itself to."""
        self.assertNotIn("/the-book.html", self.xml)
        self.assertIsNone(re.search(
            r"<loc>https://thebookandme.com/the-book(?:\.html)?/?</loc>",
            self.xml))



    def test_the_stories_page_is_in_it(self):
        """The Stories page is a real address, linked from home, and must be
        in the list a crawler is told to read. Leaving it out after adding
        the page is how 267 story links go undiscovered."""
        self.assertIn(
            "<loc>https://thebookandme.com/stories/</loc>", self.xml)



class ASitemapBuiltOnItsOwn(unittest.TestCase):
    """The file in docs/ is gitignored, so the tests above skip on a fresh
    checkout. These build a sitemap in a temporary folder and check the
    dates and the Stories URL there, which is what the deploy actually
    ships."""

    def test_overlay_files_do_not_move_the_text_date(self):
        """stories.json and the English word list are not part of the text
        date. On a shallow checkout git only has this commit, and reports
        every file as added today, so the date itself is not checked unless
        the history is deep enough to see an older text commit."""
        spec = build_pages.source_date_pathspec()
        for name in build_pages.SOURCE_DATE_EXCLUDES:
            self.assertIn(":(exclude)docs/data/" + name, spec)
        got = subprocess.run(
            ["git", "-C", ROOT, "log", "-1", "--format=%H", "--"] + spec,
            capture_output=True, text=True, encoding="utf-8", timeout=20)
        stamp = (got.stdout or "").strip()
        if not stamp:
            self.skipTest("no git history here to check against")
        parent = subprocess.run(
            ["git", "-C", ROOT, "rev-parse", "--verify", stamp + "^"],
            capture_output=True, text=True, encoding="utf-8", timeout=20)
        if parent.returncode != 0:
            self.skipTest("git history is too shallow to date the text")
        self.assertEqual(build_pages.source_date(),
                         subprocess.run(
                             ["git", "-C", ROOT, "log", "-1", "--format=%cs",
                              stamp],
                             capture_output=True, text=True, encoding="utf-8",
                             timeout=20).stdout.strip())

    def test_stories_is_in_a_freshly_built_sitemap_with_honest_dates(self):
        import os
        import tempfile
        data = os.path.join(ROOT, "docs", "data")
        genesis = "https://thebookandme.com/read/genesis/1/"
        urls = [
            "https://thebookandme.com/",
            "https://thebookandme.com/stories/",
            "https://thebookandme.com/about/",
            genesis,
            "https://thebookandme.com/read/amos/8/",
        ]
        # Include one noted chapter if the notes file has any.
        notes = build_pages.load_notes(data)
        noted_url = None
        for key, note in notes.items():
            if "/" in key and note.get("updated"):
                work, slug = key.split("/", 1)
                noted_url = "https://thebookandme.com/read/%s/%s/" % (work, slug)
                urls.append(noted_url)
                break
        with tempfile.TemporaryDirectory() as tmp:
            os.symlink(data, os.path.join(tmp, "data"))
            build_pages.NOTE_DATES.clear()
            build_pages.sitemap(tmp, urls)
            with open(os.path.join(tmp, "sitemap.xml"), encoding="utf-8") as fh:
                xml = fh.read()
        self.assertIn("<loc>https://thebookandme.com/stories/</loc>", xml)
        pairs = dict(re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", xml))
        # The site's own pages move when that writing moves, not when a book does.
        self.assertEqual(pairs["https://thebookandme.com/"], build_pages.site_date())
        self.assertEqual(pairs["https://thebookandme.com/stories/"], build_pages.site_date())
        self.assertEqual(pairs["https://thebookandme.com/about/"], build_pages.site_date())
        works = build_pages.work_text_dates()
        # Genesis is older than the day every chapter page gained its note
        # block. A later edit to some other book must not move it. On a
        # shallow checkout there is no per-work date, and the floor is the
        # same day rather than today.
        self.assertEqual(
            pairs[genesis],
            build_pages._max_date(build_pages.PAGES_DATE, works.get("genesis"))
            or build_pages.PAGES_DATE)
        if noted_url:
            self.assertEqual(pairs[noted_url], build_pages.page_lastmod(noted_url))
        today = datetime.date.today().isoformat()
        if build_pages.PAGES_DATE != today and build_pages.site_date() != today:
            self.assertNotIn(today, set(pairs.values()))

    def test_one_corrected_book_does_not_redate_the_library(self):
        """The failure that stamped all 2,851 live URLs with one day.

        Enoch's text moving is a reason to re-read Enoch. It is not a reason
        to tell Google that Genesis moved too, which is how a sitemap gets
        its dates ignored.
        """
        import json
        import os
        import tempfile
        keys = ("BOOK_WORK_DATES", "BOOK_HUB_DATES", "BOOK_SITE_DATE")
        saved = {k: os.environ.get(k) for k in keys}
        os.environ["BOOK_WORK_DATES"] = json.dumps({
            "genesis": "2026-09-05",
            "1-enoch-the-book-of-the-watchers-chapters-1-36": "2026-12-05",
            "jubilees": "2026-12-05",
        })
        os.environ["BOOK_HUB_DATES"] = json.dumps({
            "manifest": "2026-12-05",
            "threads": "2026-12-05",
        })
        os.environ["BOOK_SITE_DATE"] = "2026-11-30"
        home = "https://thebookandme.com/"
        genesis = "https://thebookandme.com/read/genesis/1/"
        enoch = ("https://thebookandme.com/read/"
                 "1-enoch-the-book-of-the-watchers-chapters-1-36/6/")
        plan = "https://thebookandme.com/enoch-reading-plan/"
        contents = "https://thebookandme.com/contents/"
        urls = [home, "https://thebookandme.com/stories/",
                "https://thebookandme.com/about/", contents, plan,
                "https://thebookandme.com/read/genesis/", genesis, enoch,
                "https://thebookandme.com/read/jubilees/1/",
                "https://thebookandme.com/threads/the-dead/"]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.symlink(os.path.join(ROOT, "docs", "data"),
                           os.path.join(tmp, "data"))
                build_pages.NOTE_DATES.clear()
                # A dummy entry keeps sitemap() from reloading the real notes,
                # so this test is about the work dates and nothing else.
                build_pages.NOTE_DATES["sentinel"] = "2026-01-01"
                build_pages.sitemap(tmp, urls)
                with open(os.path.join(tmp, "sitemap.xml"), encoding="utf-8") as fh:
                    xml = fh.read()
        finally:
            build_pages.NOTE_DATES.clear()
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        pairs = dict(re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", xml))
        self.assertEqual(pairs[home], "2026-11-30")
        self.assertEqual(pairs["https://thebookandme.com/about/"], "2026-11-30")
        # A chapter is never older than PAGES_DATE, the day every chapter page
        # last changed in substance; past that, only its own work moves it.
        self.assertEqual(pairs[genesis], build_pages.PAGES_DATE)
        self.assertEqual(pairs["https://thebookandme.com/read/genesis/"],
                         build_pages._max_date("2026-11-21", build_pages.PAGES_DATE))
        self.assertEqual(pairs[enoch], build_pages._max_date("2026-12-05", build_pages.PAGES_DATE))
        floor = build_pages.PAGES_DATE
        self.assertEqual(pairs["https://thebookandme.com/read/jubilees/1/"],
                         build_pages._max_date("2026-12-05", floor))
        self.assertEqual(pairs[plan], build_pages._max_date("2026-12-05", floor))
        self.assertEqual(pairs[contents], build_pages._max_date("2026-12-05", floor))
        self.assertEqual(pairs["https://thebookandme.com/threads/the-dead/"],
                         build_pages._max_date("2026-12-05", floor))
        self.assertGreater(len(set(pairs.values())), 1)
        # Today may appear only because PAGES_DATE is today (the chapter pages
        # really changed); never because the build stamped its own clock.
        if floor != datetime.date.today().isoformat():
            self.assertNotIn(datetime.date.today().isoformat(), set(pairs.values()))




if __name__ == "__main__":
    unittest.main()


class TheSupportPage(unittest.TestCase):
    """/support/ is linked from every page's footer and is indexable while
    contributions are open, so both sitemaps must list it exactly once. The
    noindex thank-you and checkout-hop pages must stay out."""

    def test_support_is_listed_once_in_both_sitemaps(self):
        import tempfile
        with tempfile.TemporaryDirectory() as out:
            os.symlink(os.path.join(ROOT, "docs", "data"),
                       os.path.join(out, "data"))
            build_pages.build(out)
            for name in ("sitemap.xml", "sitemap-priority.xml"):
                with open(os.path.join(out, name), encoding="utf-8") as fh:
                    xml = fh.read()
                self.assertEqual(
                    xml.count("<loc>https://thebookandme.com/support/</loc>"), 1,
                    name)
                self.assertNotIn("thebookandme.com/support/thanks/", xml, name)
                self.assertNotIn("thebookandme.com/support/go/", xml, name)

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


def notes():
    return build_pages.load_notes(os.path.join(ROOT, "docs", "data"))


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
        change.
        """
        # A third kind of date is allowed, and only where it is true: a
        # chapter page carrying a hand-written note moved on the day the note
        # says it was written (docs/data/chapter_notes.json, "updated").
        noted = {}
        for key, note in notes().items():
            work, slug = key.split("/", 1)
            noted["https://thebookandme.com/read/%s/%s/" % (work, slug)] = note["updated"]
        pairs = re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", self.xml)
        text = max(build_pages.source_date(), build_pages.PAGES_DATE)
        own = max(text, build_pages.site_date())
        for loc, stamp in pairs:
            if loc in noted:
                self.assertEqual(stamp, max(text, noted[loc]), loc)
        stamps = {stamp for loc, stamp in pairs if loc not in noted}
        # Two clocks at most: the text's, and the site's own writing (home,
        # about, contact, privacy, press), which may only be newer.
        self.assertLessEqual(len(stamps), 2,
                             "got %r" % (sorted(stamps),))
        # The text pages move with the text, or with PAGES_DATE when the
        # generated pages themselves changed in substance.
        self.assertEqual(stamps, {text, own})
        # Every text page carries the text date, and only the five pages of
        # the site's own writing may carry the later one.
        later = [loc for loc in re.findall(
            r"<loc>([^<]+)</loc><lastmod>%s</lastmod>" % own, self.xml) if loc not in noted]
        own_urls = {"https://thebookandme.com/", "https://thebookandme.com/stories/"} | {
            "https://thebookandme.com/%s/" % p for p in build_pages.INFO_PAGES}
        if own != text:
            self.assertEqual(set(later), own_urls, later)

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
        text = max(build_pages.source_date(), build_pages.PAGES_DATE)
        own = max(text, build_pages.site_date())
        data = os.path.join(ROOT, "docs", "data")
        urls = [
            "https://thebookandme.com/",
            "https://thebookandme.com/stories/",
            "https://thebookandme.com/about/",
            "https://thebookandme.com/read/genesis/1/",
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
        self.assertEqual(pairs["https://thebookandme.com/"], own)
        self.assertEqual(pairs["https://thebookandme.com/stories/"], own)
        self.assertEqual(pairs["https://thebookandme.com/read/genesis/1/"], text)
        if noted_url:
            self.assertEqual(pairs[noted_url], max(text, notes[key]["updated"]))
        # The lie this is here to prevent: every URL stamped with today.
        today = datetime.date.today().isoformat()
        if text != today and own != today:
            self.assertNotIn(today, set(pairs.values()))




if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""The Bible study resources page links only to free things and promises nothing.

It is built by tools/build_pages.py. What is held here: every place it lists
opens a chapter that exists, the map guide links to /guide/ and takes no payment
here, no affiliate link or disclosure is written until a programme has
approved the site, and the page is reachable from the footer and the sitemap.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "tools"))
import build_pages                                              # noqa: E402

DOCS = os.path.join(HERE, os.pardir, os.pardir, "docs")


def flat(s):
    return " ".join(re.sub(r"<[^>]+>", " ", s).split())


class ResourcesPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DOCS, "data", "manifest.json"), encoding="utf-8") as fh:
            cls.manifest = json.load(fh)
        cls.out = tempfile.mkdtemp()
        try:
            os.symlink(os.path.join(DOCS, "data"), os.path.join(cls.out, "data"))
        except OSError:                      # no symlinks (Windows without rights)
            shutil.copytree(os.path.join(DOCS, "data"), os.path.join(cls.out, "data"))
        cls.url = build_pages.resources_page(cls.manifest, cls.out)
        with open(os.path.join(cls.out, "resources", "index.html"), encoding="utf-8") as fh:
            cls.html = fh.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_address_title_and_canonical(self):
        self.assertEqual(self.url, "https://thebookandme.com/resources/")
        self.assertIn('<link rel="canonical" href="https://thebookandme.com/resources/">', self.html)
        self.assertIn("<h1>Bible study resources</h1>", self.html)
        self.assertNotIn('content="noindex"', self.html)

    def test_every_place_opens_a_chapter_that_exists(self):
        wanted = sum(len(p) for _, p in build_pages.RESOURCE_PLACES)
        links = re.findall(r'<li><a href="\.\./read/([^/"]+)/([^/"]+)/">', self.html)
        self.assertEqual(len(links), wanted)
        slugs = {w["id"]: w.get("slugs") or []
                 for sec in self.manifest["sections"] for w in sec["works"]}
        for wid, slug in links:
            self.assertIn(slug, slugs.get(wid, []), "%s/%s" % (wid, slug))

    def test_the_place_list_names_each_place_once(self):
        names = [n for _, places in build_pages.RESOURCE_PLACES for n, *_ in places]
        self.assertEqual(len(names), len(set(names)))
        for n in names:
            self.assertEqual(self.html.count(">%s</a>" % n), 1, n)

    def test_map_guide_links_to_its_own_page_and_takes_no_payment_here(self):
        text = flat(self.html)
        self.assertIn('href="../guide/"', self.html)
        self.assertNotIn("coming soon", text.lower())
        for banned in ("$", "buy.stripe.com", "/support/go/", "checkout", "Buy now",
                       "Add to cart", "USD"):
            self.assertNotIn(banned, self.html, banned)

    def test_no_affiliate_link_or_disclosure_while_none_is_approved(self):
        self.assertEqual(build_pages.AFFILIATE_LINKS, [])
        self.assertNotIn("sponsored", self.html)
        self.assertNotIn("affiliate", self.html.lower())
        self.assertNotIn('id="recommended"', self.html)

    def test_only_this_site_and_the_two_channels_are_linked(self):
        for href in re.findall(r'href="(https?://[^"]+)"', self.html):
            ok = href.startswith(("https://www.youtube.com/@thebookandme",
                                  "https://kick.com/jonesproject",
                                  "https://thebookandme.com/"))
            self.assertTrue(ok, href)
        low = self.html.lower()
        for banned in ("tiktok", "instagram", "amazon.", "christianbook", "logos.com"):
            self.assertNotIn(banned, low)

    def test_internal_links_point_at_pages_the_site_builds(self):
        for href in set(re.findall(r'href="\.\./([a-z-]+)/"', self.html)):
            self.assertIn(href, {"contents", "stories", "enoch-reading-plan", "timeline",
                                 "threads", "support", "about", "contact", "privacy",
                                 "press", "shorts", "podcast", "enoch", "resources", "guide", "places", "discover"}, href)


class AffiliateBlock(unittest.TestCase):
    def test_empty_writes_nothing(self):
        self.assertEqual(build_pages.affiliate_block([]), "")

    def test_rows_come_with_the_disclosure_and_are_marked_sponsored(self):
        block = build_pages.affiliate_block([("A Bible atlas", "https://example.com/atlas?a=1&b=2", "Maps.")])
        self.assertIn("Disclosure:", block)
        self.assertIn(build_pages.e(build_pages.AFFILIATE_DISCLOSURE), block)
        self.assertIn('rel="sponsored noopener noreferrer"', block)
        self.assertIn("a=1&amp;b=2", block)


class Reachable(unittest.TestCase):
    def test_footer_links_to_it(self):
        self.assertIn('<a href="../resources/">Bible study resources</a>', build_pages.footer(1))

    def test_front_page_footer_links_to_it(self):
        with open(os.path.join(DOCS, "index.html"), encoding="utf-8") as fh:
            self.assertIn('<a href="/resources/">Bible study resources</a>', fh.read())

    def test_it_is_dated_like_the_other_information_pages(self):
        self.assertEqual(build_pages.page_lastmod("https://thebookandme.com/resources/"),
                         build_pages.page_lastmod("https://thebookandme.com/about/"))


if __name__ == "__main__":
    unittest.main()

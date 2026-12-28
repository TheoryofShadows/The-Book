#!/usr/bin/env python3
"""The map guide page sells one thing, honestly, and the deploy stages the PDF.

/guide/ is built by tools/build_pages.py: it names the price once per buy box,
links only to its own Stripe Payment Link, and is in the sitemap; its download
page is noindex and asks the Worker before offering anything. The PDF is not
in this repository: tools/deploy_cloudflare.py copies it in under a random path
and writes that path into the staged worker.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, os.pardir, os.pardir)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_pages                                              # noqa: E402
import deploy_cloudflare                                        # noqa: E402

DOCS = os.path.join(ROOT, "docs")


class GuidePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DOCS, "data", "manifest.json"), encoding="utf-8") as fh:
            cls.manifest = json.load(fh)
        cls.out = tempfile.mkdtemp()
        cls.url = build_pages.guide_pages(cls.manifest, cls.out)
        with open(os.path.join(cls.out, "guide", "index.html"), encoding="utf-8") as fh:
            cls.html = fh.read()
        with open(os.path.join(cls.out, "guide", "download", "index.html"), encoding="utf-8") as fh:
            cls.dl = fh.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_address(self):
        self.assertEqual(self.url, "https://thebookandme.com/guide/")
        self.assertIn('<link rel="canonical" href="https://thebookandme.com/guide/">', self.html)

    def test_the_only_payment_link_is_the_guide_link(self):
        self.assertEqual(re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', self.html), [])
        # Buy buttons are forms that POST, so following a link (GET) never opens a Checkout Session.
        self.assertEqual(re.findall(r'href="(/guide/go/[^"]*)"', self.html), [])
        forms = re.findall(r'<form class="guide-go" method="post" action="(/guide/go/(?:map|enoch|dead|worship))">'
                           r'<input type="hidden" name="ref" value="([^"]+)">'
                           r'<button type="submit" class="give" data-track="buy_click" data-src="([^"]+)">', self.html)
        self.assertEqual(sorted(set((a, r) for a, r, _ in forms)),
                         [("/guide/go/dead", "guide-page-dead"), ("/guide/go/enoch", "guide-page-enoch"),
                          ("/guide/go/map", "guide-page"), ("/guide/go/worship", "guide-page-worship")])
        self.assertIn(("/guide/go/worship", "guide-page-worship"), sorted(set((a, r) for a, r, _ in forms)))
        self.assertEqual(len(forms), 8)  # three hero buttons, the Map Guide buy box twice (top and bottom), the Enoch buy box, the dead packet buy box, and the For Pastors packet buy box

    def test_the_enoch_companion_is_listed_with_what_is_inside(self):
        self.assertIn('id="enoch-companion"', self.html)
        self.assertIn("The Book of Enoch Study &amp; Timeline Companion", self.html)
        for bit in ("All five parts of 1 Enoch", "Jude 14", "Dating notes", "Mount Hermon",
                    "instant PDF download"):
            self.assertIn(bit, self.html, bit)
        self.assertIn("$3", self.html)

    def test_the_dead_packet_is_listed_at_three_dollars(self):
        self.assertIn('id="where-do-the-dead-go"', self.html)
        self.assertIn("Where Do the Dead Go?", self.html)
        for bit in ("chronological timeline", "southern Babylonia map", "Al-Yahudu", "Qumran",
                    "reflection question", "chapters remain free"):
            self.assertIn(bit, self.html, bit)
        self.assertIn("$3 · 9 pages", self.html)
        self.assertIn('action="/guide/go/dead"', self.html)

    def test_the_for_pastors_packet_is_listed_at_two_dollars(self):
        self.assertIn('id="for-pastors"', self.html)
        self.assertIn("For Pastors — Available now", self.html)
        self.assertIn("They hated the worship", self.html)
        self.assertIn("$2 · Early adopter packet", self.html)
        for bit in ("A finished sermon manuscript built from the chronological library.",
                    "Amos 5:21–24, with Hosea 6:6, Isaiah 1:16–17, and Micah 6:8.",
                    "The wholesome claim",
                    "Worship that ignores justice is not neutral.",
                    "Complete spoken manuscript",
                    "Key verses printed in full",
                    "The chronological observation that makes the sermon possible",
                    "One clear claim and one question for the room",
                    "Every purchase helps support more research data, continued verification of the texts, and the next features on the site.",
                    "This is the first packet in an upcoming For Pastors series.",
                    "Ready for immediate use.",
                    "assets/guide/worship-cover.jpg",
                    "assets/guide/worship-timeline.jpg",
                    "assets/guide/worship-verses.jpg"):
            self.assertIn(bit, self.html, bit)
        self.assertIn('action="/guide/go/worship"', self.html)
        # The For Pastors section sits below the three $3 study guides.
        self.assertLess(self.html.index('id="where-do-the-dead-go"'), self.html.index('id="for-pastors"'))
        for keep in ("Bible Geography Map Guide", "Book of Enoch Companion", "Where Do the Dead Go?"):
            self.assertIn(keep, self.html, keep)

    def test_it_lists_every_place_and_the_count_matches(self):
        names = [n for _, ns in build_pages.GUIDE_PARTS for n in ns]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("%d places" % len(names), self.html)
        for n in names:
            self.assertIn(build_pages.e(n), self.html, n)

    def test_preview_images_exist(self):
        for src in re.findall(r'src="\.\./(assets/guide/[^"]+)"', self.html):
            self.assertTrue(os.path.isfile(os.path.join(DOCS, src)), src)

    def test_no_tip_affiliate_or_social_links(self):
        low = self.html.lower()
        for banned in ("tiktok", "instagram", "amazon.", "ko-fi", "patreon", "sponsored"):
            self.assertNotIn(banned, low)

    def test_download_page_is_noindex_and_holds_no_file_address(self):
        self.assertIn('<meta name="robots" content="noindex">', self.dl)
        self.assertIn("assets/guide-download.js", self.dl)
        self.assertNotIn(".pdf", self.dl.lower())

    def test_a_link_that_is_not_stripe_is_refused(self):
        with self.assertRaises(SystemExit):
            build_pages.guide_pages(self.manifest, self.out, link="https://example.com/pay")


class StageGuide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.site = os.path.join(self.tmp, "site")
        os.makedirs(self.site)
        with open(os.path.join(ROOT, "worker", "worker.js"), encoding="utf-8") as fh:
            code = fh.read()
        self.worker = os.path.join(self.site, "_worker.js")
        with open(self.worker, "w", encoding="utf-8") as fh:
            fh.write(code)
        self.old = os.environ.get("GUIDE_PDF")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("GUIDE_PDF", None)
        else:
            os.environ["GUIDE_PDF"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_worker_carries_the_placeholder(self):
        with open(self.worker, encoding="utf-8") as fh:
            self.assertIn('"__GUIDE_ASSET_PATH__"', fh.read())

    def test_staging_copies_the_pdf_under_a_random_path_and_points_the_worker_at_it(self):
        pdf = os.path.join(self.tmp, "g.pdf")
        with open(pdf, "wb") as fh:
            fh.write(b"%PDF-1.4 test")
        os.environ["GUIDE_PDF"] = pdf
        from pathlib import Path
        deploy_cloudflare.stage_guide(Path(self.site))
        with open(self.worker, encoding="utf-8") as fh:
            code = fh.read()
        m = re.search(r'const GUIDE_ASSET_PATH = "(/g/[0-9a-f]{32}/Bible-Geography-Map-Guide\.pdf)";', code)
        self.assertTrue(m, "worker not pointed at the staged file")
        with open(os.path.join(self.site, m.group(1).lstrip("/")), "rb") as fh:
            self.assertEqual(fh.read(), b"%PDF-1.4 test")

    def test_without_the_pdf_the_worker_is_left_unconfigured(self):
        os.environ["GUIDE_PDF"] = os.path.join(self.tmp, "missing.pdf")
        from pathlib import Path
        deploy_cloudflare.stage_guide(Path(self.site))
        with open(self.worker, encoding="utf-8") as fh:
            self.assertIn('"__GUIDE_ASSET_PATH__"', fh.read())
        self.assertFalse(os.path.exists(os.path.join(self.site, "g")))


if __name__ == "__main__":
    unittest.main()

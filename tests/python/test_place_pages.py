"""The Places of the Bible pages: which places earn one, how the guide's
names are matched to the place data, and what every page carries."""

import glob
import json
import os
import re
import shutil
import tempfile
import unittest

import _tools  # noqa: F401
import build_pages

ROOT = _tools.ROOT
DATA = os.path.join(ROOT, "docs", "data")


class GuideMatching(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        build_pages.load_context(DATA)
        cls.places = build_pages.CONTEXT["places"]
        cls.guide, cls.missing = build_pages.guide_place_keys(cls.places)

    def test_every_guide_name_is_found(self):
        self.assertEqual(self.missing, [])
        names = [n for _, ns in build_pages.GUIDE_PARTS for n in ns]
        self.assertEqual(sorted(self.guide.values()), sorted(names))

    def test_the_two_that_were_missed(self):
        self.assertEqual(self.guide.get("mount carmel"), "Mount Carmel")
        self.assertEqual(self.guide.get("sea of galilee"), "Sea of Galilee")
        # "Carmel" in the data is the town in Judah (1 Samuel 25), not the
        # mountain, so it must not carry the guide's Mount Carmel offer.
        self.assertNotIn("carmel", self.guide)

    def test_numbered_and_aliased_names(self):
        self.assertEqual(self.guide.get("bethel 1"), "Bethel")
        self.assertEqual(self.guide.get("antioch 1"), "Antioch")
        self.assertEqual(self.guide.get("ararat"), "Mount Ararat")

    def test_normalising(self):
        n = build_pages._norm_place
        self.assertEqual(n("Ramoth-gilead"), n("ramothgilead"))
        self.assertEqual(n("Bethel 1"), n("bethel"))
        self.assertEqual(n("Sea of Galilee"), n("sea  of galilee"))

    def test_slugs_are_unique_and_guide_places_get_pages(self):
        sel = build_pages.select_places(self.places, extra=self.guide)
        self.assertEqual(len(set(sel.values())), len(sel))
        for k in ("mount carmel", "sea of galilee", "ephesus", "corinth"):
            self.assertIn(k, sel)
        for k, slug in sel.items():
            self.assertRegex(slug, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_modern_marks_are_not_shown_as_names(self):
        m = build_pages._modern_name
        for junk in ("~", "?", "water", "river", "http://example.com/x"):
            self.assertEqual(m(junk), "")
        self.assertEqual(m("Now Wadi Mojib"), "Wadi Mojib")


class PlacePages(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        build_pages.load_context(DATA)
        with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as fh:
            cls.manifest = json.load(fh)
        slugs = {}
        for sec in cls.manifest["sections"]:
            for w in sec["works"]:
                with open(os.path.join(DATA, "works", w["id"] + ".json"), encoding="utf-8") as fh:
                    work = json.load(fh)
                slugs[w["id"]] = build_pages.chapter_slugs(w, work["chapters"])
        cls.slugs = slugs
        cls.out = tempfile.mkdtemp()
        cls.urls = build_pages.place_pages(cls.manifest, slugs, cls.out)
        cls.pages = {}
        for f in glob.glob(os.path.join(cls.out, "places", "*", "index.html")):
            with open(f, encoding="utf-8") as fh:
                cls.pages[os.path.basename(os.path.dirname(f))] = fh.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_one_url_per_page_and_no_duplicates(self):
        self.assertEqual(len(self.urls), len(set(self.urls)))
        self.assertEqual(len(self.urls), len(self.pages) + 1)
        self.assertGreaterEqual(len(self.pages), 57)

    def test_titles_descriptions_canonicals_h1(self):
        titles, descs = set(), set()
        for slug, html in self.pages.items():
            t = re.search(r"<title>(.*?)</title>", html).group(1)
            d = re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
            self.assertNotIn(t, titles, slug)
            self.assertNotIn(d, descs, slug)
            titles.add(t)
            descs.add(d)
            self.assertIn('<link rel="canonical" href="https://thebookandme.com/places/%s/">' % slug, html)
            self.assertEqual(len(re.findall(r"<h1[ >]", html)), 1, slug)
            self.assertNotIn("Today: water", html)

    def test_structured_data_parses(self):
        for slug, html in self.pages.items():
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)<\/script>', html, re.S)
            types = [json.loads(b)["@type"] for b in blocks]
            self.assertIn("Place", types, slug)
            self.assertIn("BreadcrumbList", types, slug)

    def test_chapter_links_resolve(self):
        for slug, html in self.pages.items():
            for href in re.findall(r'href="\.\./\.\./read/([^"]+)"', html):
                wid, _, rest = href.strip("/").partition("/")
                self.assertIn(wid, self.slugs, href)
                if rest:
                    self.assertIn(rest, self.slugs[wid], href)

    def test_related_places_exist(self):
        for slug, html in self.pages.items():
            for other in re.findall(r'href="\.\./([a-z0-9-]+)/"', html):
                self.assertIn(other, self.pages, "%s -> %s" % (slug, other))

    def test_guide_offer_only_where_the_guide_covers_it(self):
        guide, _ = build_pages.guide_place_keys(build_pages.CONTEXT["places"])
        covered = {build_pages.PLACE_SLUGS[k] for k in guide if k in build_pages.PLACE_SLUGS}
        for slug, html in self.pages.items():
            has = "guide-offer" in html
            self.assertEqual(has, slug in covered, slug)
            if has:
                self.assertIn('<form class="guide-go" method="post" action="/guide/go/map">'
                              '<input type="hidden" name="ref" value="place-%s">' % slug, html)
                self.assertNotIn('href="/guide/go/', html)
                self.assertNotIn("buy.stripe.com", html)
        self.assertIn("guide-offer", self.pages["mount-carmel"])
        self.assertIn("guide-offer", self.pages["sea-of-galilee"])
        self.assertNotIn("guide-offer", self.pages["carmel"])

    def test_place_shorts_and_click_counting(self):
        vids = build_pages.place_videos()
        self.assertIn("youtube.com/shorts/%s" % vids["mount-carmel"], self.pages["mount-carmel"])
        for slug, html in self.pages.items():
            self.assertEqual("place-video" in html, slug in vids, slug)
            if "guide-offer" in html:
                self.assertIn('data-track="guide_click" data-src="place-%s"' % slug, html)
                self.assertIn('data-track="buy_click" data-src="place-%s"' % slug, html)
                self.assertIn("assets/track.js", html)
            else:
                # Pages the guide does not cover now carry the plain map guide card,
                # whose clicks the same script counts.
                self.assertIn("guide-plain", html)
                self.assertIn("assets/track.js", html)

    def test_every_place_page_ends_with_the_optional_weekly_email_form(self):
        """The same plain form as the Enoch reading plan, tagged with its own page."""
        hub_path = os.path.join(self.out, "places", "index.html")
        with open(hub_path, encoding="utf-8") as fh:
            hub = fh.read()
        pages = dict(self.pages)
        pages[""] = hub
        for slug, html in pages.items():
            self.assertEqual(html.count('<form class="signup" method="post" action="/api/subscribe">'), 1, slug)
            self.assertIn('<input type="hidden" name="from" value="/places/%s">'
                          % ((slug + "/") if slug else ""), html, slug)
            self.assertEqual(html.count('id="signup-email"'), 1, slug)
            # After the main content: the form follows the credit line / the list.
            form_at = html.index('<form class="signup"')
            marker = 'class="tiny"' if slug else "</ul>"
            self.assertLess(html.rindex(marker), form_at, slug)
            self.assertNotIn("<script", html.split('<form class="signup"')[1].split("</form>")[0], slug)

    def test_places_lastmod_is_launch_day(self):
        self.assertEqual(build_pages.page_lastmod("https://thebookandme.com/places/jerusalem/", {}, {}),
                         build_pages.PLACES_DATE)

    def test_disputed_sites_say_so(self):
        self.assertIn("traditional site", self.pages["mount-sinai"])
        self.assertIn("one proposed site", self.pages["sodom"])


class BatchTwoNotes(unittest.TestCase):
    """tools/place_notes.json: every note names a real place, says something,
    and the places it covers get their own page with that text on it."""

    @classmethod
    def setUpClass(cls):
        build_pages.load_context(DATA)
        cls.places = build_pages.CONTEXT["places"]
        cls.notes = build_pages.place_notes()

    def test_notes_name_real_places_and_have_text(self):
        self.assertGreaterEqual(len(self.notes), 40)
        for key, n in self.notes.items():
            self.assertIn(key, self.places, key)
            self.assertGreater(len(n["about"]), 40, key)
            self.assertGreater(len(n["why"]), 60, key)
        self.assertEqual(len({n["about"] for n in self.notes.values()}), len(self.notes))

    def test_must_have_places_are_covered(self):
        sel = build_pages.select_places(self.places, include=self.notes)
        for key in ("capernaum", "joppa", "bethany 1", "caesarea", "nineveh",
                    "caesarea philippi"):
            self.assertIn(key, sel)
            self.assertIn(key, self.notes)

    def test_disputed_sites_are_hedged(self):
        for key in ("ziklag", "tirzah", "gerar", "zoar", "kadesh 1"):
            self.assertTrue(build_pages.place_disputed(key), key)


if __name__ == "__main__":
    unittest.main()

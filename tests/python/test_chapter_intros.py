#!/usr/bin/env python3
"""The short original introductions (tools/chapter_intros.json) and the
priority sitemap that lists the pages carrying them.

These pages print public-domain text that many other sites also carry, so the
introduction is what makes them this site's own. What is held here is the
shape a later hand could break: every key names a real page, every
introduction is short plain prose of a sensible length, every link goes to a
page that exists, the text is in the HTML a crawler reads, and
sitemap-priority.xml lists the unique pages first without dropping anything
from sitemap.xml.
"""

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


class Intros(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        cls.slugs = {w["id"]: (w.get("slugs") or [])
                     for s in manifest["sections"] for w in s["works"]}
        cls.doc = build_pages.load_chapter_intros()
        cls.notes = build_pages.load_notes(DATA)

    def test_there_are_intros(self):
        self.assertGreaterEqual(len(self.doc["works"]), 15)
        self.assertGreaterEqual(len(self.doc["chapters"]), 3)

    def test_every_book_with_chapters_has_an_intro(self):
        """Every work that has chapter pages has an introduction of its own;
        the editorial entries with no text keep their written note."""
        with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        missing = []
        for s in manifest["sections"]:
            for w in s["works"]:
                if build_pages.book_about_text(w) and (
                        w["id"] in self.doc["works"] or build_pages.work_intro_html(w)
                        or not w.get("chapters")):
                    continue
                missing.append(w["id"])
        self.assertEqual(missing, [])

    def test_every_key_is_a_real_page(self):
        for wid in self.doc["works"]:
            self.assertIn(wid, self.slugs, wid)
        for key in self.doc["chapters"]:
            work, _, slug = key.partition("/")
            self.assertIn(slug, self.slugs.get(work, []), key)
            self.assertNotIn(key, self.notes,
                             "%s already has a hand-written note, which wins" % key)

    def entries(self):
        for k, v in self.doc["works"].items():
            yield k, " ".join(v["paras"]), v
        for k, v in self.doc["chapters"].items():
            yield k, v["intro"], v

    def test_each_is_plain_prose_of_a_sensible_length(self):
        for key, text, ent in self.entries():
            n = len(text.split())
            self.assertTrue(75 <= n <= 160, "%s: %d words" % (key, n))
            for bad in ("http", "www.", "<", "@", "#/read/"):
                self.assertNotIn(bad, text, key)
            self.assertRegex(ent.get("updated", ""), r"^\d{4}-\d{2}-\d{2}$", key)

    def test_no_two_intros_share_a_sentence(self):
        seen = {}
        for key, text, _ in self.entries():
            for s in re.split(r"(?<=[.!?])\s+", text):
                # A credit line ("The English is from ...") is a citation, not prose.
                if len(s) > 25 and not s.startswith(("The English is", "Translation:")):
                    self.assertNotIn(s, seen, "%s repeats a sentence of %s" % (key, seen.get(s)))
                    seen[s] = key

    def test_links_go_to_pages_that_exist(self):
        build_pages.load_context(DATA)
        guide, _ = build_pages.guide_place_keys(build_pages.CONTEXT["places"])
        sel = build_pages.select_places(build_pages.CONTEXT["places"], extra=guide)
        places = set(sel.values())
        for key, _, ent in self.entries():
            for l in ent.get("links") or []:
                href = l["href"]
                self.assertTrue(href.startswith("/") and href.endswith("/"), key)
                self.assertTrue(l["label"].strip(), key)
                parts = href.strip("/").split("/")
                if parts[0] == "places":
                    self.assertIn(parts[1], places, "%s: %s" % (key, href))
                elif parts[0] == "read":
                    self.assertIn(parts[1], self.slugs, "%s: %s" % (key, href))
                    if len(parts) > 2:
                        self.assertIn(parts[2], self.slugs[parts[1]], "%s: %s" % (key, href))
                else:
                    self.assertIn(parts[0], ("enoch-reading-plan",), "%s: %s" % (key, href))


class BuiltPages(unittest.TestCase):
    """A real build into a scratch copy of docs/."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="intros-")
        cls.out = os.path.join(cls.tmp, "docs")
        shutil.copytree(os.path.join(ROOT, "docs"), cls.out)
        build_pages.NOTE_DATES.clear()
        build_pages.build(cls.out)
        build_pages.NOTE_DATES.clear()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def read(self, rel):
        with open(os.path.join(self.out, rel), encoding="utf-8") as fh:
            return fh.read()

    def locs(self, name):
        return re.findall(r"<loc>([^<]+)</loc>", self.read(name))

    def test_the_intro_is_in_the_html(self):
        for wid, ent in build_pages.load_chapter_intros()["works"].items():
            html = self.read("read/%s/index.html" % wid)
            self.assertIn("About this work", html, wid)
            first = build_pages.e(" ".join(ent["paras"][0].split()))
            self.assertIn(first, html, wid)
        for key in build_pages.load_chapter_intros()["chapters"]:
            html = self.read("read/%s/index.html" % key)
            self.assertIn("About this chapter", html, key)

    def test_priority_sitemap_lists_the_unique_pages_first(self):
        pri = self.locs("sitemap-priority.xml")
        full = self.locs("sitemap.xml")
        base = build_pages.BASE
        self.assertEqual(pri[:3], [base + "/", base + "/guide/", base + "/places/"])
        self.assertEqual(len(pri), len(set(pri)))
        self.assertTrue(set(pri) <= set(full))
        places = [u for u in full if u.startswith(base + "/places/") and u != base + "/places/"]
        self.assertGreater(len(places), 50)
        self.assertEqual(pri[3:3 + len(places)], sorted(places))
        intros = build_pages.intro_page_urls(os.path.join(self.out, "data"))
        for u in intros:
            self.assertIn(u, pri, u)
        # Every plain chapter stays out of the priority list ...
        notes = set(intros)
        for u in pri:
            if re.match(r"^https?://[^/]+/read/[^/]+/[^/]+/$", u):
                self.assertIn(u, notes, u)
        # ... and out of nothing in the full sitemap.
        self.assertEqual(len(full), len(set(full)))
        for u in (base + "/contents/", base + "/places/rome/"):
            self.assertIn(u, full)

    def test_the_intro_pages_carry_their_own_date(self):
        xml = self.read("sitemap.xml")
        m = re.search(r"<loc>%s/read/the-epistle-of-ignatius-to-the-romans/</loc><lastmod>([^<]+)</lastmod>"
                      % re.escape(build_pages.BASE), xml)
        self.assertTrue(m)
        self.assertGreaterEqual(m.group(1), "2026-12-14")

    def chapter_pages(self):
        import glob
        return sorted(glob.glob(os.path.join(self.out, "read", "*", "*", "index.html")))

    def test_every_chapter_page_has_a_book_block_and_a_facts_block(self):
        pages = self.chapter_pages()
        self.assertGreater(len(pages), 2000)
        for p in pages:
            html = open(p, encoding="utf-8").read()
            self.assertIn('class="note-block book-about"', html, p)
            self.assertIn('class="note-block chapter-facts"', html, p)

    def test_no_two_chapter_pages_share_a_description(self):
        seen = {}
        for p in self.chapter_pages():
            html = open(p, encoding="utf-8").read()
            m = re.search(r'<meta name="description" content="([^"]*)"', html)
            self.assertTrue(m, p)
            d = m.group(1)
            self.assertLessEqual(len(build_pages.html.unescape(d)), 165, p)
            self.assertNotIn(d, seen, "%s and %s" % (p, seen.get(d)))
            seen[d] = p

    def test_the_facts_name_places_with_their_verses(self):
        html = self.read("read/genesis/12/index.html")
        block = re.search(r'chapter-facts.*?</section>', html, re.S).group(0)
        self.assertIn("places/bethel/", block)
        self.assertRegex(block, r"Bethel</a> \(verse 8\)")
        self.assertIn("Abram", block)

    def test_home_contents_and_footer_link_to_places(self):
        for rel in ("index.html", "contents/index.html", "read/genesis/index.html"):
            self.assertIn("places/", self.read(rel), rel)


if __name__ == "__main__":
    unittest.main()

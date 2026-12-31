"""The daily-reading widget is iframe-able and stays out of the reader's way."""
import json
import os
import tempfile
import unittest

import _tools  # noqa: F401
import build_embed
import deploy_cloudflare


ROOT = _tools.ROOT
DATA = os.path.join(ROOT, "docs", "data")


class TheWidget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.symlink(DATA, os.path.join(cls.tmp.name, "data"))
        cls.dest, cls.n = build_embed.write(cls.tmp.name)
        def _read(name):
            with open(os.path.join(cls.dest, name), encoding="utf-8") as fh:
                return fh.read()
        cls.html = _read("index.html")
        cls.snippet_page = _read("snippet.html")
        cls.js = _read("embed.js")
        cls.data = _read("readings.js")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_it_has_a_chapter_for_every_stop_in_the_story(self):
        with open(os.path.join(DATA, "manifest.json"), encoding="utf-8") as fh:
            chapters = json.load(fh)["totals"]["chapters"]
        self.assertEqual(self.n, chapters)
        self.assertIn("window.TBM_READINGS", self.data)
        self.assertIn("Genesis 1", self.data)

    def test_it_does_not_load_the_reader_or_a_service_worker(self):
        for needle in ("app.js", "sw.js", "sw-register", "localStorage",
                       "serviceWorker", "sync.js"):
            self.assertNotIn(needle, self.html)
            self.assertNotIn(needle, self.js)

    def test_it_picks_the_day_in_new_york_and_does_not_store_anything(self):
        self.assertIn("America/New_York", self.js)
        self.assertNotIn("localStorage", self.js)
        self.assertNotIn("sessionStorage", self.js)
        self.assertNotIn("indexedDB", self.js)
        self.assertNotIn("cookie", self.js.lower())

    def test_the_snippet_documents_the_iframe(self):
        from xml.sax.saxutils import escape
        self.assertIn(escape(build_embed.SNIPPET), self.snippet_page)
        # A live preview, unescaped, so the how-to page shows the widget.
        self.assertIn('<iframe src="./"', self.snippet_page)

    def test_the_noscript_fallback_still_names_a_real_chapter(self):
        self.assertIn("<noscript>", self.html)
        self.assertIn("Genesis 1", self.html)
        self.assertIn("/read/genesis/1/", self.html)


class TheHeadersAllowFramingTheWidget(unittest.TestCase):
    def test_only_the_embed_paths_can_be_framed(self):
        h = deploy_cloudflare.HEADERS
        self.assertIn("X-Frame-Options: DENY", h)
        self.assertIn("frame-ancestors 'none'", deploy_cloudflare.CSP)
        for path in ("/embed", "/embed/", "/embed/*"):
            self.assertIn(path + "\n  ! X-Frame-Options", h)
        # The exception is not a wildcard that would open the rest of the site.
        self.assertIn("frame-ancestors *", deploy_cloudflare.EMBED_CSP)
        self.assertNotIn("frame-ancestors *", deploy_cloudflare.CSP)
        # The widget may play a recording from the archive.
        self.assertIn("https://archive.org", deploy_cloudflare.EMBED_CSP)
        self.assertIn("media-src", deploy_cloudflare.EMBED_CSP)


if __name__ == "__main__":
    unittest.main()

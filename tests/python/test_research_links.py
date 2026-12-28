import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import research_links as rl


class ResearchLinks(unittest.TestCase):
    def test_only_plain_html_anchors_are_crawlable(self):
        p = rl.Links()
        p.feed('<main><a href="#/threads">Hash</a><a href="/threads/">Threads</a>'
               '<script type="application/json">ignored</script>'
               '<template><a href="/template/">x</a></template>'
               '<a data-href="/script-only/">x</a></main>'
               '<footer><a href="../discover/">Research</a></footer>')
        self.assertEqual(rl.resolve("/", p.links), {"/threads/", "/discover/"})
        self.assertEqual(rl.resolve("/", p.main_links), {"/threads/"})
        self.assertEqual(rl.resolve("/", p.navigation), {"/discover/"})
        self.assertIsNone(rl.internal("/", "https://example.com/threads/"))

    def test_insertion_preserves_existing_content(self):
        original = '<main><div><p>Original text.</p></div></main>'
        changed = rl.insert_main(original, '<nav><a href="/discover/">Research</a></nav>')
        self.assertIn('<nav><a href="/discover/">Research</a></nav>', changed)
        self.assertEqual(rl.BLOCK.sub("", changed), original)

    def test_sitemaps_add_missing_research_without_removing_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            (docs / "discover").mkdir()
            (docs / "discover" / "index.html").write_text("<main>Research</main>")
            original = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                        '  <url><loc>https://thebookandme.com/</loc><lastmod>2026-10-01</lastmod></url>\n'
                        '</urlset>\n')
            for name in ("sitemap.xml", "sitemap-priority.xml"):
                (docs / name).write_text(original)
            inv = {"research": ["/discover/"], "hubs": []}
            rl.ensure_sitemaps(docs, inv, "2026-12-20")
            for name in ("sitemap.xml", "sitemap-priority.xml"):
                text = (docs / name).read_text()
                self.assertIn("https://thebookandme.com/</loc><lastmod>2026-10-01", text)
                self.assertEqual(text.count("https://thebookandme.com/discover/"), 1)
            rl.ensure_sitemaps(docs, inv, "2026-12-20")
            self.assertEqual((docs / "sitemap.xml").read_text().count("<loc>"), 2)


if __name__ == "__main__":
    unittest.main()

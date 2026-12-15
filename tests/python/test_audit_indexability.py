import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import audit_indexability


class AuditIndexabilityTests(unittest.TestCase):
    def test_maps_directory_urls_to_index_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("home", encoding="utf-8")
            (root / "read" / "acts" / "10").mkdir(parents=True)
            (root / "read" / "acts" / "10" / "index.html").write_text(
                "chapter", encoding="utf-8")
            self.assertEqual(audit_indexability.html_path_for_url(
                root, "https://thebookandme.com/"), root / "index.html")
            self.assertEqual(audit_indexability.html_path_for_url(
                root, "https://thebookandme.com/read/acts/10/"),
                root / "read" / "acts" / "10" / "index.html")

    def test_flags_noindex_and_canonical_mismatch_from_sitemap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            page = root / "read" / "acts" / "10" / "index.html"
            page.parent.mkdir(parents=True)
            page.write_text(
                '<html><head><title>Acts 10</title>'
                '<meta name="description" content="Peter visits Cornelius.">'
                '<meta name="robots" content="noindex">'
                '<link rel="canonical" href="https://example.org/acts/10/">'
                '</head></html>', encoding="utf-8")
            sitemap = root / "sitemap.xml"
            sitemap.write_text(
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://thebookandme.com/read/acts/10/</loc></url>'
                '</urlset>', encoding="utf-8")
            count, problems = audit_indexability.audit(root, sitemap)
            kinds = {kind for kind, _, _ in problems}
            self.assertEqual(count, 1)
            self.assertIn("noindex-in-sitemap", kinds)
            self.assertIn("canonical-mismatch", kinds)
            self.assertNotIn("missing-title", kinds)
            self.assertNotIn("missing-description", kinds)

    def test_xml_feed_is_checked_for_existence_not_html_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "podcast.xml").write_text(
                '<?xml version="1.0"?><rss><channel><title>Podcast</title></channel></rss>',
                encoding="utf-8")
            sitemap = root / "sitemap.xml"
            sitemap.write_text(
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://thebookandme.com/podcast.xml</loc></url>'
                '</urlset>', encoding="utf-8")
            count, problems = audit_indexability.audit(root, sitemap)
            self.assertEqual(count, 1)
            self.assertEqual(problems, [])

    def test_duplicate_description_reports_all_affected_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            urls = ["https://thebookandme.com/read/a/",
                    "https://thebookandme.com/read/b/"]
            for slug in ("a", "b"):
                page = root / "read" / slug / "index.html"
                page.parent.mkdir(parents=True)
                page.write_text(
                    '<html><head><title>%s</title>'
                    '<meta name="description" content="Same description.">'
                    '<link rel="canonical" href="https://thebookandme.com/read/%s/">'
                    '</head></html>' % (slug, slug), encoding="utf-8")
            sitemap = root / "sitemap.xml"
            sitemap.write_text(
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                + "".join("<url><loc>%s</loc></url>" % u for u in urls)
                + "</urlset>", encoding="utf-8")
            _, problems = audit_indexability.audit(root, sitemap)
            duplicate = [p for p in problems if p[0] == "duplicate-description"][0]
            self.assertIn(urls[0], duplicate[2])
            self.assertIn(urls[1], duplicate[2])

    def test_reports_missing_html_for_sitemap_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sitemap = root / "sitemap.xml"
            sitemap.write_text(
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://thebookandme.com/read/acts/10/</loc></url>'
                '</urlset>', encoding="utf-8")
            count, problems = audit_indexability.audit(root, sitemap)
            self.assertEqual(count, 1)
            self.assertEqual(problems[0][0], "missing-html")


if __name__ == "__main__":
    unittest.main()

"""IndexNow: a public key at the site root, and a pinger that reads the sitemap."""
import json
import os
import tempfile
import unittest
from xml.etree.ElementTree import Element, SubElement, tostring

import _tools  # noqa: F401
import indexnow_ping


ROOT = _tools.ROOT
DOCS = os.path.join(ROOT, "docs")
KEY = "ecd1034f74661d825ea2211eed9739ee"


def _sitemap(urls, path):
    urlset = Element("urlset")
    urlset.set("xmlns", "http://www.sitemaps.org/schemas/sitemap/0.9")
    for u in urls:
        url = SubElement(urlset, "url")
        loc = SubElement(url, "loc")
        loc.text = u
    with open(path, "wb") as fh:
        fh.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
        fh.write(tostring(urlset, encoding="utf-8"))


class TheKeyFile(unittest.TestCase):
    def test_it_is_at_the_site_root_and_matches_its_name(self):
        key, path = indexnow_ping.find_key(DOCS)
        self.assertEqual(key, KEY)
        self.assertEqual(os.path.basename(path), KEY + ".txt")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read().strip(), KEY)

    def test_it_is_the_only_key_file(self):
        # A second file whose name happens to look like a key (robots.txt
        # does not) would make the pinger refuse to guess.
        self.assertEqual(indexnow_ping.find_key(DOCS)[0], KEY)


class ThePinger(unittest.TestCase):
    def test_it_reads_the_sitemap_and_does_not_post_on_a_dry_run(self):
        urls = [
            "https://thebookandme.com/",
            "https://thebookandme.com/read/genesis/1/",
            "https://example.com/other",
            "https://thebookandme.com/",  # duplicate
        ]
        with tempfile.TemporaryDirectory() as tmp:
            sitemap = os.path.join(tmp, "sitemap.xml")
            _sitemap(urls, sitemap)
            # Reuse the real key file; the dry-run never talks to the network.
            code = indexnow_ping.main(["--dry-run", "--sitemap", sitemap, "--docs", DOCS])
            self.assertEqual(code, 0)
            got = indexnow_ping.sitemap_urls(sitemap)
            self.assertEqual(got, [
                "https://thebookandme.com/",
                "https://thebookandme.com/read/genesis/1/",
            ])

    def test_a_payload_names_this_host_and_the_key_file(self):
        key, _ = indexnow_ping.find_key(DOCS)
        body = indexnow_ping.payload(key, ["https://thebookandme.com/"])
        self.assertEqual(body["host"], "thebookandme.com")
        self.assertEqual(body["key"], key)
        self.assertEqual(body["keyLocation"],
                         "https://thebookandme.com/%s.txt" % key)
        # Round-trip: IndexNow asks for JSON, and the key must appear as itself.
        json.dumps(body)


class SinceKeepsOnlyWhatChanged(unittest.TestCase):
    def test_old_entries_are_dropped_and_undated_ones_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sitemap.xml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                         '<url><loc>https://thebookandme.com/a/</loc><lastmod>2026-12-01</lastmod></url>'
                         '<url><loc>https://thebookandme.com/b/</loc><lastmod>2026-12-05</lastmod></url>'
                         '<url><loc>https://thebookandme.com/c/</loc></url></urlset>')
            self.assertEqual(indexnow_ping.sitemap_urls(path, "2026-12-04"),
                             ["https://thebookandme.com/b/", "https://thebookandme.com/c/"])
            self.assertEqual(indexnow_ping.sitemap_urls(path, "2027-01-01"),
                             ["https://thebookandme.com/c/"])
            self.assertEqual(len(indexnow_ping.sitemap_urls(path)), 3)


if __name__ == "__main__":
    unittest.main()

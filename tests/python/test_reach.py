#!/usr/bin/env python3
"""Verify the organic discovery & AI-citation artifacts built by tools/build_reach.py."""

import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_pages  # noqa: E402
import build_reach  # noqa: E402


class ReachArtifactsTests(unittest.TestCase):
    def test_write_all_emits_valid_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = os.path.join(tmp, "data")
            os.symlink(os.path.join(ROOT, "docs", "data"), data_dir)
            with open(os.path.join(data_dir, "manifest.json"), encoding="utf-8") as fh:
                manifest = json.load(fh)

            urls, place_count = build_reach.write_all(tmp, manifest, build_pages)
            self.assertEqual(urls, [build_pages.BASE + "/enoch-faq/"])
            self.assertGreater(place_count, 500)

            # 1. /enoch-faq/index.html contains FAQPage JSON-LD
            faq_html = open(os.path.join(tmp, "enoch-faq", "index.html"), encoding="utf-8").read()
            self.assertIn('"@type": "FAQPage"', faq_html)
            self.assertIn("Book of Enoch", faq_html)

            # 2. /llms.txt and /llms-full.txt
            llms = open(os.path.join(tmp, "llms.txt"), encoding="utf-8").read()
            llms_full = open(os.path.join(tmp, "llms-full.txt"), encoding="utf-8").read()
            self.assertIn("/enoch-faq/", llms)
            self.assertIn("/llms-full.txt", llms)
            self.assertIn("/places/places.geojson", llms_full)
            self.assertGreater(len(llms_full), 5000)

            # 3. /places/places.geojson is valid RFC 7946 FeatureCollection
            gj = json.load(open(os.path.join(tmp, "places", "places.geojson"), encoding="utf-8"))
            self.assertEqual(gj["type"], "FeatureCollection")
            self.assertEqual(len(gj["features"]), place_count)

            # 4. /opensearch.xml is valid XML with search template
            os_root = ET.parse(os.path.join(tmp, "opensearch.xml")).getroot()
            self.assertTrue(os_root.tag.endswith("OpenSearchDescription"))

            # 5. /feed.xml is valid RSS 2.0
            rss_root = ET.parse(os.path.join(tmp, "feed.xml")).getroot()
            self.assertEqual(rss_root.tag, "rss")
            self.assertGreaterEqual(len(rss_root.findall("./channel/item")), 5)


if __name__ == "__main__":
    unittest.main()

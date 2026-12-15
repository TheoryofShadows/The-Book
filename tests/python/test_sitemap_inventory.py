import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_pages


class SitemapInventoryTests(unittest.TestCase):
    def test_counts_are_derived_from_the_actual_url_list(self):
        base = build_pages.BASE
        urls = [
            base + "/",
            base + "/read/genesis/",
            base + "/read/genesis/1/",
            base + "/places/",
            base + "/places/jerusalem/",
            base + "/threads/",
            base + "/threads/where-do-the-dead-go/",
            base + "/podcast.xml",
            base + "/about/",
        ]
        counts = build_pages.sitemap_counts(urls)
        self.assertEqual(counts, {
            "home": 1, "work": 1, "chapter": 1, "place": 1,
            "thread": 1, "podcast": 1, "other": 3,
        })
        self.assertEqual(sum(counts.values()), len(urls))

    def test_place_pages_are_not_lost_from_the_report(self):
        base = build_pages.BASE
        urls = [base + "/"] + [
            base + "/places/place-%d/" % n for n in range(58)
        ]
        counts = build_pages.sitemap_counts(urls)
        self.assertEqual(counts["place"], 58)
        self.assertEqual(sum(counts.values()), len(urls))


if __name__ == "__main__":
    unittest.main()

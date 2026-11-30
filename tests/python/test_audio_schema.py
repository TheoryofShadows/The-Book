"""Chapter pages advertise a recording only when one is on the archive item."""
import unittest

import _tools  # noqa: F401
import audio_catalog
import build_pages


class ChapterStructuredData(unittest.TestCase):
    def test_a_recorded_chapter_has_an_audio_object(self):
        self.assertTrue(audio_catalog.has("genesis", 0))
        got = build_pages.chapter_audio_ld({"id": "genesis"}, 0, "Genesis 1")
        self.assertEqual(got["@type"], "AudioObject")
        self.assertEqual(got["encodingFormat"], "audio/mp4")
        self.assertTrue(got["contentUrl"].endswith("genesis/0.m4a"))
        self.assertTrue(int(got["contentSize"]) > 0)

    def test_an_unrecorded_chapter_has_none(self):
        # Pick a chapter the snapshot says is missing, so the page cannot
        # advertise a file that 404s.
        catalog = audio_catalog.load()["chapters"]
        missing = None
        for work in ("the-sinodos", "the-apostolic-canons", "similitude-9"):
            if "%s/0" % work not in catalog:
                missing = (work, 0)
                break
        if missing is None:
            self.skipTest("the snapshot has no unrecorded chapter to check")
        self.assertIsNone(build_pages.chapter_audio_ld(
            {"id": missing[0]}, missing[1], "x"))

    def test_the_homepage_already_declares_a_website_search_action(self):
        import json, re, os
        with open(os.path.join(_tools.ROOT, "docs", "index.html"),
                  encoding="utf-8") as fh:
            html = fh.read()
        blocks = re.findall(
            r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        data = json.loads(blocks[0])
        self.assertEqual(data["@type"], "WebSite")
        self.assertEqual(data["potentialAction"]["@type"], "SearchAction")
        self.assertIn("{search_term_string}",
                      data["potentialAction"]["target"]["urlTemplate"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""The SPA's authored introductions are generated from the editorial source."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_study_data


class StudyDataTests(unittest.TestCase):
    def test_reader_copy_matches_editorial_source(self):
        with open(os.path.join(ROOT, "tools", "chapter_intros.json"), encoding="utf-8") as fh:
            source = json.load(fh)
        with open(os.path.join(ROOT, "docs", "data", "chapter_intros.json"), encoding="utf-8") as fh:
            reader = json.load(fh)
        self.assertEqual(reader, source)

    def test_every_introduction_names_a_real_work_or_chapter(self):
        with open(os.path.join(ROOT, "docs", "data", "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        works = {}
        for section in manifest["sections"]:
            for work in section["works"]:
                works[work["id"]] = work
        with open(os.path.join(ROOT, "docs", "data", "chapter_intros.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        for wid, entry in data["works"].items():
            self.assertIn(wid, works, wid)
            self.assertTrue(entry.get("paras"), wid)
        for key, entry in data["chapters"].items():
            wid, slug = key.split("/", 1)
            self.assertIn(wid, works, key)
            self.assertIn(slug, works[wid].get("slugs") or [], key)
            self.assertTrue(entry.get("intro"), key)

    def test_builder_writes_the_public_reader_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = build_study_data.build(tmp)
            with open(target, encoding="utf-8") as fh:
                built = json.load(fh)
            source_path = os.path.join(ROOT, "tools", "chapter_intros.json")
            with open(source_path, encoding="utf-8") as fh:
                source = json.load(fh)
            self.assertEqual(built, source)
            with open(target, "rb") as fh:
                generated_bytes = fh.read()
            with open(source_path, "rb") as fh:
                source_bytes = fh.read()
            self.assertEqual(generated_bytes, source_bytes)


if __name__ == "__main__":
    unittest.main()

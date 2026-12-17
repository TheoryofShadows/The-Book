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
            with open(os.path.join(ROOT, "tools", "chapter_intros.json"), encoding="utf-8") as fh:
                source = json.load(fh)
            self.assertEqual(built, source)

    def test_builder_writes_small_per_work_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            build_study_data.build(tmp)
            with open(os.path.join(ROOT, "tools", "chapter_intros.json"), encoding="utf-8") as fh:
                source = json.load(fh)
            shard_dir = os.path.join(tmp, "chapter-intros")
            self.assertTrue(os.path.isdir(shard_dir))
            with open(os.path.join(ROOT, "docs", "data", "chapter_notes.json"), encoding="utf-8") as fh:
                note_source = json.load(fh)["notes"]
            with open(os.path.join(ROOT, "docs", "data", "manifest.json"), encoding="utf-8") as fh:
                manifest = json.load(fh)
            manifest_work_ids = {
                work["id"] for section in manifest["sections"] for work in section["works"]
            }
            work_ids = manifest_work_ids | set(source["works"]) | {
                key.split("/", 1)[0] for key in source["chapters"]
            } | {key.split("/", 1)[0] for key in note_source}
            for wid in work_ids:
                with open(os.path.join(shard_dir, wid + ".json"), encoding="utf-8") as fh:
                    shard = json.load(fh)
                self.assertEqual(shard["works"], (
                    {wid: source["works"][wid]} if wid in source["works"] else {}
                ))
                # Reader lookups use chapter slugs within a
                # work-specific shard, not the full work/slug source key.
                expected_chapters = {
                    key.split("/", 1)[1]: entry
                    for key, entry in source["chapters"].items()
                    if key.startswith(wid + "/")
                }
                self.assertEqual(shard["chapters"], expected_chapters)
                # Reader lookups use the chapter slug within a
                # work-specific shard, not the full work/slug source key.
                expected_notes = {
                    key.split("/", 1)[1]: entry
                    for key, entry in note_source.items()
                    if key.startswith(wid + "/")
                }
                self.assertEqual(shard["notes"], expected_notes)
                self.assertLess(os.path.getsize(os.path.join(shard_dir, wid + ".json")), 20000)


if __name__ == "__main__":
    unittest.main()

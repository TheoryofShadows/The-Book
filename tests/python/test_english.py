#!/usr/bin/env python3
"""The general dictionary is what a tap gets when Easton has nothing.

It is Webster's of 1913, only for a word this volume uses, and it does not
repeat a headword Easton already answers.
"""

import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENG = os.path.join(ROOT, "docs", "data", "english")
LEX = os.path.join(ROOT, "docs", "data", "lexicon")


def shard(word):
    with open(os.path.join(ENG, word[0] + ".json"), encoding="utf-8") as handle:
        return json.load(handle)


def entry(word):
    return shard(word).get(word)


class EnglishDictionaryTest(unittest.TestCase):
    def test_a_word_easton_lacks_is_defined(self):
        void = entry("void")
        self.assertIn("empty", void["text"])
        self.assertEqual(void["name"], "Void")
        self.assertIn("opposition", entry("against")["text"])
        self.assertIn("procreate", entry("begat")["text"])
        self.assertIn("bring into being", entry("created")["text"])
        self.assertIn("fluttering", entry("hover")["text"])
        self.assertIn("utter", entry("said")["text"])

    def test_it_does_not_define_grammar_or_an_easton_headword(self):
        self.assertIsNone(entry("the"))
        self.assertIsNone(entry("and"))
        easton = set()
        for name in os.listdir(LEX):
            if name.endswith(".json"):
                with open(os.path.join(LEX, name), encoding="utf-8") as handle:
                    easton.update(json.load(handle))
        self.assertIn("firmament", easton)
        self.assertIsNone(entry("firmament"))

    def test_a_miss_is_a_miss(self):
        self.assertIsNone(entry("xyzzy"))
        self.assertTrue(os.path.exists(os.path.join(ENG, "q.json")))


if __name__ == "__main__":
    unittest.main()

"""The Python question builder is a validation counterpart, not a second source.

Its vocabulary and retrieval rules are held against the browser's actual
functions in app.js, and its fixture proves that quotes come from the indexed
source data rather than copied editorial strings.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[2]
sys_path = str(ROOT / "tools")
if sys_path not in sys.path:
    sys.path.insert(0, sys_path)

import question_thread  # noqa: E402


def make_fixture(root: Path) -> None:
    (root / "index").mkdir(parents=True)
    (root / "works").mkdir()
    manifest = {
        "sources": {"charles": {"label": "Charles, 1917"}},
        "sections": [{
            "id": "section-i", "roman": "I", "dates": "c. 100 BCE",
            "works": [
                {"id": "alpha", "title": "ALPHA", "source": "web",
                 "slugs": ["1", "2"]},
                {"id": "beta", "title": "BETA", "source": "charles",
                 "slugs": ["1"]},
            ],
        }],
    }
    chapters = [
        ["alpha", 0, "Chapter 1", "ALPHA"],
        ["alpha", 1, "Chapter 2", "ALPHA"],
        ["beta", 0, "Chapter 1", "BETA"],
    ]
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "chapters.json").write_text(json.dumps({"chapters": chapters}), encoding="utf-8")
    # Index values are chapter IDs, exactly as build_index.py emits them.
    for shard, data in {
        "r": {"resurrection": [0], "raised": [1]},
        "c": {"covenant": [2], "oath": [2]},
    }.items():
        (root / "index" / (shard + ".json")).write_text(json.dumps(data), encoding="utf-8")
    works = {
        "alpha": {
            "chapters": [
                {"label": "Chapter 1", "verses": [
                    {"v": 1, "t": "Resurrection is hoped for."}
                ]},
                {"label": "Chapter 2", "verses": [
                    {"v": 2, "t": "The people await life.",
                     "alts": [{"t": "They were raised from the dead."}]
                    }
                ]},
            ]
        },
        "beta": {
            "chapters": [
                {"label": "Chapter 1", "verses": [
                    {"v": 3, "t": "The covenant was sworn."}
                ]}
            ]
        },
    }
    for wid, value in works.items():
        (root / "works" / (wid + ".json")).write_text(json.dumps(value), encoding="utf-8")


def js_vocabulary(questions: list[str]) -> list[dict]:
    app = ROOT / "docs" / "assets" / "app.js"
    script = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
function block(start, end) {
  const a = src.indexOf(start), b = src.indexOf(end);
  if (a < 0 || b < 0 || b <= a) throw new Error('question search markers missing');
  return src.slice(a + start.length, b);
}
const fold = block('/* --8<-- fold: start --8<-- */',
                   '/* --8<-- fold: end --8<-- */');
const question = block('/* --8<-- question-search: start --8<-- */',
                       '/* --8<-- question-search: end --8<-- */');
const api = new Function(fold + question +
  '; return { questionTerms: questionTerms, questionSearchTerms: questionSearchTerms };')();
const questions = JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(questions.map(q => {
  const terms = api.questionTerms(q);
  return { terms, searchTerms: api.questionSearchTerms(terms) };
})));
"""
    run = subprocess.run(
        ["node", "-e", script, str(app), json.dumps(questions)],
        capture_output=True, text=True, check=False)
    if run.returncode:
        raise AssertionError("could not execute the browser question rules: " + run.stderr)
    return json.loads(run.stdout)


class QuestionThreadCounterpart(unittest.TestCase):
    def test_python_vocabulary_matches_the_actual_browser_functions(self):
        questions = [
            "How do resurrection and covenant relate?",
            "How do creation, covenant, justice, sacrifice, prayer, wisdom, women, and exile develop across the writings?",
            "Where does Satan come from?",
        ]
        browser = js_vocabulary(questions)
        for question, expected in zip(questions, browser):
            terms = question_thread.question_terms(question)
            self.assertEqual(terms, expected["terms"], question)
            self.assertEqual(question_thread.question_search_terms(terms),
                             expected["searchTerms"], question)

    def test_all_original_terms_precede_related_expansions(self):
        terms = ["creation", "covenant", "justice", "sacrifice",
                 "prayer", "wisdom", "women", "exile"]
        expanded = question_thread.question_search_terms(terms)
        self.assertEqual(expanded[:len(terms)], terms)

    def test_search_returns_real_quotes_and_separates_direct_from_related(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fixture(root)
            result = question_thread.build_thread(root, "How do resurrection and covenant relate?")
        self.assertEqual(result["terms"], ["resurrection", "covenant"])
        self.assertEqual(len(result["stops"]), 3)
        self.assertEqual(result["stops"][0]["work"], "alpha")
        self.assertEqual(result["stops"][0]["matchedQuestionTerms"], ["resurrection"])
        self.assertEqual(result["stops"][1]["work"], "beta")
        self.assertEqual(result["stops"][1]["sourceLabel"], "Charles, 1917")
        related = result["stops"][2]
        self.assertEqual(related["matchedRelatedTerms"], ["raised"])
        self.assertIn("They were raised from the dead.", related["verses"][0]["t"])

    def test_broad_question_keeps_eight_subjects(self):
        question = ("How do creation, covenant, justice, sacrifice, prayer, "
                    "wisdom, women, and exile develop across the writings?")
        self.assertEqual(question_thread.question_terms(question),
                         ["creation", "covenant", "justice", "sacrifice",
                          "prayer", "wisdom", "women", "exile"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Deterministic Python counterpart of Ask a Question / Build my Thread.

This reads the same published chapter index, manifest and work JSON as the
browser. It is intended for offline validation, reproducible JSON fixtures and
ranking experiments; it does not publish anything or change reader storage.

The browser remains the production implementation. tests/python verifies that
the vocabulary rules below agree with the marked functions in app.js, so a
change to one side cannot silently make the two implementations diverge.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from textnorm import fold, search_tokens  # noqa: E402

IGNORED = set("""
a an and are as at be been but can could did do does for from had has have
how i in into is it its me my of on or our should tell that the their them
then there these they this those to us was we were what when where which who
why will with would you your bible biblical scripture scriptures verse verses
idea ideas develop develops developed development change changes changed writings
different across through time relate related relationship relationships
mean means meaning meanings teach teaches taught teaching tells told say says
said show shows shown appear appears happen happens between about compare
compares comparison similarities similar connected connect connects connection
connections describe describes explain explains explanation text texts
""".split())

RELATED = {
    "resurrection": ["resurrect", "raised", "rise", "risen", "awake", "immortality"],
    "afterlife": ["death", "dead", "soul", "souls", "spirit", "spirits", "grave", "resurrection"],
    "satan": ["devil", "adversary", "serpent", "accuser", "dragon"],
    "devil": ["satan", "adversary", "serpent", "accuser"],
    "adversary": ["satan", "devil", "accuser"],
    "angels": ["angel", "messenger", "messengers", "watchers", "spirits"],
    "angel": ["angels", "messenger", "messengers", "watchers"],
    "watchers": ["angel", "angels", "giants", "nephilim"],
    "women": ["woman", "wife", "wives", "mother", "mothers", "daughter", "daughters"],
    "woman": ["women", "wife", "wives", "mother", "mothers", "daughter", "daughters"],
    "covenant": ["oath", "promise", "sworn", "testament"],
    "justice": ["righteous", "righteousness", "mercy", "poor", "widow", "orphan", "judgment"],
    "sacrifice": ["offering", "offerings", "burnt", "altar", "priest", "priests"],
    "exile": ["captive", "captivity", "babylon", "return", "scattered"],
    "messiah": ["christ", "anointed", "king", "kingship"],
    "creation": ["created", "create", "beginning", "heavens", "earth", "formed"],
    "prayer": ["pray", "prayed", "supplication", "petition"],
    "wisdom": ["wise", "understanding", "knowledge", "instruction"],
    "god": ["lord", "yahweh", "elohim", "almighty", "creator"],
    "jesus": ["christ", "messiah", "anointed", "rabbi", "teacher"],
    "sin": ["sins", "sinned", "sinful", "transgression", "iniquity", "trespass", "wickedness"],
    "forgiveness": ["forgive", "forgiven", "pardon", "mercy", "atonement"],
    "love": ["loved", "loving", "beloved", "charity", "kindness"],
    "kingdom": ["king", "kingship", "reign", "throne", "dominion", "rule"],
    "prophecy": ["prophet", "prophets", "vision", "oracle", "seer", "foretold"],
    "temple": ["sanctuary", "house", "altar", "holy", "priest", "priests"],
    "law": ["commandment", "commandments", "statute", "statutes", "ordinance", "torah"],
    "faith": ["believe", "believed", "belief", "faithful", "trust", "trusted"],
    "heaven": ["heavens", "firmament", "paradise", "throne", "sky"],
    "hell": ["gehenna", "hades", "sheol", "pit", "torment"],
    "evil": ["wicked", "wickedness", "demon", "demons", "devil", "satan"],
    "spirit": ["spirits", "breath", "soul", "souls", "life"],
}


def question_terms(question: str) -> list[str]:
    seen: set[str] = set()
    out = []
    for term in search_tokens(question):
        if len(term) < 3 or term in IGNORED or term in seen:
            continue
        seen.add(term)
        out.append(term)
        if len(out) == 10:
            break
    return out


def question_search_terms(terms: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def add(term: str) -> None:
        if term and term not in seen:
            seen.add(term)
            out.append(term)

    # Preserve every original term before adding retrieval-only vocabulary.
    for term in terms:
        add(term)
    for term in terms:
        for related in RELATED.get(term, []):
            add(related)
    return out[:36]


def _verse_text(verse: dict[str, Any]) -> str:
    text = verse.get("t") or ""
    for alt in verse.get("alts") or []:
        text += " " + (alt.get("t") or "")
    return text


def build_thread(data_dir: str | Path, question: str) -> dict[str, Any]:
    root = Path(data_dir)
    asked = question.strip()
    if len(asked) < 8:
        raise ValueError("Please enter a fuller question.")
    terms = question_terms(asked)
    if not terms:
        raise ValueError("Add subject words, such as resurrection, covenant or exile.")

    search_terms = question_search_terms(terms)
    chapters = json.loads((root / "chapters.json").read_text(encoding="utf-8"))["chapters"]
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))

    shard_keys = sorted({term[0] if term[0].isascii() and term[0].isalpha() else "0"
                         for term in search_terms})
    shards: dict[str, dict] = {}
    for key in shard_keys:
        path = root / "index" / (key + ".json")
        shards[key] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    candidate: set[int] = set()
    found_terms: list[str] = []
    for term in search_terms:
        key = term[0] if term[0].isascii() and term[0].isalpha() else "0"
        table = shards.get(key, {})
        matched = False
        postings: set[int] = set()
        usable = False
        for token, ids in table.items():
            if not token.startswith(term):
                continue
            matched = True
            if ids == 0:
                continue
            usable = True
            postings.update(ids)
        if matched:
            found_terms.append(term)
            if usable:
                candidate.update(postings)

    if not found_terms:
        raise ValueError("I couldn't find those subject words in the library. Try the names or concepts used in the text.")
    if not candidate:
        raise ValueError("Those words are too common to narrow the library. Add a more specific person, place or subject.")

    by_work: dict[str, list[tuple[int, int]]] = {}
    for cid in candidate:
        if cid < 0 or cid >= len(chapters):
            continue
        row = chapters[cid]
        by_work.setdefault(row[0], []).append((cid, row[1]))

    work_meta: dict[str, tuple[dict, dict, int]] = {}
    for si, section in enumerate(manifest["sections"]):
        for wi, work in enumerate(section["works"]):
            work_meta[work["id"]] = (work, section, si * 1000 + wi)

    found_terms = list(dict.fromkeys(found_terms))
    patterns = {term: re.compile(r"\b" + re.escape(term), re.IGNORECASE)
                for term in found_terms}
    matches: list[dict[str, Any]] = []
    sources = manifest.get("sources") or {}

    for wid, pairs in by_work.items():
        if wid not in work_meta:
            continue
        path = root / "works" / (wid + ".json")
        if not path.is_file():
            continue
        work_data = json.loads(path.read_text(encoding="utf-8"))
        work, section, work_order = work_meta[wid]
        for _cid, chapter_index in pairs:
            if chapter_index < 0 or chapter_index >= len(work_data.get("chapters", [])):
                continue
            chapter = work_data["chapters"][chapter_index]
            for verse in chapter.get("verses") or []:
                raw_text = _verse_text(verse)
                folded = fold(raw_text)
                hit_terms = [term for term, pattern in patterns.items()
                             if pattern.search(folded)]
                if not hit_terms:
                    continue
                direct = [term for term in hit_terms if term in terms]
                related = [term for term in hit_terms if term not in terms]
                source = sources.get(work.get("source"), {})
                source_label = (source.get("label") if source and work.get("source") != "web"
                                else "See source notes on the chapter page")
                slug_list = work.get("slugs") or []
                slug = slug_list[chapter_index] if chapter_index < len(slug_list) else str(chapter_index + 1)
                matches.append({
                    "score": len(direct) * 10 + len(related),
                    "order": work_order,
                    "chapter": chapter_index,
                    "verse": int(verse.get("v") or 0),
                    "stop": {
                        "work": wid,
                        "workTitle": work["title"],
                        "chapter": chapter_index,
                        "slug": slug,
                        "label": chapter.get("label") or f"Chapter {chapter_index + 1}",
                        "section": section.get("roman") or "",
                        "dates": section.get("dates") or "Date not supplied",
                        "sourceLabel": source_label,
                        "matchedTerms": hit_terms,
                        "matchedQuestionTerms": direct,
                        "matchedRelatedTerms": related,
                        "verses": [{"v": verse.get("v"), "t": raw_text}],
                    },
                })

    matches.sort(key=lambda hit: (-hit["score"], hit["order"],
                                  hit["chapter"], hit["verse"]))
    stops = []
    seen: set[str] = set()
    per_work: dict[str, int] = {}
    for hit in matches:
        stop = hit["stop"]
        wid = stop["work"]
        key = wid + "/" + str(stop["chapter"])
        if key in seen or len(stops) >= 16 or per_work.get(wid, 0) >= 2:
            continue
        seen.add(key)
        per_work[wid] = per_work.get(wid, 0) + 1
        stops.append(stop)

    if not stops:
        raise ValueError("No matching passages were found for those subject words. Try a different wording or a more specific person, place or concept.")

    return {
        "id": "q-" + hashlib.sha256(asked.encode("utf-8")).hexdigest()[:12],
        "question": asked,
        "terms": terms,
        "searchTerms": search_terms,
        "indexedTerms": found_terms,
        "matchedQuestionTerms": [
            term for term in terms
            if any(term in hit["stop"]["matchedQuestionTerms"] for hit in matches)
        ],
        "unmatchedTerms": [
            term for term in terms
            if not any(term in hit["stop"]["matchedQuestionTerms"] for hit in matches)
        ],
        "relatedTerms": [
            term for term in search_terms
            if term not in terms
            and any(term in hit["stop"]["matchedRelatedTerms"] for hit in matches)
        ],
        "stops": stops,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=str(ROOT / "docs" / "data"),
                        help="published docs/data directory")
    parser.add_argument("--question", required=True)
    parser.add_argument("--output", help="write JSON to this file instead of stdout")
    args = parser.parse_args()
    try:
        result = build_thread(args.data, args.question)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

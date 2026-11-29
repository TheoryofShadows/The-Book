#!/usr/bin/env python3
"""A general dictionary for the words Easton's Bible Dictionary does not have.

A tap on a word looks in Easton first. Easton is a Bible dictionary: it knows
Jerusalem and it does not know "void". This builds the fallback, one short
file per letter, from Webster's Revised Unabridged Dictionary of 1913.

The text is public domain. The rows used here are the webster1913 source in
the CloudBytes compilation of that dictionary (itself from Project Gutenberg
and OPTED). Open English WordNet rows in the same file are not read.

    python3 tools/build_english.py /path/to/dictionary.jsonl.gz

The gzipped file is v2/dictionary.jsonl.gz from
https://github.com/CloudBytes-Academy/English-Dictionary-Open-Source
It is not committed. The shards this writes are.
"""

from __future__ import annotations

import glob
import gzip
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textnorm  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
OUT = os.path.join(DATA, "english")

# The same words the reader refuses to define. A tap on "the" is not a
# question, and the shard should not carry an answer the page will not show.
STOP = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "had", "has", "have", "he", "her", "him", "his", "i", "in", "is", "it",
    "me", "my", "no", "not", "of", "on", "or", "our", "out", "shall", "she",
    "so", "that", "the", "their", "them", "then", "there", "they", "this",
    "to", "unto", "up", "was", "we", "were", "which", "who", "will", "with",
    "you", "your", "all", "when", "if", "into", "upon", "one", "also", "now",
}

# A sense that only points at another headword. "of Beget" is not a definition.
FOLLOW = re.compile(
    r"^(?:of |pl\. of |p\. p\. of |imp\. & p\. p\. of |p\. pr\. of )"
    r"([A-Za-z][A-Za-z-]*)\.?$"
)
XREF = re.compile(r"^(?:of |pl\. of |See |imp\.|p\. p\.|p\. pr\.)", re.I)
OBS = re.compile(r"\[(?:Obs|Archaic|R\.)")
LABEL = {
    "noun": "noun",
    "verb": "verb",
    "adjective": "adjective",
    "adverb": "adverb",
    "article": "article",
    "preposition": "preposition",
    "conjunction": "conjunction",
    "pronoun": "pronoun",
}


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def useful(text: str) -> bool:
    if len(text) < 20:
        return False
    if XREF.match(text):
        return False
    if OBS.search(text):
        return False
    return True


def clip(text: str) -> str:
    if len(text) <= 170:
        return text if text.endswith(".") else text + "."
    return text[:170].rsplit(" ", 1)[0].rstrip(" ;,") + "…"


def label_for(pos: str | None, text: str) -> str | None:
    if text.startswith("To "):
        return "verb"
    return LABEL.get((pos or "").lower())


def choose(senses: list[tuple[str | None, str]]) -> str | None:
    """One ordinary sense.

    Two senses put the offline copy over the 15 MB ceiling. The sense kept
    is the one a chapter is using: the noun or adjective when Webster leads
    with it ("void", "water"), and the verb when the thing filed first is a
    short rare noun ("say" as an assay, "hover" as a shelter).
    """
    good = []
    for pos, text in senses:
        if not useful(text):
            continue
        low = text.lower()
        if "in this sense" in low or "legal style" in low:
            continue
        good.append((pos, text))
    if not good:
        return None
    verb = next((item for item in good
                 if item[1].startswith("To ") and len(item[1]) >= 40), None)
    nominals = [item for item in good if not item[1].startswith("To ") and len(item[1]) >= 40]
    opposed = next((item for item in nominals if item[1].startswith("In opposition")), None)
    pick = good[0]
    if opposed:
        pick = opposed
    elif verb and nominals:
        nom = nominals[0][1]
        if nom.startswith(("A ", "An ", "The ", "Containing", "In ", "From ")):
            pick = nominals[0]
        else:
            pick = verb
    elif verb:
        pick = verb
    elif nominals:
        pick = nominals[0]
    pos, text = pick
    shown = clip(text)
    label = label_for(pos, text)
    return f"{label}. {shown}" if label else shown


def load_webster(path: str) -> dict[str, list[tuple[str | None, str]]]:
    grouped: dict[str, list[tuple[str | None, str]]] = defaultdict(list)
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("source") != "webster1913":
                continue
            key = textnorm.lookup_key(row.get("word") or "")
            if not key or " " in key:
                continue
            grouped[key].append((row.get("pos"), clean(row.get("definition") or "")))
    return grouped


def resolve(grouped: dict[str, list[tuple[str | None, str]]], key: str, depth: int = 0) -> str | None:
    senses = grouped.get(key) or []
    picked = choose(senses)
    if picked or depth >= 2:
        return picked
    targets = []
    for _pos, text in senses:
        match = FOLLOW.match(text)
        if match:
            targets.append(textnorm.lookup_key(match.group(1)))
    if len(set(targets)) == 1 and targets[0] and targets[0] != key:
        return resolve(grouped, targets[0], depth + 1)
    return None


def corpus_words() -> set[str]:
    words: set[str] = set()
    for path in glob.glob(os.path.join(DATA, "index", "*.json")):
        words.update(json.load(open(path, encoding="utf-8")))
    return words


def easton_words() -> set[str]:
    words: set[str] = set()
    for path in glob.glob(os.path.join(DATA, "lexicon", "*.json")):
        words.update(json.load(open(path, encoding="utf-8")))
    return words


def title_of(word: str) -> str:
    return " ".join(part[:1].upper() + part[1:] for part in word.split(" "))


def candidates(key: str) -> list[str]:
    """The same order as englishKeys() in the reader."""
    out: list[str] = []

    def add(word: str) -> None:
        if word and len(word) > 2 and word not in STOP and word not in out:
            out.append(word)

    add(key)
    if key.endswith("ies"):
        add(key[:-3] + "y")
    if key.endswith("es"):
        add(key[:-2])
    if key.endswith("s") and not key.endswith("ss"):
        add(key[:-1])
    if key.endswith("ied"):
        add(key[:-3] + "y")
    if key.endswith("ed"):
        add(key[:-2] + "e")
        add(key[:-2])
        if len(key) > 4 and key[-3] == key[-4]:
            add(key[:-3])
    if key.endswith("ing"):
        add(key[:-3] + "e")
        add(key[:-3])
        if len(key) > 5 and key[-4] == key[-5]:
            add(key[:-4])
    if key.endswith("ly"):
        add(key[:-2])
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python3 tools/build_english.py dictionary.jsonl.gz", file=sys.stderr)
        return 1
    grouped = load_webster(sys.argv[1])
    easton = easton_words()
    have = corpus_words() - easton
    shards: dict[str, dict] = defaultdict(dict)
    kept = 0
    for word in sorted(have):
        if not word or not word[0].isalpha() or word in STOP:
            continue
        stems = candidates(word)
        # "Firmaments" is not an Easton headword, but "firmament" is, and the
        # page already finds that by taking the s off. Storing it again would
        # be a second definition of a word the Bible dictionary answers.
        if any(stem in easton for stem in stems):
            continue
        text = resolve(grouped, word)
        key = word
        if not text:
            for stem in sorted(stems, key=len):
                text = resolve(grouped, stem)
                if text:
                    key = stem
                    break
        if not text:
            continue
        shards[key[0]][key] = {"name": title_of(key), "text": text}

    os.makedirs(OUT, exist_ok=True)
    # A letter with nothing still gets a file, so a lookup is a miss and not
    # a 404.
    for letter in ["0", *list("abcdefghijklmnopqrstuvwxyz")]:
        path = os.path.join(OUT, letter + ".json")
        blob = json.dumps(shards.get(letter, {}), ensure_ascii=False, separators=(",", ":"))
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            handle.write(blob)
        os.replace(path + ".tmp", path)
    kept = sum(len(rows) for rows in shards.values())
    print(f"{kept} words -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

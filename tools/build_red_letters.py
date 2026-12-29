#!/usr/bin/env python3
"""Build character ranges for official USFX Words-of-Jesus markup.

Maps the source <wj> ranges onto existing reader verse text without rewriting
Scripture. The source archive is deliberately not vendored; pass the signed
eBible ZIP or its extracted XML. The XML digest is pinned below.
"""
from __future__ import annotations
import argparse
import difflib
import hashlib
import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.sax import make_parser
from xml.sax.handler import ContentHandler, feature_external_ges, feature_external_pes

EXPECTED_XML_SHA256 = "e3921fbb702dfb0b7ccd08191e9b1eebb7ac9321f984e28eb56392e95cafde86"
SOURCE_URL = "https://ebible.org/Scriptures/eng-web_usfx.zip"
SOURCE_EDITION = "World English Bible Classic (ENGWEB)"
EXPECTED_BOOKS = {
    "MAT": "matthew", "MRK": "mark", "LUK": "luke", "JHN": "john",
    "ACT": "acts", "1CO": "1-corinthians", "2CO": "2-corinthians",
    "1TI": "1-timothy", "REV": "revelation",
}
WORD = re.compile(r"[\w]+(?:[’'][\w]+)*(?:\s*[-‐‑–—]\s*[\w]+)*", re.UNICODE)
SKIP_TAGS = {"f", "x"}

def token_key(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold().replace("’", "'")
    return re.sub(r"[\s‐‑–—-]", "", value)

def tokens(value: str):
    return [(m.group(0), m.start(), m.end(), token_key(m.group(0)))
            for m in WORD.finditer(value)]

class USFXWordsOfJesus(ContentHandler):
    def __init__(self):
        super().__init__()
        self.book = self.chapter = self.verse = None
        self.skip_depth = 0
        self.wj_depth = 0
        self.open_wj = None
        self.rows = {}
        self.wj_count = 0

    def _row(self):
        if self.book not in EXPECTED_BOOKS or not self.chapter or not self.verse:
            return None
        return self.rows.get((self.book, str(self.chapter), str(self.verse)))

    def startElement(self, name, attrs):
        tag = name.lower()
        if tag in SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag == "book":
            self.book = attrs.get("id")
            self.chapter = self.verse = None
        elif tag == "c":
            self.chapter = attrs.get("id")
        elif tag == "v":
            bcv = attrs.get("bcv", "")
            if bcv.count(".") == 2:
                book, chapter, verse = bcv.split(".")
                self.book, self.chapter, self.verse = book, chapter, verse
            else:
                self.verse = attrs.get("id")
            if self.book in EXPECTED_BOOKS and self.chapter and self.verse:
                self.rows.setdefault((self.book, str(self.chapter), str(self.verse)),
                                     {"chars": [], "flags": []})
        elif tag == "wj":
            self.wj_depth += 1
            if self.wj_depth == 1:
                row = self._row()
                self.open_wj = len(row["chars"]) if row is not None else None
                if row is not None:
                    self.wj_count += 1

    def endElement(self, name):
        tag = name.lower()
        if tag in SKIP_TAGS:
            self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if tag == "wj" and self.wj_depth:
            self.wj_depth -= 1
            if self.wj_depth == 0:
                row = self._row()
                if row is not None and self.open_wj is not None:
                    row.setdefault("raw_ranges", []).append(
                        (self.open_wj, len(row["chars"])))
                self.open_wj = None
        elif tag == "book":
            self.book = self.chapter = self.verse = None

    def characters(self, content):
        if self.skip_depth:
            return
        row = self._row()
        if row is None:
            return
        row["chars"].extend(content)
        row["flags"].extend([bool(self.wj_depth)] * len(content))

def parse_usfx(xml_bytes: bytes):
    handler = USFXWordsOfJesus()
    parser = make_parser()
    parser.setContentHandler(handler)
    for feature in (feature_external_ges, feature_external_pes):
        try:
            parser.setFeature(feature, False)
        except Exception:
            pass
    import io
    parser.parse(io.BytesIO(xml_bytes))
    result = {}
    for ref, row in handler.rows.items():
        normalized, flags = [], []
        pending_space = pending_mark = False
        for char, marked in zip(row["chars"], row["flags"]):
            if char.isspace():
                if normalized:
                    pending_space = True
                    pending_mark = pending_mark or marked
                continue
            if pending_space:
                normalized.append(" ")
                flags.append(pending_mark)
                pending_space = pending_mark = False
            normalized.append(char)
            flags.append(marked)
        while normalized and normalized[-1] == " ":
            normalized.pop()
            flags.pop()
        text = "".join(normalized)
        ranges, start = [], None
        for i, marked in enumerate(flags + [False]):
            if marked and start is None:
                start = i
            elif not marked and start is not None:
                ranges.append((start, i))
                start = None
        result[ref] = {"text": text, "marked": ranges}
    return result, handler.wj_count

def load_reader_verses(works_dir: Path):
    verses = {}
    for book, filename in EXPECTED_BOOKS.items():
        path = works_dir / (filename + ".json")
        if not path.is_file():
            raise ValueError(f"missing reader work file: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        for chapter in data.get("chapters", []):
            chapter_no = str(chapter.get("n"))
            for verse in chapter.get("verses", []):
                ref = (book, chapter_no, str(verse.get("v")))
                if ref in verses:
                    raise ValueError(f"duplicate reader verse: {ref}")
                verses[ref] = verse.get("t", "")
    return verses

def align_marked_ranges(source_text: str, source_ranges, target_text: str, ref):
    src_tokens, dst_tokens = tokens(source_text), tokens(target_text)
    matcher = difflib.SequenceMatcher(
        a=[x[3] for x in src_tokens], b=[x[3] for x in dst_tokens],
        autojunk=False)
    mapping = {}
    for a, b, size in matcher.get_matching_blocks():
        for offset in range(size):
            mapping[a + offset] = b + offset
    output = []
    if len(source_ranges) == 1:
        left, right = source_ranges[0]
        all_marked = [i for i, token in enumerate(src_tokens)
                      if token[1] < right and token[2] > left]
        # A single WJ block covering every source word marks the entire verse.
        # Preserve the reader's full punctuation even when edition wording differs.
        if src_tokens and len(all_marked) == len(src_tokens):
            return [[0, len(target_text)]] if target_text else []
    for left, right in source_ranges:
        marked = [i for i, token in enumerate(src_tokens)
                  if token[1] < right and token[2] > left]
        if not marked:
            continue
        missing = [i for i in marked if i not in mapping]
        if missing:
            words = [src_tokens[i][0] for i in missing]
            raise ValueError(
                f"{ref}: cannot safely align marked source word(s) {words!r}; "
                f"source={source_text!r}; reader={target_text!r}")
        target_indices = [mapping[i] for i in marked]
        groups, group = [], [target_indices[0]]
        for index in target_indices[1:]:
            if index == group[-1] + 1:
                group.append(index)
            else:
                groups.append(group)
                group = [index]
        groups.append(group)
        for group in groups:
            output.append([dst_tokens[group[0]][1], dst_tokens[group[-1]][2]])
    return output

def build(xml_bytes: bytes, works_dir: Path):
    digest = hashlib.sha256(xml_bytes).hexdigest()
    if digest != EXPECTED_XML_SHA256:
        raise ValueError(f"WEB Classic XML SHA-256 mismatch: {digest}")
    source, wj_count = parse_usfx(xml_bytes)
    reader = load_reader_verses(works_dir)
    reader_only = sorted(set(reader) - set(source))
    if reader_only:
        sample = ", ".join(".".join(ref) for ref in reader_only[:12])
        raise ValueError(f"{len(reader_only)} reader verses absent from source XML: {sample}")
    result = {name: {} for name in EXPECTED_BOOKS.values()}
    missing = []
    for ref, row in source.items():
        if not row["marked"]:
            continue
        if ref not in reader:
            missing.append(ref)
            continue
        name = EXPECTED_BOOKS[ref[0]]
        key = f"{ref[1]}:{ref[2]}"
        result[name][key] = align_marked_ranges(
            row["text"], row["marked"], reader[ref], ".".join(ref))
        if not result[name][key]:
            raise ValueError(f"{'.'.join(ref)}: marked verse yielded no ranges")
        for start, end in result[name][key]:
            if not (0 <= start < end <= len(reader[ref])):
                raise ValueError(f"{'.'.join(ref)}: generated range is out of bounds")
    if missing:
        sample = ", ".join(".".join(ref) for ref in missing[:12])
        raise ValueError(f"{len(missing)} marked verses absent from reader: {sample}")
    marked_verses = sum(len(book) for book in result.values())
    range_count = sum(len(ranges) for book in result.values() for ranges in book.values())
    if (wj_count, marked_verses, range_count) != (2290, 2059, 2290):
        raise ValueError(
            f"unexpected source totals: WJ tags={wj_count}, "
            f"marked verses={marked_verses}, mapped ranges={range_count}")
    return {
        "schema": 1,
        "source": {
            "edition": SOURCE_EDITION,
            "url": SOURCE_URL,
            "file": "eng-web_usfx.xml",
            "sha256": digest,
            "verified_manifest": "signature.txt.asc",
            "verified_signing_key_fingerprint":
                "54D714D76956DA6673DC1EEA5F62009D93505F26",
            "markup": "USFX <wj> (Words of Jesus)",
        },
        "counts": {"books": 9, "marked_verses": marked_verses,
                   "ranges": range_count, "source_wj_spans": wj_count},
        "works": result,
    }

def read_xml(args):
    if args.archive:
        with zipfile.ZipFile(args.archive) as archive:
            matches = [n for n in archive.namelist()
                       if n.rsplit("/", 1)[-1] == "eng-web_usfx.xml"]
            if len(matches) != 1:
                raise ValueError("archive must contain exactly one eng-web_usfx.xml")
            return archive.read(matches[0])
    if args.xml:
        return Path(args.xml).read_bytes()
    raise ValueError("supply --archive or --xml")

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--archive", help="eBible signed ZIP archive")
    group.add_argument("--xml", help="extracted eng-web_usfx.xml")
    parser.add_argument("--works-dir", type=Path, default=Path("docs/data/works"))
    parser.add_argument("--output", type=Path, default=Path("docs/data/red_letters.json"))
    args = parser.parse_args(argv)
    try:
        data = build(read_xml(args), args.works_dir)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"red-letter data build failed: {exc}", file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False,
                                      separators=(",", ":")) + "\n",
                           encoding="utf-8")
    print(f"red-letter data: {data['counts']['marked_verses']} verses, "
          f"{data['counts']['ranges']} ranges; source SHA-256 verified")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

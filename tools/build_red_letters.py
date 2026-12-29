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
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from xml.sax import make_parser
from xml.sax.handler import ContentHandler, feature_external_ges, feature_external_pes

EXPECTED_XML_SHA256 = "e3921fbb702dfb0b7ccd08191e9b1eebb7ac9321f984e28eb56392e95cafde86"
EXPECTED_SIGNING_FINGERPRINT = "54D714D76956DA6673DC1EEA5F62009D93505F26"
SOURCE_URL = "https://ebible.org/Scriptures/eng-web_usfx.zip"
SOURCE_EDITION = "World English Bible Classic (ENGWEB)"
EXPECTED_BOOKS = {
    "MAT": "matthew", "MRK": "mark", "LUK": "luke", "JHN": "john",
    "ACT": "acts", "1CO": "1-corinthians", "2CO": "2-corinthians",
    "1TI": "1-timothy", "REV": "revelation",
}
WORD = re.compile(r"[\w]+(?:[’'][\w]+)*(?:\s*[-‐‑–—]\s*[\w]+)*", re.UNICODE)
SKIP_TAGS = {"f", "x"}

# The source edition is pinned by the archive digest. These two reader verses
# have known full-verse wording differences from the source edition. Permit a
# whole-verse fallback only for the exact reader strings checked here.
FULL_VERSE_READER_VARIANTS = {
    "MAT.23.37": "“Jerusalem, Jerusalem, who kills the prophets and stones "
                 "those who are sent to her! How often I would have gathered "
                 "your children together, even as a hen gathers her chicks "
                 "under her wings, and you would not!",
    "LUK.13.34": "“Jerusalem, Jerusalem, you who kills the prophets and stones "
                 "those who are sent to her! How often I wanted to gather your "
                 "children together, like a hen gathers her own brood under her "
                 "wings, and you refused!",
}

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
        if (src_tokens and len(all_marked) == len(src_tokens)
                and FULL_VERSE_READER_VARIANTS.get(ref) == target_text):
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
            "verified_signing_key_fingerprint": EXPECTED_SIGNING_FINGERPRINT,
            "markup": "USFX <wj> (Words of Jesus)",
        },
        "counts": {"books": 9, "marked_verses": marked_verses,
                   "ranges": range_count, "source_wj_spans": wj_count},
        "works": result,
    }

def _archive_member(archive, basename):
    matches = [name for name in archive.namelist()
               if PurePosixPath(name).name == basename]
    if len(matches) != 1:
        raise ValueError(f"archive must contain exactly one {basename}")
    return matches[0], archive.read(matches[0])


def _normalise_newlines(value: bytes) -> bytes:
    return value.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def verify_archive(archive_path: str | Path) -> bytes:
    """Verify the eBible clear-signed manifest, pinned signer, and every listed file."""
    try:
        archive = zipfile.ZipFile(archive_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError(f"cannot open eBible archive: {exc}") from exc

    with archive:
        xml_name, xml_bytes = _archive_member(archive, "eng-web_usfx.xml")
        _, manifest_bytes = _archive_member(archive, "signature.txt")
        _, signature_bytes = _archive_member(archive, "signature.txt.asc")
        _, keys_bytes = _archive_member(archive, "keys.asc")

        with tempfile.TemporaryDirectory(prefix="ebible-gpg-") as home:
            os.chmod(home, 0o700)

            def gpg(arguments, **kwargs):
                try:
                    return subprocess.run(
                        ["gpg", "--batch", "--homedir", home, *arguments],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        check=False, **kwargs)
                except FileNotFoundError as exc:
                    raise ValueError("GPG is required to verify the eBible archive") from exc

            imported = gpg(["--import"], input=keys_bytes)
            if imported.returncode != 0:
                raise ValueError("GPG could not import the archive's public keys")

            listed = gpg(["--with-colons", "--fingerprint", "--list-keys"])
            if listed.returncode != 0:
                raise ValueError("GPG could not list the imported public keys")
            imported_fingerprints = {
                line.split(":")[9].upper()
                for line in listed.stdout.decode("utf-8", "replace").splitlines()
                if line.startswith("fpr:") and len(line.split(":")) > 9
            }
            if EXPECTED_SIGNING_FINGERPRINT not in imported_fingerprints:
                raise ValueError("archive does not contain the pinned eBible signing key")

            signature_path = Path(home) / "signature.txt.asc"
            signature_path.write_bytes(signature_bytes)
            checked = gpg(["--status-fd", "1", "--verify", str(signature_path)])
            if checked.returncode != 0:
                raise ValueError("eBible signature verification failed")
            valid_signatures = [
                line.split() for line in checked.stdout.decode("utf-8", "replace").splitlines()
                if line.startswith("[GNUPG:] VALIDSIG ")
            ]
            if not valid_signatures:
                raise ValueError("GPG did not report a cryptographically valid signature")
            signers = set()
            for fields in valid_signatures:
                if len(fields) > 2:
                    signers.add(fields[2].upper())
                if len(fields) > 11:
                    signers.add(fields[11].upper())
            if EXPECTED_SIGNING_FINGERPRINT not in signers:
                raise ValueError("manifest signature was not made by the pinned eBible key")

            plaintext = gpg(["--output", "-", "--decrypt", str(signature_path)])
            if plaintext.returncode != 0:
                raise ValueError("GPG could not recover the signed SHA-256 manifest")
            if _normalise_newlines(plaintext.stdout) != _normalise_newlines(manifest_bytes):
                raise ValueError("signature.txt does not match the clear-signed manifest")

        manifest = _normalise_newlines(manifest_bytes).decode("utf-8")
        seen, verified_xml = set(), False
        names = archive.namelist()
        for line_number, line in enumerate(manifest.splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match = re.match(r"^([0-9a-fA-F]{64}) [ *](.+)$", line)
            if not match:
                raise ValueError(f"invalid SHA-256 manifest line {line_number}")
            expected_hash, listed_name = match.groups()
            relative = PurePosixPath(listed_name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"unsafe path in SHA-256 manifest: {listed_name}")
            if listed_name in seen:
                raise ValueError(f"duplicate SHA-256 manifest entry: {listed_name}")
            seen.add(listed_name)
            matches = [name for name in names
                       if name == listed_name or name.endswith("/" + listed_name)]
            if len(matches) != 1:
                raise ValueError(f"manifest file is missing or ambiguous in archive: {listed_name}")
            actual_hash = hashlib.sha256(archive.read(matches[0])).hexdigest()
            if actual_hash.lower() != expected_hash.lower():
                raise ValueError(f"SHA-256 mismatch for manifest file: {listed_name}")
            if PurePosixPath(matches[0]).name == "eng-web_usfx.xml":
                if actual_hash.lower() != EXPECTED_XML_SHA256:
                    raise ValueError("WEB Classic XML does not match the pinned archive digest")
                verified_xml = True
        if not verified_xml:
            raise ValueError("signed SHA-256 manifest does not cover eng-web_usfx.xml")
        return xml_bytes


def read_xml(args):
    if not args.archive:
        raise ValueError("supply the signed eBible --archive ZIP")
    return verify_archive(args.archive)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True,
                        help="eBible signed ZIP archive (GPG signature and manifest verified)")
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
          f"{data['counts']['ranges']} ranges; GPG signature and source SHA-256 verified")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

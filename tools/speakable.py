#!/usr/bin/env python3
"""What the voice is handed, in Python, for the side that renders audio.

docs/assets/app.js decides what a speech engine is given: the editorial marks
blanked, the roman numerals said as numbers, the doubled hyphen turned into
the pause it was printed for. That rule ran in one place while the only
narrator was the browser's own.

Pre-rendering puts a second narrator on the other side of the build, and it
has to be handed exactly the same string. If the two drift, the audio says
"dagger" where the page is silent, or reads LXXXIX as letters -- and nothing
fails, because both sides are individually well-formed. The audio is simply
wrong, in a hundred and sixteen hours of it that nobody is going to listen to
in full.

tests/python/test_speakable_agreement.py runs the reader's own copy of the
rule against this one and fails if they part company, the way
test_tokeniser_agreement.py already does for the search tokeniser.

Deliberately stdlib-only. tools/render_audio.py needs a neural engine and
half a gigabyte of wheels; the rule it shares with the reader must not, or
the test that holds the two together could not run in CI.
"""

from __future__ import annotations

import os
import re

APP_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      os.pardir, "docs", "assets", "app.js")

# The numerals Charles prints in his running text, matched only when a full
# stop follows -- which is what keeps an ordinary capitalised word made of
# numeral letters ("DID", "MIX") out of it.
ROMAN = re.compile(
    r"\b(?=[MDCLXVI]{2,}\b)M{0,3}(?:CM|CD|D?C{0,3})"
    r"(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\b\.")

ROMAN_VALUE = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

PAD = " " * 10


def editorial_pattern(app_js: str = APP_JS) -> re.Pattern:
    """The blanked class, read out of the reader rather than copied.

    tests/python/test_narration.py already reads EDITORIAL this way to hold it
    against the characters the volume contains. Reading it again here means a
    mark added for the page is blanked in the audio by the same edit, and
    there is no second list to forget.

    Not finding it is a hard failure. A renderer that quietly fell back to a
    class of its own would agree with nothing and say so never.
    """
    with open(app_js, encoding="utf-8") as fh:
        m = re.search(r"var EDITORIAL = /\[(.*?)\]/g;", fh.read())
    if not m:
        raise AssertionError(
            "docs/assets/app.js no longer declares EDITORIAL as expected; "
            "if the declaration moved, point this at it -- do not guess the "
            "character class")

    body, chars, i = m.group(1), [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\":                      # \\ and \] arrive escaped
            i += 1
            ch = body[i]
        chars.append(ch)
        i += 1
    return re.compile("[" + re.escape("".join(chars)) + "]")


def from_roman(text: str) -> int:
    """MDCCCXCIV -> 1894, reading right to left the way the reader does."""
    total = highest = 0
    for ch in reversed(text):
        value = ROMAN_VALUE[ch]
        total = total - value if value < highest else total + value
        highest = max(highest, value)
    return total


def speakable(text: str, editorial: re.Pattern | None = None) -> str:
    """The string the reader would hand a speech engine, for this text.

    The padding looks pointless on this side -- nothing here highlights a
    word by character offset -- and it is kept anyway, because the value of
    this function is being character-for-character what app.js produces. A
    difference that "does not matter" is a difference the agreement test has
    to be taught to ignore, and then it is not holding the two together any
    more.
    """
    if editorial is None:
        editorial = editorial_pattern()

    text = editorial.sub(" ", text)
    text = text.replace("--", ", ")

    def say(match: re.Match) -> str:
        whole = match.group(0)
        said = str(from_roman(whole[:-1])) + "."
        if len(said) > len(whole):          # CD is 400 and would grow
            return whole
        return said + PAD[:len(whole) - len(said)]

    return ROMAN.sub(say, text)


# Verse and footnote markers handed to the pre-rendered voice. On-screen text
# is unchanged: this runs only after speakable(), and only in render_audio.py.
# Charles's Jubilees/Enoch and similar printings leave footnote marks and verse
# numbers as arabic digits in the running text, and a speech engine reads them
# out as "six", "twenty-five". Only numbers in a marker's position are dropped:
#   - at the very start of a unit, before a capitalised word ("8 And then");
#   - between a sentence end and a capitalised word ("earth. 8 And then",
#     "Isaac. 3. And he rose");
#   - alone at the end of a unit after a sentence end ('them." 6', "Amen. 25");
#   - inside a sentence, only when two or more of them count up in order
#     within the unit ("the angels 2 of the presence ... 3 and the angels"),
#     which is how a printing numbers its notes and not how a text counts.
# Everything else is kept: a lone number inside a clause ("200 in all"),
# dates (2450 A.M.), comma-grouped numbers, ranges (1-9) and a number before
# a plural noun ("in 5 years 6 days"), even when it happens to count up.
_PROTECT = re.compile(
    r"""
    \d{1,3}(?:,\d{3})+
    |\d{1,3}(?:,[oO]{3})+
    |\b\d{1,4}\s*[-–]\s*\d{1,4}\s*A\s*\.?\s*M\.
    |\b\d{1,4}\s*\(\?\d{1,4}\)\s*A\s*\.?\s*M\.
    |\b\d{1,4}\s*A\s*\.?\s*M\.
    |\b\d{1,4}\s*B\s*\.?\s*C\.
    |\b\d{1,4}\s*A\s*\.?\s*D\.
    |\b\d{1,4}\s*[-–]\s*\d{1,4}\b
    """,
    re.IGNORECASE | re.VERBOSE,
)
_CAP = "(?=[\\[\"“‘'(]*[A-Z])"
_LEADING = re.compile(r"^\s*\d{1,3}\s*\.?\s+" + _CAP)
_AFTER_SENTENCE = re.compile(
    r"(?<=[.!?;:\"”’'\])])\s+\d{1,3}\s*\.?(?:\s+\d{1,3}\s*\.?)?\s+" + _CAP)
# OCR of the vocative "O" as a zero: "0 Lord" is spoken "O Lord".
_ZERO_FOR_O = re.compile(r"(?<![\w.,])0(?=\s+[A-Z])")
# "enemies, 16. And in thy seed": a verse number with its full stop after a comma.
_VERSE_AFTER_COMMA = re.compile(r"(?<=,)\s+\d{1,3}\.\s+" + _CAP)
_TRAILING = re.compile(r"(?<=[.!?\"”’'\])])\s+\d{1,3}\s*$")
_INLINE = re.compile(r"(?<![\w.,(\uE000-\uF8FF])(\d{1,3})(?![\w,)\uE000-\uF8FF])(\s+([A-Za-z]+))?")
_NOT_PLURAL = {"is", "was", "his", "this", "thus", "as", "has", "us", "yes",
               "does", "goes", "its", "hers", "ours", "yours", "theirs",
               "less", "unless", "whereas", "across"}


# Charles letters the lines inside a verse: "6a.", "b.", "7c.", "14d." and so
# on, because he moved some lines out of their printed place. The page keeps
# them, they are his; a voice must not read "six a" or "b", so they go from
# the spoken text. Bare letters go only in a unit that is plainly lettered
# (it opens on "a." or carries a digit-and-letter label), so nothing else that
# happens to end a clause with one letter is touched.
_SUB_DIGIT = re.compile(r"(?<![\w.])\d{1,3}[a-e]\.\s+")
_SUB_BARE = re.compile(r"(?<![\w.])[a-j]\.\s+(?=[\[\"“‘'(\u231c]*[A-Z.])")
_SUB_OPENS = re.compile(r"^\s*a\.\s+")


def _drop_subverse_labels(text):
    lettered = bool(_SUB_DIGIT.search(text) or _SUB_OPENS.match(text))
    if not lettered:
        return text
    text = _SUB_DIGIT.sub("", text)
    return _SUB_BARE.sub("", text)


def _counts_something(word):
    w = (word or "").lower()
    return len(w) > 2 and w.endswith("s") and w not in _NOT_PLURAL


def _drop_note_runs(texts):
    """Remove inline numbers that count up 1, 2, 3... across a chapter's units.

    A printing numbers its notes through the chapter, one or two to a verse,
    so the run is looked for across all the units together, in order.
    """
    found = [(k, m) for k, t in enumerate(texts) for m in _INLINE.finditer(t)
             if not _counts_something(m.group(3))]
    drop, run = [], []
    for k, m in found:
        n = int(m.group(1))
        if run and n == int(run[-1][1].group(1)) + 1:
            run.append((k, m))
        else:
            if len(run) >= 2:
                drop.extend(run)
            run = [(k, m)]
    if len(run) >= 2:
        drop.extend(run)
    out = list(texts)
    for k, m in sorted(drop, key=lambda km: (km[0], km[1].start(1)), reverse=True):
        out[k] = out[k][:m.start(1)] + out[k][m.end(1):]
    return out


def for_voice_units(texts):
    """for_voice() over a whole chapter's units, so a run of note marks that
    spans several verses is recognised as one."""
    holders = []

    def hold(match: re.Match) -> str:
        holders.append(match.group(0))
        return chr(0xE000 + len(holders) - 1)

    work = []
    for text in texts:
        text = _PROTECT.sub(hold, text)
        text = _LEADING.sub("", text)
        text = _AFTER_SENTENCE.sub(" ", text)
        text = _VERSE_AFTER_COMMA.sub(" ", text)
        text = _TRAILING.sub("", text)
        text = _ZERO_FOR_O.sub("O", text)
        text = _drop_subverse_labels(text)
        work.append(text)
    out = []
    for text in _drop_note_runs(work):
        text = "".join(
            holders[ord(ch) - 0xE000] if 0xE000 <= ord(ch) < 0xE000 + len(holders) else ch
            for ch in text
        )
        text = re.sub(r"[ \t]{2,}", " ", text)
        text = re.sub(r" +([,.;:])", r"\1", text)
        out.append(text.strip())
    return out


def for_voice(text: str) -> str:
    """Speakable text with verse/footnote markers removed; real numbers kept.

    Character length is not preserved. Do not use this for on-page highlight
    offsets; speakable() remains the agreement with app.js. For a whole
    chapter use for_voice_units(), which also sees note runs across verses.
    """
    return for_voice_units([text])[0]

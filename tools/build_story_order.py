#!/usr/bin/env python3
"""Every chapter, once, in the order the story reaches it.

The written order of the library dates books. This is the other way
through the same chapters: follow the stories on the shelf, and where a
chapter has no story of its own, read it with the chapter before it.
A book the shelf never opens is placed at one moment in that story, and
the moment is named in the table below rather than guessed inside a
chapter.

Nothing here writes a verse. The output is a list of chapter addresses
the reader already has.

    python3 tools/build_story_order.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
MANIFEST = DATA / "manifest.json"
STORIES = DATA / "stories.json"
OUT = DATA / "story-order.json"

# Whole books the shelf never cites, inserted just after that story.
# The order inside a group is the order they are read.
# era=None keeps the era of the story they follow.
AFTER: list[tuple[int, str | None, list[str]]] = [
    # After the fall. The lives of Adam and Eve retell what follows it.
    (2, None, [
        "the-life-of-adam-and-eve",
        "the-apocalypse-of-moses",
    ]),
    # Enoch is still the one on the page. Not a date for these books.
    (6, None, [
        "1-enoch-the-astronomical-book-chapters-72-82",
        "1-enoch-the-book-of-parables-chapters-37-71",
        "2-enoch-the-book-of-the-secrets-of-enoch",
        "3-enoch-the-hebrew-book-of-enoch",
    ]),
    # Abraham's death, after Isaac has a wife.
    (26, None, ["the-testament-of-abraham"]),
    # Joseph in Egypt, before his brothers come down.
    (41, None, ["joseph-and-aseneth"]),
    # The sons' farewell speeches, after Jacob and Joseph are buried.
    (46, None, [
        "the-testament-of-reuben",
        "the-testament-of-simeon",
        "the-testament-of-levi",
        "the-testament-of-judah",
        "the-testament-of-issachar",
        "the-testament-of-zebulun",
        "the-testament-of-dan",
        "the-testament-of-naphtali",
        "the-testament-of-gad",
        "the-testament-of-asher",
        "the-testament-of-joseph",
        "the-testament-of-benjamin",
    ]),
    # David's story has been told. The psalter is one collection.
    (120, None, ["psalms", "psalm-151"]),
    # Solomon's story has been told.
    (123, None, [
        "proverbs",
        "ecclesiastes",
        "song-of-songs",
        "the-wisdom-of-solomon",
    ]),
    # The northern prophets, before Samaria falls.
    (138, None, ["amos", "hosea"]),
    # After Hezekiah, before Josiah.
    (141, None, [
        "micah",
        "isaiah-1-39-first-isaiah",
        "the-ascension-of-isaiah",
        "the-prayer-of-manasseh",
    ]),
    # Josiah has found the book. These speak before the city falls.
    (142, None, ["zephaniah", "nahum", "habakkuk", "jeremiah"]),
    # The city has fallen. Lament, the prophets of the exile, then the
    # same years told again from Adam to the fall.
    (143, None, [
        "lamentations",
        "ezekiel",
        "isaiah-40-55-second-isaiah",
        "baruch",
        "the-letter-of-jeremiah-baruch-6",
        "obadiah",
        "the-rest-of-the-words-of-baruch",
        "2-baruch",
        "3-baruch",
        "1-chronicles",
        "2-chronicles",
    ]),
    # The return has begun. The prophets who push the rebuilding.
    (159, None, ["haggai", "zechariah-1-8"]),
    # Ezra has read the law. The Greek retelling of that return.
    (160, None, ["1-esdras", "the-letter-of-aristeas"]),
    # After the return, before Antiochus.
    (162, None, [
        "isaiah-56-66-third-isaiah",
        "joel",
        "zechariah-9-14",
        "malachi",
        "sirach-ecclesiasticus",
    ]),
    (168, None, ["4-maccabees", "the-sibylline-oracles", "the-psalms-of-solomon", "the-damascus-document",
                 "philo-of-alexandria", "philo-on-the-life-of-moses",
                 "philo-on-the-contemplative-life", "philo-on-the-embassy-to-gaius"]),
    # After the infancy stories already on the shelf.
    (180, None, ["the-gospel-of-pseudo-matthew"]),
    # After the burial, before the empty tomb. Pilate's acts tell it again.
    (237, None, ["the-gospel-of-nicodemus-part-i-the-acts-of-pilate",
                 "the-gospel-of-nicodemus-part-ii-the-descent-into-hell",
                 "the-gospel-of-peter"]),
    # After Acts, before Polycarp. A reading sequence, not a date.
    (260, None, [
        "1-thessalonians",
        "2-thessalonians",
        "galatians",
        "1-corinthians",
        "2-corinthians",
        "romans",
        "philippians",
        "philemon",
        "colossians",
        "ephesians",
        "1-timothy",
        "titus",
        "2-timothy",
        "hebrews",
        "james",
        "1-peter",
        "jude",
        "1-john",
        "2-john",
        "3-john",
        "2-peter",
        # The hymns and the history of the war, after the letters.
        "the-odes-of-solomon",
        "josephus-the-wars-of-the-jews",
        "josephus-the-antiquities-of-the-jews",
        "josephus-against-apion",
        "the-epistle-to-the-laodiceans",
        "3-corinthians",
        "the-acts-of-john",
    ]),
    # The church's next books, after the martyrdom and before the visions.
    # The long rulebooks are not in this list. They are not the next event,
    # and reading them here would put several hundred chapters in front of
    # the visions.
    (261, None, [
        "the-teaching-of-the-twelve-apostles-didache",
        "the-first-epistle-of-clement-to-the-corinthians",
        "the-epistle-of-ignatius-to-the-ephesians",
        "the-epistle-of-ignatius-to-the-magnesians",
        "the-epistle-of-ignatius-to-the-trallians",
        "the-epistle-of-ignatius-to-the-romans",
        "the-epistle-of-ignatius-to-the-philadelphians",
        "the-epistle-of-ignatius-to-the-smyrnaeans",
        "the-epistle-of-ignatius-to-polycarp",
        "the-epistle-of-polycarp-to-the-philippians",
        "fragments-of-papias",
        "the-epistle-of-barnabas",
        "the-second-epistle-of-clement",
        "the-epistle-of-mathetes-to-diognetus",
        "vision-1",
        "vision-2",
        "vision-3",
        "vision-4",
        "vision-5",
        "commandment-1",
        "commandment-2",
        "commandment-3",
        "commandment-4",
        "commandment-5",
        "commandment-6",
        "commandment-7",
        "commandment-8",
        "commandment-9",
        "commandment-10",
        "commandment-11",
        "commandment-12",
        "similitude-1",
        "similitude-2",
        "similitude-3",
        "similitude-4",
        "similitude-5",
        "similitude-6",
        "similitude-7",
        "similitude-8",
        "similitude-9",
        "similitude-10",
    ]),
    # After the last vision. These are the church's rulebooks, not the next
    # event, and they used to stand between the letters and the visions.
    (266, None, [
        "the-apocalypse-of-peter",
        "the-ethiopic-didascalia",
        "the-sinodos",
        "the-apostolic-canons",
        "the-testament-of-our-lord",
        "eusebius-church-history",
        "pistis-sophia",
        "the-book-of-the-covenant",
    ]),
]

# A short work that is the same words as a chapter already in the story.
# It is read immediately after that chapter, not as a second event.
BESIDE: list[tuple[str, str, str]] = [
    ("exodus", "15", "the-song-of-the-sea-exodus-15"),
    ("judges", "5", "the-song-of-deborah-judges-5"),
    ("numbers", "6", "numbers-6-the-priestly-blessing-is-verses-24-26"),
    ("deuteronomy", "5", "deuteronomy-5-the-decalogue"),
    ("deuteronomy", "6", "deuteronomy-6-the-shema-is-verses-4-9"),
]

# A chapter the shelf tells from another book. Read it at that story
# instead of gluing it to an earlier chapter of its own book. The numbers
# are the chapter slugs.
PARK = [
    ("matthew", 3, 3, 181),
    # The sermon (5-7) stays with the temptation. The chapters after it
    # retell episodes Mark has already told, so they are read there
    # rather than as one block before the ministry gets going.
    ("matthew", 8, 8, 187),
    ("matthew", 9, 9, 188),
    ("matthew", 12, 12, 195),
    ("matthew", 10, 11, 196),
    ("matthew", 13, 13, 197),
    ("matthew", 14, 14, 205),
    ("matthew", 15, 15, 207),
    ("matthew", 16, 16, 209),
    ("matthew", 17, 17, 210),
    ("matthew", 21, 25, 227),
    ("matthew", 26, 28, 236),
    ("luke", 3, 3, 181),
    ("luke", 20, 21, 227),
    ("luke", 22, 23, 230),
    ("john", 1, 1, 181),
]

NOTES = {
    "psalms": "The psalter is one collection, read once David’s story has been told. Not a claim that every psalm was written then.",
    "1-chronicles": "Chronicles tells the same years again, from Adam to the fall.",
    "1-thessalonians": "The letters, after Acts, in a usual narrative sequence. A reading order, not a date for each letter.",
    "1-enoch-the-astronomical-book-chapters-72-82": "Read while Enoch is the one on the page. Not a claim about when the book was written.",
    "the-teaching-of-the-twelve-apostles-didache": "The church’s next books, after the apostles’ story and before the visions.",
    "the-ethiopic-didascalia": "The church’s rulebooks, after the story has ended. Not the next event.",
}


def load() -> tuple[list[dict], list[dict], list[dict]]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    catalog = json.loads(STORIES.read_text(encoding="utf-8"))
    works = []
    for section in manifest["sections"]:
        for work in section.get("works") or []:
            if not work.get("chapters"):
                continue
            slugs = [str(slug) for slug in work.get("slugs") or []]
            if len(slugs) != work["chapters"]:
                raise SystemExit(f"{work['id']}: {work['chapters']} chapters, {len(slugs)} slugs")
            works.append({"id": work["id"], "slugs": slugs})
    return catalog["stories"], catalog["eras"], works


def build() -> dict:
    _stories, eras, works = load()
    stories = _stories
    by_id = {work["id"]: work for work in works}
    first: dict[tuple[str, str], tuple[int, int]] = {}
    for story_index, story in enumerate(stories):
        for span_index, span in enumerate(story["spans"]):
            key = (span["work"], str(span["ch"]))
            first.setdefault(key, (story_index, span_index))

    for work_id, start, end, story_index in PARK:
        work = by_id.get(work_id)
        if work is None:
            raise SystemExit(f"park names no text: {work_id}")
        for idx, slug in enumerate(work["slugs"]):
            if not slug.isdigit():
                continue
            number = int(slug)
            if start <= number <= end:
                first.setdefault((work_id, slug), (story_index, 400))

    anchored = {work_id for _after, _era, group in AFTER for work_id in group}
    extracted = {extract for _host, _slug, extract in BESIDE}
    if anchored & extracted:
        raise SystemExit(f"a work is both anchored and an extract: {anchored & extracted}")

    # (story, frac, seq, chapter index) so a stable sort keeps book order
    # when two chapters share a moment.
    placed: dict[tuple[str, int], tuple] = {}

    def put(work_id: str, idx: int, story: int, frac: float, seq: int) -> None:
        key = (work_id, idx)
        if key not in placed:
            placed[key] = (story, frac, seq, idx)

    for work in works:
        cites = []
        for idx, slug in enumerate(work["slugs"]):
            hit = first.get((work["id"], slug))
            if hit:
                cites.append((idx, hit[0], hit[1]))
        if not cites:
            continue
        for idx, slug in enumerate(work["slugs"]):
            hit = first.get((work["id"], slug))
            if hit:
                put(work["id"], idx, hit[0], 0.0, hit[1])
                continue
            prev = next((row for row in reversed(cites) if row[0] < idx), None)
            nxt = next((row for row in cites if row[0] > idx), None)
            if prev:
                # Immediately after the previous chapter of this book, and
                # still before the next story.
                put(work["id"], idx, prev[1], (idx - prev[0]) * 1e-3, prev[2])
            else:
                # Before the first chapter of this book the shelf opens.
                put(work["id"], idx, nxt[1], -(nxt[0] - idx) * 1e-3, nxt[2])

    for after, _era, group in AFTER:
        for seq, work_id in enumerate(group):
            work = by_id.get(work_id)
            if work is None:
                raise SystemExit(f"anchor names no text: {work_id}")
            if any((work_id, slug) in first for slug in work["slugs"]):
                raise SystemExit(f"{work_id} is already on the shelf; do not anchor it")
            # After every span of that story. Span indexes stay small.
            for idx in range(len(work["slugs"])):
                put(work_id, idx, after, idx * 1e-3, 10_000 + seq)

    missing = []
    for work in works:
        for idx in range(len(work["slugs"])):
            if (work["id"], idx) not in placed and work["id"] not in extracted:
                missing.append(f"{work['id']}/{idx}")
    if missing:
        raise SystemExit("chapters with nowhere to go:\n" + "\n".join(missing[:30]))

    # Extracts sit just after the host chapter, before anything else that
    # shares that moment.
    for host, slug, extract in BESIDE:
        host_work = by_id[host]
        try:
            host_idx = host_work["slugs"].index(slug)
        except ValueError:
            raise SystemExit(f"{host} has no chapter {slug}") from None
        story, _frac, seq, _idx = placed[(host, host_idx)]
        extract_work = by_id[extract]
        for idx in range(len(extract_work["slugs"])):
            put(extract, idx, story, 1e-4, seq)

    rows = sorted(
        ((key[0], key[1], pos) for key, pos in placed.items()),
        key=lambda row: (row[2][0], row[2][2], row[2][1], row[0], row[2][3]),
    )

    def era_of(story_index: int, frac: float, work_id: str) -> str:
        for after, era, group in AFTER:
            if work_id in group and pos[2] >= 10_000:
                return era or stories[after]["era"]
        return stories[story_index]["era"]

    flat = []
    for work_id, idx, pos in rows:
        flat.append({
            "work": work_id,
            "idx": idx,
            "era": era_of(pos[0], pos[1], work_id),
        })

    seen = {}
    for n, row in enumerate(flat):
        key = (row["work"], row["idx"])
        if key in seen:
            raise SystemExit(f"duplicate {key}")
        seen[key] = n
    if len(flat) != sum(len(work["slugs"]) for work in works):
        raise SystemExit("the story order is not every chapter")

    runs = []
    for row in flat:
        work = by_id[row["work"]]
        slug = work["slugs"][row["idx"]]
        number = int(slug) if slug.isdigit() else None
        prev = runs[-1] if runs else None
        if (
            prev
            and prev["work"] == row["work"]
            and prev["era"] == row["era"]
            and row["idx"] == prev["to"] + 1
        ):
            prev["to"] = row["idx"]
            prev["n2"] = number
            continue
        run = {
            "era": row["era"],
            "work": row["work"],
            "from": row["idx"],
            "to": row["idx"],
            "n1": number,
            "n2": number,
        }
        if not runs or not any(item["work"] == row["work"] and item.get("note") for item in runs):
            note = NOTES.get(row["work"])
            if note and not any(item["work"] == row["work"] for item in runs):
                run["note"] = note
        runs.append(run)

    # `at` was filled with a placeholder expression. Recompute it.
    cursor = 0
    for run in runs:
        run["at"] = cursor
        cursor += run["to"] - run["from"] + 1

    return {
        "note": (
            "Every chapter in the library, once, in the order the events are told. "
            "The written order of the same library is a different list. "
            "A chapter with no story of its own is read with the chapter before it. "
            "A book the shelf never opens is placed at one moment, named in "
            "tools/build_story_order.py, and that placement is a reading order, "
            "not a finding about when the book was written. "
            "Works with no text are not in this list."
        ),
        "count": cursor,
        "eras": [{"id": era["id"], "label": era["label"]} for era in eras],
        "runs": runs,
    }


def main() -> None:
    order = build()
    OUT.write_text(json.dumps(order, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{order['count']} chapters in {len(order['runs'])} runs -> {OUT}")


if __name__ == "__main__":
    main()

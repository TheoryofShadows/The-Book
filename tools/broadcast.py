#!/usr/bin/env python3
"""Today's stream card for The Book. No model, no new scripture.

The 24/7 reading is a loop of chapters already rendered. It does not run
out, and nothing here writes a verse. Day and night are a clock. The Short
is one story from the shelf, chosen by the date, and the same date always
picks the same story.

    python3 tools/broadcast.py
    python3 tools/broadcast.py --because ended
    python3 tools/broadcast.py --json --date 2026-11-28 --hour 22
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, time
from zoneinfo import ZoneInfo

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORIES = ROOT / "docs" / "data" / "stories.json"
WORKS = ROOT / "docs" / "data" / "works"
ZONE = ZoneInfo("America/New_York")
DAY_START = time(7, 0)
NIGHT_START = time(21, 0)
TITLE_LIMIT = 100
SITE = "https://thebookandme.com"
_DECODER = json.JSONDecoder()
_SPACE = re.compile(r"\s+")


def load_catalog() -> dict:
    with STORIES.open(encoding="utf-8") as handle:
        return json.load(handle)


def story_for(catalog: dict, when: datetime) -> tuple[int, dict]:
    stories = catalog["stories"]
    index = when.date().toordinal() % len(stories)
    return index, stories[index]


def mode_for(when: datetime) -> str:
    clock = when.timetz().replace(tzinfo=None)
    if DAY_START <= clock < NIGHT_START:
        return "day"
    return "night"


def clip(text: str, limit: int) -> str:
    text = _SPACE.sub(" ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:—–-") + "…"


def load_chapter(work_id: str, number: str) -> dict | None:
    """The one chapter, decoded from its opening brace. Not the whole book.

    Every chapter in this library is stored as {"label","n","raw",...} with
    no space after the colon, so the key is a unique place to start. The
    story's chapter number is that n; the manifest's slug list is the same
    number and is not read.
    """
    path = WORKS / f"{work_id}.json"
    if not path.is_file():
        return None
    data = path.read_text(encoding="utf-8")
    token = f',"n":{number},"raw":'
    start = 0
    while True:
        found = data.find(token, start)
        if found < 0:
            return None
        brace = data.rfind('{"label":', 0, found)
        if brace < 0:
            start = found + len(token)
            continue
        try:
            chapter, _ = _DECODER.raw_decode(data, brace)
        except json.JSONDecodeError:
            start = found + len(token)
            continue
        if str(chapter.get("n")) == number:
            return chapter
        start = found + len(token)


def opening_lines(chapter: dict, span: dict) -> str:
    verses = chapter.get("verses") or []
    if verses:
        chosen = []
        start = span.get("v1")
        end = span.get("v2")
        for verse in verses:
            number = verse.get("v")
            if start is not None and number < start:
                continue
            if end is not None and number > end:
                break
            chosen.append(verse.get("t") or "")
            if len(chosen) == 2:
                break
        return " ".join(chosen)
    paras = chapter.get("paras") or []
    if not paras:
        return ""
    first = paras[0]
    return first if isinstance(first, str) else ""


def first_passage(story: dict, limit: int = 420) -> str:
    """The opening lines already in the library. Never a paraphrase."""
    text = ""
    for span in story.get("spans") or []:
        chapter = load_chapter(span["work"], str(span["ch"]))
        if chapter is None:
            continue
        text = opening_lines(chapter, span)
        if text.strip():
            break
    text = _SPACE.sub(" ", text).strip()
    if not text:
        return story.get("blurb") or ""
    return clip(text, limit)


def titles(story: dict, mode: str) -> tuple[str, str]:
    name = story["title"]
    if mode == "night":
        youtube = clip(f"Fall asleep to The Book — {name}", TITLE_LIMIT)
    else:
        youtube = clip(f"The Book, read in written order — {name}", TITLE_LIMIT)
    return youtube, youtube


def description(story: dict, mode: str, passage: str) -> str:
    link = f"{SITE}/stories/#/s/{story['id']}"
    if mode == "night":
        lead = "Quiet reading for the night. The same texts as the day, read straight through."
    else:
        lead = "The texts, in the order they were written, read straight through."
    return (
        f"{lead}\n"
        f"Now: {story['title']} ({story['cite']}). {story['blurb']}\n\n"
        f"Opening lines, from the public-domain text, not a paraphrase:\n"
        f"“{passage}”\n\n"
        "This is pre-rendered playback, not a live performance. "
        "The voice is AI (Kokoro), not a human narrator. There is no music.\n\n"
        f"Read along: {link}\n"
        f"The library: {SITE}/\n\n"
        "Many people leave this on overnight. "
        "It is not a claim that the reading helps with sleep or any condition.\n\n"
        "When a chapter ends, the next chapter starts. "
        "After the last chapter the reading returns to the Song of the Sea "
        "(Exodus 15), which is where this library opens. It does not stop to ask what comes next."
    )


def short_title(story: dict) -> str:
    return clip(f"{story['title']} — The Book", TITLE_LIMIT)


def short_narration(story: dict, passage: str) -> str:
    spoken = passage.replace("—", ", ").replace("–", ", ")
    return (
        f"{story['title']}. {story['cite']}. {story['blurb']} "
        f"{spoken} "
        "Read the rest at the book and me dot com."
    )


def short_description(story: dict) -> str:
    link = f"{SITE}/stories/#/s/{story['id']}"
    return (
        f"{story['title']} ({story['cite']}). {story['blurb']}\n\n"
        f"Read it: {link}\n"
        "From The Book, the chronological library at thebookandme.com. "
        "The narration is text-to-speech of the public-domain text. "
        "One story a day. The same story is not posted twice on the same day."
    )


def card(when: datetime, because: str | None) -> dict:
    catalog = load_catalog()
    index, story = story_for(catalog, when)
    mode = mode_for(when)
    passage = first_passage(story)
    youtube, kick = titles(story, mode)
    ended = because == "ended"
    return {
        "date": when.date().isoformat(),
        "timezone": "America/New_York",
        "clock": when.strftime("%H:%M"),
        "mode": mode,
        "action": "continue" if ended else "retitle",
        "story_index": index + 1,
        "story_count": len(catalog["stories"]),
        "story_id": story["id"],
        "story_title": story["title"],
        "cite": story["cite"],
        "youtube_title": youtube,
        "kick_title": kick,
        "description": description(story, mode, passage),
        "pinned_chat": (
            f"Reading {story['title']} ({story['cite']}). "
            f"Follow along: {SITE}/stories/#/s/{story['id']} — "
            "AI voice, pre-rendered, looped. It does not stop when a chapter ends."
        ),
        "short_title": short_title(story),
        "short_narration": short_narration(story, passage),
        "short_description": short_description(story),
        "short_rule": (
            "Post this Short only if no upload on this date already has this "
            "exact title. If it does, post nothing. Do not write a different Short."
        ),
        "loop_rule": (
            "When the chapter ends, play the next chapter in composition order. "
            "After the last chapter, start again at the Song of the Sea (Exodus 15). "
            "Never end the stream. Never write a new script. Never pick a theme."
        ),
        "switch_rule": (
            "Day is 7:00am to 9:00pm America/New_York. Night is 9:00pm to 7:00am. "
            "Retitle only. Do not restart the audio just because the title changed."
        ),
    }


def render_text(data: dict) -> str:
    lines = [
        "BROADCAST CARD",
        f"date: {data['date']}",
        f"timezone: {data['timezone']}",
        f"clock: {data['clock']}",
        f"mode: {data['mode']}",
        f"action: {data['action']}",
        f"story: {data['story_index']} of {data['story_count']} — {data['story_title']} ({data['cite']})",
        f"read: {SITE}/stories/#/s/{data['story_id']}",
        "",
        f"youtube_title: {data['youtube_title']}",
        f"kick_title: {data['kick_title']}",
        "description:",
        data["description"],
        "",
        "pinned_chat:",
        data["pinned_chat"],
        "",
        f"short_title: {data['short_title']}",
        "short_narration:",
        data["short_narration"],
        "short_description:",
        data["short_description"],
        "",
        f"short_rule: {data['short_rule']}",
        f"loop_rule: {data['loop_rule']}",
        f"switch_rule: {data['switch_rule']}",
        "",
        "do_not:",
        "- Do not invent a title, a verse, a theme, or a description.",
        "- Do not decide day versus night. The mode line already did.",
        "- Do not post a second Short with a different title to fill the day.",
        "- Do not stop the stream when the playlist reaches the end.",
        "- Do not draft extra posts, chat replies, or thumbnails.",
    ]
    return "\n".join(lines) + "\n"


def parse_when(date: str | None, hour: int | None) -> datetime:
    now = datetime.now(ZONE)
    if date:
        year, month, day = (int(part) for part in date.split("-"))
        clock_hour = now.hour if hour is None else hour
        minute = 0 if hour is not None else now.minute
        now = datetime(year, month, day, clock_hour, minute, tzinfo=ZONE)
    elif hour is not None:
        now = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return now


def main() -> None:
    parser = argparse.ArgumentParser(description="Print today's stream card.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--date", help="YYYY-MM-DD in America/New_York")
    parser.add_argument("--hour", type=int, help="Hour 0-23 in America/New_York")
    parser.add_argument("--because", choices=["ended"], help="The playlist reached its end.")
    args = parser.parse_args()
    data = card(parse_when(args.date, args.hour), args.because)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(render_text(data), end="")


if __name__ == "__main__":
    main()

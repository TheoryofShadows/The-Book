#!/usr/bin/env python3
"""Write docs/podcast.xml from the chapter recordings we actually host.

The audio lives on the Internet Archive item the-book-read-aloud, not in
this repository. Only chapters listed in tools/audio-published.json are
included, in the site's story order, as AAC (.m4a) for podcast-app
compatibility. The feed is generated at deploy time by tools/build_pages.py
and is not committed.

    python3 tools/build_podcast.py docs
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio_catalog  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://thebookandme.com"
FEED_PATH = "podcast.xml"
FEED_URL = BASE + "/" + FEED_PATH
TITLE = "The Book and Me"
AUTHOR = "The Book and Me"
EMAIL = "hello@thebookandme.com"
ARTWORK = BASE + "/assets/podcast-cover.jpg"
# The whole story is 2,655 chapters, and the feed is about 2 MB at that
# size. Past this ceiling the feed keeps the first N chapters in story
# order and the rest stay on the site, so a bad file list cannot publish
# an unbounded document.
MAX_ITEMS = 4000
# Compact descriptions: a long excerpt times 1,800 chapters would make the
# feed heavier than it needs to be.
EXCERPT = 220


def _opening(chapter):
    verses = chapter.get("verses") or []
    if verses:
        text = verses[0].get("t") or ""
    else:
        paras = chapter.get("paras") or []
        text = paras[0] if paras else ""
    text = " ".join(str(text).split())
    if len(text) <= EXCERPT:
        return text
    cut = text[:EXCERPT].rsplit(" ", 1)[0].rstrip(",;:/-")
    return cut + "…"


def _title_case(s):
    # Imported lazily so this script can be imported without build_pages
    # during a narrow unit test. The deployed title matches the site.
    import build_pages
    return build_pages.title_case(s)


def _heading(meta, chapter):
    import build_pages
    return build_pages.short_heading(
        meta, chapter,
        build_pages.chapter_heading(meta["title"], chapter.get("label") or ""))


def story_chapters(data_dir, catalog=None):
    """(work_id, index, heading, page_url, excerpt, m4a_bytes) in story order."""
    catalog = catalog if catalog is not None else audio_catalog.load()
    with open(os.path.join(data_dir, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    with open(os.path.join(data_dir, "story-order.json"), encoding="utf-8") as fh:
        order = json.load(fh)
    by_id = {}
    for section in manifest.get("sections") or []:
        for work in section.get("works") or []:
            by_id[work["id"]] = work

    works_cache = {}

    def work_json(wid):
        if wid not in works_cache:
            path = os.path.join(data_dir, "works", wid + ".json")
            with open(path, encoding="utf-8") as fh:
                works_cache[wid] = json.load(fh)
        return works_cache[wid]

    out = []
    for run in order.get("runs") or []:
        wid = run.get("work")
        meta = by_id.get(wid)
        if not meta:
            continue
        work = work_json(wid)
        chapters = work.get("chapters") or []
        slugs = meta.get("slugs") or []
        start, end = run.get("from"), run.get("to")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        for i in range(start, end + 1):
            nbytes = audio_catalog.size(wid, i, catalog)
            if nbytes is None:
                continue
            if i >= len(chapters) or i >= len(slugs):
                continue
            chapter = chapters[i]
            heading = _heading(meta, chapter)
            url = "%s/read/%s/%s/" % (BASE, wid, slugs[i])
            out.append((wid, i, heading, url, _opening(chapter), nbytes))
            if len(out) >= MAX_ITEMS:
                return out
    return out


def _pubdates(n, newest):
    """One date per episode, oldest first, ending on `newest`."""
    # noon UTC, so the calendar day does not slip with a timezone.
    day = datetime(newest.year, newest.month, newest.day, 12, 0, 0,
                   tzinfo=timezone.utc)
    first = day - timedelta(days=n - 1) if n else day
    return [first + timedelta(days=i) for i in range(n)]


def render(items, fetched):
    newest = datetime.fromisoformat(fetched).date() if fetched else datetime.now(timezone.utc).date()
    dates = _pubdates(len(items), newest)
    built = format_datetime(dates[-1] if dates else datetime(
        newest.year, newest.month, newest.day, 12, 0, tzinfo=timezone.utc))

    def cdata(text):
        # Escape rather than CDATA, so a stray "]]>" in a verse cannot
        # break the document.
        return escape(text, {"'": "&apos;", '"': "&quot;"})

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?xml-stylesheet type="text/xsl" href="/podcast.xsl"?>',
        '<rss version="2.0"',
        '  xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"',
        '  xmlns:atom="http://www.w3.org/2005/Atom">',
        "<channel>",
        "<title>%s</title>" % cdata(TITLE),
        "<link>%s/</link>" % BASE,
        "<language>en</language>",
        "<copyright>Public domain recordings. Site © The Book and Me.</copyright>",
        "<description>%s</description>" % cdata(
            "Every chapter of The Book, read aloud, in the order the story "
            "happened. Public-domain English texts from the Jewish, Protestant, "
            "Catholic, Orthodox and Ethiopian canons, with the apocrypha and "
            "the Apostolic Fathers. New chapters join the feed as they are "
            "recorded. The same readings are at %s." % (BASE + "/")),
        "<atom:link href=\"%s\" rel=\"self\" type=\"application/rss+xml\"/>" % FEED_URL,
        "<lastBuildDate>%s</lastBuildDate>" % built,
        "<itunes:author>%s</itunes:author>" % cdata(AUTHOR),
        "<itunes:summary>%s</itunes:summary>" % cdata(
            "Chapter-by-chapter readings of The Book, in story order."),
        "<itunes:explicit>false</itunes:explicit>",
        "<itunes:type>serial</itunes:type>",
        "<itunes:owner><itunes:name>%s</itunes:name>"
        "<itunes:email>%s</itunes:email></itunes:owner>" % (cdata(AUTHOR), EMAIL),
        "<itunes:image href=\"%s\"/>" % ARTWORK,
        "<itunes:category text=\"Religion &amp; Spirituality\">"
        "<itunes:category text=\"Christianity\"/></itunes:category>",
        "<image><url>%s</url><title>%s</title><link>%s/</link></image>" % (
            ARTWORK, cdata(TITLE), BASE),
    ]
    # Newest first, the convention podcast apps expect. pubDate and
    # itunes:episode still run in story order so a player set to go from
    # the beginning starts at Genesis.
    for episode, row, when in reversed(list(zip(range(1, len(items) + 1), items, dates))):
        wid, index, heading, url, excerpt, nbytes = row
        enclosure = audio_catalog.m4a_url(wid, index)
        desc = excerpt or heading
        parts.append("<item>")
        parts.append("<title>%s</title>" % cdata(heading))
        parts.append("<description>%s</description>" % cdata(desc))
        parts.append("<link>%s</link>" % url)
        parts.append("<guid isPermaLink=\"true\">%s</guid>" % url)
        parts.append("<pubDate>%s</pubDate>" % format_datetime(when))
        parts.append("<enclosure url=\"%s\" length=\"%d\" type=\"audio/mp4\"/>"
                     % (enclosure, nbytes))
        parts.append("<itunes:title>%s</itunes:title>" % cdata(heading))
        parts.append("<itunes:episode>%d</itunes:episode>" % episode)
        parts.append("<itunes:episodeType>full</itunes:episodeType>")
        parts.append("<itunes:explicit>false</itunes:explicit>")
        parts.append("</item>")
    parts.append("</channel>")
    parts.append("</rss>")
    return "\n".join(parts) + "\n"


def write(out_dir):
    data_dir = os.path.join(out_dir, "data")
    catalog = audio_catalog.load()
    items = story_chapters(data_dir, catalog)
    if not items:
        raise SystemExit("build_podcast: no published chapter audio to put in the feed")
    xml = render(items, catalog.get("fetched"))
    path = os.path.join(out_dir, FEED_PATH)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(xml)
    return path, len(items), len(xml.encode("utf-8"))


def main(argv):
    out_dir = argv[1] if len(argv) > 1 else os.path.join(ROOT, "docs")
    path, n, raw = write(out_dir)
    print("  %s  %d episodes, %d bytes" % (os.path.relpath(path, ROOT), n, raw))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

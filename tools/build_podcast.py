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
import uuid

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
# Free, open-source download counting (https://op3.dev). Podcast apps ask
# OP3 for each episode and OP3 redirects them straight to the recording,
# counting the download on the way. Only the feed's <enclosure> URLs go
# through OP3; the website player keeps asking archive.org directly, and
# every <guid> stays exactly as it was so apps never see a duplicate episode.
OP3_PREFIX = "https://op3.dev/e/"
# Podcast Namespace <podcast:guid>: the show's stable id, a version 5 UUID of
# the feed address under the Podcast Index namespace, as the spec defines it.
# It lets directories such as OP3 recognise the show.
PODCAST_NS = "https://podcastindex.org/namespace/1.0"
PODCAST_GUID = str(uuid.uuid5(uuid.UUID("ead4c236-bf58-58c6-a2c6-a6b28d128cb6"),
                             "thebookandme.com/podcast.xml"))


def op3_url(url):
    """https://host/path -> https://op3.dev/e/host/path (OP3's documented form)."""
    if url.startswith(OP3_PREFIX):
        return url
    if url.startswith("https://"):
        return OP3_PREFIX + url[len("https://"):]
    if url.startswith("http://"):
        return OP3_PREFIX + url
    raise ValueError("unexpected audio URL scheme: %s" % url)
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
    return book_order(out)


def _pubdates(n, newest):
    """One date per episode, oldest first, ending on `newest`."""
    # noon UTC, so the calendar day does not slip with a timezone.
    day = datetime(newest.year, newest.month, newest.day, 12, 0, 0,
                   tzinfo=timezone.utc)
    first = day - timedelta(days=n - 1) if n else day
    return [first + timedelta(days=i) for i in range(n)]


# Books the library files in several works, one work per part. For the
# podcast each of these is one book, so its chapters run straight through
# in chapter order instead of being split across the feed.
BOOK_PARTS = {
    "1-enoch-the-book-of-the-watchers-chapters-1-36": "1-enoch",
    "1-enoch-the-book-of-parables-chapters-37-71": "1-enoch",
    "1-enoch-the-astronomical-book-chapters-72-82": "1-enoch",
    "1-enoch-dream-visions-and-the-epistle-of-enoch-chapters-83-108": "1-enoch",
    "isaiah-1-39-first-isaiah": "isaiah",
    "isaiah-40-55-second-isaiah": "isaiah",
    "isaiah-56-66-third-isaiah": "isaiah",
    "zechariah-1-8": "zechariah",
    "zechariah-9-14": "zechariah",
}
for _n in range(1, 6):
    BOOK_PARTS["vision-%d" % _n] = "shepherd-of-hermas"
for _n in range(1, 13):
    BOOK_PARTS["commandment-%d" % _n] = "shepherd-of-hermas"
for _n in range(1, 11):
    BOOK_PARTS["similitude-%d" % _n] = "shepherd-of-hermas"

# Parts of the Shepherd of Hermas are numbered within each part, so the
# parts themselves are kept in their own order: Visions, Commandments,
# then Similitudes.
PART_RANK = {}
for _k, _w in enumerate(["vision-%d" % n for n in range(1, 6)]
                        + ["commandment-%d" % n for n in range(1, 13)]
                        + ["similitude-%d" % n for n in range(1, 11)]):
    PART_RANK[_w] = _k


def book_of(wid):
    return BOOK_PARTS.get(wid, wid)


def _chapter_key(row):
    """Sort key inside a book: part order, then chapter number as a number
    (so 2 comes before 10). A prologue with no number comes first."""
    wid, index, url = row[0], row[1], row[3]
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    number = int(slug) if slug.isdigit() else 0
    return (PART_RANK.get(wid, 0), number, index)


def book_order(items):
    """Group the episodes by book, books in the order they first appear in
    the story order (Genesis first), and inside each book sort by chapter
    or section number, ascending. No book is interleaved with another."""
    groups = {}
    for row in items:
        groups.setdefault(book_of(row[0]), []).append(row)
    out = []
    for rows in groups.values():
        out.extend(sorted(rows, key=_chapter_key))
    return out


def season_numbers(items):
    """One season per book, numbered in the order the books come. Each
    book's episodes are contiguous, so each season is contiguous too."""
    seen = {}
    out = []
    for row in items:
        bk = book_of(row[0])
        if bk not in seen:
            seen[bk] = len(seen) + 1
        out.append(seen[bk])
    return out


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
        '  xmlns:atom="http://www.w3.org/2005/Atom"',
        '  xmlns:podcast="%s">' % PODCAST_NS,
        "<channel>",
        "<podcast:guid>%s</podcast:guid>" % PODCAST_GUID,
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
            "Chapter-by-chapter readings of The Book, book by book, from Genesis 1."),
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
    # Oldest first: the file itself lists Genesis 1, Genesis 2, ... so a
    # reader or an importer that follows the document order starts at the
    # beginning. pubDate still rises in story order (episode 1 is the
    # oldest), and itunes:type serial tells apps to play from episode 1.
    seasons = season_numbers(items)
    for episode, row, when in zip(range(1, len(items) + 1), items, dates):
        wid, index, heading, url, excerpt, nbytes = row
        enclosure = op3_url(audio_catalog.m4a_url(wid, index))
        desc = excerpt or heading
        # Show notes point listeners to the chapter page, where they can read
        # along and find the related places and research.
        desc = "%s\n\nRead and listen to this chapter free: %s" % (desc, url)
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
        parts.append("<itunes:season>%d</itunes:season>" % seasons[episode - 1])
        parts.append("<itunes:episodeType>full</itunes:episodeType>")
        parts.append("<itunes:explicit>false</itunes:explicit>")
        parts.append("</item>")
    parts.append("</channel>")
    parts.append("</rss>")
    return "\n".join(parts) + "\n"



PAGE_DIR = "podcast"
EPISODES_JSON = "episodes.json"
# How many episodes the page prints as plain HTML, for readers without
# JavaScript and for crawlers. The script takes the list over and adds
# search; the rest of the episodes are in episodes.json.
STATIC_ROWS = 100


def _page_rows(items):
    """[episode, title, chapter path, audio path, excerpt] in reading order."""
    rows = []
    for n, row in enumerate(items, 1):
        wid, index, heading, url, excerpt, _nbytes = row
        snip = excerpt or ""
        if len(snip) > 140:
            snip = snip[:140].rsplit(" ", 1)[0] + "…"
        rows.append([n, heading, url[len(BASE):],
                     audio_catalog.m4a_url(wid, index),
                     snip])
    return rows


def write_page(out_dir, items):
    """Write docs/podcast/index.html and docs/podcast/episodes.json."""
    import html as _html
    import build_pages as bp

    rows = _page_rows(items)
    page_dir = os.path.join(out_dir, PAGE_DIR)
    os.makedirs(page_dir, exist_ok=True)
    with open(os.path.join(page_dir, EPISODES_JSON), "w", encoding="utf-8") as fh:
        json.dump({"episodes": rows}, fh, ensure_ascii=False,
                  separators=(",", ":"))

    esc = _html.escape
    static = ['<ol class="pod-list" id="pod-list" start="1">']
    for n, title, path, audio, _excerpt in rows[:STATIC_ROWS]:
        static.append(
            '<li value="%d"><a class="pod-title" href="..%s">%s</a> '
            '<a class="pod-audio" href="%s" type="audio/mp4">Listen</a></li>'
            % (n, esc(path), esc(title), esc(audio)))
    static.append("</ol>")

    url = "%s/%s/" % (BASE, PAGE_DIR)
    title = "Podcast: every chapter in order — " + bp.BRAND
    description = ("Listen to all %s read-aloud podcast episodes of The Book and Me, "
                   "from Genesis 1 onward. Search by book, chapter or word, or subscribe free." % "{:,}".format(len(rows)))
    body = """
<div class="crumbs"><a href="../">The Book</a> → <span>Podcast</span></div>
<h1>The podcast, in order</h1>
<p>Every chapter read aloud, {n} episodes, starting with Genesis 1 and going book by book, each book from its first chapter. Search for a book, a chapter or a word, or pick a book from the list.</p>
<p class="pod-feed">In a podcast app, add the feed: <a href="../podcast.xml" data-track="podcast_click" data-src="rss">thebookandme.com/podcast.xml</a>. It is set up as a series, so apps can play it from the beginning.</p>
<p class="pod-feed pod-covenant">Read along with the text: <a href="../read/the-book-of-the-covenant/">The Book of the Covenant</a>, 51 sections, the last book in the podcast reading order.</p>
<p class="pod-feed pod-listen">Listen on <a href="https://podcasts.apple.com/us/podcast/the-book-and-me/id6846607626" rel="noopener" data-track="podcast_click" data-src="apple">Apple Podcasts</a>, <a href="https://open.spotify.com/show/6R03exK26vRbHRTXdUHDHm" rel="noopener" data-track="podcast_click" data-src="spotify">Spotify</a> or <a href="https://music.amazon.com/podcasts/d3cde4ff-c8e2-4e59-9a0a-3440203acf38" rel="noopener" data-track="podcast_click" data-src="amazon">Amazon Music</a>.</p>
<form class="pod-tools" role="search" id="pod-form" action="./" method="get">
  <label class="pod-label" for="pod-q">Search episodes</label>
  <input class="pod-search" id="pod-q" name="q" type="search" placeholder="Try: Genesis 3, Job, flood, Bethlehem" autocomplete="off">
  <label class="pod-label" for="pod-book">Book</label>
  <select class="pod-book" id="pod-book" name="book"><option value="">All books</option></select>
</form>
<p class="count" id="pod-count" aria-live="polite">Showing the first {shown} of {n} episodes.</p>
<div id="pod-app">
{static}
</div>
<p class="pod-more"><button type="button" id="pod-more" hidden>Show more</button></p>
<noscript><p>Search needs JavaScript. The full list is in the <a href="../podcast.xml">podcast feed</a>.</p></noscript>
<p class="muted">Optional printable guides: <a href="../guide/" data-track="guide_click" data-src="podcast">explore the study guides</a> ($2–$3 PDFs).</p>
{signup}
<script defer src="../assets/podcast-list.js"></script>
""".format(n="{:,}".format(len(rows)), shown=min(STATIC_ROWS, len(rows)),
           static="\n".join(static), signup=bp.signup_form("/podcast/"))

    style = """<style>
  .podcast-page { max-width: 44rem; }
  .podcast-page h1 { font-family: var(--serif); letter-spacing: .04em; font-size: 1.7rem; line-height: 1.2; margin: .6rem 0 .5rem; }
  .pod-feed { color: var(--ink-soft); font-size: .92rem; }
  .pod-tools { display: grid; grid-template-columns: 1fr; gap: .35rem; margin: 1rem 0 .6rem; }
  .pod-label { font-size: .85rem; color: var(--ink-soft); }
  .pod-search, .pod-book { width: 100%; font: inherit; font-size: 1rem; padding: .7rem .9rem; border: 1px solid var(--rule); border-radius: 999px; background: var(--raised); color: var(--ink); min-height: 2.75rem; }
  .pod-list { list-style: none; margin: 0; padding: 0; border: 1px solid var(--rule); border-radius: 1rem; background: var(--raised); overflow: hidden; counter-reset: none; }
  .pod-list li { display: grid; grid-template-columns: 3.2rem 1fr auto; gap: .6rem; align-items: center; padding: .6rem .9rem; }
  .pod-list li + li { border-top: 1px solid var(--rule); }
  .pod-list li::before { content: attr(value); font-family: var(--serif); color: var(--rubric); text-align: right; }
  .pod-title { font-family: var(--serif); font-weight: 600; color: inherit; text-decoration: none; }
  .pod-title:hover { text-decoration: underline; }
  .pod-audio { font-size: .9rem; border: 1px solid var(--rule); border-radius: 999px; padding: .35rem .8rem; min-height: 2.25rem; display: inline-flex; align-items: center; text-decoration: none; color: var(--ink); }
  .pod-snip { grid-column: 2 / 4; color: var(--ink-soft); font-size: .88rem; margin: 0; }
  .pod-player { margin: .4rem 0 .8rem; }
  .pod-player audio { width: 100%; }
  .pod-more { text-align: center; margin: 1rem 0; }
  .pod-more button { font: inherit; min-height: 2.75rem; border-radius: 999px; padding: .4rem 1.2rem; border: 1px solid var(--rule); background: var(--raised); color: var(--ink); }
  @media (min-width: 40rem) { .pod-tools { grid-template-columns: 2fr 1fr; } .pod-tools .pod-label:nth-of-type(1) { grid-column: 1; } }
</style>"""
    pod_schema = {
        "@context": "https://schema.org",
        "@type": "PodcastSeries",
        "name": bp.BRAND,
        "description": description,
        "url": url,
        "webFeed": "%s/%s" % (BASE, FEED_PATH),
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "image": "%s/assets/podcast-cover.jpg" % BASE,
        "author": {"@type": "Organization", "name": bp.BRAND, "url": BASE + "/"},
    }
    crumbs_schema = bp.breadcrumb_ld([(bp.SITE, BASE + "/"), ("Podcast", url)])
    extra = style + "\n" + bp.ld(pod_schema) + "\n" + bp.ld(crumbs_schema) + (bp.TRACK_JS % "../")
    page = "\n".join([
        bp.head(title, description, url, 1, extra, og_type="website"),
        "<body>",
        bp.topbar(1),
        '<main id="main">',
        '<div class="wrap support-page podcast-page">',
        body,
        "</div>",
        "</main>",
        bp.footer(1, "the list of podcast episodes"),
    ])
    bp.write(os.path.join(page_dir, "index.html"), page)
    return url

def write(out_dir):
    data_dir = os.path.join(out_dir, "data")
    catalog = audio_catalog.load()
    items = story_chapters(data_dir, catalog)
    if not items:
        raise SystemExit("build_podcast: no published chapter audio to put in the feed")
    xml = render(items, catalog.get("fetched"))
    write_page(out_dir, items)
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

#!/usr/bin/env python3
"""One real HTML page per work and per chapter, so the library can be found.

    python3 tools/build_pages.py docs

The reader is a hash-routed single page. A fragment is never sent to a
server, so every one of the 180 works and 3,408 chapters lives at a URL that
no crawler can ask for and no crawler can index: Google sees the shell, once,
with no scripture on it at all. This writes the other half -- a plain page per
chapter, with the text really in the HTML -- and a contents page that links to
all of them, which is the hub a crawler starts from.

Nothing here is a second site. The pages load docs/assets/app.css and use the
reader's own class names, so they are the same object seen without JavaScript,
and each one carries a link into the reader for anyone who wants the search,
the map and the definitions.

There is deliberately no script that redirects into the reader. A page whose
text is replaced the moment JavaScript runs is what a search engine calls
cloaking, and the penalty for it is the whole site.

Output, all of it gitignored and rebuilt by the deploy:

    <out>/read/<work>/index.html            the work
    <out>/read/<work>/<slug>/index.html     the chapter
    <out>/contents/index.html               the crawl hub
    <out>/sitemap.xml  robots.txt  404.html

Standard library only, like every other script here.
"""

import functools
import html
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dates                                                # noqa: E402
import plain_views                                               # noqa: E402
import audio_catalog                                        # noqa: E402

BASE = "https://thebookandme.com"

# Everything after the host in BASE: empty on the custom domain, "/The-Book"
# on the project Pages address it used to be served from. robots.txt takes
# site-relative paths rather than absolute ones, so the rule below has to be
# built from this rather than spelt out beside it and left to rot.
PREFIX = urllib.parse.urlsplit(BASE).path.rstrip("/")
SITE = "The Book"

# The name the site goes by in a search result: the domain says "The Book and
# Me", and a chapter title that names it is the one a reader can match to the
# address they were given.
BRAND = "The Book and Me"

# The address of the Enoch reading plan, relative to the site root.
ENOCH_PLAN = "enoch-reading-plan"

# The last day the generated text pages changed in substance (not merely
# rebuilt). Bump it only when what a chapter page says changes.
PAGES_DATE = "2026-12-14"
# The day the Places pages went live (PR #114); their sitemap lastmod.
PLACES_DATE = "2026-12-14"

# The reader's own title, for the pages that are not a single chapter.
FULL_TITLE = "The Book — Biblical and Related Ancient Texts in Order of Composition"


# ---------------------------------------------------------------- text

_SMALL = re.compile(r"^(of|the|and|to|in|a|on|for|with|from|by|as|at|its)$")
_WORD = re.compile(r"[^\s\-/(]+")
_SHOUT = re.compile(r"\b(i|ii|iii|iv|v|vi|vii|viii|ix|x|xi|xii|bce|ce|nt|ot|web)\b",
                    re.IGNORECASE)


def title_case(s):
    """The reader's titleCase(), ported from docs/assets/app.js.

    Kept identical on purpose: a work whose heading here reads differently
    from its heading in the reader is two titles for one thing, which is
    exactly what these pages exist to stop.
    """
    def word(m):
        w = m.group(0)
        if m.start() > 0 and _SMALL.match(w):
            return w
        return w[:1].upper() + w[1:]

    return _SHOUT.sub(lambda m: m.group(0).upper(), _WORD.sub(word, s.lower()))


def _words(s):
    """The lowercase word sequence of a string, punctuation dropped, so that
    "SIMILITUDE 1" and "Similitude 1" are the same thing said twice."""
    return [w for w in re.split(r"[^a-z0-9]+", s.lower()) if w]


def chapter_heading(work_title, label):
    """"Genesis 1", not "Genesis Chapter 1" and not "Jubilees JUBILEES 1".

    Most labels are "Chapter 7" and want the work's name in front of them.
    Some two hundred and fifty -- Jubilees, the Enoch volumes, the Testaments
    -- already carry it, and putting the name in front of those says it twice.
    So a leading run of words the work's title already contains is dropped,
    but only when the run really is the name being repeated: a leading "The"
    is not, and the last word is never eaten, or a label that is nothing but
    the repeat would leave the chapter with no number.

    chapterTitle() in docs/assets/app.js is the same rule. It has to be: this
    is the title a search engine indexes and that one is the title the reader
    sees in their tab, and they are the same chapter.
    """
    rest = re.sub(r"^Chapter\s+", "", label, flags=re.IGNORECASE).strip()

    # The label is the whole title and nothing else -- Hermas's "Similitude 1"
    # inside the work "SIMILITUDE 1". There is no number to keep hold of, so
    # the repeat is the entire label and the title alone is the answer. Only
    # safe because such a work is a single chapter; the assertion in build()
    # is what keeps that true.
    if _words(rest) == _words(work_title):
        return title_case(work_title)

    in_title = set(_words(work_title))

    words = rest.split()
    run = 0
    named = False
    # Never as far as the last word. "1 ENOCH 83" belongs to "1 ENOCH: DREAM
    # VISIONS ... (chapters 83-108)", which contains 83 as well as 1 and
    # ENOCH: consuming the lot would leave every chapter of that volume with
    # the same title, which is the bug this whole helper exists to fix.
    for i in range(max(0, len(words) - 1)):
        bare = re.sub(r"[^a-z0-9]", "", words[i].lower())
        if not bare or bare not in in_title:
            break
        run = i + 1
        if len(bare) >= 4:
            named = True
    if named:
        rest = re.sub(r"^[^A-Za-z0-9]+", "", " ".join(words[run:])).strip()

    return (title_case(work_title) + (" " + rest if rest else "")).strip()


_ENOCH_WORK = re.compile(r"^([123])-enoch-")


def enoch_book(work_id):
    """"1", "2" or "3" for a work that is part of a book of Enoch, else None."""
    m = _ENOCH_WORK.match(work_id or "")
    return m.group(1) if m else None


def short_heading(meta, c, heading):
    """The chapter as a person searching for it would type it.

    "1 Enoch Chapter 84", not "1 Enoch: Dream Visions and the Epistle of
    Enoch (Chapters 83-108) 84": the volume's sections are how the library
    files the book, and nobody searches for them. Every other work keeps the
    heading chapter_heading() gives, which is already what people type.
    """
    book = enoch_book(meta.get("id"))
    n = c.get("n")
    if book and isinstance(n, int) and n > 0:
        return "%s Enoch Chapter %d" % (book, n)
    return heading


def chapter_strip_label(c):
    """Short chapter-picker label, keeping book and chapter for divided works."""
    n = c.get("n")
    if c.get("url"):
        url = c["url"]
        if url[0].isdigit():
            return url.replace("-introduction", ".Intro").replace("-", ".")
        return c.get("label") or url
    if isinstance(n, int) and n > 0:
        return str(n)
    return re.sub(r"^.*?(\d+).*$", r"\1", c.get("label") or "") or "·"


def page_title(short):
    """The <title> of a chapter page. One rule for every chapter."""
    return "%s – Read Along | %s" % (short, BRAND)


_SENTENCE_END = re.compile(r"[.!?][\u201d\u2019\"')\]]*(?=\s|$)")


_ABBREV = {"c", "ca", "cf", "ch", "chs", "v", "vv", "vol", "vols", "e.g", "i.e",
           "st", "mr", "dr", "no", "ed", "eds", "trans", "lit", "viz", "etc"}


def whole_sentences(text, limit):
    """The longest run of whole sentences from the start of text that fits in
    limit, or "" if not even the first one does."""
    text = " ".join(str(text).split())
    if len(text) <= limit and _SENTENCE_END.search(text[-3:] + " "):
        return text
    best = ""
    for m in _SENTENCE_END.finditer(text):
        if m.end() > limit:
            break
        word = text[:m.start()].rsplit(" ", 1)[-1].lower().lstrip("(")
        if word in _ABBREV or (len(word) == 1 and word.isalpha()):
            continue            # "c. 590 BCE", "cf. Isaiah", "v. 21": not an end
        best = text[:m.end()]
    return best


def describe(text, limit=160):
    """A description that reads as finished: whole sentences where they fit
    (a snippet that trails off in an ellipsis looks broken in a search result
    and a link preview), cut at a word only when one sentence is too long."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    whole = whole_sentences(text, limit)
    if len(whole) >= 20:
        return whole
    cut = text[:limit]
    space = cut.rfind(" ")
    if space > 40:
        cut = cut[:space]
    return cut.rstrip(" ,;:.—-") + "…"


def chapter_description(short, by, opening, places, limit=160):
    """A chapter's meta description, always complete. The opening sentence(s)
    when they fit; otherwise a plain account of what is on the page, naming as
    many of the chapter's places as fit."""
    lead = "Read %s%s free online: " % (short, by)
    whole = whole_sentences(opening, limit - len(lead))
    if len(whole) >= 25:
        return lead + whole
    base = "Read %s%s free online, with a note on when it was written" % (short, by)
    for n in range(min(len(places), 6), 0, -1):
        names = places[:n]
        lst = names[0] if n == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        cand = "%s and the places it names: %s." % (base, lst)
        if len(cand) <= limit:
            return cand
    return base + "."


def e(s):
    return html.escape("" if s is None else str(s), quote=True)


# ---------------------------------------------------------------- slugs

def chapter_slugs(meta, chapters):
    """The addresses of this work's chapters, read rather than worked out.

    They used to be computed here, on the way to naming a file, and thrown
    away -- so the reader, which is where a person actually presses "copy
    link to this verse", had no way to name the page this script had just
    built for that purpose and handed out its own array index in a fragment
    instead. tools/build_slugs.py now writes the list into the manifest, both
    halves read it from there, and there is one list rather than two rules.
    """
    slugs = meta.get("slugs")
    if slugs is None:
        raise SystemExit(
            "%s has no chapter addresses in the manifest -- run "
            "tools/build_slugs.py (./tools/build.sh does)" % meta["id"])
    if len(slugs) != len(chapters):
        raise SystemExit("%s: %d addresses for %d chapters"
                         % (meta["id"], len(slugs), len(chapters)))
    if len(set(slugs)) != len(slugs):
        raise SystemExit("%s: two chapters share an address" % meta["id"])
    return slugs


# ---------------------------------------------------------------- the shell

def head(title, description, canonical, depth, extra_head="", og_type="article"):
    """Everything above <body>, with the asset paths written for this depth."""
    up = "../" * depth
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en" data-theme="auto">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>%s</title>" % e(title),
        '<meta name="description" content="%s">' % e(description),
        '<link rel="canonical" href="%s">' % e(canonical),
        '<link rel="alternate" type="application/rss+xml" title="The Book and Me — Reading &amp; Study Feed" href="https://thebookandme.com/feed.xml">',
        '<link rel="search" type="application/opensearchdescription+xml" title="The Book and Me" href="https://thebookandme.com/opensearch.xml">',
        '<link rel="stylesheet" href="%sassets/app.css">' % up,
        '<link rel="icon" href="%sassets/favicon.svg" type="image/svg+xml">' % up,
        '<link rel="apple-touch-icon" href="%sassets/icon-180.png">' % up,
        # Most phones reach the library through one of these pages rather
        # than through the front page, so the manifest has to be reachable
        # from here too or there is nothing for Android to offer to install.
        # start_url in it is relative to the manifest, not to this page, so
        # installing from a chapter still opens the reader at its root.
        '<link rel="manifest" href="%ssite.webmanifest">' % up,
        '<meta name="mobile-web-app-capable" content="yes">',
        '<meta name="apple-mobile-web-app-capable" content="yes">',
        '<meta name="apple-mobile-web-app-status-bar-style" content="default">',
        '<meta name="apple-mobile-web-app-title" content="The Book">',
        # The brand navy, spelt out because a browser reads it before any
        # stylesheet. docs/index.html carries the same two values and
        # tests/python/test_webmanifest.py holds both copies to the manifest.
        '<meta name="theme-color" content="#12295f" media="(prefers-color-scheme: light)">',
        '<meta name="theme-color" content="#0a1d49" media="(prefers-color-scheme: dark)">',
        '<meta name="referrer" content="strict-origin-when-cross-origin">',
        # The download URL redirects onto ia*.us.archive.org and
        # dn*.ca.archive.org. A policy that names only archive.org itself
        # blocks that hop, so the chapter index and the recording never
        # arrive. *.archive.org is the CDN. blob: is the retyped file
        # Firefox will decode; the archive serves .opus as
        # application/octet-stream.
        '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; base-uri \'self\'; form-action \'self\'; object-src \'none\'; img-src \'self\' data: https://*.google-analytics.com https://*.googletagmanager.com https://*.clarity.ms https://c.bing.com; style-src \'self\' \'unsafe-inline\'; script-src \'self\' https://static.cloudflareinsights.com https://www.googletagmanager.com https://*.clarity.ms; worker-src \'self\'; manifest-src \'self\'; connect-src \'self\' https://cloudflareinsights.com https://archive.org https://*.archive.org https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com https://*.clarity.ms https://c.bing.com; media-src \'self\' blob: https://archive.org https://*.archive.org">',
        # Cloudflare Web Analytics, cookieless; allowed by the policy above.
        '<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon=\'{"token": "8f4f21d9a22040fbb72ceb3302ecb4ea", "spa": true}\'></script>',
        # Google Analytics 4 and Microsoft Clarity.
        '<script defer src="%sassets/analytics.js"></script>' % up,
        # Lets Google use a large image and a real snippet. Without it,
        # Discover and the search result are free to show almost nothing.
        '<meta name="robots" content="max-image-preview:large, max-snippet:-1, max-video-preview:-1">',
        '<meta property="og:type" content="%s">' % e(og_type),
        '<meta property="og:site_name" content="The Book and Me">',
        '<meta property="og:title" content="%s">' % e(title),
        '<meta property="og:description" content="%s">' % e(description),
        '<meta property="og:url" content="%s">' % e(canonical),
        '<meta property="og:image" content="%s/assets/og-card-v2.png">' % BASE,
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="The Book and Me: the Bible, 1 Enoch and 180 ancient texts, free. Read as it was written or as a story.">',
        '<meta property="og:locale" content="en_US">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="twitter:title" content="%s">' % e(title),
        '<meta name="twitter:description" content="%s">' % e(description),
        '<meta name="twitter:image" content="%s/assets/og-card-v2.png">' % BASE,
        extra_head,
        *([] if "assets/track.js" in extra_head else ['<script src="%sassets/track.js" defer></script>' % up]),
        "</head>",
    ])


def topbar(depth):
    """The reader's header, with the links that have a real page pointing at
    one and the rest going to the reader's own routes."""
    up = "../" * depth
    # Timeline and Threads have real pages of their own now, so they point at
    # them rather than at a fragment, the way Contents always has. A link to
    # #/threads from a static page is a link a crawler cannot follow and a
    # preview cannot unfurl, which for the thirteen threads -- the one thing
    # here a canonical Bible cannot do -- meant the argument of the site was
    # the only part of it with no indexable address.
    nav = [
        ("%stimeline/" % up, "Timeline"),
        ("%sthreads/" % up, "Threads"),
        ("%scontents/" % up, "Contents"),
        ("%s#/search" % up, "Search"),
        ("%s#/canons" % up, "Canons"),
        ("%s#/accuracy" % up, "Accuracy"),
    ]
    links = "\n    ".join('<a href="%s">%s</a>' % (e(h), e(t)) for h, t in nav)
    return """<a class="skip" href="#main">Skip to content</a>

<header class="topbar">
  <a class="brand" href="{up}" aria-label="The Book, home">
    <span class="brand-text">
      <span class="brand-name">The Book</span>
      <span class="brand-sub">written order, or as a story</span>
    </span>
  </a>
  <nav class="nav" aria-label="Main">
    {links}
  </nav>
</header>
""".format(up=e(up or "./"), links=links)


@functools.lru_cache(maxsize=1)
def _footer_coffee():
    return bool(coffee_link())


def footer(depth, what="a plain page of one chapter", coffee=True):
    up = "../" * depth
    return """<footer class="foot">
  <p class="muted foot-support">The Book and Me is free for everyone, forever. If it helps you, you can keep it going: <a href="{up}support/">ways to support</a>{coffee}</p>
  <p class="sleep-yt"><a href="https://www.youtube.com/@thebookandme/live" rel="noopener noreferrer" target="_blank">🌙 Listen live on YouTube</a> — the Bible read aloud, live around the clock.</p>
  <p>
    <strong>The texts are public domain</strong> — the World English Bible with
    Deuterocanon, R. H. Charles's 1917 Enoch and Jubilees, Morfill's 2 Enoch
    (1896) and Odeberg's 3 Enoch (1928), and the Ante-Nicene Fathers of 1870
    and 1885. The <a href="{up}#/accuracy">accuracy report</a>
    sets out what was verified, what was corrected, and what is still missing.
  </p>
  <p class="muted foot-links">
    <a href="{up}about/">About</a> · <a href="{up}contact/">Contact</a> ·
    <a href="{up}privacy/">Privacy</a> · <a href="{up}press/">Press and credits</a> ·
    <a href="{up}support/">Support the project</a> ·
    <a href="{up}resources/">Bible study resources</a> ·
    <a href="{up}places/">Places of the Bible</a> ·
    <a href="{up}enoch/">Enoch</a> ·
    <a href="{up}discover/">Research Library</a> ·
    <a href="{up}enoch-reading-plan/">Enoch reading plan</a> ·
    <a href="{up}shorts/">Shorts briefs</a> ·
    <a href="{up}podcast/">Podcast</a> ·
    <a href="{up}#/account">Account (optional)</a>
    — read aloud by an AI voice.
  </p>
  <p class="muted">
    This is {what}. The
    <a href="{up}">reader</a> has the search, the map, the word definitions,
    the saved verses and the reading aloud.
  </p>
</footer>
</body>
</html>
""".format(up=e(up or "./"), what=e(what), coffee=(
        ' · <a href="{0}support/go/coffee/" rel="nofollow" data-track="checkout_click" data-src="footer-coffee">Buy me a coffee</a>'.format(e(up or "./"))
        if coffee and _footer_coffee() else ""))


def ld(obj):
    return ('<script type="application/ld+json">%s</script>'
            % json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def pager(prev, nxt, big=False, top=False):
    """Real anchors, because a crawler follows anchors and nothing else.

    The arrows are the reader's, so a keyboard reader arriving from there
    finds the same two shapes in the same two corners.

    big is the chapter pages' version: three of every four readers arrive on
    a phone, so the two buttons are a thumb's width tall and say which way
    they go. top is a second copy above the text, which carries no rel --
    one rel="next" per page is what a crawler and the tests both expect.
    """
    cls = "pager" + (" pager-big" if big else "") + (" pager-top" if top else "")
    parts = ['<nav class="%s" aria-label="%s">'
             % (cls, "Chapters, top" if top else "Chapters")] if big else ['<div class="pager">']
    rel_p = "" if top else ' rel="prev"'
    rel_n = "" if top else ' rel="next"'
    if prev:
        inner = ('<span class="dir">← Previous</span><span class="to">%s</span>' % e(prev[1])
                 if big else "← %s" % e(prev[1]))
        parts.append('<a%s href="%s">%s</a>' % (rel_p, e(prev[0]), inner))
    else:
        parts.append('<span class="spacer"></span>')
    if nxt:
        inner = ('<span class="dir">Next →</span><span class="to">%s</span>' % e(nxt[1])
                 if big else "%s →" % e(nxt[1]))
        parts.append('<a%s href="%s">%s</a>' % (rel_n, e(nxt[0]), inner))
    parts.append("</nav>" if big else "</div>")
    return "\n".join(parts)


def rel_links(prev, nxt):
    out = []
    if prev:
        out.append('<link rel="prev" href="%s">' % e(prev[0]))
    if nxt:
        out.append('<link rel="next" href="%s">' % e(nxt[0]))
    return "\n".join(out)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------- pages

def crumbs(depth, section, work=None):
    up = "../" * depth
    bits = ['<div class="crumbs">',
            # Not "Timeline": that name belongs to /timeline/, which draws the
            # library against a scale. This is the front page.
            '<a href="%s">The Book</a> → ' % e(up or "./"),
            '<a href="%scontents/">Contents</a>' % e(up)]
    if section:
        name = ((("Section " + section["roman"] + ". ") if section.get("roman") else "")
                + title_case(section.get("name") or section.get("title") or "")
                + ((" · " + section["dates"]) if section.get("dates") else ""))
        bits.append(" → <span>%s</span>" % e(name))
    if work:
        bits.append(' → <a href="%s">%s</a>' % (e(work[0]), e(work[1])))
    bits.append("</div>")
    return "".join(bits)


def strip_html(work_id, chapters, slugs, current, depth):
    """The chapter strip, every entry a real link. This is what makes a work
    page worth crawling: 3,408 addresses reachable in two hops from the root."""
    if len(chapters) < 2:
        return ""
    up = "../" * (depth - 2)          # back up to /read/<work>/
    out = ['<nav class="chapter-strip" aria-label="Chapters">']
    for c, slug in zip(chapters, slugs):
        n = c.get("n")
        label = chapter_strip_label(c)
        current_attr = ' aria-current="true"' if slug == current else ""
        out.append('<a href="%s%s/" title="%s"%s>%s</a>'
                   % (e(up), e(slug), e(c.get("label") or ""), current_attr, e(label)))
    out.append("</nav>")
    return "\n".join(out)


# ---------------------------------------------------------------- chapter context
#
# Google crawled the chapter pages and declined to index them ("Crawled -
# currently not indexed"): a page that is nothing but public-domain text is the
# same page as on a thousand other sites. What this volume has that they do not
# is its own apparatus -- when each work was written, the places each chapter
# names, and the threads that pass through it. build() fills this in from the
# data files the reader already ships, and chapter_page() prints it under the
# text, so each page carries something only this site says.
CONTEXT = {"mentions": {}, "places": {}, "threads": {}, "notes": {}}

# The chapter notes (docs/data/chapter_notes.json) are the other half of that
# answer: a few sentences written for this site about what happens in a
# chapter and why it matters, and a line on each place it names. They are
# hand-written rather than built from source/, so build.sh never touches the
# file, and they are keyed by the address a reader sees -- <work>/<slug> --
# so that whoever extends them can read the key off the URL.
NOTES_FILE = "chapter_notes.json"
# Overlay files in docs/data that do not change the chapter text a crawler
# reads. source_date() used to watch the whole directory, so adding the
# stories catalogue, the story-order file, the English word list, or the
# weekly-email list re-stamped all 2,849 sitemap URLs as "changed today".
# Google discounts a sitemap once the dates stop being verifiable.
SOURCE_DATE_EXCLUDES = (
    NOTES_FILE,
    "stories.json",
    "story-order.json",
    "weekly.json",
    "english",
)

# The page URL -> the note's own "updated" date, filled in as chapter pages
# are written, so the sitemap can date exactly the pages a note changed.
NOTE_DATES = {}


def load_notes(data):
    try:
        with open(os.path.join(data, NOTES_FILE), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    notes = got.get("notes") if isinstance(got, dict) else None
    return notes if isinstance(notes, dict) else {}



def load_note_dates(data):
    """Fill NOTE_DATES from the notes file, keyed by the public chapter URL."""
    NOTE_DATES.clear()
    for key, note in load_notes(data).items():
        if "/" not in key or not isinstance(note, dict) or not note.get("updated"):
            continue
        work, slug = key.split("/", 1)
        NOTE_DATES["%s/read/%s/%s/" % (BASE, work, slug)] = note["updated"]
    ci = load_chapter_intros()
    for wid, ent in ci["works"].items():
        if isinstance(ent, dict) and _is_date(ent.get("updated")):
            NOTE_DATES["%s/read/%s/" % (BASE, wid)] = ent["updated"]
    for key, ent in ci["chapters"].items():
        if isinstance(ent, dict) and _is_date(ent.get("updated")):
            NOTE_DATES["%s/read/%s/" % (BASE, key)] = ent["updated"]
    return NOTE_DATES


CHAPTER_INTROS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "chapter_intros.json")


def load_chapter_intros(path=None):
    """tools/chapter_intros.json: the short original introductions for pages
    that would otherwise be a bare copy of a public-domain text. {"works":
    {work id: {...}}, "chapters": {"<work>/<slug>": {...}}}, each entry with
    "paras" (works) or "intro" (chapters), optional "links" and "updated"."""
    try:
        with open(path or CHAPTER_INTROS_FILE, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {"works": {}, "chapters": {}}
    out = {}
    for k in ("works", "chapters"):
        v = got.get(k) if isinstance(got, dict) else None
        out[k] = v if isinstance(v, dict) else {}
    return out


def intro_links_html(entry, depth):
    """The "Related" links under an introduction: site-root paths such as
    /places/rome/, written relative to the page like every other link here."""
    links = [l for l in (entry.get("links") or [])
             if isinstance(l, dict) and str(l.get("href") or "").startswith("/")
             and l.get("label")]
    if not links:
        return ""
    up = "../" * depth
    return ('<p class="intro-links">Related: %s</p>'
            % " \u00b7 ".join('<a href="%s%s">%s</a>'
                              % (up, e(l["href"].lstrip("/")), e(l["label"]))
                              for l in links))


def intro_page_urls(data=None):
    """The public URLs of the chapter and work pages that carry a note or an
    introduction of their own, works first."""
    ci = load_chapter_intros()
    urls = ["%s/read/%s/" % (BASE, wid) for wid in ci["works"]]
    urls += ["%s/read/%s/" % (BASE, key) for key in ci["chapters"]]
    if data:
        urls += ["%s/read/%s/" % (BASE, key) for key in load_notes(data) if "/" in key]
    return urls


def load_context(data):
    import glob
    ctx = {"mentions": {}, "places": {}, "threads": {}, "notes": load_notes(data)}
    try:
        with open(os.path.join(data, "mentions.json"), encoding="utf-8") as fh:
            ctx["mentions"] = json.load(fh)
    except (OSError, ValueError):
        pass
    for f in sorted(glob.glob(os.path.join(data, "places", "*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                ctx["places"].update(json.load(fh))
        except (OSError, ValueError):
            pass
    try:
        with open(os.path.join(data, "threads.json"), encoding="utf-8") as fh:
            for t in json.load(fh):
                for stop in t.get("stops") or []:
                    key = "%s/%s" % (stop.get("work"), stop.get("chapter"))
                    ctx["threads"].setdefault(key, []).append((t, stop))
    except (OSError, ValueError):
        pass
    CONTEXT.update(ctx)


# OpenBible's "modern" column is mostly empty and otherwise mixes real names
# ("Now Wadi Mojib") with editing marks ("~", "?"), kinds ("water", "river")
# and the odd source URL. Only something that reads as a place name is shown.
_MODERN_JUNK = {"~", "?", "water", "river", "island", "from tyndale"}


def _modern_name(raw):
    m = (raw or "").strip()
    if not m or m.lower() in _MODERN_JUNK or "://" in m or not re.search(r"[A-Za-z]{3}", m):
        return ""
    return re.sub(r"^now\s+", "", m, flags=re.I)


def place_label(key):
    p = CONTEXT["places"].get(key) or {}
    name = re.sub(r"\s+\d+$", "", p.get("name") or title_case(key))
    return name, _modern_name(p.get("modern"))


def breadcrumb_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": n + 1, "name": name, "item": url}
            for n, (name, url) in enumerate(items)],
    }


def chapter_note(meta, slug):
    """The hand-written note for this chapter, or None."""
    key = "%s/%s" % (meta["id"], slug)
    n = CONTEXT["notes"].get(key)
    if isinstance(n, dict) and str(n.get("intro") or "").strip():
        return n
    # No hand-written note: tools/chapter_intros.json may carry a short one.
    n = load_chapter_intros()["chapters"].get(key)
    if isinstance(n, dict) and str(n.get("intro") or "").strip():
        return n
    return None


def chapter_intro(note, depth=3):
    """The note, printed above the text: what happens here and why it
    matters, then the places it names with a line on each. Server-rendered,
    so a crawler reads it without running a script, and a fixed block of text
    above the chapter rather than anything that arrives late and shifts it."""
    out = ['<section class="note-block chapter-intro" aria-label="About this chapter">',
           "<h2>About this chapter</h2>",
           "<p>%s</p>" % e(" ".join(str(note["intro"]).split()))]
    places = [p for p in (note.get("places") or [])
              if isinstance(p, dict) and p.get("name") and p.get("note")]
    if places:
        out.append('<h3>Places in this chapter</h3>')
        out.append('<ul class="place-notes">')
        for p in places:
            out.append("<li><strong>%s.</strong> %s</li>" % (e(p["name"]), e(p["note"])))
        out.append("</ul>")
    if note.get("links"):
        out.append(intro_links_html(note, depth))
    out.append("</section>")
    return "\n".join(out)


def chapter_context(meta, section, i, slug, depth, more=False):
    """The block under a chapter's text: when the work was written, the places
    the chapter names, and the threads that stop here. Empty if there is
    nothing true to say. Headed "More about this chapter" when the note above
    the text has already taken the plain title."""
    up = "../" * depth
    name = title_case(meta["title"])
    out = []
    note = meta.get("note") or []
    sec = ""
    if section:
        sec = ((("Section " + section["roman"] + ", ") if section.get("roman") else "")
               + title_case(section.get("name") or section.get("title") or "")
               + ((" (" + section["dates"] + ")") if section.get("dates") else ""))
    when = []
    if sec:
        when.append("In this volume %s sits in %s." % (name, sec))
    if note:
        when.append(describe(note[0], 360))
    if when:
        out.append('<p><strong>When it was written.</strong> %s '
                   '<a href="../">More on %s</a> · '
                   '<a href="%stimeline/">See it on the timeline</a></p>'
                   % (e(" ".join(when)), e(name), e(up)))

    keys = CONTEXT["mentions"].get("%s/%d" % (meta["id"], i)) or []
    seen, names = set(), []
    for k in keys:
        nm, modern = place_label(k)
        if nm.lower() in seen:
            continue
        seen.add(nm.lower())
        label = e(nm)
        if k in PLACE_SLUGS:
            label = '<a href="%splaces/%s/">%s</a>' % (e(up), PLACE_SLUGS[k], label)
        names.append(label + ((" <span class=\"muted\">(%s)</span>" % e(modern))
                              if modern else ""))
    if names:
        out.append('<p><strong>Places named in this chapter.</strong> %s. '
                   '<a href="%s#/read/%s/%d">See them on the map in the reader</a></p>'
                   % (", ".join(names), e(up), e(meta["id"]), i))

    for t, stop in CONTEXT["threads"].get("%s/%d" % (meta["id"], i)) or []:
        why = stop.get("why") or ""
        out.append('<p><strong>A stop on the thread '
                   '<a href="%sthreads/%s/">%s</a></strong>%s</p>'
                   % (e(up), e(t["id"]), e(t.get("title") or t["id"]),
                      (" — " + e(why)) if why else ""))
    if not out:
        return ""
    label = "More about this chapter" if more else "About this chapter"
    return ('<section class="note-block chapter-context" aria-label="%s">\n'
            '<h2>%s</h2>\n' % (label, label) + "\n".join(out) + "\n</section>")



def chapter_audio_ld(meta, i, heading):
    """An AudioObject for this chapter, or None if we do not host a recording."""
    nbytes = audio_catalog.size(meta["id"], i)
    if nbytes is None:
        return None
    obj = {
        "@type": "AudioObject",
        "name": "%s, read aloud" % heading,
        "contentUrl": audio_catalog.m4a_url(meta["id"], i),
        "encodingFormat": "audio/mp4",
        "inLanguage": "en",
    }
    if nbytes:
        obj["contentSize"] = str(nbytes)
    return obj


def ordinal(n):
    n = int(n)
    if 10 <= (n % 100) <= 20:
        suf = "th"
    else:
        suf = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%d%s" % (n, suf)


def library_frame_text(meta, section, i, chapters, shelf, src):
    """Where this chapter sits in this library.

    Facts from the manifest only. Nothing about what the chapter means, and
    nothing that rewrites the text: the words underneath stay the published
    source. The work's place in the order and the chapter's place in the
    work change from page to page, so two chapters do not carry the same
    paragraph.
    """
    name = title_case(meta["title"])
    total = len(chapters)
    label = (chapters[i].get("label") or "").strip() or ("Chapter %d" % (i + 1))
    if shelf:
        place = "the %s of %d works in this library" % (
            ordinal(shelf["at"] + 1), shelf["count"])
    else:
        place = "a work in this library"
    where = ""
    if section:
        sec = title_case(section.get("name") or section.get("title") or "")
        roman = section.get("roman")
        where = (("Section " + roman + ", ") if roman else "") + sec
        dates = (section.get("dates") or "").strip()
        if dates:
            where += ", " + dates
    # Hermas labels already carry the work's name ("Vision 1, 1" in the work
    # "Vision 1"), so do not say the name twice.
    if _words(label)[:len(_words(name))] == _words(name):
        # Keep the label as printed, which already starts with the name.
        lead = "%s, is %s" % (label, place)
    else:
        lead = "%s, %s, is %s" % (name, label, place)
    if where.strip(" ,"):
        lead += ", filed in %s" % where
    lead += "."
    bits = [lead]
    # Only speak of "the date" where a date is actually shown, and describe it
    # as the section's placement, which is all it is.
    if section and (section.get("dates") or "").strip():
        bits[0] += (" The date shown is the period this library files the work "
                    "under, not when the story is set.")
    if meta.get("id") == "3-enoch-the-hebrew-book-of-enoch":
        bits.append("Most scholars date 3 Enoch's final form to the fifth or "
                    "sixth century CE, far later than this section; it is "
                    "placed here, after 2 Enoch, so that the three books of "
                    "Enoch can be read together, not because of its date.")
    bits.append("This page is %d of %d in the work." % (i + 1, total))
    if src and src.get("label"):
        bits.append("The words of the chapter are %s, printed as published "
                    "and not rewritten." % src["label"])
    if i > 0:
        prev = (chapters[i - 1].get("label") or "").strip() or ("chapter %d" % i)
        bits.append("Before it in this work is %s." % prev)
    elif shelf and shelf.get("prev"):
        bits.append("The work before it in this order is %s."
                    % title_case(shelf["prev"]["title"]))
    if i + 1 < total:
        nxt = (chapters[i + 1].get("label") or "").strip() or ("chapter %d" % (i + 2))
        bits.append("After it in this work is %s." % nxt)
    elif shelf and shelf.get("next"):
        bits.append("The work after it in this order is %s."
                    % title_case(shelf["next"]["title"]))
    return " ".join(bits)


def library_frame(text):
    return ('<section class="note-block library-frame" aria-label="Where this sits">'
            "<h2>Where this sits</h2><p>%s</p></section>" % e(text))



# ---------------------------------------------------------------------------
# What makes each chapter page this site's own, beyond the text every other
# copy prints: a line about the book it belongs to, and a block built only
# from data the library already holds -- the places the chapter names and the
# verses that name them, other chapters that name the same places, the words
# that set the chapter apart from the rest of the library, and its size.
# Nothing here is written by hand per chapter, and nothing is guessed: a
# sentence is left out when there is no data behind it.

# Words that are common everywhere in old English translations and say
# nothing about one chapter, on top of the document-frequency cut below.
_KW_STOP = set("""
about above after again against also among another because been before being
behold between both came cometh come could didst doth down each even every
from have having hath hear heard here himself into itself just know known
let like made make many more most much must neither never none nothing now
once only other ought over said same saying says shall should since some
such than that their them themselves then there therefore these they thing
things this those thou thee thine thus thy till toward under unto upon very
were what when where which while whom whose will with within without would
your yourselves according again great good went go goes going yea also ye
""".split())

KEYWORDS = {}
SLUGS_BY_WORK = {}
PLACE_INDEX = {}
WORK_RANK = {}


def chapter_plain_text(c):
    verses = c.get("verses") or []
    if verses:
        return " ".join(str(v.get("t") or "") for v in verses)
    return " ".join(str(p) for p in (c.get("paras") or []))


def compute_keywords(data, ordered):
    """{"<work>/<index>": [word, ...]}: up to five words used at least twice
    in a chapter and in few other chapters of the library, scored by
    tf * idf. Deterministic, and drawn only from the chapter's own words."""
    import math
    from collections import Counter
    KEYWORDS.clear()
    per, df = {}, Counter()
    for _section, meta in ordered:
        path = os.path.join(data, "works", meta["id"] + ".json")
        try:
            with open(path, encoding="utf-8") as fh:
                chapters = json.load(fh).get("chapters") or []
        except (OSError, ValueError):
            continue
        for i, c in enumerate(chapters):
            forms = {}
            tf = Counter()
            for w in re.findall(r"[A-Za-z][A-Za-z]+", chapter_plain_text(c)):
                lw = w.lower()
                if len(lw) < 4 or lw in _KW_STOP:
                    continue
                tf[lw] += 1
                forms.setdefault(lw, Counter())[w] += 1
            per["%s/%d" % (meta["id"], i)] = (tf, forms)
            df.update(tf.keys())
    n = max(len(per), 1)
    cap = max(3, int(n * 0.04))
    for key, (tf, forms) in per.items():
        scored = [(tf[w] * math.log(n / df[w]), w) for w in tf
                  if tf[w] >= 2 and df[w] <= cap]
        scored.sort(key=lambda t: (-t[0], t[1]))
        if len(scored) < 3:
            # A short chapter (a psalm, a commandment) seldom repeats a rare
            # word; take its rarest words used once instead.
            once = sorted((df[w], w) for w in tf if tf[w] == 1 and df[w] <= cap // 2)
            scored += [(0, w) for _, w in once[:5 - len(scored)]]
        KEYWORDS[key] = [forms[w].most_common(1)[0][0] for _, w in scored[:5]]
    return KEYWORDS


def build_place_index(ordered, slugs_by_work):
    """{place key: [(rank, work id, index)]} in library order."""
    PLACE_INDEX.clear()
    WORK_RANK.clear()
    for n, (_s, meta) in enumerate(ordered):
        WORK_RANK[meta["id"]] = (n, meta)
    for ch, keys in CONTEXT["mentions"].items():
        wid, _, idx = ch.rpartition("/")
        if wid not in WORK_RANK or not idx.isdigit():
            continue
        if int(idx) >= len(slugs_by_work.get(wid) or []):
            continue
        for k in set(keys):
            PLACE_INDEX.setdefault(k, []).append((WORK_RANK[wid][0], wid, int(idx)))
    for k in PLACE_INDEX:
        PLACE_INDEX[k].sort()


def _pick(url, options):
    """One of several wordings, chosen by the page's address, so the same
    page always reads the same and neighbouring pages read differently."""
    import zlib
    return options[zlib.crc32(url.encode("utf-8")) % len(options)]


def _and(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _verse_list(nums):
    nums = [str(x) for x in nums]
    if len(nums) == 1:
        return "verse " + nums[0]
    return "verses " + _and(nums)


def book_about_text(meta):
    """The book's own introduction as plain text: tools/chapter_intros.json,
    else the introduction written into work_intro_html, else its first note."""
    ent = load_chapter_intros()["works"].get(meta.get("id"))
    if isinstance(ent, dict) and ent.get("paras"):
        return " ".join(" ".join(str(p) for p in ent["paras"]).split())
    paras = work_intro_html(meta)
    if paras:
        return " ".join(re.sub(r"<[^>]+>", "", html.unescape(p)) for p in paras)
    note = meta.get("note") or []
    return " ".join(str(note[0]).split()) if note else ""


def book_about_lead(meta, limit=260):
    text = book_about_text(meta)
    if not text:
        return ""
    lead = whole_sentences(text, limit)
    return lead or describe(text, limit)


def book_about_block(meta, url):
    lead = book_about_lead(meta)
    if not lead:
        return ""
    name = title_case(meta["title"])
    more = _pick(url, ["More about %s", "Read the introduction to %s",
                       "About %s, in full", "The whole introduction to %s"]) % name
    return ('<section class="note-block book-about" aria-label="About this book">'
            '<h2>About this book</h2><p>%s <a href="../">%s</a></p></section>'
            % (e(lead), e(more)))


def chapter_label(wid, i, slugs):
    rank_meta = WORK_RANK.get(wid)
    name = title_case(rank_meta[1]["title"]) if rank_meta else title_case(wid)
    slug = slugs[i] if i < len(slugs) else str(i + 1)
    return "%s %s" % (name, slug) if slug.isdigit() else "%s, %s" % (name, slug)


def chapter_facts(meta, c, i, slug, url, slugs_by_work, depth=3):
    """The block of facts only this page carries. Returns (html, summary
    bits for the meta description)."""
    up = "../" * depth
    short_name = title_case(meta["title"])
    verses = c.get("verses") or []
    text = chapter_plain_text(c)
    words = len(text.split())
    out = []
    bits = {"places": [], "keywords": []}

    if words:
        minutes = max(1, int(round(words / 200.0)))
        size = ("%d verses and %s words" % (len(verses), format(words, ","))
                if len(verses) > 1 else "%s words" % format(words, ","))
        out.append("<p>%s</p>" % e(_pick(url, [
            "This chapter has %s, about %d minute%s to read or hear.",
            "At %s, this chapter takes about %d minute%s to read aloud.",
            "In all it runs to %s: roughly %d minute%s of reading.",
        ]) % (size, minutes, "" if minutes == 1 else "s")))

    keys = CONTEXT["mentions"].get("%s/%d" % (meta["id"], i)) or []
    seen, places = set(), []
    for k in keys:
        nm, _modern = place_label(k)
        if nm.lower() in seen:
            continue
        seen.add(nm.lower())
        places.append((k, nm))
    if places:
        lines = []
        for k, nm in places[:8]:
            label = e(nm)
            if k in PLACE_SLUGS:
                label = '<a href="%splaces/%s/">%s</a>' % (e(up), PLACE_SLUGS[k], label)
            nums = []
            if verses:
                pat = re.compile(r"\b%s\b" % re.escape(nm))
                nums = [v.get("v") for v in verses if pat.search(str(v.get("t") or ""))]
            if nums:
                lines.append("%s (%s)" % (label, e(_verse_list(nums[:6]))))
            else:
                lines.append(label)
        lead = _pick(url, ["Where it happens: ", "Places this chapter names: ",
                           "The chapter names ", "On the map, this chapter names "])
        more = " and %d more" % (len(places) - 8) if len(places) > 8 else ""
        joined = "; ".join(lines[:-1]) + ("; and " if len(lines) > 2 else " and ") + lines[-1]             if len(lines) > 1 else lines[0]
        out.append("<p>%s%s%s.</p>" % (e(lead), joined, more))
        bits["places"] = [nm for _, nm in places[:4]]

        # Other chapters naming the same places: the first elsewhere in the
        # library and the nearest in this same work, for up to three places.
        rel, used = [], {(meta["id"], i)}
        for k, nm in places:
            if k not in PLACE_SLUGS:
                continue
            others = [t for t in PLACE_INDEX.get(k, []) if (t[1], t[2]) not in used]
            pick = [t for t in others if t[1] != meta["id"]][:1]
            same = sorted((t for t in others if t[1] == meta["id"]),
                          key=lambda t: abs(t[2] - i))[:1]
            got = []
            for _r, wid, j in same + pick:
                used.add((wid, j))
                sl = slugs_by_work.get(wid) or []
                got.append('<a href="%sread/%s/%s/">%s</a>'
                           % (e(up), e(wid), e(sl[j]), e(chapter_label(wid, j, sl))))
            if got:
                rel.append((nm, got))
            if len(rel) >= 3:
                break
        if rel:
            parts = [_pick(url + nm, ["%s also comes up in %s",
                                      "%s appears again in %s",
                                      "%s is named as well in %s"])
                     % (e(nm), _and(got)) for nm, got in rel]
            out.append("<p>%s.</p>" % "; ".join(parts))

        guide = [GUIDE_KEYS[k] for k, _ in places if k in GUIDE_KEYS]
        if guide:
            out.append('<p class="guide-callout">%s <a href="%sguide/">%s</a></p>' % (
                e(_pick(url, ["%s: among the places mapped in the printable Bible map guide.",
                              "The Bible map guide covers %s.",
                              "%s: on a printable map in the Bible map guide."]) % _and(guide[:3])),
                e(up), e("Open the guide")))

    kw = KEYWORDS.get("%s/%d" % (meta["id"], i)) or []
    if kw:
        out.append("<p>%s</p>" % e(_pick(url, [
            "Words that set this chapter apart from the rest of the library: %s.",
            "Words used here and seldom elsewhere in the library: %s.",
            "Distinctive words in this chapter, compared with every other: %s.",
        ]) % _and(kw)))
        bits["keywords"] = kw[:4]

    if not out:
        return "", bits
    heading = _pick(url, ["In this chapter", "This chapter at a glance",
                          "What is in this chapter"])
    return ('<section class="note-block chapter-facts" aria-label="%s">\n<h2>%s</h2>\n%s\n</section>'
            % (heading, heading, "\n".join(out)), bits)


def chapter_meta_description(short, bits, meta, n_verses):
    """A description built from this chapter's own places or words and the
    book's introduction, rather than the stock placement line."""
    if bits.get("places"):
        first = "%s names %s." % (short, _and(bits["places"]))
    elif bits.get("keywords"):
        first = "%s uses words such as %s." % (short, _and(bits["keywords"]))
    elif n_verses:
        first = "%s, %d verses." % (short, n_verses)
    else:
        first = "%s." % short
    lead = book_about_lead(meta, 400)
    if lead:
        room = 160 - len(first) - 1
        more = whole_sentences(lead, room) if room > 40 else ""
        if not more and room > 50:
            cut = lead[:room - 1]
            cut = cut[:cut.rfind(" ")] if " " in cut else cut
            more = cut.rstrip(" ,;:.—-") + "…"
        if more:
            return "%s %s" % (first, more)
    if len(first) > 160:
        return describe(first, 160)
    return first if len(first) >= 50 else "%s Read it free online in The Book and Me." % first


def reading_guide_line(up, work_id, kind):
    """A quiet, relevant guide link for a book or chapter without a guide card."""
    src = "%s-%s" % (kind, work_id)
    if not re.fullmatch(r"[a-z0-9-]{1,60}", src):
        src = "%s-other" % kind
    if work_id in ("amos", "hosea", "micah"):
        anchor, name, price = "#for-pastors", "They hated the worship", 2
    elif work_id in ("ezekiel", "daniel", "2-maccabees", "the-wisdom-of-solomon", "revelation"):
        anchor, name, price = "#where-do-the-dead-go", "Where Do the Dead Go?", 3
    else:
        anchor, name, price = "", "Bible Geography Map Guide", 3
    return (
        '<p class="muted reading-guide">Optional printable guide: '
        '<a href="%sguide/%s" data-track="guide_click" data-src="%s">%s</a> '
        '($%d PDF). The online library stays free forever.</p>'
    ) % (up, anchor, e(src), name, price)


def chapter_page(manifest, section, meta, work, chapters, slugs, i, out_dir,
                 shelf=None):
    c = chapters[i]
    slug = slugs[i]
    work_url = "%s/read/%s/" % (BASE, meta["id"])
    url = "%s/read/%s/%s/" % (BASE, meta["id"], slug)
    heading = chapter_heading(meta["title"], c.get("label") or "")
    short = short_heading(meta, c, heading)
    title = page_title(short)

    verses = c.get("verses") or []
    paras = c.get("paras") or []
    opening = (verses[0]["t"] if verses else (paras[0] if paras else meta["title"]))
    src = (manifest.get("sources") or {}).get(meta.get("source"))
    by = (" (%s)" % src["label"]) if src and meta.get("source") != "web" else ""
    place_names = []
    for k in CONTEXT["mentions"].get("%s/%d" % (meta["id"], i)) or []:
        nm = place_label(k)[0]
        if nm not in place_names:
            place_names.append(nm)
    note = chapter_note(meta, slug)
    description = chapter_description(short, by, opening, place_names)
    if note:
        # The note's own opening, which says what the chapter is about in
        # words found nowhere else, rather than the chapter's first verse,
        # which is word for word what every other copy of the text says.
        # A note may carry its own one-line "description" for when its
        # opening sentence is too long or too short to stand alone.
        intro = " ".join(str(note.get("description") or note["intro"]).split())
        lead = whole_sentences(intro, 160 - len(short) - 2)
        if len(lead) >= 50:
            description = "%s: %s" % (short, lead)
        else:
            lead = whole_sentences(intro, 160)
            if len(lead) >= 50:
                description = lead

    frame_text = library_frame_text(meta, section, i, chapters, shelf, src)
    # A chapter with no note of its own was described by its first verse,
    # which is the sentence every other copy of that verse already uses.
    # The snippet is this library's placement instead.
    facts_html, facts_bits = chapter_facts(meta, c, i, slug, url, SLUGS_BY_WORK)
    if not note:
        description = chapter_meta_description(short, facts_bits, meta, len(verses))

    def near(k):
        return chapter_heading(meta["title"], chapters[k].get("label") or "")
    book = enoch_book(meta["id"])
    prev = (("../%s/" % slugs[i - 1]), short_heading(meta, chapters[i - 1], near(i - 1))) \
        if i > 0 else None
    nxt = (("../%s/" % slugs[i + 1]), short_heading(meta, chapters[i + 1], near(i + 1))) \
        if i < len(chapters) - 1 else None
    # The last chapter of a section of Enoch goes on to the reading plan,
    # which says where the next part is, rather than stopping dead.
    if book and nxt is None:
        nxt = ("../../../%s/" % ENOCH_PLAN, "Enoch reading plan")

    body = [
        '<div class="wrap">',
        crumbs(3, section, ("../", title_case(meta["title"]))),
        '<div class="reader-head">',
        "<h1>%s</h1>" % e(title_case(meta["title"])),
        strip_html(meta["id"], chapters, slugs, slug, 3),
        "</div>",
        pager(prev, nxt, big=True, top=True),
        # Most visitors to a chapter page arrive from a YouTube "read along"
        # link expecting to hear it. The recorded reading lives in the reader,
        # so say so above the text instead of only at the foot of the page.
        '<p class="listen-cta"><a class="chip primary" href="../../../#/read/%s/%d">'
        '\u25b6 Listen to this chapter</a></p>' % (e(meta["id"]), i),
    ]
    if note:
        body.append(chapter_intro(note))
    body.append(library_frame(frame_text))
    body += [
        '<div class="reader">',
        '<h2 class="chapter-title">%s</h2>' % e(c.get("label") or heading),
    ]
    for sub in c.get("subtitles") or []:
        body.append('<h3 class="chapter-subtitle">%s</h3>' % e(sub))

    if verses:
        body.append("<p>")
        for v in verses:
            pieces = [e(v["t"])]
            for alt in v.get("alts") or []:
                pieces.append(
                    '<span class="siglum" aria-hidden="true">G<sup>g</sup></span> '
                    + e(alt["t"]))
            body.append('<span class="v" id="v%s"><span class="vnum">%s</span> %s </span>'
                        % (e(v["v"]), e(v["v"]), " ".join(pieces)))
        body.append("</p>")
    else:
        for t in paras:
            body.append("<p>%s</p>" % e(t))
        if not paras:
            body.append('<p class="empty">This chapter has no text in the '
                        'public-domain sources this volume is built from.</p>')

    body.append("</div>")
    if facts_html:
        body.append(facts_html)
    about = book_about_block(meta, url)
    if about:
        body.append(about)
    ctx = chapter_context(meta, section, i, slug, 3, more=bool(note))
    if ctx:
        body.append(ctx)

    # The reader's hash routes count chapters from zero, so chapter 1 is
    # #/read/genesis/0. That is a fine internal index and a poor public URL,
    # which is why these pages use the printed number instead -- but the link
    # back into the reader has to speak the reader's own arithmetic.
    body.append('<p><a class="chip" href="../../../#/read/%s/%d">Open in the reader</a> '
                '<a class="chip" href="../">All of %s</a>%s</p>'
                % (e(meta["id"]), i, e(title_case(meta["title"])),
                   (' <a class="chip" href="../../../%s/">Enoch reading plan</a>' % ENOCH_PLAN)
                   if book else ""))

    if src:
        body.append('<div class="apparatus"><strong>Text.</strong> %s. %s</div>'
                    % (e(src.get("label")), e(src.get("detail"))))

    body.append(pager(prev, nxt, big=True))
    if book:
        # The same Enoch Companion card the /enoch/ hub and the 1 Enoch book
        # pages carry, so a reader who lands on one chapter sees the guide.
        body.append(enoch_companion_card("../../../", "chapter-%s-%s" % (meta["id"], slug)))
        body.append(signup_form("/read/%s/%s/" % (meta["id"], slug)))
    if not book:
        body.append(reading_guide_line("../../../", meta["id"], "chapter"))
    if meta["id"] == "the-book-of-the-covenant":
        body.append(moat_links_strip("Related reading", [
            ("../../../read/luke/24/", "Luke 24: the risen Jesus"),
            ("../../../read/acts/1/", "Acts 1: Jesus and the apostles"),
            ("../../../read/the-teaching-of-the-twelve-apostles-didache/", "The Didache"),
        ]))
    body.append('<p class="muted chapter-support">The Book and Me is free for everyone, '
                'forever. If it helps you, you can keep it going: '
                '<a href="../../../support/" data-track="support_click" data-src="chapter">ways to support</a></p>')
    body.append("</div>")

    schema = {
        "@context": "https://schema.org",
        "@type": "Chapter",
        "name": heading,
        "url": url,
        "description": description,
        "inLanguage": "en",
        "isPartOf": {"@type": "Book", "name": title_case(meta["title"]), "url": work_url},
    }
    if isinstance(c.get("n"), int) and c["n"] > 0:
        schema["position"] = c["n"]
    audio = chapter_audio_ld(meta, i, heading)
    if audio:
        schema["associatedMedia"] = audio
        schema["audio"] = audio

    page = "\n".join([
        head(title, description, url, 3, rel_links(prev, nxt) + "\n" + ld(schema) + "\n"
             + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Contents", BASE + "/contents/"),
                                 (title_case(meta["title"]), work_url), (short, url)]))
             + "\n" + TRACK_JS % "../../../"),
        "<body>",
        topbar(3),
        '<main id="main">',
        "\n".join(body),
        "</main>",
        footer(3),
    ])
    write(os.path.join(out_dir, "read", meta["id"], slug, "index.html"), page)
    if note and _is_date(note.get("updated")):
        NOTE_DATES[url] = note["updated"]
    return url


def _is_date(s):
    if not isinstance(s, str) or len(s) != 10 or s[4] != "-":
        return False
    try:
        import datetime
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


# A short introduction for a few work pages that would otherwise be a list of
# chapter numbers. Each says only what the manifest and the volume's own notes
# say about the work; the figures are read from the manifest, not typed here.
def work_intro_html(meta):
    wid = meta.get("id")
    chapters = meta.get("chapters") or 0
    words = format(meta.get("words") or 0, ",")
    if wid == "genesis":
        return [
            "Genesis is the first book of the Torah and of the Christian Old "
            "Testament. This library prints it in the World English Bible, a "
            "public-domain translation published by eBible.org: %d chapters, %s "
            "verses, %s words. Chapters 1\u201311 are the primeval history, from "
            "creation to the tower of Babel, and chapters 12\u201350 follow the "
            "ancestral narratives of Abraham, Isaac, Jacob and Joseph. The "
            '<a href="../../stories/">stories</a> page begins with Genesis 1.'
            % (chapters, format(meta.get("verses") or 0, ","), words),
            "Jewish and Christian tradition ascribes the Torah to Moses. Critical "
            "scholars read it as a composite whose final form took shape in the "
            "Persian period, c. 500\u2013400 BCE, which is why this library places "
            "Genesis in Section V, Early Post-Exilic / Persian Period, and not "
            "first. That placement is a scholarly reconstruction, not a fact. "
            '<a href="../jubilees/">Jubilees</a>, in Section VII, rewrites Genesis '
            'and the early part of Exodus. The full list is on the '
            '<a href="../../contents/">contents</a> page.',
        ]
    if wid == "the-testament-of-benjamin":
        return [
            "The Testament of Benjamin is the last of the Testaments of the Twelve "
            "Patriarchs: twelve deathbed addresses, one from each son of Jacob, "
            "each recalling the patriarch\u2019s own life and drawing a moral "
            "from it. Here Benjamin, the youngest son, speaks to his sons after "
            "he had lived a hundred and twenty years. It has %d short chapters, "
            "%s words in all." % (chapters, words),
            "The Testaments were composed in Greek, probably in the second century "
            "BCE, and carry later Christian interpolations. Aramaic and Hebrew "
            "fragments of Levi and Naphtali found at Qumran show that part of "
            "the tradition is older than the Christian era. The English is from "
            "the Ante-Nicene Fathers, edited by Roberts and Donaldson in 1885 "
            "and public domain by age; it has no verse numbers, and the chapter "
            'divisions are the editors\u2019. See the <a href="../../contents/">'
            "contents</a> for the other eleven testaments.",
        ]
    ent = load_chapter_intros()["works"].get(wid)
    if isinstance(ent, dict) and ent.get("paras"):
        return [e(" ".join(str(p).split())) for p in ent["paras"]]
    return []


def named_work_description(name, text, limit=160):
    """Prefix a shared source note with the work it describes."""
    prefix = name.strip() + ": "
    budget = max(1, limit - len(prefix))
    text = " ".join(str(text or "").split())
    lead = whole_sentences(text, budget)
    if len(lead) < min(25, budget):
        lead = text[:budget]
        if len(text) > budget:
            lead = lead.rsplit(" ", 1)[0].rstrip(" ,;:.—-") + "…"
    return (prefix + lead)[:limit]


def work_page(manifest, section, meta, chapters, slugs, prev_work, next_work, out_dir):
    url = "%s/read/%s/" % (BASE, meta["id"])
    name = title_case(meta["title"])
    # 2026-12-13: a title and a fallback description that say what the page is
    # (a free place to read this work), the way people search for it.
    title = "%s: Read Online Free | %s" % (name, BRAND)
    note = meta.get("note") or []
    description = describe(note[0]) if note else ""
    if description:
        bare = re.sub(r"[^a-z0-9]", "", name.lower())
        if bare and bare not in re.sub(r"[^a-z0-9]", "", description.lower()):
            description = named_work_description(name, description)
    if not description or description.endswith("…"):
        if meta.get("chapters"):
            description = describe(
                "Read %s free online, all %d %s, in The Book and Me: the library "
                "arranged in the order it was written."
                % (name, meta["chapters"], "chapter" if meta["chapters"] == 1 else "chapters"))
        else:
            description = describe(
                "%s, in The Book: the library arranged in the order it was written." % name)

    ent = load_chapter_intros()["works"].get(meta.get("id"))
    if (not note or len(description) < 50 or description.startswith("Read ")) and isinstance(ent, dict) and ent.get("paras"):
        # No manifest note (or one too short to describe the page): describe
        # it by its own introduction rather than by the stock "read free
        # online" line every work would share.
        intro = " ".join(" ".join(str(p) for p in ent["paras"]).split())
        lead = whole_sentences(intro, 160)
        if len(lead) < 50:
            cut = intro[:158]
            cut = cut[:cut.rfind(" ")] if cut.rfind(" ") > 40 else cut
            lead = cut.rstrip(" ,;:.—-") + "…"
        description = lead

    if meta.get("chapters"):
        stats = ("%d %s" % (meta["chapters"],
                            "chapter" if meta["chapters"] == 1 else "chapters")
                 + (" · %s verses" % format(meta["verses"], ",") if meta.get("verses") else "")
                 + " · %s words" % format(meta.get("words") or 0, ","))
    else:
        stats = "described in the volume, no text in the public-domain sources"

    prev = (("../%s/" % prev_work["id"]), title_case(prev_work["title"])) if prev_work else None
    nxt = (("../%s/" % next_work["id"]), title_case(next_work["title"])) if next_work else None

    body = [
        '<div class="wrap">',
        crumbs(2, section),
        '<div class="reader-head">',
        "<h1>%s</h1>" % e(name),
        '<p class="muted">%s</p>' % e(stats),
        "</div>",
    ]
    if note:
        body.append('<div class="note-block">')
        for p in note:
            body.append("<p>%s</p>" % e(p))
        body.append("</div>")

    intro_paras = work_intro_html(meta)
    if intro_paras:
        body.append('<div class="note-block work-intro">')
        body.append("<h2>About this work</h2>")
        for p in intro_paras:
            body.append("<p>%s</p>" % p)
        ent = load_chapter_intros()["works"].get(meta.get("id"))
        if isinstance(ent, dict):
            body.append(intro_links_html(ent, 2))
            if _is_date(ent.get("updated")):
                NOTE_DATES[url] = ent["updated"]
        body.append("</div>")

    if chapters:
        body.append("<h2>Chapters</h2>")
        body.append('<nav class="chapter-strip" aria-label="Chapters">')
        for c, slug in zip(chapters, slugs):
            n = c.get("n")
            label = chapter_strip_label(c)
            body.append('<a href="%s/" title="%s">%s</a>'
                        % (e(slug), e(c.get("label") or ""), e(label)))
        body.append("</nav>")
        body.append('<p><a class="chip" href="%s/">Start reading: %s</a> '
                    '<a class="chip" href="../../#/read/%s/0">Open in the reader</a></p>'
                    % (e(slugs[0]), e(chapters[0].get("label") or "the first chapter"),
                       e(meta["id"])))
    else:
        body.append('<p class="empty">No text was available from a public-domain '
                    'source, so this work is described rather than printed. The '
                    'accuracy report says why.</p>')

    body.append(pager(prev, nxt))
    if meta["id"].startswith("1-enoch"):
        body.append(enoch_companion_card("../../", "work-" + meta["id"]))
        body.append(moat_links_strip("Continue exploring Enoch & ancient texts", [
            ("../../enoch/", "Enoch hub"),
            ("../../enoch/and-genesis-6/", "Genesis 6 & the Watchers"),
            ("../../enoch/quoted-in-the-bible/", "Quoted in the Bible"),
            ("../../timeline/", "Chronological timeline"),
            ("../../places/", "Bible places"),
        ]))
    else:
        if meta["id"] in ("the-book-of-the-covenant", "jubilees") or meta["id"].startswith(("2-enoch", "3-enoch")):
            body.append(moat_links_strip("Explore related ancient texts & maps", [
                ("../../enoch/", "1, 2 & 3 Enoch"),
                ("../../places/", "120 Bible places"),
                ("../../timeline/", "Chronological timeline"),
                ("../../guide/", "Printable study guides ($2–$3)"),
            ]))
        if meta["id"] == "the-book-of-the-covenant":
            body.append(moat_links_strip("Read next: Jesus and the early church", [
                ("../../read/luke/24/", "Luke 24: the risen Jesus"),
                ("../../read/acts/1/", "Acts 1: Jesus and the apostles"),
                ("../../read/the-teaching-of-the-twelve-apostles-didache/", "The Didache"),
            ]))
        if meta["id"].startswith(("2-enoch", "3-enoch")):
            body.append(enoch_companion_card("../../", "work-" + meta["id"][:7]))
        else:
            body.append(reading_guide_line("../../", meta["id"], "work"))
        body.append('<p class="muted"><a href="../../support/" data-track="support_click" '
                    'data-src="work">Support this free library</a>.</p>')
    body.append(signup_form("/read/%s/" % meta["id"]))
    body.append("</div>")

    schema = {
        "@context": "https://schema.org",
        "@type": "Book",
        "name": name,
        "url": url,
        "description": description,
        "inLanguage": "en",
        "numberOfPages": meta.get("chapters") or 0,
        "isPartOf": {"@type": "CollectionPage", "name": SITE,
                     "url": "%s/contents/" % BASE},
    }

    page = "\n".join([
        head(title, description, url, 2, rel_links(prev, nxt) + "\n" + ld(schema) + "\n"
             + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Contents", BASE + "/contents/"),
                                 (name, url)])) + "\n" + TRACK_JS % "../../",
             og_type="book"),
        "<body>",
        topbar(2),
        '<main id="main">',
        "\n".join(body),
        "</main>",
        footer(2),
    ])
    write(os.path.join(out_dir, "read", meta["id"], "index.html"), page)
    return url


# The plain /timeline/ and /contents/ pages keep their static HTML for
# crawlers and readers without script; this stylesheet and script draw the
# switches on top of it, written into the HTML at build time by
# tools/plain_views.py. No script: these pages are tested with every script
# blocked, and a blocked script is itself a console error there.
PLAIN_VIEWS_HEAD = '\n<link rel="stylesheet" href="../assets/plain-views.css">'


def contents_page(manifest, out_dir):
    """The hub. Every work is a real anchor here, and every work page carries
    a real anchor per chapter, so the whole library is two clicks from this."""
    url = "%s/contents/" % BASE
    totals = manifest.get("totals") or {}
    description = describe(
        "Every work in The Book, in the order it was written: %s works, %s "
        "chapters of the Jewish, Protestant, Catholic, Orthodox and Ethiopian "
        "canons with the apocrypha and the Apostolic Fathers."
        % (format(totals.get("works", 0), ","), format(totals.get("chapters", 0), ",")))

    body = ['<div class="wrap">',
            "<h1>Contents</h1>",
            '<p class="lede">%s</p>' % e(description),
            '<p>This page lists every work in the library, grouped by the period '
            'scholars place it in, with %s works and %s chapters in all. That order '
            'is a scholarly reconstruction, not the traditional order of the Bible, '
            'and each work page names the period it sits in. Pick a title to see '
            'its chapters. To follow the events as they are told instead, try the '
            '<a href="../stories/">stories</a>, the <a href="../timeline/">timeline</a> '
            'or the <a href="../threads/">threads</a>; <a href="../about/">About</a> '
            'explains how the library is made and what is read aloud by a synthetic '
            'voice.</p>' % (format(totals.get("works", 0), ","),
                            format(totals.get("chapters", 0), ",")),
            '<p>Looking for where something happened? <a href="../places/">Places of '
            'the Bible</a> has a page for each place, with the chapters that '
            'name it.</p>',
            '<p>New to the Enoch books? The <a href="../%s/">Enoch reading plan</a> '
            'takes 1, 2 and 3 Enoch chapter by chapter.</p>' % ENOCH_PLAN]

    for s in manifest["sections"]:
        if not s["works"]:
            continue
        name = ((("%s. " % s["roman"]) if s.get("roman") else "")
                + title_case(s.get("name") or s.get("title") or ""))
        body.append('<div class="era open">')
        body.append("<h2>%s%s</h2>" % (e(name),
                                       e(" · " + s["dates"]) if s.get("dates") else ""))
        intro = s.get("intro")
        if intro:
            # The manifest keeps a section's intro as a list of paragraphs.
            for para in ([intro] if isinstance(intro, str) else intro):
                if str(para).strip():
                    body.append('<p class="muted">%s</p>' % e(para))
        body.append("<ul>")
        for w in s["works"]:
            meta = ("%d %s" % (w["chapters"], "chapter" if w["chapters"] == 1 else "chapters")
                    if w.get("chapters") else "described, no text in the sources")
            body.append('<li><a href="../read/%s/">%s</a> <span class="muted">%s</span></li>'
                        % (e(w["id"]), e(title_case(w["title"])), e(meta)))
        body.append("</ul>")
        body.append("</div>")

    body.append('<p><a class="chip" href="../#/contents">Open in the reader</a></p>')
    body.append("</div>")

    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Contents — " + SITE,
        "url": url,
        "description": description,
        "inLanguage": "en",
        "isPartOf": {"@type": "WebSite", "name": SITE, "url": BASE + "/"},
    }

    # The three orders behind a switch, then the static list folded below.
    _t = next(i for i, x in enumerate(body) if x.startswith('<div class="era'))
    _end = len(body) - 1
    _static = body[_t:_end]
    _h = next(i for i, x in enumerate(body) if x.startswith("<h1")) + 1
    body = (body[:_h] + [plain_views.contents_views(manifest, title_case)] + body[_h:_t]
            + ['<details class="pv-static"><summary>The full contents list, '
               'grouped by period</summary>'] + _static + ["</details>"]
            + body[_end:])

    page = "\n".join([
        head("Contents — " + SITE, description, url, 1, ld(schema) + PLAIN_VIEWS_HEAD,
             og_type="website"),
        "<body>",
        topbar(1),
        '<main id="main">',
        "\n".join(body),
        "</main>",
        footer(1),
    ])
    write(os.path.join(out_dir, "contents", "index.html"), page)
    return url


# ------------------------------------------------- threads and the timeline
#
# These two are the site's argument, and until now they were the two parts of
# it with no address a crawler, a preview card or a footnote could use. The
# reader has 3,408 chapters at real URLs and thirteen threads at fragments --
# which is the wrong way round, because the chapters are in every Bible and
# the threads are the thing this arrangement exists to make possible.


# ---------------------------------------------------------------- places

# One plain page per much-named place. The reader already knows, chapter by
# chapter, which places a text names (build_mentions.py, from OpenBible's own
# curated verse lists -- never a regex guess). Turned round, that is the page
# someone searching "where is Bethel in the Bible" wants: what the place is
# now, how sure anyone is of the spot, and every chapter that names it, each
# linked to the free text. That combination is this site's own data, not a
# copy of text found everywhere else.
PLACE_MIN_MENTIONS = 20
PLACE_SLUGS = {}
# {place key: guide name} for the places the Bible map guide covers, filled in
# by place_pages() so a chapter can say so only when it names one of them.
GUIDE_KEYS = {}

_PLACE_CERTAINTY = {
    "point": "OpenBible.info places it at a single site; some identifications are still debated.",
    "approximate": "OpenBible.info marks its location as approximate: known roughly, not precisely.",
    "region": "This is a region, so the point marks roughly its middle.",
    "within": "OpenBible.info places it inside a larger city, so the point marks that city.",
}


# Places the guide covers earn a page at a lower bar than the rest, so the
# guide offer has a free, useful page to sit on; below this they stay thin.
GUIDE_PLACE_MIN_MENTIONS = 4

# Disputed sites: the page says so plainly instead of implying certainty.
# Only places whose identification is openly debated belong here; the text
# names no candidate sites beyond what the coordinates already show.
_PLACE_DISPUTED = {
    "mount sinai": "Where Mount Sinai was is debated. The point shown is the "
                   "traditional site in the south of the Sinai peninsula, one "
                   "proposed site among several.",
}
_PLACE_DISPUTED_KEYS = {"sodom", "gomorrah", "tarshish", "ai 1", "ararat",
                        "bethsaida", "cana", "gilgal 1", "mizpah 3", "gibeah 1",
                        # batch 2: sites whose location is argued or only traditional
                        "goshen 1", "ziklag", "jabeshgilead", "tirzah", "kadesh 1",
                        "zoar", "gerar", "pisgah", "adullam"}


# Names English reads with "the": seas, rivers and named stretches of land.
_PLACE_THE = {"sea of galilee", "red sea", "nile", "euphrates", "jordan",
              "negeb", "arabah", "salt sea", "arnon", "kidron", "shephelah",
              "mount of olives", "valley of the son of hinnom",
              "valley of rephaim"}


def place_the(key, name):
    return ("the " + name) if key in _PLACE_THE else name


def place_disputed(key):
    if key in _PLACE_DISPUTED:
        return _PLACE_DISPUTED[key]
    if key in _PLACE_DISPUTED_KEYS:
        return ("Where exactly %s was is debated. The point shown is one "
                "proposed site, not a settled identification." % place_label(key)[0])
    return ""


def _norm_place(s):
    """Compare place names without case, punctuation or the dataset's
    "Bethel 1" suffixes: "Ramoth-gilead" == "ramothgilead" == "Ramoth Gilead"."""
    s = re.sub(r"\s+\d+$", "", (s or "").strip().lower())
    return re.sub(r"[^a-z0-9]+", "", s)


def guide_place_keys(places, parts=None, aliases=None):
    """{place key: guide name} for every GUIDE_PARTS name found in the place
    data, matched on _norm_place of the key or the display name, then through
    GUIDE_ALIASES. Of several matches the most-named wins (Antioch of Syria
    over Pisidian Antioch, the Bethel of Genesis over the other one).
    Returns (mapping, [guide names with no match])."""
    parts = GUIDE_PARTS if parts is None else parts
    aliases = GUIDE_ALIASES if aliases is None else aliases
    index = {}
    for k, p in places.items():
        for n in {_norm_place(k), _norm_place(p.get("name"))}:
            index.setdefault(n, []).append(k)
    out, missing = {}, []
    for _, names in parts:
        for gname in names:
            cands = [gname] + list(aliases.get(_norm_place(gname), []))
            found = []
            for c in cands:
                found.extend(index.get(_norm_place(c), []))
                if found:
                    break
            if not found:
                missing.append(gname)
                continue
            best = max(found, key=lambda k: ((places[k].get("mentions") or 0), k))
            out[best] = gname
    return out, missing


def _place_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def select_places(places, minimum=PLACE_MIN_MENTIONS, extra=(),
                  extra_minimum=GUIDE_PLACE_MIN_MENTIONS, include=()):
    """{place key: slug} for the places named often enough to earn a page,
    plus the keys in extra (the guide's places) named at least extra_minimum
    times. Two keys that share a display name ("Bethel 1", "Bethel 2") keep
    the better-attested one under the plain name and suffix the rest."""
    extra = set(extra)
    include = set(include)
    keys = sorted((k for k, p in places.items()
                   if k in include
                   or (p.get("mentions") or 0) >= minimum
                   or (k in extra and (p.get("mentions") or 0) >= extra_minimum)),
                  key=lambda k: (-(places[k].get("mentions") or 0), k))
    out, taken = {}, set()
    for k in keys:
        name, _ = place_label(k)
        slug = _place_slug(name) or _place_slug(k)
        n = 2
        base = slug
        while slug in taken:
            slug = "%s-%d" % (base, n)
            n += 1
        taken.add(slug)
        out[k] = slug
    return out


def _place_chapters(manifest, slugs_by_work):
    """{place key: [(work title, chapter label, href from /places/x/)]} in the
    library's own order."""
    order, titles, labels = [], {}, {}
    for sec in manifest["sections"]:
        for w in sec["works"]:
            order.append(w["id"])
            titles[w["id"]] = title_case(w["title"])
    rank = {wid: n for n, wid in enumerate(order)}
    by_place = {}
    for ch, keys in CONTEXT["mentions"].items():
        wid, _, idx = ch.rpartition("/")
        if wid not in rank or not idx.isdigit():
            continue
        i = int(idx)
        slugs = slugs_by_work.get(wid) or []
        href = ("../../read/%s/%s/" % (wid, slugs[i]) if i < len(slugs)
                else "../../read/%s/" % wid)
        for k in set(keys):
            by_place.setdefault(k, []).append((rank[wid], i, titles[wid], i + 1, href))
    for k in by_place:
        by_place[k].sort()
    return by_place


PLACE_NOTES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "place_notes.json")


def place_notes(path=None):
    """{place key: {"about", "why"}}: the hand-written text for the places added
    after the first batch. A key listed here earns a page whatever its mention
    count, because someone wrote it a page's worth of words."""
    try:
        with open(path or PLACE_NOTES_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items()
            if not k.startswith("_") and isinstance(v, dict)
            and str(v.get("about") or "").strip() and str(v.get("why") or "").strip()}


PLACE_VIDEOS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "place_videos.json")
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def place_videos(path=None):
    """{place slug: YouTube video ID} of the channel's "Where was ...?" Shorts."""
    try:
        with open(path or PLACE_VIDEOS_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items()
            if not k.startswith("_") and isinstance(v, str) and _YT_ID.match(v)}


TRACK_JS = '<script src="%sassets/track.js" defer></script>'


def place_pages(manifest, slugs_by_work, out_dir):
    """/places/ and one page per selected place. Returns their URLs."""
    places = CONTEXT["places"]
    PLACE_SLUGS.clear()
    guide, missing = guide_place_keys(places)
    if missing:
        raise SystemExit("places: guide names with no place in the data: %s"
                         % ", ".join(missing))
    notes = place_notes()
    PLACE_SLUGS.update(select_places(places, extra=guide,
                                     include=[k for k in notes if k in places]))
    GUIDE_KEYS.clear()
    GUIDE_KEYS.update(guide)
    chapters = _place_chapters(manifest, slugs_by_work)
    urls = []
    hub_items = []
    titles = set()
    videos = place_videos()

    for key, slug in PLACE_SLUGS.items():
        p = places[key]
        name, modern = place_label(key)
        chs = chapters.get(key) or []
        if not chs:
            continue
        url = "%s/places/%s/" % (BASE, slug)
        works = []
        for _, _, wt, _, _ in chs:
            if wt not in works:
                works.append(wt)
        lede = "%s is named in %d verses across %d chapters of %s." % (
            place_the(key, name)[:1].upper() + place_the(key, name)[1:], p.get("mentions") or 0, len(chs),
            works[0] if len(works) == 1 else "%d books" % len(works))
        if modern:
            lede += " Today: %s." % modern.rstrip(".")
        disputed = place_disputed(key)
        certainty = disputed or _PLACE_CERTAINTY.get(p.get("kind"), "")
        shown = name if name not in titles else "%s (%s)" % (name, modern or slug)
        titles.add(shown)
        title = "Where is %s in the Bible? | %s" % (
            place_the(key, shown), BRAND)
        note = notes.get(key)
        description = describe(((note["about"] + " ") if note else "") + lede
                               + ("" if note else " " + certainty))

        near = {}
        for ch, keys in CONTEXT["mentions"].items():
            if key in keys:
                for other in keys:
                    if other != key and other in PLACE_SLUGS:
                        near[other] = near.get(other, 0) + 1
        near = sorted(near, key=lambda o: (-near[o], o))[:8]

        body = ['<div class="wrap">',
                '<div class="crumbs"><a href="../../">The Book</a> → '
                '<a href="../">Places</a> → <span>%s</span></div>' % e(shown),
                "<h1>Where is %s in the Bible?</h1>" % e(place_the(key, shown)),
                '<p class="lede">%s</p>' % e(lede)]
        if note:
            body.append("<h2>What %s is</h2>" % e(place_the(key, shown)))
            body.append("<p>%s</p>" % e(note["about"]))
            body.append("<h2>Why it matters</h2>")
            body.append("<p>%s</p>" % e(note["why"]))
        if slug in videos:
            body.append('<p class="place-video">Watch the one-minute Short: '
                        '<a href="https://www.youtube.com/shorts/%s" rel="noopener">'
                        'Where was %s? Then and now</a> (YouTube)</p>'
                        % (videos[slug], e(place_the(key, shown))))
        lat, lon = p.get("lat"), p.get("lon")
        if lat is not None and lon is not None:
            body.append('<p>%s Coordinates %.4f, %.4f. '
                        '<a href="https://www.openstreetmap.org/?mlat=%.5f&amp;mlon=%.5f#map=10/%.5f/%.5f" '
                        'rel="noopener">Open on a map</a></p>'
                        % (e(certainty), lat, lon,
                           lat, lon, lat, lon))
        base = re.sub(r"\s+\d+$", "", key)
        if base != key and any(re.sub(r"\s+\d+$", "", k) == base and k != key for k in places):
            body.append('<p class="muted">Several places in the Bible share this '
                        'name. This page covers the one named most often; the '
                        'others are listed under their own chapters.</p>')
        if key not in guide:
            # A plain card: it offers the map guide without saying this place
            # is one of the places the guide covers.
            body.append(plain_map_guide_card("../../", slug))
        if key in guide:
            # Shown only on the places the guide covers. The ?client_reference_id
            # rides through Stripe's Payment Link onto the Checkout Session, so a
            # paid session can be traced to the page that sold it.
            body.append(map_guide_card(
                "../../", slug, guide[key], sum(len(n) for _, n in GUIDE_PARTS) - 1))
        body.append("<h2>Every chapter that names %s</h2>" % e(name))
        body.append('<ul class="place-chapters">')
        grouped = []
        for _, _, wt, n, href in chs:
            label = href.rstrip("/").rsplit("/", 1)[-1]
            link = '<a href="%s">%s</a>' % (e(href), e(label if label.isdigit() else str(n)))
            if grouped and grouped[-1][0] == wt:
                grouped[-1][1].append(link)
            else:
                grouped.append((wt, [link]))
        for wt, links in grouped:
            body.append("<li><strong>%s</strong>: %s</li>" % (e(wt), ", ".join(links)))
        body.append("</ul>")
        if near:
            body.append("<h2>Named alongside it</h2><p>")
            body.append(" · ".join('<a href="../%s/">%s</a>' % (PLACE_SLUGS[o], e(place_label(o)[0]))
                                   for o in near))
            body.append("</p>")
        body.append(moat_links_strip("Explore more in this library", [
            ("../", "All Bible places"),
            ("../../journeys/paul/", "Paul’s journeys"),
            ("../../timeline/", "Chronological timeline"),
            ("../../enoch/", "1, 2 & 3 Enoch"),
            ("../../guide/", "Printable map guide ($3)"),
        ]))
        body.append('<p class="tiny">Places and coordinates from OpenBible.info’s '
                    'Bible Geocoding (CC BY 4.0), parts derived from OpenStreetMap '
                    '(ODbL). Which chapters name a place comes from that dataset’s '
                    'own verse lists, not a text search. The text is public domain.</p>')
        body.append(signup_form("/places/%s/" % slug))
        body.append("</div>")

        schema = [{
            "@context": "https://schema.org",
            "@type": "Place",
            "name": shown,
            "url": url,
            "description": description,
        }, breadcrumb_ld([(SITE, BASE + "/"), ("Places", BASE + "/places/"), (shown, url)])]
        if lat is not None and lon is not None:
            schema[0]["geo"] = {"@type": "GeoCoordinates", "latitude": lat, "longitude": lon}
        page = "\n".join([
            head(title, description, url, 2, "".join(ld(s) for s in schema)
                 + "\n" + TRACK_JS % "../../"),
            "<body>", topbar(2), '<main id="main">', "\n".join(body), "</main>",
            footer(2, "one place, as a plain page"),
        ])
        write(os.path.join(out_dir, "places", slug, "index.html"), page)
        urls.append(url)
        hub_items.append((shown, slug, len(chs), modern))

    url = "%s/places/" % BASE
    description = describe("%d places of the Bible: where each one is today, how "
                           "sure anyone is of the spot, and every chapter that "
                           "names it, linked to the free text." % len(hub_items))
    body = ['<div class="wrap">', crumbs(1, None), "<h1>Places of the Bible</h1>",
            '<p class="lede">%s</p>' % e(description),
            '<p class="places-journeys"><a href="../journeys/paul/">Paul’s journeys in Acts</a>: '
            'the three missionary journeys and the voyage to Rome, stop by stop.</p>',
            '<ul class="thread-list">']
    for name, slug, n, modern in sorted(hub_items):
        body.append('<li><a href="%s/">%s</a> <span class="muted">%d chapters%s</span></li>'
                    % (slug, e(name), n, (" · " + e(modern)) if modern else ""))
    body.append("</ul>")
    places_faq_html, places_faq_ld = faq_section_and_ld([
        ("How many Bible places are covered here?",
         "This index covers %d much-named Bible places across the library, each with its modern location, coordinates, certainty note, and every chapter that names it." % len(hub_items)),
        ("Where do the coordinates and chapter lists come from?",
         "Place identifications, coordinates, and chapter verse lists come from OpenBible.info's Bible Geocoding dataset (CC BY 4.0), with parts derived from OpenStreetMap (ODbL)."),
        ("How do I tell if a Bible place's modern site is certain or disputed?",
         "Every place page states how sure scholars are of the identification, flagging traditional or proposed locations such as Mount Sinai and Sodom rather than pretending certainty where none exists."),
        ("Is there a printable map version?",
         "Yes. The optional $3 Bible Geography Map Guide is a 39-page printable PDF with real Copernicus Sentinel-2 satellite maps for 32 key places, Paul's journeys, and a printable checklist. Every online place page stays free forever."),
    ])
    body.append(places_faq_html)
    body.append(moat_links_strip("Keep exploring", [
        ("../journeys/paul/", "Paul’s journeys in Acts"),
        ("../timeline/", "Chronological timeline"),
        ("../enoch/", "Books of Enoch"),
        ("../read/the-book-of-the-covenant/", "Book of the Covenant"),
        ("../guide/", "Bible Geography Map Guide ($3)"),
    ]))
    body.append(signup_form("/places/"))
    body.append("</div>")
    page = "\n".join([
        head("Places of the Bible: Maps & Chapters | " + BRAND,
             description, url, 1,
             ld(breadcrumb_ld([(SITE, BASE + "/"), ("Places", url)])) + "\n" + ld(places_faq_ld)),
        "<body>", topbar(1), '<main id="main">', "\n".join(body), "</main>",
        footer(1, "the places, as a plain page"),
    ])
    write(os.path.join(out_dir, "places", "index.html"), page)
    return [url] + urls



PAUL_JOURNEYS_STYLE = """<style>
  .journeys { max-width: 42rem; }
  .journeys h2 { font-family: var(--serif); color: var(--rubric); margin: 1.8rem 0 .4rem; }
  .journeys h3 { font-family: var(--serif); font-size: 1.05rem; margin: 1.1rem 0 .3rem; }
  .journeys .stops { padding-left: 1.3rem; }
  .journeys .stops li { margin: .35rem 0; }
  .journeys .reads { font-size: .95rem; }
</style>"""


def _acts(chapters):
    return ", ".join('<a href="../../read/acts/%d/">Acts %d</a>' % (c, c) for c in chapters)


def _pl(slug, name):
    return '<a href="../../places/%s/">%s</a>' % (slug, name) if slug in set(PLACE_SLUGS.values()) else name


def pauls_journeys_page(out_dir):
    """/journeys/paul/: Paul's three missionary journeys and the voyage
    to Rome, stop by stop, from the Acts chapters, linked to the place pages
    and the free text. Static HTML. Returns its URL."""
    url = "%s/journeys/paul/" % BASE
    P = _pl
    title = "Paul’s journeys in Acts: the three missionary journeys and the voyage to Rome — " + SITE
    description = ("Paul’s three missionary journeys and his voyage to Rome, stop by stop, "
                   "from Acts 13–28, with links to each place and the free text of Acts.")
    body = ['<div class="wrap journeys">',
            '<div class="crumbs"><a href="../../">%s</a> → <a href="../../places/">Places</a> → <span>Paul’s journeys</span></div>' % e(SITE),
            "<h1>Paul’s journeys in Acts</h1>",
            '<p class="lede">The Book of Acts tells of three journeys Paul made to carry his message '
            'through Cyprus, Asia Minor, Macedonia and Greece, and of the voyage that took him as a '
            'prisoner to Rome. This page follows each one stop by stop, in the order Acts gives, and '
            'links every stop that has its own page here to that page and to the chapter to read.</p>',
            '<p class="reads">Before the journeys: Paul, then called Saul, meets the risen Jesus on the '
            'road to %s (%s), and is later brought from %s to %s, where the followers of Jesus were '
            'first called Christians (%s).</p>' % (P("damascus", "Damascus"), _acts([9]),
                                                  P("tarsus", "Tarsus"), P("antioch", "Antioch"), _acts([11])),

            "<h2>The first journey: Acts 13–14</h2>",
            '<p class="reads">Read %s.</p>' % _acts([13, 14]),
            '<ol class="stops">',
            "<li>The church at %s in Syria sends out Barnabas and Saul (%s).</li>" % (P("antioch", "Antioch"), _acts([13])),
            "<li>%s: they preach at Salamis, then cross to Paphos, where the proconsul Sergius Paulus believes. From here Acts calls Saul by the name Paul (%s).</li>" % (P("cyprus", "Cyprus"), _acts([13])),
            "<li>Perga in Pamphylia, where John Mark leaves them, then Pisidian Antioch, where Paul preaches in the synagogue (%s). Pisidian Antioch is a different city from Antioch in Syria.</li>" % _acts([13]),
            "<li>%s, then Lystra and Derbe in Lycaonia. At Lystra Paul is stoned, dragged out of the city and left for dead (%s).</li>" % (P("iconium", "Iconium"), _acts([14])),
            "<li>They return through Lystra, Iconium and Pisidian Antioch, sail from Attalia, and report back to %s (%s).</li>" % (P("antioch", "Antioch"), _acts([14])),
            "</ol>",

            "<h2>Between the journeys: the meeting at Jerusalem, Acts 15</h2>",
            "<p>Paul and Barnabas go up to %s, where the apostles and elders agree that Gentile believers need not be circumcised. Afterward they separate: Barnabas sails to %s with Mark, and Paul chooses Silas (%s).</p>" % (P("jerusalem", "Jerusalem"), P("cyprus", "Cyprus"), _acts([15])),

            "<h2>The second journey: Acts 15:36–18:22</h2>",
            '<p class="reads">Read %s.</p>' % _acts([15, 16, 17, 18]),
            '<ol class="stops">',
            "<li>Paul and Silas go through Syria and Cilicia, then Derbe and Lystra, where Timothy joins them (%s).</li>" % _acts([16]),
            "<li>At Troas Paul sees a vision of a man of %s asking for help. They sail by Samothrace to Neapolis and reach %s, “a city of Macedonia” (%s).</li>" % (P("macedonia", "Macedonia"), P("philippi", "Philippi"), _acts([16])),
            "<li>Through Amphipolis and Apollonia to %s, then Berea, whose hearers were “examining the Scriptures daily” (%s).</li>" % (P("thessalonica", "Thessalonica"), _acts([17])),
            "<li>%s, where Paul speaks at the Areopagus (%s).</li>" % (P("athens", "Athens"), _acts([17])),
            "<li>%s, where Paul stays a year and six months with Aquila and Priscilla (%s).</li>" % (P("corinth", "Corinth"), _acts([18])),
            "<li>By way of %s he lands at %s, goes up and greets the church, and returns to %s (%s). Acts does not name the church he greets; it is usually read as Jerusalem.</li>" % (P("ephesus", "Ephesus"), P("caesarea", "Caesarea"), P("antioch", "Antioch"), _acts([18])),
            "</ol>",

            "<h2>The third journey: Acts 18:23–21:17</h2>",
            '<p class="reads">Read %s.</p>' % _acts([18, 19, 20, 21]),
            '<ol class="stops">',
            "<li>Paul goes through the Galatian region and Phrygia, strengthening the disciples (%s).</li>" % _acts([18]),
            "<li>%s, where he teaches for two years, so that “all those who lived in Asia heard the word of the Lord”, and where the silversmiths riot (%s).</li>" % (P("ephesus", "Ephesus"), _acts([19])),
            "<li>%s and Greece, then back through Macedonia to Troas (%s).</li>" % (P("macedonia", "Macedonia"), _acts([20])),
            "<li>By Assos, Mitylene, Chios and Samos to Miletus, where he meets the elders of Ephesus (%s).</li>" % _acts([20]),
            "<li>By Cos, Rhodes and Patara to Tyre, then Ptolemais and %s, where the prophet Agabus warns him (%s).</li>" % (P("caesarea", "Caesarea"), _acts([21])),
            "<li>%s, where Paul is arrested in the temple (%s).</li>" % (P("jerusalem", "Jerusalem"), _acts([21])),
            "</ol>",
            "<p>Paul is then held at %s for two years under the governors Felix and Festus, and appeals to Caesar (%s).</p>" % (P("caesarea", "Caesarea"), _acts([23, 24, 25, 26])),

            "<h2>The voyage to Rome: Acts 27–28</h2>",
            '<p class="reads">Read %s.</p>' % _acts([27, 28]),
            '<ol class="stops">',
            "<li>From %s by Sidon and under the lee of %s to Myra, where they board a ship from Alexandria bound for Italy (%s).</li>" % (P("caesarea", "Caesarea"), P("cyprus", "Cyprus"), _acts([27])),
            "<li>Past Cnidus to Crete, by Salmone to Fair Havens, then a storm drives the ship for fourteen days (%s).</li>" % _acts([27]),
            "<li>The ship runs aground and breaks up, and everyone reaches the island safely. Acts calls the island Melita, usually identified with Malta (%s).</li>" % _acts([28]),
            "<li>After three months, by Syracuse and Rhegium to Puteoli, then on foot by the Forum of Appius and Three Taverns to %s (%s).</li>" % (P("rome", "Rome"), _acts([28])),
            "<li>Acts ends with Paul in %s for two whole years, “preaching God’s Kingdom and teaching the things concerning the Lord Jesus Christ with all boldness, without hindrance” (%s).</li>" % (P("rome", "Rome"), _acts([28])),
            "</ol>",

            "<h2>A note on dates and places</h2>",
            "<p>Acts does not give calendar dates for these journeys, and scholars place them at different points in the middle of the first century. Where a place has its own page here, that page says how sure the identification of the site is. Stops without a page are named as Acts names them.</p>",
            '<p>See also: <a href="../../places/">all places of the Bible</a> · <a href="../../read/acts/">read Acts</a> · <a href="../../timeline/">the timeline</a> · <a href="../../guide/">the Bible Geography Map Guide</a>, which includes a map of Paul’s journeys.</p>',
            '<p class="muted">Optional: the <a href="../../guide/">Places of the Bible Map Guide</a> ($3 PDF) has a printable map of Paul’s journeys. This page and the whole library stay free.</p>',
            signup_form("/journeys/paul/"),
            "</div>"]
    schema = [{"@context": "https://schema.org", "@type": "Article", "headline": "Paul’s journeys in Acts",
               "url": url, "description": description},
              breadcrumb_ld([(SITE, BASE + "/"), ("Places", BASE + "/places/"),
                             ("Paul’s journeys", url)])]
    page = "\n".join([
        head(title, description, url, 2, PAUL_JOURNEYS_STYLE + "".join(ld(s) for s in schema)),
        "<body>", topbar(2), '<main id="main">', "\n".join(body), "</main>",
        footer(2, "Paul’s journeys, as a plain page"),
    ])
    write(os.path.join(out_dir, "journeys", "paul", "index.html"), page)
    return url


def thread_hub_page(threads, out_dir):
    url = "%s/threads/" % BASE
    description = describe(
        "%d questions followed across the whole collection in the order the "
        "texts were written: where the dead go, whether God wants sacrifice "
        "or justice, where Satan comes from." % len(threads))

    body = ['<div class="wrap">',
            crumbs(1, None),
            "<h1>Threads</h1>",
            '<p class="lede">One question, followed across the whole collection '
            'in the order the texts were written. This is the thing a '
            'chronological arrangement can show and a normal Bible cannot: an '
            'idea being asked, answered, contradicted and answered again over '
            'eight hundred years.</p>',
            '<ul class="thread-list">']
    for t in threads:
        span = t.get("sections") or {}
        meta = "%d passages" % len(t["stops"])
        if span.get("earliest"):
            meta += " · " + (span["earliest"] if span["earliest"] == span["latest"]
                             else "%s to %s" % (span["earliest"], span["latest"]))
        body.append('<li><a href="%s/">%s</a> <span class="muted">%s</span>'
                    '<p class="muted">%s</p></li>'
                    % (e(t["id"]), e(t["title"]), e(meta), e(t["question"])))
    body.append("</ul>")
    body.append('<p><a class="chip" href="../#/ask">Ask your own question</a> '
                '<a class="chip" href="../#/my-threads">My saved Threads</a></p>')
    body.append('<p><a class="chip" href="../#/threads">Open in the reader</a></p>')
    body.append("</div>")

    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Threads — " + SITE,
        "url": url,
        "description": description,
        "inLanguage": "en",
        "isPartOf": {"@type": "WebSite", "name": SITE, "url": BASE + "/"},
    }
    page = "\n".join([
        head("Threads — " + SITE, description, url, 1, ld(schema),
             og_type="website"),
        "<body>",
        topbar(1),
        '<main id="main">',
        "\n".join(body),
        "</main>",
        footer(1, "the list of threads"),
    ])
    write(os.path.join(out_dir, "threads", "index.html"), page)
    return url


def thread_page(manifest, slugs_by_work, t, out_dir):
    """One thread, with the passages really in the HTML.

    Every stop links to the chapter page for the passage it quotes, which is
    what makes this worth crawling rather than a wall of text: the thread is
    a path through the library and the path is made of anchors.
    """
    url = "%s/threads/%s/" % (BASE, t["id"])
    title = t["title"] + " — " + SITE
    description = describe(t["question"])

    body = ['<div class="wrap">',
            '<div class="crumbs"><a href="../../">The Book</a> → '
            '<a href="../">Threads</a></div>',
            "<h1>%s</h1>" % e(t["title"]),
            '<p class="lede">%s</p>' % e(t["question"]),
            '<ol class="thread">']

    for stop in t["stops"]:
        slug = slugs_by_work.get(stop["work"], [])
        where = ("../../read/%s/%s/" % (stop["work"], slug[stop["chapter"]])
                 if stop["chapter"] < len(slug) else "../../read/%s/" % stop["work"])
        body.append('<li class="stop">')
        body.append('<div class="stop-when"><span class="stop-era">%s</span>'
                    '<span class="stop-date">%s</span></div>'
                    % (e(stop["section"] or "＋"), e(stop["dates"])))
        body.append('<div class="stop-card">')
        body.append('<a class="stop-ref" href="%s#v%s">%s · %s</a>'
                    % (e(where), e(stop["verses"][0]["v"]),
                       e(title_case(stop["workTitle"])), e(stop["label"])))
        for v in stop["verses"]:
            body.append('<blockquote class="stop-text">'
                        '<span class="stop-vnum">%s</span> %s</blockquote>'
                        % (e(v["v"]), e(v["t"])))
        body.append('<p class="stop-why">%s</p>' % e(stop["why"]))
        if stop.get("aside"):
            body.append('<p class="stop-aside">%s</p>' % e(stop["aside"]))
        body.append("</div></li>")

    body.append("</ol>")
    body.append('<div class="callout"><p>%s</p></div>' % e(t["closing"]))
    if t.get("sources"):
        body.append('<section class="thread-sources"><h2>Sources and further reading</h2><ul>')
        for source in t["sources"]:
            note = (' — ' + e(source.get("note", ""))) if source.get("note") else ""
            body.append('<li><a href="%s" rel="noopener noreferrer">%s</a>%s</li>'
                        % (e(source["url"]), e(source["title"]), note))
        body.append('</ul></section>')
    body.append('<p class="tiny">The passages above are the text, reproduced '
                'exactly and checked against the same files the reader uses; '
                'every reference is verified when the site is built. The '
                'commentary between them is editorial, written for this '
                'volume.</p>')
    body.append('<p><a class="chip" href="../../#/thread/%s">Open in the '
                'reader</a> <a class="chip" href="../">All the threads</a></p>'
                % e(t["id"]))
    body.append("</div>")

    schema = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": t["title"],
        "url": url,
        "description": description,
        "inLanguage": "en",
        "isPartOf": {"@type": "CollectionPage", "name": "Threads — " + SITE,
                     "url": "%s/threads/" % BASE},
    }
    page = "\n".join([
        head(title, description, url, 2, ld(schema)),
        "<body>",
        topbar(2),
        '<main id="main">',
        "\n".join(body),
        "</main>",
        footer(2, "one thread, as a plain page"),
    ])
    write(os.path.join(out_dir, "threads", t["id"], "index.html"), page)
    return url


def timeline_page(manifest, out_dir):
    """Every work against the critical column, in the order the bars start.

    The reader draws this; a crawler cannot see a canvas of positioned spans
    and neither can a person with the stylesheet off, so the same reordering
    is written out here as a table with the ranges in words. The dates are
    read from the manifest -- the same spans the reader positions its bars
    from -- and formatted by tools/dates.py, which is the function the
    reader's own spanText() is held against by
    tests/python/test_span_agreement.py.
    """
    url = "%s/timeline/" % BASE
    title = "The library on one axis — " + SITE
    description = describe(
        "Every work in The Book against time, in the order the critical "
        "positions start rather than the order tradition files them.")

    rows = []
    undated = []
    for section in manifest["sections"]:
        for w in section["works"]:
            positions = w.get("positions") or {}
            own = (positions.get("span") or {}).get("crit")
            span = own or section.get("span")
            row = {"w": w, "section": section, "span": span,
                   "own": bool(own), "composite": positions.get("composite")}
            (rows if span else undated).append(row)

    rows.sort(key=lambda r: (r["span"]["frm"], r["span"]["to"]))

    body = ['<div class="wrap-wide">',
            crumbs(1, None),
            "<h1>The library on one axis</h1>",
            '<p class="lede">Every work in the volume, against time. A range '
            'is a range and not a date: its width is how much the position it '
            'comes from actually commits to. This page is the critical column, '
            'which is the one that reorders the library; the reader draws both '
            'and lets you switch between them.</p>',
            '<table class="grid timeline-table"><thead><tr>'
            "<th>Work</th><th>When</th><th>Era it is filed under</th>"
            "<th>How it is placed</th></tr></thead><tbody>"]

    for r in rows:
        placed = ("its own dated position" if r["own"]
                  else "the era it is filed under")
        when = e(dates.describe(r["span"]))
        if r["composite"]:
            when += (' <span class="muted">— not one date: %s</span>'
                     % e(r["composite"]))
        body.append("<tr><td><a href=\"../read/%s/\">%s</a></td>"
                    "<td>%s</td><td>%s</td><td>%s</td></tr>"
                    % (e(r["w"]["id"]), e(title_case(r["w"]["title"])), when,
                       e(((r["section"]["roman"] + ". ") if r["section"].get("roman") else "")
                         + title_case(r["section"].get("name")
                                      or r["section"].get("title") or "")),
                       e(placed)))
    body.append("</tbody></table>")

    layered = [r for r in rows if r["composite"]]
    if layered:
        body.append("<h2>%d of these are not one date</h2>" % len(layered))
        body.append('<p class="muted">A range is drawn from one position, and '
                    'some of these books are not one composition. Where a '
                    "work's own critical position says so, it is quoted here. "
                    'This volume keeps such books whole rather than splitting '
                    'them, so saying it is the only warning the arrangement '
                    'can give.</p>')
        body.append("<ul>")
        for r in layered:
            body.append('<li><a href="../read/%s/">%s</a> '
                        '<span class="muted">— %s</span></li>'
                        % (e(r["w"]["id"]), e(title_case(r["w"]["title"])),
                           e(r["composite"])))
        body.append("</ul>")

    if undated:
        body.append("<h2>%d works carry no date under this column</h2>"
                    % len(undated))
        body.append('<p class="muted">Nothing here is a gap in the data. The '
                    'later collections — the Testaments, the Apostolic '
                    'Fathers, the Shepherd — are filed after the numbered eras '
                    'and have no era range to fall back on.</p>')
        body.append("<ul>")
        for r in undated:
            body.append('<li><a href="../read/%s/">%s</a></li>'
                        % (e(r["w"]["id"]), e(title_case(r["w"]["title"]))))
        body.append("</ul>")

    body.append('<p><a class="chip" href="../#/timeline">Open in the reader</a> '
                '<a class="chip" href="../#/method">How the dating was '
                'decided</a></p>')
    timeline_faq_html, timeline_faq_ld = faq_section_and_ld([
        ("How is the chronological timeline arranged?",
         "The timeline places the library's works along a single axis using each work's dated critical position, or the range of the historical era it is filed under, so you can read the texts in the order they were written."),
        ("Why do some books say 'not one date'?",
         "Several ancient books were composed or compiled across more than one period. Where a work's critical position notes multiple layers, this page quotes that warning rather than splitting the book apart."),
        ("Can I switch between chronological, canonical, and story order?",
         "Yes. The switch at the top of the timeline and the Contents page lets you compare written order, traditional canon order, and story order across the whole library."),
    ])
    body.append(timeline_faq_html)
    body.append(moat_links_strip("Unique paths through the library", [
        ("../contents/", "Full contents (3 orders)"),
        ("../places/", "120 Bible places"),
        ("../enoch/", "1, 2 & 3 Enoch"),
        ("../read/the-book-of-the-covenant/", "Book of the Covenant"),
        ("../guide/", "Printable guides ($3)"),
    ]))
    body.append(signup_form("/timeline/"))
    body.append("</div>")

    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "The library on one axis — " + SITE,
        "url": url,
        "description": description,
        "inLanguage": "en",
        "isPartOf": {"@type": "WebSite", "name": SITE, "url": BASE + "/"},
    }
    # The graph and its three-way switch, then the static table folded below.
    _t = next(i for i, x in enumerate(body) if x.startswith("<table"))
    _faq_idx = next(i for i, x in enumerate(body) if x.startswith('<section class="moat-faq"'))
    _static = body[_t:_faq_idx]
    _tail = body[_faq_idx:]
    _h = next(i for i, x in enumerate(body) if x.startswith("<h1")) + 1
    body = (body[:_h] + [plain_views.timeline_views(manifest, title_case)] + body[_h:_t]
            + ['<details class="pv-static"><summary>The same list as a table, '
               'with the dates in words</summary>'] + _static + ["</details>"]
            + _tail)

    page = "\n".join([
        head(title, description, url, 1,
             ld(schema) + "\n" + ld(timeline_faq_ld) + PLAIN_VIEWS_HEAD, og_type="website"),
        "<body>",
        topbar(1),
        '<main id="main">',
        "\n".join(body),
        "</main>",
        footer(1, "the timeline as a plain page"),
    ])
    write(os.path.join(out_dir, "timeline", "index.html"), page)
    return url


def not_found_page(out_dir):
    """Served by Pages from any depth, so its links and its stylesheet are
    absolute -- a relative path here resolves against whatever address was
    mistyped, which is the one place relative paths cannot work."""
    page = """<!DOCTYPE html>
<html lang="en" data-theme="auto">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Not found — {site}</title>
<meta name="robots" content="noindex">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self'; manifest-src 'self'; connect-src 'self' https://archive.org https://*.archive.org; media-src 'self' blob: https://archive.org https://*.archive.org">
<link rel="stylesheet" href="{base}/assets/app.css">
<link rel="icon" href="{base}/assets/favicon.svg" type="image/svg+xml">
<script src="/assets/short-link.js"></script>
</head>
<body>
<main id="main">
<div class="wrap">
  <h1>No page at that address</h1>
  <p class="empty">
    Nothing here answers to that. A chapter may have been renumbered, or the
    link may have been cut short somewhere between here and you.
  </p>
  <p>
    <a class="chip" href="{base}/contents/">Everything in the volume</a>
    <a class="chip" href="{base}/#/search">Search the text</a>
    <a class="chip" href="{base}/timeline/">The timeline</a>
  </p>
</div>
</main>
</body>
</html>
""".format(base=BASE, site=SITE)
    write(os.path.join(out_dir, "404.html"), page)


# ---------------------------------------------------------------- about, contact, privacy, press
#
# Four plain pages that say who is behind the site, how the audio is made,
# what is counted and where to reach it. Everything on them is a fact that can
# be checked in this repository or on the pages linked from them; nothing is
# claimed about a company, an address, staff or awards, because none is
# documented anywhere. The voice is synthetic and the pages say so first.

ORG = "The Book and Me"
# The publisher, by the owner's say-so. A name and nothing else: no address, staff or claims.
PUBLISHER = "OpenPrints"
ORG_ID = BASE + "/#organization"
CHANNELS = [
    ("YouTube", "https://www.youtube.com/@thebookandme"),
    ("Kick", "https://kick.com/jonesproject"),
]
YOUTUBE = CHANNELS[0][1]
REPO = "https://github.com/TheoryofShadows/The-Book"
AUDIO_ITEM = "https://archive.org/details/the-book-read-aloud"
POLICY_DATE = "20 December 2026"

# Who sends the sign-in email. The privacy page names it, so it must be the
# service the deployed worker actually uses (see ACCOUNTS.md).
MAIL_PROVIDER = "Resend"

# The public contact address: Cloudflare Email Routing forwards it to the
# maintainer. Set to None to fall back to the YouTube/GitHub contact text.
CONTACT_EMAIL = "hello@thebookandme.com"

INFO_PAGES = ["about", "contact", "privacy", "press"]


def org_schema():
    node = {
        "@type": "Organization",
        "@id": ORG_ID,
        "name": PUBLISHER,
        "url": BASE + "/",
        "logo": BASE + "/assets/icon-512.png",
        "brand": {"@type": "Brand", "name": ORG, "alternateName": SITE},
        "description": ("A free, searchable library of biblical and related "
                        "ancient texts in the order they were written, read "
                        "aloud by a synthetic voice."),
        "sameAs": [u for _, u in CHANNELS],
    }
    if CONTACT_EMAIL:
        node["email"] = CONTACT_EMAIL
    return node


def website_schema():
    return {
        "@type": "WebSite",
        "@id": BASE + "/#website",
        "name": ORG,
        "alternateName": SITE,
        "url": BASE + "/",
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "publisher": {"@id": ORG_ID},
    }


def _ext(url, text):
    return '<a href="%s" rel="noopener noreferrer">%s</a>' % (e(url), e(text))


def _channel_links():
    return " · ".join(_ext(u, n) for n, u in CHANNELS)


def _info_page(slug, title, description, body, page_type, manifest, extra=""):
    """Write /<slug>/index.html and return its URL."""
    url = "%s/%s/" % (BASE, slug)
    nodes = [{
        "@type": page_type,
        "@id": url + "#page",
        "name": title,
        "url": url,
        "description": description,
        "inLanguage": "en",
        "isPartOf": {"@id": BASE + "/#website"},
        "about": {"@id": ORG_ID},
    }]
    if slug == "about":
        nodes += [org_schema(), website_schema()]
    schema = {"@context": "https://schema.org", "@graph": nodes}
    page = "\n".join([
        head(title, description, url, 1, ld(schema) + extra, og_type="website"),
        "<body>",
        topbar(1),
        '<main id="main">',
        '<div class="wrap">',
        '<div class="crumbs"><a href="../">The Book</a> → <span>%s</span></div>'
        % e(title.split(" — ")[0]),
        body,
        "</div>",
        "</main>",
        footer(1, "an information page about the project", coffee=slug not in ("resources", "support")),
    ])
    write(os.path.join(slug_dir(slug), "index.html"), page)
    return url


_OUT = [None]


def slug_dir(slug):
    return os.path.join(_OUT[0], slug)


def about_page(manifest):
    t = manifest.get("totals") or {}
    works, chapters = t.get("works", 0), t.get("chapters", 0)
    body = """
<h1>About {org}</h1>
<p class="lede">{org} is a free, independent project. It publishes biblical
and related ancient texts in the order scholars believe they were written,
lets you search and read them, and reads them aloud — in a synthetic voice,
not a human one.</p>

<h2>The voice is AI-generated</h2>
<p>Every recorded reading on this site, and on our 24/7 streams, is produced by
a text-to-speech model (<strong>Kokoro</strong>, voice “bm_lewis”). There is no
human narrator. The files that exist are published at the
{ia}, one recording per chapter, with verse timings; the Internet Archive
hosts them, it did not record them. Not every chapter has a file yet. When
you press Listen, the page plays that synthetic reading if one is there, and
your own device’s built-in speech voice if it is not.</p>

<h2>What the library is</h2>
<p>{works:,} works and {chapters:,} chapters of the Jewish, Protestant,
Catholic, Orthodox and Ethiopian canons, with the apocrypha, pseudepigrapha
and Apostolic Fathers, arranged by when each is dated — not by traditional
Bible order. That order is a scholarly reconstruction, not a fact, and the
site says so. The texts are public domain: the World English Bible
(eBible.org) for the canonical books, R. H. Charles’s 1917 Enoch and Jubilees,
and the Ante-Nicene Fathers, among others. Nothing is taken from a modern
copyrighted translation. See the <a href="../press/">credits</a> for the
full list, and the <a href="../#/accuracy">accuracy report</a> for what has
been checked and what has not.</p>

<h2>Where to start</h2>
<p>The <a href="../contents/">contents</a> lists every work by period. The
<a href="../stories/">stories</a> page follows the events in the order they are
told, beginning with creation in <a href="../read/genesis/">Genesis</a>. For a
short text from the wider library, try the
<a href="../read/the-testament-of-benjamin/">Testament of Benjamin</a>, twelve
short chapters. The <a href="../timeline/">timeline</a> and the
<a href="../threads/">threads</a> are two other ways into the same texts.
If you would like something to print, the optional
<a href="../guide/" data-track="guide_click" data-src="about">printable study guides</a>
($2–$3) help keep the library free.</p>

<h2>The livestreams</h2>
<p>The same recordings play around the clock on {channels}. The title of the
stream names the window that is on now: sometimes the order the texts were
written, sometimes the order the story happened. These are pre-rendered
playback, not live performances. Where a platform has a rerun label we use
it. Some replies in stream chat are written by an AI assistant working for
the project. A phone locks the page on this site; the stream is the reading
that keeps going.</p>

<h2>What this is not</h2>
<ul>
<li>It is not medical, mental-health or pastoral advice. Many people listen at
bedtime; we make no claim that it helps with sleep, anxiety or any condition.</li>
<li>It takes no side between the canons: it prints them all and says which is
which.</li>
<li>It has no ads and needs no account. Reading and listening are free; an account is an optional way to keep your place across devices.</li>
</ul>

<h2>Who runs it</h2>
<p>{org} is published by {publisher}, an independent publisher. The code is open source (MIT licence) and
public at {repo}; the texts are public domain and the reference data carries
its own credits on the <a href="../press/">credits page</a>. See
<a href="../contact/">Contact</a> to get in touch and
<a href="../privacy/">Privacy</a> for what is and is not collected.</p>
""".format(org=e(ORG), publisher=e(PUBLISHER), works=works, chapters=chapters,
           ia=_ext(AUDIO_ITEM, "Internet Archive"),
           channels=_channel_links(), repo=_ext(REPO, "GitHub"))
    return _info_page(
        "about", "About — " + ORG,
        "The Book and Me is a free, independent library of biblical and related "
        "ancient texts in the order they were written, read aloud by a "
        "synthetic (AI) voice.", body, "AboutPage", manifest)


def contact_page(manifest):
    if CONTACT_EMAIL:
        # email_off: Cloudflare's Email Obfuscation would otherwise rewrite this
        # into /cdn-cgi/l/email-protection, a link that 404s without JavaScript.
        mail = ('<li><strong>Email:</strong> <!--email_off--><a href="mailto:{m}">{m}</a><!--/email_off--></li>'
                .format(m=e(CONTACT_EMAIL)))
    else:
        mail = ""
    body = """
<h1>Contact</h1>
<p class="lede">How to reach {org}. It is a small independent project, so
replies can take a few days.</p>
<ul>
{mail}
<li><strong>YouTube:</strong> {yt}. Comment on a video or in the live chat.</li>
<li><strong>Kick:</strong> {kick} — stream chat.</li>
<li><strong>Corrections to a text or a date:</strong> open an issue on
{repo}. Say the work, the chapter and what is wrong; the accuracy report
explains how checks are done.</li>
</ul>
<p class="muted">We will never ask for a password, payment or personal
details by message. See <a href="../privacy/">Privacy</a>.</p>
""".format(org=e(ORG), mail=mail, yt=_ext(YOUTUBE, "The Book and Me on YouTube"),
           kick=_ext(CHANNELS[1][1], "kick.com/jonesproject"),
           repo=_ext(REPO + "/issues", "the project’s GitHub issues"))
    return _info_page(
        "contact", "Contact — " + ORG,
        "How to reach The Book and Me: the YouTube channel, stream chat, "
        "and GitHub issues for corrections.", body, "ContactPage", manifest)


def privacy_page(manifest):
    reach = ("through the contact address on the <a href=\"../contact/\">Contact</a> page"
             if CONTACT_EMAIL else
             "through the channels on the <a href=\"../contact/\">Contact</a> page")
    mail_note = (
        "<li><strong>Email.</strong> If you write to us, we keep your message "
        "and address only to reply and to fix what you reported. They are not "
        "shared or sold.</li>" if CONTACT_EMAIL else
        "<li><strong>Messages.</strong> If you contact us through YouTube, "
        "Kick or GitHub, that platform’s own privacy policy applies to "
        "the message.</li>")
    body = """
<h1>Privacy</h1>
<p class="lede">Short version: accounts are optional and off by default, so
nothing you save leaves your device unless you choose to sign in. No ads, no
sale of personal data, and no cookies unless you sign in or Google Analytics and
Microsoft Clarity set their own. Last updated
{date}.</p>

<h2>What this site counts</h2>
<p>We use <strong>Cloudflare Web Analytics</strong> to count visits: which pages
are read and roughly where visitors come from. Cloudflare describes it as
cookie-less and says it does not use client-side storage or fingerprinting to
build a profile of a person. We use the totals to see which texts are read; we
do not look at individuals and we do not sell or share the data. Cloudflare
also serves the site and, like any host, handles the technical details of a
request (such as the IP address) to deliver pages and block abuse, under its
<a href="https://www.cloudflare.com/privacypolicy/" rel="noopener noreferrer">own
privacy policy</a>.</p>
<p>We also use <strong>Google Analytics</strong> to see how the site is
found and read. Google Analytics sets cookies (such as <code>_ga</code>) in your
browser and receives standard details of the visit, such as the page, the
referring site, and approximate location. We do not use it for ads, and we do
not sell or share the data. Google handles it under its
<a href="https://policies.google.com/privacy" rel="noopener noreferrer">own
privacy policy</a>.</p>
<p>We also use <strong>Microsoft Clarity</strong> to see how people read and
move through pages, for example where they click and how far they scroll.
Clarity sets cookies (such as <code>_clck</code> and <code>_clsk</code>) in your
browser and receives standard details of the visit, such as the page, the
referring site, device type, and approximate location. We do not use it for
ads, and we do not sell or share the data. Microsoft handles it under its
<a href="https://privacy.microsoft.com/privacystatement" rel="noopener noreferrer">own
privacy statement</a>.</p>
<p>This site also counts a few kinds of click on its own server: a link to the
guide, a press of a buy button, a choice on the home page’s “Explore the free
library” list, a link to the support page, and a choice of a support option.
Each adds one to a daily total for the page or choice it came from, and so does
each new sign-up for the weekly chapter email (counted by the page the form was
on). Nothing about the person is sent or kept: no cookie, no identifier, no IP
address.</p>

<h2>What stays on your device</h2>
<p>The reader remembers your theme, reading position, saved verses, private
question Threads and their notes, and any diary notes in your browser’s local storage, and keeps an offline copy of
pages through a service worker. Unless you sign in (next section), this data
is on your device only; the site has no server that receives it, and clearing
your browser’s site data removes it.</p>

<h2 id="accounts">Optional accounts</h2>
<p>You never need an account. If you want your saved verses and notes on more
than one device you can sign in with your email address. There is no password:
we email you a one-time link that works once and expires in 15 minutes.</p>
<p><strong>What is stored on our server if you sign in:</strong></p>
<ul>
<li>your email address;</li>
<li>the things you chose to keep: saved verses (with the verse text and
reference), your notes on them, your
diary entries, your reading position, and
a few settings (theme, text size, listening speed and pace and similar);</li>
<li>a hash of your current sign-in session on each device, and, for a short
time, a hash of an unused sign-in link;</li>
<li>abuse-limit counters keyed by a hash of your address and connection, not
the address itself, kept for at most two days.</li>
</ul>
<p><strong>What is not stored:</strong> any password (none exists), your search
history, which chapters you read or listen to, or any profile of you. Signing
in does not change how the Cloudflare visit counter above works.</p>
<p><strong>Cookie.</strong> Signing in sets one cookie, <code>tbm_session</code>. It
is HttpOnly, sent only to this site’s sign-in and sync addresses, and lasts 30
days (renewed when you use it). Signing out removes it. Nobody who has not
signed in is given a cookie.</p>
<p><strong>Who handles it.</strong> The data is held in a Cloudflare D1 database in
our Cloudflare account. The sign-in email is sent through {mail_provider}, which
therefore sees your address and the message. We do not sell or share the data,
and we do not use it for advertising.</p>
<p><strong>Keeping it, taking it, deleting it.</strong> Your data is kept until you
delete it. On the <a href="../#/account">Account page</a> you can download
everything held for you, sign out, or choose <em>Delete my account and data</em>,
which immediately and permanently removes your email address, your items and
all your sessions from our database. Items you delete yourself are kept as
small deletion markers, without their content, for up to 90 days so your other
devices learn of the deletion, and then removed. Copies already in your own
browsers are not touched and remain yours. Cloudflare’s database platform keeps
point-in-time recovery history for a short period (up to 30 days), so deleted
data can persist there until it ages out. If you cannot use the page, write to
us and we will delete it by hand. We do not currently delete inactive accounts
automatically.</p>

<h2 id="weekly">A new chapter every week</h2>
<p>The Enoch pages have a small form, <em>A new chapter every week</em>. If you
fill it in, we keep your email address, the date you signed up and the page you
signed up from, in the same Cloudflare D1 database as the accounts, and use the
address only to send that weekly chapter: one email each Sunday morning (US
Eastern time), with the next chapter of the Enoch reading plan, starting at
1 Enoch 1. We also keep which chapter you are up to and when the last one was
sent. The emails go out through Resend, which therefore handles your address.
Nothing else is asked for and no cookie is set. Every email has a one-click
unsubscribe link; using it deletes your address and your place in the plan
straight away. You can also write to us and we will remove it by hand.</p>

<h2 id="guide">The map guide</h2>
<p>If you buy the <a href="../guide/">Bible Geography Map Guide</a>, the payment
is taken by Stripe on its own checkout page, as below. We keep a record of the
sale (the amount, the date and Stripe’s reference for it) so the download page
can check that the guide was paid for. Stripe passes us your email address
once, and we use it only to send you the download link; it is not stored.</p>

<h2 id="support">Support payments</h2>
<p>If you choose to contribute on the <a href="../support/">Support</a> page,
the payment is taken by <strong>Stripe</strong> on its own checkout page. Your
card details go to Stripe and never reach this site. Stripe shares with us what
it needs to record the payment: your name, email address, billing country, the
amount and, for monthly support, the subscription. We use that only to keep
the accounts, answer you and cancel or refund on request. It is not shared or
sold. Stripe handles the payment under its
<a href="https://stripe.com/privacy" rel="noopener noreferrer">own privacy
policy</a>. Choosing an option passes through a short page on this site so the
cookie-less visit counter can count how often each option is picked; it sets
nothing on your device.</p>

<h2>Other services your browser contacts</h2>
<ul>
<li><strong>Internet Archive</strong> (archive.org) — when you play the recorded
reading, your browser fetches the audio from there, so it sees your IP address
and the file requested, under <a href="https://archive.org/about/terms.php"
rel="noopener noreferrer">its terms</a>.</li>
<li><strong>Kick</strong> — the front page checks whether our Kick stream is
live by asking kick.com. That request carries no cookies from us, but Kick sees
your IP address.</li>
<li><strong>Links out</strong> — YouTube, Kick, GitHub and Stripe. Once you follow a
link, that site’s policy applies.</li>
</ul>

<h2>What we do not do</h2>
<ul>
<li>No required accounts and no advertising; no email from us unless you sign up for the weekly chapter; no sign-up wall.</li>
<li>No selling or renting of personal data, and no data brokers.</li>
<li>No health, location or other sensitive data is asked for or collected.</li>
</ul>
{mail}
<p>Questions about any of this? Ask {reach}. If this page ever stops matching
how the site works, that is a bug we want to hear about.</p>
""".format(date=POLICY_DATE, mail="<ul>%s</ul>" % mail_note, reach=reach,
           mail_provider=e(MAIL_PROVIDER))
    return _info_page(
        "privacy", "Privacy — " + ORG,
        "Optional accounts, no ads, no sale of personal data. The Book and Me "
        "counts visits with cookie-less Cloudflare Web Analytics; reader data "
        "stays on your device unless you choose to sign in.", body, "WebPage", manifest)


def press_page(manifest):
    t = manifest.get("totals") or {}
    works, chapters = t.get("works", 0), t.get("chapters", 0)
    assets = [
        ("Mark (SVG)", "../assets/logo.svg"),
        ("Wordmark lockup (SVG)", "../assets/lockup.svg"),
        ("Icon, 512 px (PNG)", "../assets/icon-512.png"),
        ("Channel avatar, 800 px (PNG)", "../assets/press/the-book-and-me-avatar.png"),
        ("Channel banner, 2560 × 1440 (JPG)", "../assets/press/the-book-and-me-banner.jpg"),
    ]
    asset_li = "\n".join('<li><a href="%s">%s</a></li>' % (e(h), e(n)) for n, h in assets)
    short = ("%s is a free, independent library of %d biblical and related "
             "ancient texts, arranged in the order scholars believe they were "
             "written and read aloud by a synthetic (AI) voice. The texts are "
             "public domain. thebookandme.com" % (ORG, works))
    contact = ("Email <!--email_off-->%s<!--/email_off-->, or " % CONTACT_EMAIL) if CONTACT_EMAIL else ""
    body = """
<h1>Press and credits</h1>
<p class="lede">Facts, a short description and logo files for anyone writing
about {org}. Everything here can be checked on the site.</p>

<h2>Quick facts</h2>
<ul>
<li><strong>Name:</strong> {org} (the reader is titled “The Book”)</li>
<li><strong>Publisher:</strong> {publisher}</li>
<li><strong>What it is:</strong> A free, searchable reader and 24/7 read-aloud stream of
{works:,} biblical and related ancient texts ({chapters:,} chapters), ordered by
date of composition rather than by traditional Bible order.</li>
<li><strong>Voice:</strong> <strong>AI-generated.</strong> Kokoro text-to-speech, voice
“bm_lewis”. No human narrator. Audio is hosted by the {ia}.</li>
<li><strong>Streams:</strong> Pre-rendered playback on {channels}.</li>
<li><strong>Cost:</strong> Free to read and listen. No account needed, no ads.</li>
<li><strong>Website:</strong> <a href="{base}/">thebookandme.com</a></li>
<li><strong>Source:</strong> Code under the MIT licence at {repo}.</li>
</ul>

<h2>Short description</h2>
<p>{short}</p>

<h2>Logos and images</h2>
<p>Provided for press and review use. Please do not imply endorsement.</p>
<p><img src="../assets/press/the-book-and-me-avatar.png" alt="The Book and Me logo: an open book with a flame, cream on plum" width="160" height="160"></p>
<ul>
{assets}
</ul>

<h2>Texts, data and audio credits</h2>
<ul>
<li><strong>World English Bible with Deuterocanon</strong> (eBible.org), dedicated
to the public domain: the canonical Old and New Testaments and the deuterocanon.</li>
<li><strong>R. H. Charles</strong> (1917, Enoch and Jubilees), the
<strong>Ante-Nicene Fathers</strong> (1870 and 1885), and the other editions named
on each work’s page: public domain by age. The full list of editions is in the
<a href="{repo_url}#sources">project README</a>.</li>
<li><strong>Word definitions:</strong> Easton’s Bible Dictionary (1897, public
domain) in a parse by NEUU, CC BY 4.0.</li>
<li><strong>Place coordinates:</strong> OpenBible.info Bible Geocoding, CC BY 4.0,
with parts derived from OpenStreetMap contributors (ODbL). Land outlines: Natural
Earth, public domain.</li>
<li><strong>Voice:</strong> Kokoro text-to-speech model, rendered by this project;
the resulting audio is published at the {ia} with a CC0 dedication.</li>
</ul>
<p>The <a href="../#/accuracy">accuracy report</a> sets out what was checked
against the sources, what was corrected and what is still missing.</p>

<h2>Press contact</h2>
<p>{contact}see <a href="../contact/">Contact</a>. For how the site handles
data, see <a href="../privacy/">Privacy</a>.</p>
""".format(org=e(ORG), publisher=e(PUBLISHER), works=works, chapters=chapters, base=BASE,
           ia=_ext(AUDIO_ITEM, "Internet Archive"), channels=_channel_links(),
           repo=_ext(REPO, "GitHub"), repo_url=e(REPO), short=e(short),
           assets=asset_li, contact=contact)
    return _info_page(
        "press", "Press and credits — " + ORG,
        "Facts, a short description, logo files and source credits for The "
        "Book and Me, a free library of ancient texts read aloud by a "
        "synthetic (AI) voice.", body, "WebPage", manifest)


def info_pages(manifest, out_dir):
    _OUT[0] = out_dir
    return [about_page(manifest), contact_page(manifest),
            privacy_page(manifest), press_page(manifest)]


# ---------------------------------------------------------------- Bible study resources
#
# /resources/: free ways into the library, the places the Then and Now Shorts
# map (each linked to a chapter that names it), and the two streaming channels.
# The Bible Geography Map Guide is described and linked to its own page,
# /guide/, which carries the price and the buy button. One thing is a
# placeholder on purpose:
#   * book and software recommendations: AFFILIATE_LINKS is empty, so that
#     section is not written at all. When an affiliate programme has approved
#     the site, add (label, url, note) rows below and the section and its
#     disclosure appear. Nothing here may carry an affiliate link before then.

RESOURCES = "resources"
# (part, [(place, work id, chapter, reference)]) -- the places of the Then and
# Now Shorts, in the order the story meets them. The chapter named is one
# where the place is named, and the build refuses a chapter that does not exist.
RESOURCE_PLACES = [
    ("Beginnings and the patriarchs", [
        ("Mount Ararat", "genesis", 8, "Genesis 8:4"),
        ("Babylon", "genesis", 11, "Genesis 11:9"),
        ("Haran", "genesis", 12, "Genesis 12:4"),
        ("Shechem", "genesis", 12, "Genesis 12:6"),
        ("Beersheba", "genesis", 21, "Genesis 21:31"),
    ]),
    ("Judges, kings and prophets", [
        ("Bethel", "genesis", 28, "Genesis 28:19"),
        ("Shiloh", "joshua", 18, "Joshua 18:1"),
        ("Megiddo", "revelation", 16, "Revelation 16:16"),
        ("Mount Carmel", "1-kings", 18, "1 Kings 18:20"),
    ]),
    ("The Gospels", [
        ("Bethlehem", "matthew", 2, "Matthew 2:1"),
        ("Nazareth", "luke", 4, "Luke 4:16"),
        ("Sea of Galilee", "mark", 1, "Mark 1:16"),
        ("Bethsaida", "john", 1, "John 1:44"),
        ("Jerusalem", "2-samuel", 5, "2 Samuel 5:7"),
    ]),
    ("Paul's journeys", [
        ("Damascus", "acts", 9, "Acts 9:3"),
        ("Tarsus", "acts", 21, "Acts 21:39"),
        ("Antioch", "acts", 11, "Acts 11:26"),
        ("Philippi", "acts", 16, "Acts 16:12"),
        ("Athens", "acts", 17, "Acts 17:16"),
        ("Corinth", "acts", 18, "Acts 18:1"),
        ("Ephesus", "acts", 19, "Acts 19:1"),
        ("Rome", "acts", 28, "Acts 28:16"),
    ]),
    ("Revelation and the churches of Asia", [
        ("Patmos", "revelation", 1, "Revelation 1:9"),
        ("Pergamum", "revelation", 2, "Revelation 2:12"),
        ("Thyatira", "revelation", 2, "Revelation 2:18"),
        ("Laodicea", "revelation", 3, "Revelation 3:14"),
    ]),
]

# Book and software recommendations. EMPTY until an affiliate programme has
# approved this site; rows are (label, https url, one-line note). While it is
# empty the section is not written, and neither is the disclosure.
AFFILIATE_LINKS = []
AFFILIATE_DISCLOSURE = ("Some links in this section are affiliate links. If you buy "
                        "through one, The Book and Me may earn a small commission at "
                        "no extra cost to you. Nothing in the library depends on it: "
                        "the texts stay free to read and listen to.")

RESOURCES_STYLE = """<style>
  .resources-page { max-width: 44rem; }
  .resources-page h1 { font-family: var(--serif); letter-spacing: .04em; font-size: 1.7rem; line-height: 1.2; margin: .6rem 0 .5rem; }
  .resources-page h2 { font-family: var(--serif); color: var(--rubric); font-size: 1.2rem; margin: 1.8rem 0 .5rem; }
  .resources-page h3 { font-family: var(--serif); font-size: 1rem; margin: 1.1rem 0 .3rem; }
  .res-list { margin: 0; padding-left: 1.2rem; }
  .res-list li { margin: .35rem 0; }
  .res-places { list-style: none; margin: 0; padding: 0; columns: 2 15rem; column-gap: 1.5rem; }
  .res-places li { margin: .2rem 0; break-inside: avoid; }
  .res-soon { border: 1px solid var(--rule); border-radius: 1rem; background: var(--raised); padding: .85rem 1rem; margin-top: .6rem; }
  .res-soon strong { font-family: var(--serif); font-weight: 600; }
</style>"""


def _resource_place_links(manifest, out_dir):
    """The place lists as HTML, each chapter checked against the manifest."""
    works = {w["id"]: w for sec in manifest["sections"] for w in sec["works"]}
    cache = {}
    blocks = []
    for part, places in RESOURCE_PLACES:
        items = []
        for name, wid, ch, ref in places:
            meta = works.get(wid)
            if meta is None:
                raise SystemExit("resources: no work %s in the manifest" % wid)
            if wid not in cache:
                with open(os.path.join(out_dir, "data", "works", wid + ".json"),
                          encoding="utf-8") as fh:
                    chapters = json.load(fh).get("chapters") or []
                cache[wid] = (chapters, chapter_slugs(meta, chapters))
            chapters, slugs = cache[wid]
            idx = [i for i, c in enumerate(chapters) if c.get("n") == ch]
            if len(idx) != 1:
                raise SystemExit("resources: %s has no single chapter %d" % (wid, ch))
            items.append('<li><a href="../read/%s/%s/">%s</a> <span class="muted">· %s</span></li>'
                         % (e(wid), e(slugs[idx[0]]), e(name), e(ref)))
        blocks.append("<h3>%s</h3>\n<ul class=\"res-places\">\n%s\n</ul>"
                      % (e(part), "\n".join(items)))
    return "\n".join(blocks)


def affiliate_block(links=None):
    """The recommendations section and its disclosure, or "" while there are none."""
    links = AFFILIATE_LINKS if links is None else links
    if not links:
        return ""
    rows = "\n".join('<li><a href="%s" rel="sponsored noopener noreferrer">%s</a> — %s</li>'
                     % (e(url), e(label), e(note)) for label, url, note in links)
    return ('<h2 id="recommended">Books and software we recommend</h2>\n'
            '<p class="muted"><strong>Disclosure:</strong> %s</p>\n'
            '<ul class="res-list">\n%s\n</ul>' % (e(AFFILIATE_DISCLOSURE), rows))


def resources_page(manifest, out_dir):
    """/resources/ -- returns its URL."""
    _OUT[0] = out_dir
    body = """
<h1>Bible study resources</h1>
<p class="lede">Free ways into the texts, the places they name, and the
channels that read them aloud. The library has no ads and no paywalls, and it
stays that way.</p>

<h2 id="read">Read and listen, free</h2>
<ul class="res-list">
<li><a href="../contents/">Contents</a> — every work in the library, by period.</li>
<li><a href="../stories/">Stories</a> — the events in the order they are told, beginning with Genesis 1.</li>
<li><a href="../enoch-reading-plan/">Enoch reading plan</a> — every chapter of 1, 2 and 3 Enoch, in order, one link each.</li>
<li><a href="../timeline/">Timeline</a> — every work in the library, laid out against time.</li>
<li><a href="../threads/">Threads</a> — one question at a time, followed across the whole collection.</li>
<li><a href="../#/search">Search</a> — find a word or a phrase across the whole library.</li>
</ul>

<h2 id="places">Bible places, in the text</h2>
<p>These are the places we map in our “Then and Now” videos. Each link opens a
free chapter where the place is named.</p>
{places}

<h2 id="watch">Watch and listen</h2>
<p>The same recordings play around the clock, and the YouTube channel also posts
short “Then and Now” videos about Bible places. {channels}</p>

<h2 id="map-guide">Bible Geography Map Guide</h2>
<div class="res-soon">
<p>A printable guide to 32 of these places, with a satellite map, the key
verses and a short “then and now” note for each, a map of Paul’s journeys,
and a link back to the free reading. <a href="../guide/">See what is inside</a>.</p>
</div>
{affiliate}
<p class="muted">The library itself is free for everyone, forever. If it helps
you, you can <a href="../support/">keep it going</a>.</p>
""".format(places=_resource_place_links(manifest, out_dir),
           channels=_channel_links(), affiliate=affiliate_block())
    return _info_page(
        RESOURCES, "Bible study resources — " + ORG,
        "Free ways into the library: reading plans, the Bible places we map, and "
        "the channels that read it aloud.", body, "CollectionPage", manifest,
        extra=RESOURCES_STYLE)


# ---------------------------------------------------------------- Map guide

# /guide/ sells the Bible Geography Map Guide, a $3 PDF, through its own
# Stripe Payment Link (metadata project=thebookandme-guide). Stripe sends the
# buyer to /guide/download/, which asks the Worker whether that checkout was
# recorded by a signed webhook and then offers the file. The PDF is not in
# this repository; tools/deploy_cloudflare.py stages it at deploy time.
GUIDE = "guide"
GUIDE_LINK = "https://buy.stripe.com/fZuaEW6jjcusdOGahf5c40C"
ENOCH_LINK = "https://buy.stripe.com/9B68wOePPgKI11Uexv5c40D"
ENOCH_PAGES = 8
DEAD_PAGES = 9
DEAD_PRICE = 3
WORSHIP_PAGES = 12
WORSHIP_PRICE = 2
GUIDE_PRICE = 3
GUIDE_PAGES = 39
GUIDE_PARTS = [
    ("Beginnings and the Patriarchs", ["Mount Ararat", "Babylon", "Haran", "Shechem", "Beersheba", "Bethel"]),
    ("Judges, Kings and Prophets", ["Shiloh", "Gaza", "Samaria", "Mount Carmel", "Megiddo"]),
    ("The Gospels", ["Bethlehem", "Nazareth", "Cana", "Sea of Galilee", "Bethsaida", "Sidon", "Jerusalem"]),
    ("Paul’s journeys", ["Damascus", "Tarsus", "Antioch", "Iconium", "Philippi", "Thessalonica",
                         "Athens", "Corinth", "Ephesus", "Rome"]),
    ("Revelation and the churches of Asia", ["Patmos", "Pergamum", "Thyatira", "Laodicea"]),
]

# Guide names that the place data spells another way, compared after
# _norm_place. Only real alternative names of the same place belong here.
GUIDE_ALIASES = {
    "mountararat": ["Ararat"],
    "seaofgalilee": ["Sea of Tiberias", "Sea of Chinnereth"],
}

GUIDE_STYLE = """<style>
  .guide-page { max-width: 46rem; }
  .guide-page h1 { font-family: var(--serif); letter-spacing: .04em; font-size: 1.8rem; line-height: 1.2; margin: .6rem 0 .5rem; }
  .guide-page h2 { font-family: var(--serif); color: var(--rubric); font-size: 1.2rem; margin: 1.8rem 0 .5rem; }
  .guide-buy { border: 1px solid var(--rule); border-radius: 1rem; background: var(--raised); padding: 1rem 1.1rem; display: flex; align-items: center; justify-content: space-between; gap: .8rem; flex-wrap: wrap; margin: 1.2rem 0; }
  .guide-buy strong { font-family: var(--serif); font-size: 1.25rem; }
  .guide-buy .muted { display: block; font-size: .9rem; }
  .give { display: inline-flex; align-items: center; justify-content: center; min-height: 2.75rem; min-width: 9rem; padding: .45rem 1.2rem; border-radius: 999px; background: var(--accent); border: 1px solid var(--accent); color: var(--paper); font: inherit; font-weight: 600; text-decoration: none; }
  .give:hover, .give:focus-visible { filter: brightness(1.1); }
  form.guide-go { display: inline; margin: 0; }
  form.guide-go button.give { cursor: pointer; }
  .guide-hero-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 1rem; margin: 1.2rem 0 1.8rem; }
  .guide-hero-card { border: 1px solid var(--rule); border-radius: 1rem; background: var(--raised); padding: 1rem; display: flex; flex-direction: column; gap: .65rem; }
  .guide-hero-top { display: flex; gap: .85rem; align-items: flex-start; }
  .guide-hero-top img { width: 78px; flex: 0 0 78px; height: auto; border-radius: .45rem; border: 1px solid var(--rule); display: block; }
  .guide-hero-meta { min-width: 0; flex: 1 1 auto; }
  .guide-hero-eyebrow { margin: 0 0 .15rem; font-size: .72rem; letter-spacing: .09em; text-transform: uppercase; font-weight: 700; color: var(--rubric); }
  .guide-hero-card h2 { margin: 0 0 .25rem; font-family: var(--serif); font-size: 1.12rem; line-height: 1.28; }
  .guide-hero-card p { margin: 0; font-size: .9rem; color: var(--ink-soft); line-height: 1.45; }
  .guide-hero-actions { display: flex; flex-wrap: wrap; gap: .5rem .8rem; align-items: center; margin-top: auto; padding-top: .25rem; }
  .guide-shots { display: grid; grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr)); gap: .8rem; margin: 1rem 0; }
  .guide-shots figure { margin: 0; }
  .guide-shots img { width: 100%; height: auto; border: 1px solid var(--rule); border-radius: .5rem; display: block; }
  .guide-shots figcaption { color: var(--ink-soft); font-size: .85rem; margin-top: .3rem; }
  .guide-page ul { padding-left: 1.2rem; }
  .guide-page dt { font-weight: 600; margin-top: .9rem; }
  .guide-page dd { margin: .2rem 0 0; color: var(--ink-soft); }
  .guide-places li { margin: .25rem 0; }
  .secure { color: var(--ink-faint); font-size: .9rem; }
  .guide-pastors { border-top: 1px solid var(--rule); margin-top: 2.2rem; padding-top: 1.2rem; }
  .guide-pastors > .guide-hero-eyebrow { margin: 0 0 .6rem; }
  .guide-pastor-card { margin: 0 0 1rem; }
  .guide-pastor-card .guide-hero-top img { width: 110px; flex-basis: 110px; }
  .guide-pastor-card h2 { font-size: 1.35rem; }
  .guide-pastors h3 { font-family: var(--serif); font-size: 1.02rem; margin: 1.2rem 0 .3rem; }
  .guide-pastors p { line-height: 1.55; }
</style>"""


def guide_go(which, ref):
    """The site's own checkout hop for a $3 guide ("map" or "enoch"). The Worker
    opens a Stripe Checkout Session whose cancel/back returns to /guide/, and
    passes ref on as client_reference_id. Root-relative, so it works from any
    folder depth. Buy buttons no longer link here with GET: a plain GET opens
    no Checkout Session (see guide_buy_form)."""
    from urllib.parse import quote
    return "/guide/go/%s?ref=%s" % (which, quote(str(ref), safe="-_"))



def guide_buy_form(which, ref, label, cls, src):
    """A $3 guide buy button as a small form that POSTs to /guide/go/<which>.

    A press is a real click, and only that POST makes the Worker open a Stripe
    Checkout Session. A plain GET of /guide/go/<which> (a crawler, a link
    checker, a prefetch) opens none, so scrapers that follow links no longer
    leave unpaid sessions behind. Works without JavaScript. ref travels as a
    hidden field and is passed on as client_reference_id."""
    from urllib.parse import quote
    return ('<form class="guide-go" method="post" action="/guide/go/%s">'
            '<input type="hidden" name="ref" value="%s">'
            '<button type="submit" class="%s" data-track="buy_click" data-src="%s">%s</button>'
            '</form>' % (which, e(quote(str(ref), safe="-_")), cls, e(src), label))


def guide_pages(manifest, out_dir, link=None):
    """/guide/ (in the sitemap) and /guide/download/ (noindex). Returns the
    guide page's URL."""
    _OUT[0] = out_dir
    link = GUIDE_LINK if link is None else link
    if not _STRIPE_LINK.match(link):
        raise SystemExit("guide: %r is not a Stripe Payment Link" % link)
    count = sum(len(names) for _, names in GUIDE_PARTS)
    places = "\n".join(
        '<li><strong>%s:</strong> %s</li>' % (e(part), e(", ".join(names)))
        for part, names in GUIDE_PARTS)
    buy = """<div class="guide-buy">
<div><strong>${price}</strong> <span class="muted">Instant PDF download · {pages} pages · Keeps the whole library free &amp; ad-free.</span></div>
{buy_map}
</div>""".format(price=GUIDE_PRICE, pages=GUIDE_PAGES,
                buy_map=guide_buy_form("map", "guide-page", "Buy the Map Guide", "give", "guide-page"))
    enoch_buy = """<div class="guide-buy">
<div><strong>${price}</strong> <span class="muted">Instant PDF download · {pages} pages · Keeps the whole library free &amp; ad-free.</span></div>
{buy_enoch}
</div>""".format(price=GUIDE_PRICE, pages=ENOCH_PAGES,
                   buy_enoch=guide_buy_form("enoch", "guide-page-enoch", "Buy the Enoch Companion", "give", "guide-page-enoch"))
    dead_buy = """<div class="guide-buy">
<div><strong>${price}</strong> <span class="muted">Instant PDF download · {pages} pages · Keeps the whole library free &amp; ad-free.</span></div>
{buy_dead}
</div>""".format(price=DEAD_PRICE, pages=DEAD_PAGES,
                  buy_dead=guide_buy_form("dead", "guide-page-dead", "Buy Where Do the Dead Go?", "give", "guide-page-dead"))
    worship_buy = """<div class="guide-buy">
<div><strong>${price}</strong> <span class="muted">Early adopter packet · Instant PDF download · {pages} pages · Ready for immediate use.</span></div>
{buy_worship}
</div>""".format(price=WORSHIP_PRICE, pages=WORSHIP_PAGES,
                    buy_worship=guide_buy_form("worship", "guide-page-worship", "Buy They hated the worship ($%d)" % WORSHIP_PRICE, "give", "guide-page-worship"))
    hero = """<div class="guide-hero-grid">
<div class="guide-hero-card">
<div class="guide-hero-top">
<img src="../assets/guide/cover.jpg" width="760" height="984" alt="Cover of the Bible Geography Map Guide PDF" fetchpriority="high">
<div class="guide-hero-meta">
<p class="guide-hero-eyebrow">${price} · {pages} pages · {count} satellite maps</p>
<h2>Bible Geography Map Guide</h2>
<p>Real Copernicus Sentinel-2 satellite imagery, key verses, then-and-now notes, Paul’s journeys, and a printable checklist.</p>
</div></div>
<div class="guide-hero-actions">
{map_buy}
<a href="#inside">See sample pages ↓</a>
</div></div>
<div class="guide-hero-card">
<div class="guide-hero-top">
<img src="../assets/guide/enoch-cover.jpg" width="760" height="984" alt="Cover of The Book of Enoch Study and Timeline Companion PDF">
<div class="guide-hero-meta">
<p class="guide-hero-eyebrow">${price} · {enoch_pages} pages · 30-day plan</p>
<h2>Book of Enoch Companion</h2>
<p>All five parts of 1 Enoch, when each was written, Jude 14–15 &amp; Genesis 6 side by side, and a 30-day reading plan.</p>
</div></div>
<div class="guide-hero-actions">
{enoch_buy_btn}
<a href="#enoch-companion">See sample pages ↓</a>
</div></div>
<div class="guide-hero-card">
<div class="guide-hero-top">
<img src="../assets/guide/dead-cover.jpg" width="760" height="984" alt="Cover of the Where Do the Dead Go? chronological study packet PDF">
<div class="guide-hero-meta">
<p class="guide-hero-eyebrow">${dead_price} · {dead_pages} pages · chronological study packet</p>
<h2>Where Do the Dead Go?</h2>
<p>Ten stops in composition order, with a timeline, a southern Babylonia map, the Al-Yahudu and Qumran anchors, and reflection questions.</p>
</div></div>
<div class="guide-hero-actions">
{dead_buy_btn}
<a href="#where-do-the-dead-go">See sample pages ↓</a>
</div></div>
</div>""".format(
        price=GUIDE_PRICE, pages=GUIDE_PAGES, count=count, enoch_pages=ENOCH_PAGES,
        map_buy=guide_buy_form("map", "guide-page", "Buy Map Guide ($%d)" % GUIDE_PRICE, "give", "guide-hero-map"),
        enoch_buy_btn=guide_buy_form("enoch", "guide-page-enoch", "Buy Enoch Companion ($%d)" % GUIDE_PRICE, "give", "guide-hero-enoch"),
        dead_price=DEAD_PRICE, dead_pages=DEAD_PAGES,
        dead_buy_btn=guide_buy_form("dead", "guide-page-dead", "Buy Where Do the Dead Go? ($%d)" % DEAD_PRICE, "give", "guide-hero-dead"),
    )
    guide_faq_html, guide_faq_ld = faq_section_and_ld([
        ("What is inside the Bible Geography Map Guide?",
         "It is a 39-page printable PDF covering 32 Bible places from Genesis to Revelation, each with real Copernicus Sentinel-2 satellite imagery, key verses from the World English Bible, what happened there, then-and-now notes, Paul's journeys route map, and a printable checklist."),
        ("What is inside The Book of Enoch Study & Timeline Companion?",
         "It is an 8-page printable PDF laying out the five parts of 1 Enoch, a dating timeline for each part, Jude 14-15 beside 1 Enoch 1:9, Genesis 6 beside 1 Enoch 6 and Jubilees 5 with Mount Hermon, a 30-day reading plan, and study questions."),
        ("What is inside Where Do the Dead Go?",
         "It is a 9-page printable chronological study packet that follows ten stops in the library's composition order, from Ezekiel 37 to Revelation 21. It has a timeline, a southern Babylonia map, the Al-Yahudu and Qumran anchors, and a reflection question at each stop. The chapters themselves stay free on the site."),
        ("How do I get my PDF after checkout?",
         "Checkout runs on Stripe's secure page. Immediately after payment you go straight to your download page, and we also email you a working download link alongside Stripe's receipt."),
        ("Does the online library stay free if I do not buy a guide?",
         "Yes. Every chapter, audio recording, place page, and Enoch study page on The Book and Me is free forever with no ads and no paywalls. The printable PDFs ($2–$3) are optional extras that help keep the library running."),
    ])
    body = """
<h1>Printable Study Guides</h1>
<p class="lede">Four optional PDFs built directly from the free library: three study guides for $3 each and <a href="#for-pastors">They hated the worship</a> for $2 — instant download, yours to keep and print, keeping the entire site free and ad-free.</p>
{hero}
<h2 id="map-guide">Bible Geography Map Guide</h2>
<p class="lede">{count} places from Genesis to Revelation, then and now. A
printable PDF with a real satellite map of every place, the verses that name
it, and a link to read the whole chapter free on The Book and Me.</p>
<ul class="guide-gets">
<li>Real satellite imagery of each place, nothing drawn in.</li>
<li>Ancient and modern names side by side: each place page says where it is today.</li>
<li>Places from the Old Testament, the Gospels and Paul’s journeys in Acts.</li>
<li>An instant PDF download after checkout, yours to keep and print.</li>
</ul>
{buy}
<div class="guide-shots">
<figure><img src="../assets/guide/cover.jpg" width="760" height="984" alt="The guide's cover: the Sea of Galilee from space" fetchpriority="high"><figcaption>The cover</figcaption></figure>
<figure><img src="../assets/guide/place.jpg" width="760" height="984" alt="A place page: Cana, with its satellite map, key verse and notes" loading="lazy"><figcaption>A place page (Cana)</figcaption></figure>
<figure><img src="../assets/guide/journeys.jpg" width="760" height="984" alt="Paul's journeys on one map" loading="lazy"><figcaption>Paul’s journeys</figcaption></figure>
</div>

<h2 id="inside">What is inside</h2>
<ul>
<li>A page for each of {count} places, each with a satellite map, the key verses
with their references, what happened there, “then and now”, and the chapters to
read next, linked to the free text.</li>
<li>Overview maps of the lands of the Bible and of the Holy Land.</li>
<li>A map of Paul’s three missionary journeys and his voyage to Rome.</li>
<li>A printable checklist to tick off each place as you read.</li>
</ul>

<span id="enoch"></span>
<h2 id="enoch-companion">The Book of Enoch Study &amp; Timeline Companion</h2>
<p class="lede">An {enoch_pages}-page printable PDF for reading 1 Enoch alongside the
rest of the library: its five parts, when each was written, where the New
Testament echoes it, and a 30-day reading plan that links to the free text.</p>
<ul class="guide-gets">
<li>All five parts of 1 Enoch, with the chapters in each and what each part is about.</li>
<li>Jude 14–15 set side by side with 1 Enoch 1:9, the passage it quotes.</li>
<li>Dating notes for each part, with the words scholars hedge (“possibly”, “probably”).</li>
<li>Mount Hermon and the Watchers, with Genesis 6, 1 Enoch 6 and Jubilees 5 side by side.</li>
<li>A 30-day reading plan, study questions, and an instant PDF download.</li>
</ul>
{enoch_buy}
<div class="guide-shots">
<figure><img src="../assets/guide/enoch-cover.jpg" width="760" height="984" alt="Cover of The Book of Enoch Study and Timeline Companion" loading="lazy"><figcaption>The cover</figcaption></figure>
<figure><img src="../assets/guide/enoch-inside.jpg" width="760" height="984" alt="Contents and overview of the five parts of 1 Enoch" loading="lazy"><figcaption>Contents &amp; overview</figcaption></figure>
<figure><img src="../assets/guide/enoch-jude.jpg" width="760" height="984" alt="Side-by-side comparison of 1 Enoch 1:9, Jude 14-15, and 2 Peter 2:4" loading="lazy"><figcaption>Where the New Testament quotes Enoch</figcaption></figure>
</div>

<span id="dead"></span>
<h2 id="where-do-the-dead-go">Where Do the Dead Go?</h2>
<p class="lede">A {dead_pages}-page chronological study packet that follows one question
through the library’s composition order, from Ezekiel 37 to Revelation 21. The
chapters remain free to read on the site.</p>
<ul class="guide-gets">
<li>Ten stops in order, from Ezekiel 37 and Isaiah 26 through 1 Enoch 22, Daniel 12, 2 Maccabees 7 and Wisdom 3 to the New Testament.</li>
<li>A chronological timeline across the library’s sections, with the Babylonian Exile and the Maccabean persecution marked.</li>
<li>A southern Babylonia map, with the Al-Yahudu archive and the Qumran manuscripts as historical anchors.</li>
<li>A reflection question at each stop, and an instant PDF download.</li>
</ul>
{dead_buy}
<div class="guide-shots">
<figure><img src="../assets/guide/dead-cover.jpg" width="760" height="984" alt="Cover of Where Do the Dead Go?" loading="lazy"><figcaption>The cover</figcaption></figure>
<figure><img src="../assets/guide/dead-timeline.jpg" width="760" height="984" alt="The ten stops in order on a chronological timeline" loading="lazy"><figcaption>The ten stops in order</figcaption></figure>
<figure><img src="../assets/guide/dead-map.jpg" width="760" height="984" alt="Southern Babylonia, with the Al-Yahudu region marked" loading="lazy"><figcaption>Southern Babylonia and Al-Yahudu</figcaption></figure>
</div>


<section class="guide-pastors" id="for-pastors" aria-labelledby="for-pastors-title">
<p class="guide-hero-eyebrow" id="for-pastors-title">For Pastors — Available now</p>
<div class="guide-hero-card guide-pastor-card">
<div class="guide-hero-top">
<img src="../assets/guide/worship-cover.jpg" width="760" height="984" alt="Cover of the They hated the worship For Pastors sermon packet PDF" loading="lazy">
<div class="guide-hero-meta">
<p class="guide-hero-eyebrow">${worship_price} · Early adopter packet</p>
<h2 id="they-hated-the-worship">They hated the worship</h2>
<p><em>A finished sermon manuscript built from the chronological library.</em></p>
<p>Amos 5:21–24, with Hosea 6:6, Isaiah 1:16–17, and Micah 6:8.</p>
</div></div>
<p>The oldest prophetic voices did not begin by teaching people how to worship better. They began by telling people their worship had become offensive because justice was missing. In the order the texts were written, the protest comes first. The full sacrificial system reaches its final written form later. The packet follows that sequence, states the wholesome claim clearly, and leaves the congregation with a direct question instead of a forced application.</p>
<h3>The wholesome claim</h3>
<p>Worship that ignores justice is not neutral. It becomes something God rejects. The alternative the oldest voices offer is not better technique. It is justice that actually moves—publicly, steadily, toward the people who have no protection.</p>
<h3>What you receive</h3>
<ul class="guide-gets">
<li>Complete spoken manuscript</li>
<li>Key verses printed in full</li>
<li>The chronological observation that makes the sermon possible</li>
<li>One clear claim and one question for the room</li>
</ul>
{worship_buy}
<div class="guide-shots">
<figure><img src="../assets/guide/worship-cover.jpg" width="760" height="984" alt="Cover of They hated the worship" loading="lazy"><figcaption>The cover</figcaption></figure>
<figure><img src="../assets/guide/worship-verses.jpg" width="760" height="984" alt="Key verses printed in full from the World English Bible" loading="lazy"><figcaption>Key verses printed in full</figcaption></figure>
<figure><img src="../assets/guide/worship-timeline.jpg" width="760" height="984" alt="The chronological observation across the library’s sections" loading="lazy"><figcaption>The chronological observation</figcaption></figure>
</div>
<h3>Why this exists</h3>
<p>The free library stays free. This $2 packet is an optional companion for pastors and teachers. Every purchase helps support more research data, continued verification of the texts, and the next features on the site.</p>
<h3>Early adopter note</h3>
<p>This is the first packet in an upcoming For Pastors series. It is available now for $2. Additional packets will follow the same pattern and the same price. The reader, the audio, and every chapter remain free for everyone.</p>
<p><strong>Ready for immediate use.</strong></p>
</section>

<h2 id="places">The places</h2>
<ul class="guide-places">
{places}
</ul>

<h2 id="faq">Good to know</h2>
<dl>
<dt>Where do the maps come from?</dt>
<dd>Real satellite images from the European Union’s Copernicus Sentinel-2
satellites, with country outlines from Natural Earth. Nothing is drawn in.</dd>
<dt>Which Bible is quoted?</dt>
<dd>The World English Bible, the same text you can read free here. Every
reference was checked against it.</dd>
<dt>How do I get it?</dt>
<dd>Pay on Stripe’s secure checkout and you go straight to your download page.
We also email you the download link, and Stripe emails your receipt.</dd>
<dt>Questions or trouble downloading?</dt>
<dd>Write to <a href="mailto:hello@thebookandme.com">hello@thebookandme.com</a>.</dd>
</dl>
{guide_faq}
{buy}
<p class="secure">Checkout is handled by Stripe on its own secure page. Your
card details never reach this site. See the <a href="../privacy/#guide">privacy
page</a>.</p>
<p class="muted">The library itself is free for everyone, forever. The guides are
optional extras that help keep it going.</p>
{moat_links}
{signup}
""".format(count=count, buy=buy, places=places, hero=hero,
                      enoch_pages=ENOCH_PAGES, enoch_buy=enoch_buy,
                      dead_pages=DEAD_PAGES, dead_buy=dead_buy,
                      worship_price=WORSHIP_PRICE, worship_buy=worship_buy,
                      guide_faq=guide_faq_html,
                      moat_links=moat_links_strip("Explore the free library", [
                          ("../places/", "All 120 Bible places"),
                          ("../enoch/", "Books of Enoch"),
                          ("../timeline/", "Chronological timeline"),
                          ("../read/the-book-of-the-covenant/", "Book of the Covenant"),
                      ]),
                      signup=signup_form("/guide/"))
    url = _info_page(
        GUIDE, "Printable Study Guides — " + ORG,
        "Optional printable PDFs: the %d-page Bible Geography Map Guide (%d real satellite maps), "
        "the %d-page Book of Enoch Study & Timeline Companion, the %d-page Where Do the Dead Go? chronological study packet, and the They hated the worship sermon packet for pastors."
        % (GUIDE_PAGES, count, ENOCH_PAGES, DEAD_PAGES),
        '<div class="guide-page">' + body + "</div>", "WebPage", manifest,
        extra=(GUIDE_STYLE + "\n"
               + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Guide", BASE + "/guide/")])) + "\n"
               + ld(guide_faq_ld) + TRACK_JS % "../"))

    dl = """
<div class="crumbs"><a href="../../">The Book</a> → <a href="../">Map guide</a> → <span>Download</span></div>
<h1 id="guide-title">Your guide</h1>
<p class="lede" id="guide-thanks">Thank you for your purchase.</p>
<p id="guide-status">Open this page from the link Stripe sent you back with, or
from your email.</p>
<p><a class="give" id="guide-download" href="#" hidden>Download the PDF</a></p>
<p class="muted">We also email you this page’s link, so you can download the
guide again later. Trouble? Write to
<a href="mailto:hello@thebookandme.com">hello@thebookandme.com</a>.</p>
<p class="muted">Keep reading in <a href="../../">the free library</a>, or
follow <a href="../../enoch-reading-plan/">the Enoch reading plan</a>, one
chapter at a time.</p>
<script src="../../assets/guide-download.js" defer></script>
"""
    _simple_page("guide/download", "Download your map guide — " + ORG,
                 "Download the Bible Geography Map Guide.", dl, 2,
                 noindex=True, extra=GUIDE_STYLE)
    return url


# ---------------------------------------------------------------- Support

# Reader support through Stripe Payment Links. The page holds no keys and
# takes no card details: every button leads to a checkout hosted by Stripe.
# The link addresses live in tools/support_links.json (public URLs only), so
# switching from test links to live ones is a data change, not a code change.
SUPPORT_LINKS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "support_links.json")
# (key, label, amount in dollars, kind). Monthly tiers first, then one-time.
SUPPORT_CHOICES = [
    ("friend", "Friend of The Book and Me", 3, "monthly"),
    ("supporter", "Supporter", 5, "monthly"),
    ("founding", "Founding Supporter", 10, "monthly"),
    ("once-5", "One-time $5", 5, "once"),
    ("once-10", "One-time $10", 10, "once"),
    ("once-25", "One-time $25", 25, "once"),
]
# Stripe's hosted customer portal (its own configuration, not the account
# default): the payer signs in with the email they used and can cancel,
# change the card, or download receipts.
# What each tier helps pay for. Only costs the page already names under
# "How contributions help"; no tier is given its own exclusive purpose,
# because every contribution goes into running the same things.
_HELPS = ("Helps pay for the web hosting and the domain, the storage and "
          "delivery of the recorded readings, the 24-hour read-aloud stream, "
          "and the time spent checking texts and adding new works.")
SUPPORT_TIER_HELPS = {k: _HELPS for k in ("friend", "supporter", "founding")}
SUPPORT_ONCE_HELPS = "A one-time contribution " + _HELPS[0].lower() + _HELPS[1:]

SUPPORT_MANAGE_URL = "https://billing.stripe.com/p/login/aFa5kCgXX9igaCudtr5c400"
_STRIPE_LINK = re.compile(r"^https://buy\.stripe\.com/[A-Za-z0-9_]+$")


def support_links(path=None):
    """{key: url or None}. Anything that is not a buy.stripe.com link is
    refused outright rather than published."""
    try:
        with open(path or SUPPORT_LINKS_FILE, encoding="utf-8") as fh:
            raw = json.load(fh).get("links") or {}
    except FileNotFoundError:
        raw = {}
    out = {}
    for key, _, _, _ in SUPPORT_CHOICES:
        url = raw.get(key)
        if url is not None and not _STRIPE_LINK.match(url):
            raise SystemExit("support_links.json: %s is not a Stripe Payment Link" % key)
        out[key] = url
    return out


def _simple_page(rel, title, description, body, depth, noindex=False, extra=""):
    """Write <out>/<rel>/index.html with the site's own header and footer."""
    url = "%s/%s/" % (BASE, rel)
    head_extra = extra
    if noindex:
        head_extra = '<meta name="robots" content="noindex">\n' + extra
    page = "\n".join([
        head(title, description, url, depth, head_extra, og_type="website"),
        "<body>",
        topbar(depth),
        '<main id="main">',
        '<div class="wrap support-page">',
        body,
        "</div>",
        "</main>",
        footer(depth, "an information page about the project", coffee=not rel.startswith("support")),
    ])
    write(os.path.join(_OUT[0], rel, "index.html"), page)
    return url


SUPPORT_STYLE = """<style>
  .support-page { max-width: 40rem; }
  .support-page h1 { font-family: var(--serif); letter-spacing: .04em; font-size: 1.7rem; line-height: 1.2; margin: .6rem 0 .5rem; }
  .support-page h2 { font-family: var(--serif); color: var(--rubric); font-size: 1.2rem; margin: 1.8rem 0 .5rem; }
  .tiers { list-style: none; margin: 0; padding: 0; display: grid; gap: .6rem; }
  .tiers li { border: 1px solid var(--rule); border-radius: 1rem; background: var(--raised); padding: .85rem 1rem; display: flex; align-items: center; justify-content: space-between; gap: .8rem; flex-wrap: wrap; }
  .tiers strong { font-family: var(--serif); font-weight: 600; font-size: 1.05rem; }
  .tier-price { color: var(--ink-soft); }
  .tier-helps { color: var(--ink-soft); font-size: .9rem; display: inline-block; max-width: 30rem; margin-top: .2rem; }
  .give { display: inline-flex; align-items: center; justify-content: center; min-height: 2.75rem; min-width: 7.5rem; padding: .45rem 1.1rem; border-radius: 999px; background: var(--accent); border: 1px solid var(--accent); color: var(--paper); font: inherit; font-weight: 600; text-decoration: none; }
  .give:hover, .give:focus-visible { filter: brightness(1.1); }
  .give.closed { background: var(--raised); color: var(--ink-faint); border-color: var(--rule); font-weight: 400; }
  .once { display: flex; flex-wrap: wrap; gap: .6rem; }
  .coffee { margin: 1.2rem 0 .4rem; }
  .coffee .tier-helps { margin-top: .45rem; }
  .once .give { min-width: 5.5rem; }
  .support-page dt { font-weight: 600; margin-top: 1rem; }
  .support-page dd { margin: .25rem 0 0; color: var(--ink-soft); }
  .secure { color: var(--ink-faint); font-size: .9rem; }
</style>"""


# "Buy me a coffee": a pay-what-you-like tip (suggested $5, from $1) through
# a Stripe Payment Link on the project's own Stripe account. Added 2026-12-27
# at the owner's request. Optional key "coffee" in support_links.json.
COFFEE_KEY = "coffee"


def coffee_link(path=None):
    """The coffee Payment Link, or None. Only a buy.stripe.com link is used."""
    try:
        with open(path or SUPPORT_LINKS_FILE, encoding="utf-8") as fh:
            url = (json.load(fh).get("links") or {}).get(COFFEE_KEY)
    except FileNotFoundError:
        return None
    if url is not None and not _STRIPE_LINK.match(url):
        raise SystemExit("support_links.json: coffee is not a Stripe Payment Link")
    return url


def _give_link(key, links, label, text):
    if links.get(key):
        return '<a class="give" href="go/%s/" rel="nofollow" aria-label="%s" data-track="checkout_click" data-src="%s">%s</a>' % (
            e(key), e(label), e(key), e(text))
    return '<span class="give closed" aria-label="%s: not open yet">Not open yet</span>' % e(label)


def support_pages(out_dir, links=None, coffee=None):
    """/support/, /support/thanks/ and one /support/go/<choice>/ hop per
    configured link. Returns the support page's URL when the page is open
    for contributions, so it can go in the sitemap, and None while it is
    closed and carries noindex. /support/thanks/ and the /support/go/
    hops are never listed: they are noindex."""
    _OUT[0] = out_dir
    if coffee is None and links is None:
        coffee = coffee_link()
    links = support_links() if links is None else links
    is_open = any(links.values())
    coffee_html = ""
    if coffee:
        coffee_html = (
            '<p class="coffee">&#9749; <a class="give" href="go/coffee/" rel="nofollow" '
            'aria-label="Buy me a coffee: choose any amount, suggested $5" '
            'data-track="checkout_click" data-src="coffee">Buy me a coffee</a><br>'
            '<span class="tier-helps">A small thank-you, any amount you like '
            '(suggested $5). It keeps the free library and the 24/7 read-along '
            'stream running.</span></p>\n')
    monthly = "\n".join(
        '<li><span><strong>{name}</strong><br><span class="tier-price">${amt} a month</span>'
        '<br><span class="tier-helps">{helps}</span></span>{btn}</li>'
        .format(name=e(label), amt=amt, helps=e(SUPPORT_TIER_HELPS[key]),
                btn=_give_link(key, links, "%s, $%d a month" % (label, amt), "Choose"))
        for key, label, amt, kind in SUPPORT_CHOICES if kind == "monthly")
    once = "\n".join(
        _give_link(key, links, "One-time contribution, $%d" % amt, "$%d" % amt)
        for key, label, amt, kind in SUPPORT_CHOICES if kind == "once")
    status = "" if is_open else (
        '<p class="note"><strong>Not open yet.</strong> Contributions will open '
        'here soon. Nothing on this page can take a payment until then.</p>')
    mail = (', or write to <!--email_off--><a href="mailto:{m}">{m}</a><!--/email_off-->'
            .format(m=e(CONTACT_EMAIL)) if CONTACT_EMAIL else "")
    body = """
<div class="crumbs"><a href="../">The Book</a> → <span>Support</span></div>
<h1>SUPPORT THE BOOK AND ME</h1>
<p class="lede">The Book and Me exists to make biblical and historical
writings accessible to everyone. Your support helps maintain the website,
preserve its growing library, and make these texts available to future
readers.</p>
<p>Everything here stays free to read and to listen to, with or without a
contribution. Nothing is locked behind it.</p>
<p>It is an independent project with no ads and no paywall. If you would
rather help another way, the optional $3 study guides, the
<a href="../guide/" data-track="guide_click" data-src="support">Bible Geography Map Guide</a> and the
<a href="../guide/#enoch-companion" data-track="guide_click" data-src="support-enoch">Book of Enoch Study &amp; Timeline
Companion</a>, also support the work.</p>

<h2>Why independent research matters</h2>
<p>The Book and Me reads the texts closely and says plainly where scholars
disagree, where a site is disputed, and where a date is uncertain. Staying
independent keeps that work answerable to the evidence and to readers, not to
advertisers.</p>

<h2>Why free forever takes resources</h2>
<p>Every page, recording and map is free to open, with no ads and no paywall.
Keeping them that way still costs money: servers, storage, the domain, and the
time it takes to check texts carefully.</p>
{status}
<h2>Monthly support</h2>
<ul class="tiers">
{monthly}
</ul>
<p class="secure"><a href="{manage}" rel="noopener">Manage or cancel your monthly support</a></p>
<h2>One-time contribution</h2>
<p>Pick a suggested amount. You can change it to any amount you like on the
next screen.</p>
<p class="muted tier-helps">{once_helps}</p>
<div class="once">
{once}
</div>
<p class="secure">Checkout is handled by Stripe on its own secure page. This
site never sees or stores your card details.</p>

<h2>How contributions help</h2>
<p>Contributions support the ongoing operation and development of The Book and
Me: the web hosting and the domain, the storage and delivery of the recorded
readings, the 24-hour read-aloud stream, and the time spent checking texts and
adding new works to the library. That includes the research behind the audio
and the texts, the maps and place pages, and new study tools for readers.</p>
<p>If a monthly or one-time contribution is not right for you, the optional
$3 guides, the <a href="../guide/">Bible Geography Map Guide</a> and
the <a href="../guide/#enoch-companion">Book of Enoch Study &amp; Timeline
Companion</a>, are another way to help, and
sharing a page you found useful costs nothing.</p>

<h2>Questions</h2>
<dl>
<dt>Is it secure?</dt>
<dd>Yes. Payment happens on Stripe’s checkout page. Your card details go to
Stripe, not to this site, and Stripe emails you a receipt.</dd>
<dt>Can I cancel a monthly contribution?</dt>
<dd>Yes, at any time. <a href="{manage}" rel="noopener">Manage or cancel your
monthly support</a> by signing in with the email you paid with{mail}. A
cancelled contribution stops before the next payment.</dd>
<dt>Where does the money go?</dt>
<dd>Into running and growing this site and its recordings, as described
above. The project is run by {publisher}.</dd>
<dt>Is it tax-deductible?</dt>
<dd>No. The Book and Me is not a registered charity, so contributions are not
tax-deductible.</dd>
<dt>Do I get anything extra?</dt>
<dd>No. The library is the same for everyone. A contribution simply helps
keep it going.</dd>
<dt>What do you keep about me?</dt>
<dd>Only what Stripe passes on to process the payment. See
<a href="../privacy/#support">Privacy</a>.</dd>
</dl>
""".format(status=status, monthly=monthly, once=once, mail=mail,
           manage=e(SUPPORT_MANAGE_URL), once_helps=e(SUPPORT_ONCE_HELPS),
           publisher=e(PUBLISHER))
    if coffee_html:
        assert body.count("<h2>Monthly support</h2>") == 1
        body = body.replace("<h2>Monthly support</h2>",
                            coffee_html + "<h2>Monthly support</h2>", 1)
    support_ld = ld({
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": "Support " + ORG,
        "url": BASE + "/support/",
        "description": "Help keep The Book and Me free: monthly support or a one-time contribution through Stripe.",
        "inLanguage": "en",
        "isPartOf": {"@id": BASE + "/#website"},
    }) + "\n" + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Support", BASE + "/support/")]))
    url = _simple_page(
        "support", "Support — " + ORG,
        "Help keep The Book and Me free: monthly support or a one-time "
        "contribution through Stripe's secure checkout.",
        body, 1, noindex=not is_open, extra=SUPPORT_STYLE + "\n" + support_ld + TRACK_JS % "../")

    thanks = """
<div class="crumbs"><a href="../../">The Book</a> → <a href="../">Support</a> → <span>Thank you</span></div>
<h1>Thank you</h1>
<p class="lede">Your contribution helps keep The Book and Me free for every
reader.</p>
<p id="payment-status">Stripe will email your receipt. If you set up a monthly contribution, you
can <a href="{manage}" rel="noopener">manage or cancel it</a> at any
time{mail}.</p>
<p><a class="give" href="../../">Back to The Book</a></p>
<p class="muted">Whenever you like, you can pick up where you left off, or
follow <a href="../../enoch-reading-plan/">the Enoch reading plan</a>, one
chapter at a time. A free weekly chapter by email is offered on that page.</p>
<script src="../../assets/support-thanks.js" defer></script>
""".format(mail=mail, manage=e(SUPPORT_MANAGE_URL))
    _simple_page("support/thanks", "Thank you — " + ORG,
                 "Thank you for supporting The Book and Me.", thanks, 2,
                 noindex=True, extra=SUPPORT_STYLE)

    for key, label, amt, kind in SUPPORT_CHOICES:
        if not links.get(key):
            continue
        what = ("%s, $%d a month" % (label, amt) if kind == "monthly"
                else "a one-time contribution (suggested $%d)" % amt)
        hop = """
<h1>Opening secure checkout…</h1>
<p>Taking you to Stripe for {what}.</p>
<p><a class="give" id="go" href="{url}" rel="noopener">Continue to Stripe</a></p>
<p class="secure"><a href="../../">Back to the support page</a></p>
<script src="../../../assets/support-go.js" defer></script>
""".format(what=e(what), url=e(links[key]))
        _simple_page("support/go/" + key, "Checkout — " + ORG,
                     "Opening Stripe checkout.", hop, 3, noindex=True,
                     extra=SUPPORT_STYLE)
    if coffee:
        hop = """
<h1>Opening secure checkout…</h1>
<p>Taking you to Stripe to buy The Book and Me a coffee (choose any amount,
suggested $5).</p>
<p><a class="give" id="go" href="{url}" rel="noopener">Continue to Stripe</a></p>
<p class="secure"><a href="../../">Back to the support page</a></p>
<script src="../../../assets/support-go.js" defer></script>
""".format(url=e(coffee))
        _simple_page("support/go/coffee", "Checkout — " + ORG,
                     "Opening Stripe checkout.", hop, 3, noindex=True,
                     extra=SUPPORT_STYLE)
    return url if is_open else None


# ---------------------------------------------------------------- Enoch plan

# The sections of the three books of Enoch, in the order the books number
# their chapters -- which is not the order the library files them in: the
# library goes by date, and puts the Astronomical Book before the Parables.
# Each intro says only what the volume's own notes on these works say.
ENOCH_GROUPS = [
    ("1 Enoch", "The Book of the Watchers", "1-enoch-the-book-of-the-watchers-chapters-1-36", 1, 36,
     "Third century BCE, one of the earliest Jewish apocalypses. The Watchers, "
     "angels who take human wives, are bound; Enoch is taken on journeys through "
     "the cosmos. Quoted in Jude 14-15."),
    ("1 Enoch", "The Book of Parables", "1-enoch-the-book-of-parables-chapters-37-71", 37, 71,
     "Three parables of the coming judgment, probably late first century BCE or "
     "first century CE, and the latest part of 1 Enoch. The figure called the Son "
     "of Man, the Elect One, sits on a throne of glory."),
    ("1 Enoch", "The Astronomical Book", "1-enoch-the-astronomical-book-chapters-72-82", 72, 82,
     "Possibly the oldest part of 1 Enoch. The angel Uriel shows Enoch the laws of "
     "the sun, moon and stars, and a calendar of 364 days."),
    ("1 Enoch", "The Dream Visions", "1-enoch-dream-visions-and-the-epistle-of-enoch-chapters-83-108", 83, 90,
     "Second century BCE. Two dream visions; the second, the Animal Apocalypse, "
     "retells Israel's history with the people as animals."),
    ("1 Enoch", "The Epistle of Enoch", "1-enoch-dream-visions-and-the-epistle-of-enoch-chapters-83-108", 91, 108,
     "Enoch's instruction to his children: the Apocalypse of Weeks, woes against the "
     "rich and the oppressor, and the birth of Noah."),
    ("2 Enoch", "The Book of the Secrets of Enoch", "2-enoch-the-book-of-the-secrets-of-enoch", 1, None,
     "Slavonic Enoch, probably late first century CE. Enoch passes through the "
     "heavens, is shown the week of creation, and returns to teach his sons."),
    ("3 Enoch", "The Hebrew Book of Enoch", "3-enoch-the-hebrew-book-of-enoch", 1, None,
     "A much later Hebrew work, in its final form fifth or sixth century CE. Rabbi "
     "Ishmael ascends to heaven and meets the angel Metatron, who was Enoch."),
]

# Crawlable study pages. The addresses are /enoch/<slug>/, not a second copy
# of the chapter pages: those already exist at /read/<work>/<chapter>/.
ENOCH_STUDY = [
    ("watchers", "The Book of the Watchers", 0),
    ("parables", "The Book of Parables", 1),
    ("astronomical-book", "The Astronomical Book", 2),
    ("dream-visions", "The Dream Visions", 3),
    ("epistle", "The Epistle of Enoch", 4),
]


def _work_chapters(data, wid):
    with open(os.path.join(data, "works", wid + ".json"), encoding="utf-8") as fh:
        return json.load(fh).get("chapters") or []


def _chapter_n(chapters, slugs, n):
    for c, slug in zip(chapters, slugs):
        if c.get("n") == n:
            return c, slug
    return None, None


def plain_span(chapter, start, end):
    """Verses start through end, Charles's apparatus brackets removed.
    The first paragraph, if a work has no verses. Empty if neither is there."""
    if not chapter:
        return ""
    bits = []
    for v in chapter.get("verses") or []:
        try:
            num = int(str(v.get("v")).split("-")[0])
        except (TypeError, ValueError):
            continue
        if start <= num <= end:
            bits.append(unwrap_charles(v.get("t") or ""))
    if bits:
        return " ".join(b for b in bits if b)
    if start == 1:
        paras = chapter.get("paras") or []
        if paras:
            return unwrap_charles(paras[0])
    return ""


def enoch_pages(manifest, out_dir, data=None):
    """Study pages a crawler can ask for: one hub, one page for each section
    of 1 Enoch, and one page that sets Genesis 6 beside the Watchers.

    The words on the comparison page are copied out of the texts this volume
    already prints. Nothing else is quoted, because Laurence, the Ge'ez, the
    Greek fragments and the Qumran manuscripts are not in the library.
    """
    data = data or os.path.join(out_dir, "data")
    works = {w["id"]: w for sec in manifest["sections"] for w in sec["works"]}
    urls = []

    def slugs_of(wid):
        return (works[wid].get("slugs") or [])

    def section_page(slug, title, group):
        book, name, wid, lo, hi, intro = ENOCH_GROUPS[group]
        chapters = _work_chapters(data, wid)
        slugs = slugs_of(wid)
        links = []
        for c, s in zip(chapters, slugs):
            n = c.get("n")
            if not isinstance(n, int) or n < lo or (hi is not None and n > hi):
                continue
            links.append('<a href="../../read/%s/%s/">%d</a>' % (e(wid), e(s), n))
        if not links:
            raise SystemExit("enoch study: %s has no chapters" % slug)
        url = "%s/enoch/%s/" % (BASE, slug)
        description = describe(intro, 160)
        body = "\n".join([
            "<h1>%s</h1>" % e(title),
            "<p>%s</p>" % e(intro),
            "<p>That is when this volume places the writing. It is not the "
            "time the story is set in. The words are R. H. Charles, 1917, "
            "printed as published.</p>",
            '<nav class="chapter-strip" aria-label="%s">%s</nav>' % (e(title), "".join(links)),
            '<p><a class="chip" href="../">Enoch in this library</a> '
            '<a class="chip" href="../../enoch-reading-plan/">Reading plan</a> '
            '<a class="chip" href="../../read/%s/">The whole work</a> '
            '<a class="chip" href="../../read/the-book-of-the-covenant/">The Book of the Covenant</a></p>' % e(wid),
        ] + (['<p><a class="chip" href="../quoted-in-the-bible/">Where 1 Enoch is quoted in the Bible</a></p>']
             if slug == "watchers" else []) + [
            enoch_companion_card("../../", "enoch-" + slug),
        ])
        schema = {"@context": "https://schema.org", "@type": "Article",
                  "headline": title, "url": url, "description": description,
                  "inLanguage": "en",
                  "isPartOf": {"@type": "WebPage", "name": "Enoch in this library",
                               "url": BASE + "/enoch/"}}
        page = "\n".join([
            head(title + " — " + BRAND, description, url, 2, ld(schema) + "\n" + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Enoch", BASE + "/enoch/"), (title, url)])) + TRACK_JS % "../../"),
            "<body>", topbar(2),
            '<main id="main"><div class="wrap">',
            '<div class="crumbs"><a href="../../">The Book</a> → '
            '<a href="../">Enoch</a> → <span>%s</span></div>' % e(title),
            body,
            "</div></main>",
            footer(2, "one section of 1 Enoch"),
        ])
        write(os.path.join(out_dir, "enoch", slug, "index.html"), page)
        return url

    def quote_block(heading, text, href, label):
        if not text:
            return ""
        return "\n".join([
            "<h2>%s</h2>" % e(heading),
            "<blockquote>%s</blockquote>" % e(text),
            '<p><a href="%s">%s</a></p>' % (e(href), e(label)),
        ])

    def genesis_page():
        def load(wid, n, a, b):
            chapter, slug = _chapter_n(_work_chapters(data, wid), slugs_of(wid), n)
            return plain_span(chapter, a, b), slug
        gen, gen_slug = load("genesis", 6, 1, 4)
        eno, eno_slug = load("1-enoch-the-book-of-the-watchers-chapters-1-36", 6, 1, 6)
        jub, jub_slug = load("jubilees", 5, 1, 1)
        jude, jude_slug = load("jude", 1, 14, 15)
        pet, pet_slug = load("2-peter", 2, 4, 4)
        if not gen or not eno:
            raise SystemExit("enoch study: Genesis 6 or 1 Enoch 6 had no text")
        url = BASE + "/enoch/and-genesis-6/"
        description = ("Genesis 6, 1 Enoch 6 and Jubilees 5 tell the same story "
                       "of the angels and the daughters of men. Three texts, not one.")
        body = "\n".join([
            "<h1>Genesis 6 and the Watchers</h1>",
            "<p>Three writings in this library tell of angels and the daughters "
            "of men. They are not one text, and they were not written at one time. "
            "What follows is their own words.</p>",
            quote_block("Genesis 6:1–4", gen, "../../read/genesis/%s/" % gen_slug, "Genesis 6"),
            quote_block("1 Enoch 6", eno,
                        "../../read/1-enoch-the-book-of-the-watchers-chapters-1-36/%s/" % eno_slug,
                        "1 Enoch 6"),
            quote_block("Jubilees 5", jub, "../../read/jubilees/%s/" % jub_slug, "Jubilees 5"),
            "<h2>Where the New Testament points back</h2>",
            quote_block("Jude 14–15", jude, "../../read/jude/%s/" % jude_slug, "Jude"),
            quote_block("2 Peter 2:4", pet, "../../read/2-peter/%s/" % pet_slug, "2 Peter 2"),
            "<p>Jude names Enoch. 2 Peter names the angels who sinned and does not "
            "name Enoch. Neither verse is a date for 1 Enoch.</p>",
            moat_links_strip("Continue reading", [
                ("../watchers/", "The Book of the Watchers"),
                ("../quoted-in-the-bible/", "Where 1 Enoch is quoted in the Bible"),
                ("../../enoch-reading-plan/", "Enoch reading plan"),
                ("../../places/mount-hermon/", "Mount Hermon"),
                ("../../timeline/", "Chronological timeline"),
                ("../../read/the-book-of-the-covenant/", "The Book of the Covenant"),
            ]),
            enoch_companion_card("../../", "enoch-genesis-6"),
        ])
        gen6_faq_html, gen6_faq_ld = faq_section_and_ld([
            ("How do Genesis 6, 1 Enoch 6, and Jubilees 5 differ on the Watchers?",
             "Genesis 6:1-4 gives a brief four-verse account of the sons of God and the daughters of men. 1 Enoch 6 expands the episode with named leaders, an oath on Mount Hermon, and two hundred angels, while Jubilees 5 retells the corruption and judgment inside a chronological retelling of Genesis."),
            ("Where is Mount Hermon in the Watchers story?",
             "In 1 Enoch 6, the Watchers descend onto the summit of Mount Hermon and swear their oath there. You can inspect Mount Hermon's modern location and every Bible chapter that names it on its place page."),
            ("Which translations are printed side by side on this page?",
             "Genesis, Jude, and 2 Peter are printed from the World English Bible (public domain), while 1 Enoch and Jubilees are printed from R. H. Charles's 1917 translations."),
        ])
        body = body + "\n" + gen6_faq_html
        schema = {"@context": "https://schema.org", "@type": "Article",
                  "headline": "Genesis 6 and the Watchers", "url": url,
                  "description": description, "inLanguage": "en",
                  "isPartOf": {"@type": "WebPage", "url": BASE + "/enoch/"}}
        page = "\n".join([
            head("Genesis 6 and the Watchers — " + BRAND, description, url, 2,
                 ld(schema) + "\n" + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Enoch", BASE + "/enoch/"), ("Genesis 6", url)])) + "\n" + ld(gen6_faq_ld) + TRACK_JS % "../../"),
            "<body>", topbar(2),
            '<main id="main"><div class="wrap">',
            '<div class="crumbs"><a href="../../">The Book</a> → '
            '<a href="../">Enoch</a> → <span>Genesis 6</span></div>',
            body,
            "</div></main>",
            footer(2, "three tellings of the Watchers, in the words this library prints"),
        ])
        write(os.path.join(out_dir, "enoch", "and-genesis-6", "index.html"), page)
        return url


    def quoted_page():
        def load(wid, n, a, b):
            chapter, slug = _chapter_n(_work_chapters(data, wid), slugs_of(wid), n)
            return plain_span(chapter, a, b), slug
        W = "1-enoch-the-book-of-the-watchers-chapters-1-36"
        jude, jude_slug = load("jude", 1, 14, 15)
        eno19, eno_slug = load(W, 1, 9, 9)
        jude6, _ = load("jude", 1, 6, 6)
        pet, pet_slug = load("2-peter", 2, 4, 4)
        eno10a, eno10_slug = load(W, 10, 4, 6)
        eno10b, _ = load(W, 10, 11, 13)
        gen, gen_slug = load("genesis", 6, 1, 4)
        if not all([jude, eno19, jude6, pet, eno10a, eno10b, gen]):
            raise SystemExit("enoch quoted: a quoted passage had no text")
        url = BASE + "/enoch/quoted-in-the-bible/"
        title = "Where Is 1 Enoch Quoted in the Bible?"
        description = ("Jude 14-15 quotes 1 Enoch 1:9 by name. Jude 6 and 2 Peter 2:4 "
                       "echo the bound angels of 1 Enoch 10. The texts, side by side.")
        eno_href = "../../read/%s/" % W
        body = "\n".join([
            "<h1>%s</h1>" % e(title),
            "<p>One New Testament passage names Enoch and quotes him. Other passages "
            "tell of angels kept in chains and darkness in words that many readers and "
            "scholars set beside 1 Enoch, though those passages do not name the book. "
            "Below, each is set beside the text it is compared with, in the words this "
            "library prints: Jude, 2 Peter and Genesis from the World English Bible, "
            "and 1 Enoch from R. H. Charles, 1917.</p>",

            "<h2>A direct quotation: Jude 14–15 and 1 Enoch 1:9</h2>",
            "<p>Jude introduces these words as a prophecy of “Enoch, the seventh from "
            "Adam”. This is the clearest case of the New Testament quoting 1 Enoch.</p>",
            quote_block("Jude 14–15", jude, "../../read/jude/%s/" % jude_slug, "Read Jude"),
            quote_block("1 Enoch 1:9", eno19, eno_href + "%s/" % eno_slug, "Read 1 Enoch 1"),
            "<p>The two passages share the Lord coming with ten thousands of his holy "
            "ones to execute judgment and to convict the ungodly of the hard things "
            "ungodly sinners have spoken. The wording is not identical, and the "
            "translations are different: Charles renders Enoch in older English.</p>",

            "<h2>Widely noted parallels: angels kept in chains and darkness</h2>",
            "<p>These are parallels, not word-for-word quotations. Neither Jude 6 nor "
            "2 Peter 2:4 names Enoch. Many scholars see in them the story of the "
            "Watchers as 1 Enoch tells it, while others discuss how far the New "
            "Testament writers drew on 1 Enoch directly and how far on traditions "
            "they shared.</p>",
            quote_block("Jude 6", jude6, "../../read/jude/%s/" % jude_slug, "Read Jude"),
            quote_block("2 Peter 2:4", pet, "../../read/2-peter/%s/" % pet_slug, "Read 2 Peter 2"),
            quote_block("1 Enoch 10:4–6", eno10a, eno_href + "%s/" % eno10_slug, "Read 1 Enoch 10"),
            quote_block("1 Enoch 10:11–13", eno10b, eno_href + "%s/" % eno10_slug, "Read 1 Enoch 10"),
            "<p>In 1 Enoch the angels are bound, cast into darkness and kept for the "
            "judgment. Jude speaks of everlasting bonds under darkness for the judgment "
            "of the great day, and 2 Peter of angels cast down to Tartarus and kept for "
            "judgment.</p>",

            "<h2>The story behind it: Genesis 6:1–4</h2>",
            quote_block("Genesis 6:1–4", gen, "../../read/genesis/%s/" % gen_slug, "Read Genesis 6"),
            "<p>Genesis tells briefly of God’s sons and men’s daughters. 1 Enoch 6–16 "
            "tells the story of the Watchers at length. "
            '<a href="../and-genesis-6/">Genesis 6 and the Watchers</a> sets Genesis 6, '
            "1 Enoch 6 and Jubilees 5 side by side.</p>",

            "<h2>Follow the thread</h2>",
            "<p>The interactive thread <a href=\"../../threads/quoting-enoch/\">The New "
            "Testament quotes a book most Bibles leave out</a> walks through these "
            "passages one stop at a time. For the book itself, start with "
            '<a href="../watchers/">The Book of the Watchers</a>.</p>',
            '<p><a class="chip" href="../../threads/quoting-enoch/">The quoting-Enoch thread</a> '
            '<a class="chip" href="../watchers/">The Book of the Watchers</a> '
            '<a class="chip" href="../">Enoch in this library</a> '
            '<a class="chip" href="../../read/the-book-of-the-covenant/">The Book of the Covenant</a></p>',
            moat_links_strip("Related Enoch & ancient texts", [
                ("../and-genesis-6/", "Genesis 6 and the Watchers"),
                ("../watchers/", "The Book of the Watchers"),
                ("../../threads/quoting-enoch/", "Thread: Quoting Enoch"),
                ("../../timeline/", "Chronological timeline"),
                ("../../places/", "Bible places"),
            ]),
            enoch_companion_card("../../", "enoch-quoted"),
        ])
        quoted_faq_html, quoted_faq_ld = faq_section_and_ld([
            ("Where does the New Testament directly quote 1 Enoch?",
             "Jude 14-15 is the one direct quotation in the New Testament that names 'Enoch, the seventh from Adam' and quotes 1 Enoch 1:9."),
            ("Do Jude 6 and 2 Peter 2:4 quote 1 Enoch word for word?",
             "No. Neither Jude 6 nor 2 Peter 2:4 names Enoch. They are widely noted parallels describing bound angels kept in darkness for judgment, which many scholars compare with 1 Enoch 10."),
            ("Why is the wording slightly different between Jude 14-15 and 1 Enoch 1:9 here?",
             "Besides transmission differences between the Greek New Testament and the Ethiopic text of 1 Enoch, this library prints Jude from the World English Bible and 1 Enoch from R. H. Charles's 1917 translation."),
        ])
        body = body + "\n" + quoted_faq_html + "\n" + signup_form("/enoch/quoted-in-the-bible/")
        schema = {"@context": "https://schema.org", "@type": "Article",
                  "headline": title, "url": url, "description": description,
                  "inLanguage": "en",
                  "isPartOf": {"@type": "WebPage", "name": "Enoch in this library",
                               "url": BASE + "/enoch/"}}
        page = "\n".join([
            head(title + " — " + BRAND, description, url, 2,
                 ld(schema) + "\n" + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Enoch", BASE + "/enoch/"), ("Quoted in the Bible", url)])) + "\n" + ld(quoted_faq_ld) + TRACK_JS % "../../"),
            "<body>", topbar(2),
            '<main id="main"><div class="wrap">',
            '<div class="crumbs"><a href="../../">The Book</a> → '
            '<a href="../">Enoch</a> → <span>Quoted in the Bible</span></div>',
            body,
            "</div></main>",
            footer(2, "where the New Testament quotes and echoes 1 Enoch"),
        ])
        write(os.path.join(out_dir, "enoch", "quoted-in-the-bible", "index.html"), page)
        return url

    section_urls = [section_page(slug, title, i) for slug, title, i in ENOCH_STUDY]
    genesis_url = genesis_page()
    quoted_url = quoted_page()
    url = BASE + "/enoch/"
    description = ("1, 2 and 3 Enoch as this library prints them: Charles 1917, "
                   "Morfill, and Odeberg. What is not here is said.")
    items = []
    for slug, title, _i in ENOCH_STUDY:
        items.append('<li><a href="%s/">%s</a></li>' % (e(slug), e(title)))
    items.append('<li><a href="../read/2-enoch-the-book-of-the-secrets-of-enoch/">2 Enoch</a></li>')
    items.append('<li><a href="../read/3-enoch-the-hebrew-book-of-enoch/">3 Enoch</a></li>')
    items.append('<li><a href="and-genesis-6/">Genesis 6 and the Watchers</a></li>')
    items.append('<li><a href="quoted-in-the-bible/">Where 1 Enoch is quoted in the Bible</a></li>')
    items.append('<li><a href="../enoch-reading-plan/">The reading plan, every chapter</a></li>')
    items.append('<li><a href="../read/the-book-of-the-covenant/">The Book of the Covenant</a>, '
                 'another book of the Ethiopian canon</li>')
    body = "\n".join([
        "<h1>Enoch in this library</h1>",
        "<p class=\"lede\">Three books. 1 Enoch is filed in five sections, and "
        "the library's order is the order of the writing, not the order of the "
        "chapters. The reading plan follows the chapter numbers instead.</p>",
        "<ul>%s</ul>" % "".join(items),
        enoch_companion_card("../", "enoch-hub"),
        "<h2>What is printed</h2>",
        "<p>1 Enoch is R. H. Charles, 1917. 2 Enoch is W. R. Morfill's translation "
        "of the Slavonic, 1896. 3 Enoch is Hugo Odeberg, 1928. Jubilees, which "
        "tells the Watchers' story again, is Charles, 1917. Genesis, Jude and "
        "2 Peter are the World English Bible. Nothing here is a modern translation.</p>",
        "<h2>What is not here</h2>",
        "<p>Richard Laurence's 1821 translation is not in this volume. Nor is "
        "George H. Schodde's Enoch, the Ge'ez, the Greek fragments from Akhmim, "
        "or the Qumran Aramaic manuscripts. This library does not mark chapters "
        "with sigla such as 4Q201, and it does not set Charles beside a text it "
        "does not print.</p>",
        moat_links_strip("Explore the Enoch collection & related hubs", [
            ("and-genesis-6/", "Genesis 6 & the Watchers"),
            ("quoted-in-the-bible/", "Where 1 Enoch is quoted"),
            ("../enoch-reading-plan/", "Full Enoch reading plan"),
            ("../read/jubilees/", "Book of Jubilees"),
            ("../timeline/", "Chronological timeline"),
            ("../places/", "Bible places"),
            ("../read/the-book-of-the-covenant/", "The Book of the Covenant"),
        ]),
    ])
    enoch_faq_html, enoch_faq_ld = faq_section_and_ld([
        ("Which books of Enoch are included in this library?",
         "This library prints 1 Enoch (in its five traditional parts), 2 Enoch (Slavonic Enoch), and 3 Enoch (Hebrew Enoch), all free to read and listen to online."),
        ("Which translation of 1 Enoch does The Book and Me use?",
         "1 Enoch is printed from R. H. Charles's 1917 public-domain translation, including Charles's section headings, without mixing in modern or unprinted translations."),
        ("Is 1 Enoch considered scripture in any Bible canon?",
         "1 Enoch is part of the scripture canon of the Ethiopian Orthodox Tewahedo Church and is not included in standard Protestant, Catholic, or Eastern Orthodox canons."),
        ("How should a first-time reader start reading 1 Enoch?",
         "Start with the Book of the Watchers (1 Enoch 1-36), follow the chapter-by-chapter Enoch reading plan, or sign up below to receive one chapter each Sunday morning."),
    ])
    body = body + "\n" + enoch_faq_html + "\n" + signup_form("/enoch/")
    schema = {"@context": "https://schema.org", "@type": "CollectionPage",
              "name": "Enoch in this library", "url": url, "description": description,
              "inLanguage": "en", "isPartOf": {"@id": BASE + "/#website"}}
    page = "\n".join([
        head("Enoch — " + BRAND, description, url, 1,
             ld(schema) + "\n" + ld(breadcrumb_ld([(SITE, BASE + "/"), ("Enoch", url)])) + "\n" + ld(enoch_faq_ld) + TRACK_JS % "../",
             og_type="website"),
        "<body>", topbar(1),
        '<main id="main"><div class="wrap">',
        '<div class="crumbs"><a href="../">The Book</a> → <span>Enoch</span></div>',
        body,
        "</div></main>",
        footer(1, "the Enoch texts this library prints, and those it does not"),
    ])
    write(os.path.join(out_dir, "enoch", "index.html"), page)
    return [url] + section_urls + [genesis_url, quoted_url]



def faq_section_and_ld(items):
    """Build a visible Key Questions section and a matching FAQPage JSON-LD dict."""
    parts = ['<section class="moat-faq">', '<h2>Key questions</h2>', '<dl class="faq-list">']
    entities = []
    for q, a in items:
        parts.append("<dt>%s</dt>" % e(q))
        parts.append("<dd>%s</dd>" % e(a))
        entities.append({
            "@type": "Question",
            "name": q,
            "acceptedAnswer": {"@type": "Answer", "text": a},
        })
    parts.extend(["</dl>", "</section>"])
    schema = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": entities,
    }
    return "\n".join(parts), schema


def moat_links_strip(label, links):
    """Compact cross-link strip connecting the library's unique hubs."""
    chips = " ".join('<a class="chip" href="%s">%s</a>' % (e(href), e(text))
                     for href, text in links)
    return (
        '<nav class="moat-links" aria-label="%s">'
        '<p class="moat-links-label">%s</p>'
        '<div class="moat-links-row">%s</div>'
        '</nav>'
    ) % (e(label), e(label), chips)


def enoch_companion_card(up, src="enoch-note"):
    """Visual preview card for the $3 Book of Enoch Study & Timeline Companion."""
    return (
        '<aside class="preview-card">'
        '<img class="preview-card-img" src="%sassets/guide/enoch-cover.jpg" width="760" height="984" '
        'alt="Cover of The Book of Enoch Study and Timeline Companion PDF" loading="lazy">'
        '<div class="preview-card-body">'
        '<p class="preview-card-eyebrow">Optional $%d printable PDF · %d pages</p>'
        '<p class="preview-card-title">The Book of Enoch Study &amp; Timeline Companion</p>'
        '<p class="preview-card-desc">All five parts of 1 Enoch, Jude 14–15 and Genesis 6 side by side, '
        'dating notes, and a 30-day reading plan. Instant PDF download · Everything in the online library stays free forever.</p>'
        '<div class="preview-card-actions">'
        '<a class="preview-card-btn" href="%sguide/#enoch" data-track="guide_click" data-src="%s">Preview sample pages</a>'
        '%s'
        '</div></div></aside>'
    ) % (up, GUIDE_PRICE, ENOCH_PAGES, up, e(src),
         guide_buy_form("enoch", src, "Buy $%d instant PDF →" % GUIDE_PRICE, "preview-card-link", src))


def map_guide_card(up, slug, place_name, other_count):
    """Visual preview card for the $3 Bible Geography Map Guide on covered place pages."""
    return (
        '<aside class="preview-card guide-offer">'
        '<img class="preview-card-img" src="%sassets/guide/cover.jpg" width="760" height="984" '
        'alt="Cover of the Bible Geography Map Guide PDF showing the Sea of Galilee from space" loading="lazy">'
        '<div class="preview-card-body">'
        '<p class="preview-card-eyebrow">Optional $%d printable PDF · %d pages</p>'
        '<p class="preview-card-title">See %s in the Bible Geography Map Guide</p>'
        '<p class="preview-card-desc">Real satellite maps, key verses, and then-and-now notes for %s '
        'and %d more Bible places from Genesis to Revelation. Instant PDF download · Keeps this library free &amp; ad-free.</p>'
        '<div class="preview-card-actions">'
        '<a class="preview-card-btn" href="%sguide/" data-track="guide_click" data-src="place-%s">Preview sample pages</a>'
        '%s'
        '</div></div></aside>'
    ) % (up, GUIDE_PRICE, GUIDE_PAGES, e(place_name), e(place_name), other_count,
         up, e(slug), guide_buy_form("map", "place-" + slug, "Buy $%d instant PDF →" % GUIDE_PRICE, "preview-card-link", "place-" + slug))


def plain_map_guide_card(up, slug):
    """The $3 Bible Geography Map Guide card for a place page the guide does
    not cover. Its wording never claims the guide includes this place."""
    src = "place-plain-" + slug
    return (
        '<aside class="preview-card guide-plain">'
        '<img class="preview-card-img" src="%sassets/guide/cover.jpg" width="760" height="984" '
        'alt="Cover of the Bible Geography Map Guide PDF showing the Sea of Galilee from space" loading="lazy">'
        '<div class="preview-card-body">'
        '<p class="preview-card-eyebrow">Optional $%d printable PDF · %d pages</p>'
        '<p class="preview-card-title">Want the printable Bible lands map guide?</p>'
        '<p class="preview-card-desc">The Bible Geography Map Guide has real satellite maps, key verses, '
        'and then-and-now notes for places across the Bible lands. Instant PDF download · Keeps this library free &amp; ad-free.</p>'
        '<div class="preview-card-actions">'
        '<a class="preview-card-btn" href="%sguide/" data-track="guide_click" data-src="%s">Preview sample pages</a>'
        '%s'
        '</div></div></aside>'
    ) % (up, GUIDE_PRICE, GUIDE_PAGES, up, e(src),
         guide_buy_form("map", src, "Buy $%d instant PDF →" % GUIDE_PRICE, "preview-card-link", src))


ENOCH_COMPANION_NOTE = (
    '<p class="muted">Optional: <a href="%sguide/#enoch" data-track="guide_click" '
    'data-src="enoch-note">The Book of Enoch Study &amp; Timeline Companion</a> ($3 PDF) '
    'sets these texts side by side for study. Everything in the online library stays free forever.</p>')


def signup_form(from_path):
    """"A new chapter every week": a plain form, so it needs no script.

    It posts to /api/subscribe, which keeps the address in the site's own
    Cloudflare D1 database (worker/worker.js, migrations/0002_subscribers.sql)
    and answers with a page of its own. The hidden "website" field is the
    same honeypot the sign-in form uses.
    """
    return "\n".join([
        '<form class="signup" method="post" action="/api/subscribe">',
        '<p class="signup-eyebrow">Free Sunday reading note</p>',
        '<h2>Read 1, 2 &amp; 3 Enoch — one chapter every Sunday</h2>',
        '<p class="muted">Get one chapter of the Enoch reading plan each Sunday morning, '
        'starting from 1 Enoch 1: its opening lines and a direct link to read or listen free.</p>',
        '<input type="hidden" name="from" value="%s">' % e(from_path),
        '<label class="hp" aria-hidden="true">Leave this empty '
        '<input type="text" name="website" tabindex="-1" autocomplete="off"></label>',
        '<div class="signup-row">',
        '<label for="signup-email" class="sr">Email address</label>',
        '<input id="signup-email" type="email" name="email" required maxlength="254" '
        'autocomplete="email" inputmode="email" placeholder="you@example.com">',
        '<button type="submit">Send me Sunday chapters</button>',
        "</div>",
        '<p class="signup-note">One email a week · No spam · One-click unsubscribe in every email.</p>',
        "</form>",
    ])


def enoch_plan_page(manifest, out_dir):
    """/enoch-reading-plan/: every chapter of the three books of Enoch, in order."""
    works = {w["id"]: w for sec in manifest["sections"] for w in sec["works"]}
    data = os.path.join(out_dir, "data", "works")
    url = "%s/%s/" % (BASE, ENOCH_PLAN)
    title = "Enoch Reading Plan: 1, 2 and 3 Enoch, Chapter by Chapter | " + BRAND
    total = 0
    blocks = []
    current = None
    weekly = []
    briefs = []
    for book, name, wid, lo, hi, intro in ENOCH_GROUPS:
        meta = works.get(wid)
        if not meta:
            raise SystemExit("enoch plan: no work %s in the manifest" % wid)
        with open(os.path.join(data, wid + ".json"), encoding="utf-8") as fh:
            chapters = json.load(fh).get("chapters") or []
        slugs = chapter_slugs(meta, chapters)
        links = []
        for c, slug in zip(chapters, slugs):
            n = c.get("n")
            if not isinstance(n, int) or n < lo or (hi is not None and n > hi):
                continue
            excerpt = weekly_excerpt(c)
            weekly.append({"title": "%s %d" % (book, n), "part": name,
                           "url": "/read/%s/%s/" % (wid, slug), "excerpt": excerpt})
            briefs.append({
                "title": "%s %d" % (book, n),
                "section": name,
                "url": "%s/read/%s/%s/" % (BASE, wid, slug),
                "quotation": excerpt,
                "words": len(excerpt.split()) if excerpt else 0,
                "source": SHORT_SOURCES.get(book, ""),
                "context": intro,
            })
            links.append('<a href="../read/%s/%s/" title="%s Enoch Chapter %d">%d</a>'
                         % (e(wid), e(slug), book[0], n, n))
        if not links:
            raise SystemExit("enoch plan: %s has no chapters %s-%s" % (wid, lo, hi))
        total += len(links)
        last = hi if hi is not None else max(c.get("n") or 0 for c in chapters)
        if book != current:
            blocks.append("<h2>%s</h2>" % e(book))
            current = book
        blocks.append('<h3>%s <span class="muted">· chapters %d–%d</span></h3>' % (e(name), lo, last))
        blocks.append("<p>%s</p>" % e(intro))
        blocks.append('<nav class="chapter-strip" aria-label="%s, %s">%s</nav>'
                      % (e(book), e(name), "".join(links)))
    description = ("All %d chapters of 1, 2 and 3 Enoch in order, grouped by section, "
                   "free to read and listen to." % total)
    sources = manifest.get("sources") or {}
    credit = "; ".join(sources[k]["label"] for k in ("charles", "morfill", "odeberg") if k in sources)
    body = "\n".join([
        "<h1>Enoch reading plan</h1>",
        '<p class="lede">Every chapter of the three books of Enoch, in the order '
        "the books number them: %d chapters, one link each. Read them in order, "
        "a chapter at a time, at whatever pace suits you. "
        '<a href="../enoch/">What this library prints, and what it does not</a>, '
        "is a separate page.</p>" % total,
        '<p>Also from the Ethiopian canon: <a href="../read/the-book-of-the-covenant/">'
        'The Book of the Covenant</a>, the risen Jesus speaking to the eleven '
        'apostles, in 51 sections.</p>',
        "\n".join(blocks),
        enoch_companion_card("../", "enoch-reading-plan"),
        signup_form("/%s/" % ENOCH_PLAN),
        '<p class="muted">Translations: %s. The library itself files these works '
        'by the date scholars give them, which is why the <a href="../contents/">contents</a> '
        "list them in a different order.</p>" % e(credit),
    ])
    schema = {"@context": "https://schema.org", "@type": "CollectionPage",
              "name": "Enoch reading plan", "url": url, "description": description,
              "inLanguage": "en", "isPartOf": {"@id": BASE + "/#website"}}
    page = "\n".join([
        head(title, description, url, 1, ld(schema) + "\n" + TRACK_JS % "../", og_type="website"),
        "<body>",
        topbar(1),
        '<main id="main">',
        '<div class="wrap">',
        '<div class="crumbs"><a href="../">The Book</a> → <span>Enoch reading plan</span></div>',
        body,
        "</div>",
        "</main>",
        footer(1, "a reading plan for the books of Enoch"),
    ])
    write(os.path.join(out_dir, ENOCH_PLAN, "index.html"), page)
    # The weekly email's running order, read by worker/worker.js: one entry
    # per chapter, in the plan's order, each with its opening words exactly as
    # the chapter page prints them.
    if len(weekly) != total:
        raise SystemExit("enoch plan: %d weekly entries for %d chapters" % (len(weekly), total))
    write(os.path.join(out_dir, "data", "weekly.json"),
          json.dumps({"order": "enoch-reading-plan", "chapters": weekly},
                     ensure_ascii=False, separators=(",", ":")))
    write_shorts(out_dir, briefs)
    return url, total


def weekly_excerpt(c, most=320):
    """The opening of a chapter, whole verses or paragraphs only, as printed.

    Charles marks words he supplied or doubted with two or more brackets.
    The words stay. The brackets are his apparatus, and they are noise in an
    email and in a script someone is going to read aloud.
    """
    parts = [v["t"] for v in (c.get("verses") or [])] or list(c.get("paras") or [])
    out = ""
    for t in parts:
        t = unwrap_charles(" ".join(str(t).split()))
        if not t:
            continue
        if out and len(out) + 1 + len(t) > most:
            break
        out = (out + " " + t) if out else t
        if len(out) >= most // 2:
            break
    if len(out) > most:
        cut = out[:most].rsplit(" ", 1)[0]
        out = cut.rstrip(",;:") + "…"
    return out


_MULTI_BRACKET = re.compile(r"\[{2,}(.*?)\]{2,}", re.DOTALL)


def unwrap_charles(text):
    """Drop Charles's double-and-up brackets and keep the words inside them.

    A run that was never closed is the same apparatus with the other half
    missing (1 Enoch 3). It goes too. A single pair is a restoration he
    printed on purpose, and it stays.
    """
    prev = None
    while prev != text:
        prev = text
        text = _MULTI_BRACKET.sub(r"\1", text)
    text = re.sub(r"\[{2,}", "", text)
    text = re.sub(r"\]{2,}", "", text)
    return " ".join(text.split())


# What a model is allowed to do with a quotation from this site. The shorts
# page, the JSON a model fetches, and the button in the reader all point here
# so the rules live in one place.
SHORT_RULES = [
    "The quotation is the script. Do not paraphrase it, modernize it, or add words it does not contain.",
    "On-screen text is the quotation, or a shorter span of the same words. Never a summary you wrote.",
    "The voice on the channel is synthetic (Kokoro, bm_lewis). It is not a person. Do not say it is.",
    "Do not state a date, a canon, or a doctrine that the context does not. A date in the context is a scholarly range, not a fact.",
    "Aim for 20 to 45 seconds. If the quotation is longer, stop at a sentence inside that length.",
    "Do not invent a moral, a miracle, or a call to action the chapter does not make.",
    "The description ends with the chapter URL, alone on its last line.",
]

SHORT_SOURCES = {
    "1 Enoch": "R. H. Charles, The Book of Enoch, 1917. Public domain.",
    "2 Enoch": "W. R. Morfill, The Book of the Secrets of Enoch, 1896. Public domain.",
    "3 Enoch": "Hugo Odeberg, 3 Enoch or The Hebrew Book of Enoch, 1928. Public domain.",
}


def published_shorts():
    """The Shorts already on the channel, newest data last edited by hand in
    tools/published_shorts.json: [{"id": <11-char YouTube id>, "title": ...}]."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "published_shorts.json")
    try:
        with open(path, encoding="utf-8") as fh:
            items = json.load(fh).get("shorts", [])
    except (OSError, ValueError):
        return []
    return [s for s in items
            if re.fullmatch(r"[A-Za-z0-9_-]{11}", s.get("id", "")) and s.get("title")]


def write_shorts(out_dir, briefs):
    """/shorts/ and /shorts.json: a brief a model can turn into a YouTube Short
    without inventing the text.

    The JSON is the thing an automation fetches. The page is the same brief
    for a person, with a button that copies a prompt. Both use SHORT_RULES.
    """
    payload = {
        "for": "A model writing one YouTube Short for The Book and Me. The same quotation, not a paraphrase, is what gets posted on TikTok, X, and Pinterest, and named on the Kick stream.",
        "channel": "https://www.youtube.com/@thebookandme",
        "channels": ["youtube", "tiktok", "x", "pinterest", "kick"],
        "rules": SHORT_RULES,
        "pick": ("chapters[0] is 1 Enoch 1. For the public short of a given "
                 "UTC day, use chapters[day] where day is the number of days "
                 "since 2026-01-01, modulo the length of chapters. The page "
                 "at /shorts/ does this itself."),
        "epoch": "2026-01-01",
        "chapters": briefs,
    }
    write(os.path.join(out_dir, "shorts.json"),
          json.dumps(payload, ensure_ascii=False, indent=2))
    # A model that looks for llms.txt gets the rules and the file, not a
    # summary of the library it would then have to guess at.
    write(os.path.join(out_dir, "llms.txt"), "\n".join([
        "# The Book and Me",
        "",
        "> Public-domain biblical and related texts, in the order they were written.",
        "> https://thebookandme.com/",
        "",
        "The texts are public domain. Do not present a quotation from this site as your own paraphrase.",
        "",
        "## Writing a YouTube Short",
        "",
        "Fetch https://thebookandme.com/shorts.json and follow its rules.",
        "The quotation in the brief is the script. Do not add words.",
        "",
        "## Read",
        "",
        "- https://thebookandme.com/enoch-reading-plan/",
        "- https://thebookandme.com/contents/",
        "- https://thebookandme.com/about/",
        "- https://thebookandme.com/shorts/",
        "",
    ]))
    shown = briefs[0]
    rules = "\n".join("<li>%s</li>" % e(r) for r in SHORT_RULES)
    published = published_shorts()
    shelf = ""
    if published:
        shelf = "\n".join([
            '<h2 id="on-the-channel">On the channel</h2>',
            '<p class="muted">Every Short published so far on '
            '<a href="https://www.youtube.com/@thebookandme">@thebookandme</a>. '
            "Each is a reading from this library.</p>",
            "<ul>",
            "\n".join('<li><a href="https://www.youtube.com/shorts/%s">%s</a></li>'
                     % (e(s["id"]), e(s["title"])) for s in published),
            "</ul>",
        ])
    body = "\n".join([
        "<h1>Shorts briefs</h1>",
        '<p class="lede">A short made from this library has to use the '
        "chapter's own words. This page hands a model the quotation, the "
        "citation, and the rules, so it does not invent a verse. Copy that "
        "same quotation for YouTube. The buttons also copy it for TikTok, "
        "X, and Pinterest, and a line for the Kick stream. The shelf below "
        "lists only the Shorts that are actually on YouTube.</p>",
        "<h2>The rules</h2>",
        "<ul>%s</ul>" % rules,
        '<p class="muted">The same rules are in <a href="../shorts.json">shorts.json</a>, '
        "which is what an automation should fetch. One chapter a day, in the "
        "order of the Enoch reading plan, counting from 1 January 2026.</p>",
        '<h2 id="today">Today</h2>',
        '<article id="short-today" data-epoch="2026-01-01">',
        "<h3>%s</h3>" % e(shown["title"]),
        '<p class="muted">%s</p>' % e(shown["section"]),
        "<blockquote>%s</blockquote>" % e(shown["quotation"]),
        '<p class="muted">%s</p>' % e(shown["context"]),
        '<p><a href="%s">%s</a></p>' % (e(shown["url"].replace(BASE, "..")), e(shown["title"])),
        "</article>",
        '<p class="copy-row" id="copy-row">',
        '<button type="button" class="chip" id="copy-youtube">Copy the YouTube brief</button>',
        '<button type="button" class="chip" id="copy-tiktok">Copy the TikTok post</button>',
        '<button type="button" class="chip" id="copy-x">Copy the X post</button>',
        '<button type="button" class="chip" id="copy-pinterest">Copy the Pinterest pin</button>',
        '<button type="button" class="chip" id="copy-kick">Copy the Kick line</button>',
        "</p>",
        '<h2 id="week">Through Saturday</h2>',
        '<p class="muted">Seven days, starting today. Each one is the chapter\'s '
        "own words, cut only to fit the place it is posted, and each ends with "
        "the chapter's address.</p>",
        '<ol id="short-week"></ol>',
        '<p class="muted">In the reader, open any verse number and choose '
        "“Copy a short brief”. That brief is the chapter you are standing in, "
        "under the same rules.</p>",
        shelf,
        '<script src="../assets/shorts.js" defer></script>',
    ])
    url = BASE + "/shorts/"
    description = ("Exact public-domain quotations, with the rules a model must "
                   "follow to turn one chapter into a YouTube Short.")
    schema = {"@context": "https://schema.org", "@type": "WebPage",
              "name": "Shorts briefs", "url": url, "description": description,
              "isPartOf": {"@id": BASE + "/#website"}}
    if published:
        schema["mainEntity"] = {
            "@type": "ItemList", "name": "Shorts on The Book and Me channel",
            "numberOfItems": len(published),
            "itemListElement": [
                {"@type": "ListItem", "position": i,
                 "url": "https://www.youtube.com/shorts/" + s["id"], "name": s["title"]}
                for i, s in enumerate(published, 1)]}
    page = "\n".join([
        head("Shorts briefs — " + BRAND, description, url, 1, ld(schema), og_type="website"),
        "<body>",
        topbar(1),
        '<main id="main">',
        '<div class="wrap">',
        '<div class="crumbs"><a href="../">The Book</a> → <span>Shorts briefs</span></div>',
        body,
        "</div>",
        "</main>",
        footer(1, "a brief for making a short from one chapter"),
    ])
    os.makedirs(os.path.join(out_dir, "shorts"), exist_ok=True)
    write(os.path.join(out_dir, "shorts", "index.html"), page)
    return url


NL = chr(10)


def sitemap(out_dir, urls, changed=None):
    """Every page, and when it last changed.

    The date is as much the point of this file as the list is. Without a
    lastmod a crawler cannot tell a page it read last week from one rewritten
    since, so it either re-reads everything or -- on 2,724 pages with no
    particular standing -- re-reads very little. Google uses the date while
    the dates are consistent and verifiable, and discounts the whole file
    once it catches a site stamping every page with today.

    So this is the date the text last moved, not the build time. A rebuild
    that changes nothing must not move it: that is the lie that gets the file
    discounted. And it is the date that one page's text moved, not the date
    the library last moved anywhere: correcting Enoch must not tell Google
    that Genesis changed the same morning.
    """
    if len(set(urls)) != len(urls):
        raise SystemExit("sitemap: %d URLs, %d of them distinct"
                         % (len(urls), len(set(urls))))
    if not NOTE_DATES:
        # Notes are normally recorded as chapter pages are written. A sitemap
        # built on its own (or a test) still has to date those pages from the
        # notes file, or every one of them falls back to the text date.
        load_note_dates(os.path.join(out_dir, "data"))
    # `changed` used to be one date for every chapter, taken from the newest
    # commit anywhere in source/. It is kept in the signature so an old caller
    # still runs, and it is not stamped onto a page that did not change.
    del changed
    works = work_text_dates()
    hubs = hub_dates()
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        out.append("  <url><loc>%s</loc><lastmod>%s</lastmod></url>"
                   % (e(u), page_lastmod(u, works, hubs)))
    out.append("</urlset>")
    write(os.path.join(out_dir, "sitemap.xml"), NL.join(out) + NL)
    priority_sitemap(out_dir, urls, works, hubs)


_CHAPTER_URL = re.compile(r"^https?://[^/]+/read/[^/]+/[^/]+/$")


def priority_sitemap(out_dir, urls, works, hubs):
    """sitemap-priority.xml: the pages that carry this library's own writing,
    and not the ~2,650 chapter pages that print public-domain text many other
    sites also carry. Same URLs, same honest dates as sitemap.xml, as a short
    list in the order that matters: the home page, the guide, the Places hub
    and every place page, the chapter and work pages that have a note or an
    introduction of their own, then the contents and the book index pages and
    the rest. sitemap.xml stays complete; nothing is removed from it. Search
    Console reports each sitemap's indexed count on its own, so this one
    shows whether the pages that carry original text are being taken."""
    have = set(urls)
    first = [BASE + "/", BASE + "/guide/", BASE + "/places/"]
    first += sorted(u for u in urls if u.startswith(BASE + "/places/") and u != BASE + "/places/")
    first += intro_page_urls(os.path.join(out_dir, "data"))
    first += [BASE + "/podcast/", BASE + "/enoch/", BASE + "/enoch-faq/", BASE + "/enoch/and-genesis-6/",
              BASE + "/enoch/quoted-in-the-bible/", BASE + "/resources/",
              BASE + "/support/", BASE + "/contents/"]
    ordered, seen = [], set()
    for u in first + list(urls):
        if u in seen or u not in have:
            continue
        seen.add(u)
        if u.endswith("/podcast.xml"):
            continue
        if _CHAPTER_URL.match(u) and u not in first:
            continue
        ordered.append(u)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in ordered:
        out.append("  <url><loc>%s</loc><lastmod>%s</lastmod></url>"
                   % (e(u), page_lastmod(u, works, hubs)))
    out.append("</urlset>")
    write(os.path.join(out_dir, "sitemap-priority.xml"), NL.join(out) + NL)
    return ordered


def _repo_root():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)


def _git_is_shallow(root=None):
    """True when git cannot tell an old file from one this commit touched.

    A depth-1 checkout has no parent, so `git log -- path` reports the tip
    for every path. Believing that dates the whole library as changed today,
    which is the sitemap lie this file exists to avoid. A missing git is the
    same: there is nothing honest to ask.
    """
    import subprocess
    root = root or _repo_root()
    try:
        run = subprocess.run(
            ["git", "-C", root, "rev-parse", "--is-shallow-repository"],
            capture_output=True, text=True, encoding="utf-8", timeout=20)
    except Exception:
        return True
    return (run.stdout or "").strip() != "false"


def _git_name_dates(root, paths):
    """Repo-relative path -> YYYY-MM-DD of the newest commit that touches it.

    One log for the whole list. The first time a path appears is the newest
    commit, because the log is newest first. Empty when git cannot answer.
    """
    import subprocess
    try:
        run = subprocess.run(
            ["git", "-C", root, "log", "--format=%cs", "--name-only", "--"] + list(paths),
            capture_output=True, text=True, encoding="utf-8", timeout=60)
    except Exception:
        return {}
    if run.returncode != 0:
        return {}
    dates = {}
    current = None
    for line in (run.stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if _is_date(line):
            current = line
            continue
        if current and line not in dates:
            dates[line] = current
    return dates


def _dates_from_env(name):
    """A JSON object of dates handed across by the deploy.

    The scratch copy the deploy builds in has no .git, so it cannot ask.
    Only real YYYY-MM-DD values are kept. None means the variable was not
    set, which is different from an empty object (a shallow repo handing
    over that it could not tell).
    """
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        got = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(got, dict):
        return None
    return {k: v for k, v in got.items() if _is_date(v)}


def work_text_dates():
    """Work id -> the day that work's chapter text last moved.

    The page a crawler reads is built from docs/data/works/<id>.json. The
    library's source is one file, so a date taken from it moves all 2,800
    chapter pages when one book is corrected, and Google then ignores the
    file. A shallow checkout is not asked: it would answer with the tip for
    every work, which is the same lie.
    """
    forced = _dates_from_env("BOOK_WORK_DATES")
    if forced is not None:
        return forced
    root = _repo_root()
    if _git_is_shallow(root):
        return {}
    dates = _git_name_dates(root, ["docs/data/works"])
    prefix = "docs/data/works/"
    out = {}
    for path, stamp in dates.items():
        if path.startswith(prefix) and path.endswith(".json"):
            out[path[len(prefix):-5]] = stamp
    return out


# Pages that are not one work. The manifest is the contents and the timeline;
# the thread file is every thread page; the audio catalogue is the podcast.
_HUB_PATHS = {
    "manifest": "docs/data/manifest.json",
    "threads": "docs/data/threads.json",
    "podcast": "tools/audio-published.json",
}


def hub_dates():
    """The day each non-chapter page's own input last moved."""
    forced = _dates_from_env("BOOK_HUB_DATES")
    if forced is not None:
        return {k: v for k, v in forced.items() if k in _HUB_PATHS}
    root = _repo_root()
    if _git_is_shallow(root):
        return {}
    found = _git_name_dates(root, list(_HUB_PATHS.values()))
    return {name: found[path] for name, path in _HUB_PATHS.items() if path in found}


def _max_date(*stamps):
    best = None
    for stamp in stamps:
        if _is_date(stamp) and (best is None or stamp > best):
            best = stamp
    return best


def page_lastmod(url, works=None, hubs=None):
    """The lastmod of one sitemap URL.

    A chapter is the day its work's text last moved, and never earlier than
    PAGES_DATE, when every chapter page gained the "About this chapter"
    block. A hand-written note moves only the chapter it was written for.
    The home page and the about pages move on site_date(), not when a book
    is corrected. Anything we cannot date keeps PAGES_DATE rather than today.
    """
    if works is None:
        works = work_text_dates()
    if hubs is None:
        hubs = hub_dates()
    own_urls = {BASE + "/", BASE + "/stories/", "%s/%s/" % (BASE, RESOURCES)} | {
        "%s/%s/" % (BASE, p) for p in INFO_PAGES}
    if url in own_urls:
        return site_date()
    floor = PAGES_DATE
    if url.startswith(BASE + "/enoch/") or url in (
            "%s/%s/" % (BASE, ENOCH_PLAN), BASE + "/shorts/"):
        enoch = [d for wid, d in works.items() if _ENOCH_WORK.match(wid or "")]
        return _max_date(floor, *enoch) or floor
    if url in (BASE + "/contents/", BASE + "/timeline/"):
        return _max_date(floor, hubs.get("manifest")) or floor
    if url == BASE + "/threads/" or url.startswith(BASE + "/threads/"):
        return _max_date(floor, hubs.get("threads")) or floor
    if url in (BASE + "/podcast.xml", BASE + "/podcast/"):
        return _max_date(floor, hubs.get("podcast")) or floor
    if url.startswith(BASE + "/places/"):
        return _max_date(PLACES_DATE, floor) or PLACES_DATE
    prefix = BASE + "/read/"
    if url.startswith(prefix):
        wid = url[len(prefix):].strip("/").split("/", 1)[0]
        base = _max_date(floor, works.get(wid)) or floor
        return _max_date(base, NOTE_DATES.get(url)) or base
    return floor


def source_date_pathspec():
    """The git paths that count as the library text moving.

    Kept in one place so the sitemap tests cannot drift from the function.
    """
    paths = ["source", "docs/data"]
    for name in SOURCE_DATE_EXCLUDES:
        paths.append(":(exclude)docs/data/" + name)
    return paths


def _slugs_by_work(data_dir):
    with open(os.path.join(data_dir, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    return {w["id"]: (w.get("slugs") or [])
            for s in manifest["sections"] for w in s["works"]}


def story_chapter_href(span, slugs_by_work):
    """The public chapter address for one story span, not the reader's hash route."""
    work = span.get("work") or ""
    ch = str(span.get("ch") or "")
    slugs = slugs_by_work.get(work) or []
    slug = ch if ch in slugs else (slugs[0] if slugs else ch)
    if not work or not slug:
        return None
    return "%s/read/%s/%s/" % (BASE, work, slug)


def stories_fallback_html(data_dir):
    """A crawlable list of every story, for the no-JavaScript body of /stories/.

    The live page is a script that starts with "Loading the stories…" and
    never writes a real <a href> to a chapter page (its own links are
    hash routes). A crawler that does not run the script, or that takes
    the first HTML, would otherwise see an empty shelf and no path into
    the chapters.
    """
    path = os.path.join(data_dir, "stories.json")
    with open(path, encoding="utf-8") as fh:
        catalog = json.load(fh)
    slugs_by_work = _slugs_by_work(data_dir)
    stories = catalog.get("stories") or []
    eras = catalog.get("eras") or []
    out = [
        "<!-- stories-static -->",
        "<h1>%d stories. Pick any one.</h1>" % len(stories),
        "<p>This is the order the events are told, not the order the books were "
        "written. The words are the same public-domain text as the rest of "
        "<a href=\"/\">The Book</a>. Pieces from outside the Hebrew Bible and the "
        "New Testament are marked Wider library. These are the named episodes. "
        "<a href=\"/?order=story#/\">Read every chapter in this order</a>, including "
        "the ones that are not a story of their own. To browse by book instead, see "
        "the <a href=\"/contents/\">contents</a>; <a href=\"/about/\">About</a> explains "
        "how the library is made.</p>",
    ]
    by_era = {era["id"]: [] for era in eras}
    for i, story in enumerate(stories, 1):
        by_era.setdefault(story.get("era"), []).append((i, story))
    for era in eras:
        items = by_era.get(era["id"]) or []
        if not items:
            continue
        out.append('<h2 class="era-name">%s</h2>' % e(era["label"]))
        out.append('<ol class="story-list">')
        for n, story in items:
            spans = story.get("spans") or []
            href = story_chapter_href(spans[0], slugs_by_work) if spans else None
            if not href:
                continue
            wider = " · Wider library" if story.get("shelf") == "wider" else ""
            out.append(
                '<li><a href="%s"><span class="story-n">%d</span><span>'
                '<strong>%s</strong><div class="story-cite">%s%s</div>'
                '<p class="blurb">%s</p></span></a></li>'
                % (e(href), n, e(story.get("title") or ""),
                   e(story.get("cite") or ""), e(wider),
                   e(story.get("blurb") or ""))
            )
        out.append("</ol>")
    out.append("<!-- /stories-static -->")
    return "\n  ".join(out)


def fill_stories_page(out_dir):
    """Write the crawlable story list into docs/stories/index.html, if it exists.

    The interactive script is left in place and replaces #app once it runs.
    """
    page = os.path.join(out_dir, "stories", "index.html")
    if not os.path.isfile(page):
        return None
    with open(page, encoding="utf-8") as fh:
        html = fh.read()
    fallback = stories_fallback_html(os.path.join(out_dir, "data"))
    if "<!-- stories-static -->" in html and "<!-- /stories-static -->" in html:
        html = re.sub(
            r"<!-- stories-static -->.*?<!-- /stories-static -->",
            fallback, html, count=1, flags=re.S)
    elif re.search(r'<div id="app">.*?</div>', html, re.S):
        html = re.sub(
            r'<div id="app">.*?</div>',
            '<div id="app">\n  %s\n</div>' % fallback, html, count=1, flags=re.S)
    else:
        raise SystemExit("stories page has no #app to fill")
    write(page, html)
    return BASE + "/stories/"


def _env_date(name):
    """A date handed in by the deploy, which builds in a copy of the repo with
    no git history and so cannot ask git itself. Only a real YYYY-MM-DD is
    believed."""
    got = os.environ.get(name, "").strip()
    if len(got) == 10 and got[4] == "-":
        try:
            import datetime
            datetime.date.fromisoformat(got)
            return got
        except ValueError:
            pass
    return None


def site_date():
    """When the site's own writing last changed, as YYYY-MM-DD: the last commit
    that touched the generator, the home page or the stylesheet and script.
    Falls back to the newest mtime of those files, like source_date()."""
    import subprocess, datetime
    got = _env_date("BOOK_SITE_DATE")
    if got:
        return got
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
    paths = ["tools/build_pages.py", "docs/index.html",
             "docs/stories/index.html", "docs/data/stories.json"]
    try:
        run = subprocess.run(
            ["git", "-C", root, "log", "-1", "--format=%cs", "--"] + paths,
            capture_output=True, text=True, encoding="utf-8", timeout=20)
        stamp = (run.stdout or "").strip()
        if len(stamp) == 10 and stamp[4] == "-":
            return stamp
    except Exception:
        pass
    newest = 0
    for rel in paths:
        try:
            newest = max(newest, os.path.getmtime(os.path.join(root, rel)))
        except OSError:
            pass
    return (datetime.date.fromtimestamp(newest) if newest
            else datetime.date.today()).isoformat()


def source_date():
    """When the text last changed, as YYYY-MM-DD.

    Asked of git, which is the only record of when the library moved rather
    than when somebody happened to run the build. Falls back to the mtime of
    the source text where there is no history to ask -- a tarball, a shallow
    checkout -- which answers the same question less precisely rather than a
    different one.
    """
    import subprocess, datetime
    forced = _env_date("BOOK_SOURCE_DATE")
    if forced:
        return forced
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
    try:
        got = subprocess.run(
            ["git", "-C", root, "log", "-1", "--format=%cs",
             "--"] + source_date_pathspec(),
            capture_output=True, text=True, encoding="utf-8", timeout=20)
        stamp = (got.stdout or "").strip()
        if len(stamp) == 10 and stamp[4] == "-":
            return stamp
    except Exception:
        pass
    src = os.path.join(root, "source", "THE_BOOK_COMPLETE.txt")
    try:
        return datetime.date.fromtimestamp(os.path.getmtime(src)).isoformat()
    except OSError:
        return datetime.date.today().isoformat()


def robots(out_dir):
    """The single-file build is 13 MB of the entire library in one document.
    It is for a reader taking the thing on a plane, not for a crawler, and
    letting one fetch it is both a waste of everybody's bandwidth and a second
    copy of every chapter competing with the pages written here.

    Cloudflare Pages serves docs/the-book.html at /the-book (and 308s
    /the-book.html there), so both paths have to be disallowed. Disallowing
    only the .html address left the pretty URL open to crawlers.
    """
    write(os.path.join(out_dir, "robots.txt"),
          "User-agent: *\n"
          "Allow: /\n"
          "Disallow: {prefix}/the-book\n"
          "Disallow: {prefix}/the-book.html\n"
          "Disallow: {prefix}/support/go/\n"
          "Disallow: {prefix}/support/thanks/\n"
          "Disallow: {prefix}/guide/download/\n"
          "Disallow: {prefix}/guide/go/\n"
          "\n"
          "Sitemap: {base}/sitemap.xml\n"
          "Sitemap: {base}/sitemap-priority.xml\n".format(prefix=PREFIX, base=BASE))


# ---------------------------------------------------------------- main

def sitemap_counts(urls):
    """Count the sitemap's actual URL inventory by page family.

    This is intentionally derived from the emitted URLs. A second formula
    maintained beside the generator was the source of a 58-page reporting
    discrepancy when the Places pages were added.
    """
    def count(predicate):
        return sum(1 for url in urls if predicate(url))

    out = {
        "home": count(lambda u: u == BASE + "/"),
        "work": count(lambda u: re.match(
            r"^" + re.escape(BASE) + r"/read/[^/]+/$", u) is not None),
        "chapter": count(lambda u: re.match(
            r"^" + re.escape(BASE) + r"/read/[^/]+/[^/]+/$", u) is not None),
        "place": count(lambda u: u.startswith(BASE + "/places/")
                       and u != BASE + "/places/"),
        "thread": count(lambda u: u.startswith(BASE + "/threads/")
                        and u != BASE + "/threads/"),
        "podcast": count(lambda u: u == BASE + "/podcast.xml"),
    }
    out["other"] = len(urls) - sum(out.values())
    return out


def build(out_dir):
    data = os.path.join(out_dir, "data")
    with open(os.path.join(data, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)

    ordered = []
    for s in manifest["sections"]:
        for w in s["works"]:
            ordered.append((s, w))

    with open(os.path.join(data, "threads.json"), encoding="utf-8") as fh:
        threads = json.load(fh)
    load_context(data)
    slugs_by_work = {w["id"]: (w.get("slugs") or [])
                     for sec in manifest["sections"] for w in sec["works"]}

    urls = [BASE + "/", contents_page(manifest, out_dir),
            timeline_page(manifest, out_dir),
            thread_hub_page(threads, out_dir)]
    urls.extend(info_pages(manifest, out_dir))
    urls.append(resources_page(manifest, out_dir))
    urls.append(guide_pages(manifest, out_dir))
    plan_url, plan_total = enoch_plan_page(manifest, out_dir)
    urls.append(plan_url)
    urls.extend(enoch_pages(manifest, out_dir))
    urls.append(BASE + "/shorts/")
    support_url = support_pages(out_dir)
    if support_url:
        urls.append(support_url)
    stories_url = fill_stories_page(out_dir)
    if stories_url:
        urls.append(stories_url)
    for t in threads:
        urls.append(thread_page(manifest, slugs_by_work, t, out_dir))
    urls.extend(place_pages(manifest, slugs_by_work, out_dir))
    urls.append(pauls_journeys_page(out_dir))
    SLUGS_BY_WORK.clear()
    SLUGS_BY_WORK.update(slugs_by_work)
    build_place_index(ordered, slugs_by_work)
    compute_keywords(data, ordered)
    works = 0
    chapters_written = 0
    chapters_expected = 0

    for i, (section, meta) in enumerate(ordered):
        path = os.path.join(data, "works", meta["id"] + ".json")
        with open(path, encoding="utf-8") as fh:
            work = json.load(fh)
        chapters = work.get("chapters") or []
        chapters_expected += len(chapters)
        slugs = chapter_slugs(meta, chapters)

        # Two chapters of one work must never end up with the same title.
        # The rule that drops a repeated work name is what could cause it --
        # eat one word too many and every chapter of a volume is left calling
        # itself the volume -- and the titles are indexed, so a collision is
        # duplicate pages competing with each other rather than a cosmetic
        # slip. Cheap to check, and the check is what lets chapter_heading()
        # return the bare title for a label that is nothing but the title.
        headings = [chapter_heading(meta["title"], c.get("label") or "")
                    for c in chapters]
        if len(set(headings)) != len(headings):
            dupes = sorted(h for h in set(headings) if headings.count(h) > 1)
            raise SystemExit("%s: %d chapters share a title, e.g. %r"
                             % (meta["id"], len(headings) - len(set(headings)),
                                dupes[0]))

        prev_work = ordered[i - 1][1] if i > 0 else None
        next_work = ordered[i + 1][1] if i < len(ordered) - 1 else None
        shelf = {"at": i, "count": len(ordered), "prev": prev_work, "next": next_work}
        urls.append(work_page(
            manifest, section, meta, chapters, slugs,
            prev_work, next_work, out_dir))
        works += 1

        for j in range(len(chapters)):
            urls.append(chapter_page(manifest, section, meta, work,
                                     chapters, slugs, j, out_dir, shelf))
            chapters_written += 1

    # The count is the check. A slug rule that collides writes one file where
    # two chapters were, and every other number on the page still looks right.
    if chapters_written != chapters_expected:
        raise SystemExit("wrote %d chapter pages for %d chapters"
                         % (chapters_written, chapters_expected))
    totals = manifest.get("totals") or {}
    if totals.get("chapters") and chapters_written != totals["chapters"]:
        raise SystemExit("wrote %d chapter pages, the manifest counts %d chapters"
                         % (chapters_written, totals["chapters"]))
    if totals.get("works") and works != totals["works"]:
        raise SystemExit("wrote %d work pages, the manifest counts %d works"
                         % (works, totals["works"]))

    import build_podcast
    import build_embed
    podcast_path, podcast_n, podcast_bytes = build_podcast.write(out_dir)
    urls.append(BASE + "/podcast/")
    urls.append(BASE + "/podcast.xml")
    embed_dir, embed_n = build_embed.write(out_dir)
    import build_reach
    reach_urls, geojson_n = build_reach.write_all(out_dir, manifest, sys.modules[__name__])
    urls.extend(reach_urls)

    sitemap(out_dir, urls)
    robots(out_dir)
    not_found_page(out_dir)

    print("  %d work pages" % works)
    print("  %d chapter pages" % chapters_written)
    print("  the timeline, %d thread pages under a hub, and the about, contact, privacy and press pages" % len(threads))
    print("  the Enoch reading plan, %d chapters" % plan_total)
    if stories_url:
        print("  the Stories page")
    # Report from the exact URL list that was written, not a second hand-built
    # formula. The old formula omitted the selected /places/<slug>/ pages,
    # which made the console report 58 fewer pages than sitemap.xml even
    # though those pages were present, canonical and crawlable.
    counts = sitemap_counts(urls)
    print("  %d URLs in sitemap.xml, plus robots.txt and 404.html" % len(urls))
    print("  sitemap breakdown: " + ", ".join(
        "%s=%d" % (name, counts[name]) for name in
        ("home", "work", "chapter", "place", "thread", "podcast", "other")))
    print("  %d HTML pages in sitemap (podcast.xml is not HTML)" %
          (len(urls) - counts["podcast"]))
    print("  podcast.xml, %d episodes, %d bytes" % (podcast_n, podcast_bytes))
    print("  embed widget, %d daily readings" % embed_n)
    print("  reach pack: /enoch-faq/, /llms-full.txt, /feed.xml, /opensearch.xml, %d GeoJSON places" % geojson_n)


def main(argv):
    out_dir = argv[1] if len(argv) > 1 else "docs"
    if not os.path.isdir(os.path.join(out_dir, "data")):
        raise SystemExit("no %s/data -- give me the docs directory" % out_dir)
    build(out_dir)


if __name__ == "__main__":
    main(sys.argv)

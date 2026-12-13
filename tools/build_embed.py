#!/usr/bin/env python3
"""A small iframe-able daily-reading page, plus a snippet for other sites.

    python3 tools/build_embed.py docs

The widget is static HTML and a few kilobytes of data. It does not load
the reader, does not register a service worker, and does not touch
localStorage, so it cannot interfere with the diary, saved passages, or
Listen on the main site.
"""
from __future__ import annotations

import json
import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio_catalog  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://thebookandme.com"
EXCERPT = 100
START = "2026-01-01"  # day 0 of the cycle, America/New_York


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


def readings(data_dir, catalog=None):
    catalog = catalog if catalog is not None else audio_catalog.load()
    with open(os.path.join(data_dir, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    with open(os.path.join(data_dir, "story-order.json"), encoding="utf-8") as fh:
        order = json.load(fh)
    by_id = {}
    for section in manifest.get("sections") or []:
        for work in section.get("works") or []:
            by_id[work["id"]] = work

    import build_pages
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
            if i >= len(chapters) or i >= len(slugs):
                continue
            chapter = chapters[i]
            heading = build_pages.short_heading(
                meta, chapter,
                build_pages.chapter_heading(meta["title"], chapter.get("label") or ""))
            item = {
                "t": heading,
                "u": "/read/%s/%s/" % (wid, slugs[i]),
                "e": _opening(chapter),
            }
            if audio_catalog.has(wid, i, catalog):
                # Flag only: embed.js builds the public archive URL, so
                # 1,800 copies of the same prefix do not bloat the widget.
                item["w"] = wid
                item["i"] = i
            out.append(item)
    return out


WIDGET_CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: transparent; }
body {
  font: 16px/1.45 Georgia, "Times New Roman", Times, serif;
  color: #12201a;
  background: #f6f1e4;
  border: 1px solid #c8bfa6;
  border-radius: 10px;
  padding: 0.9rem 1rem 0.85rem;
}
@media (prefers-color-scheme: dark) {
  body { color: #f0ead8; background: #0b1b3a; border-color: #2a3d6a; }
}
.kicker {
  font: 700 0.68rem/1.2 system-ui, sans-serif;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #7a5b18;
  margin: 0 0 0.35rem;
}
@media (prefers-color-scheme: dark) { .kicker { color: #d7b056; } }
h1 { font-size: 1.15rem; line-height: 1.25; margin: 0 0 0.4rem; font-weight: 700; }
.excerpt { margin: 0 0 0.75rem; }
.excerpt p { margin: 0; }
audio { width: 100%; margin: 0 0 0.7rem; height: 2rem; }
.links { font: 0.85rem/1.4 system-ui, sans-serif; }
a { color: #12295f; }
@media (prefers-color-scheme: dark) { a { color: #d7b056; } }
.brand { opacity: 0.8; }
noscript p { margin: 0 0 0.6rem; font: 0.9rem/1.4 system-ui, sans-serif; }
""".strip()

WIDGET_JS = """
(function () {
  "use strict";
  var START = "START_DATE";
  var data = window.TBM_READINGS || [];
  if (!data.length) return;

  function todayInNewYork() {
    var parts = new Intl.DateTimeFormat("en-US", {
      timeZone: "America/New_York",
      year: "numeric", month: "2-digit", day: "2-digit"
    }).formatToParts(new Date());
    var got = {};
    parts.forEach(function (p) { got[p.type] = p.value; });
    return got.year + "-" + got.month + "-" + got.day;
  }

  function daysBetween(from, to) {
    var a = Date.parse(from + "T00:00:00Z");
    var b = Date.parse(to + "T00:00:00Z");
    return Math.floor((b - a) / 86400000);
  }

  var iso = todayInNewYork();
  var n = daysBetween(START, iso);
  if (!(n >= 0)) n = 0;
  var item = data[n % data.length];
  var root = document.getElementById("reading");
  if (!root || !item) return;
  root.innerHTML = "";

  var kicker = document.createElement("p");
  kicker.className = "kicker";
  kicker.textContent = "Today's reading";
  var h = document.createElement("h1");
  h.textContent = item.t;
  var ex = document.createElement("div");
  ex.className = "excerpt";
  var p = document.createElement("p");
  p.textContent = item.e || "";
  ex.appendChild(p);
  root.appendChild(kicker);
  root.appendChild(h);
  root.appendChild(ex);
  if (item.w != null && item.i != null) {
    var audio = document.createElement("audio");
    audio.setAttribute("controls", "");
    audio.setAttribute("preload", "none");
    audio.src = "https://archive.org/download/the-book-read-aloud/" + item.w + "/" + item.i + ".m4a";
    root.appendChild(audio);
  }
  var links = document.createElement("p");
  links.className = "links";
  var read = document.createElement("a");
  read.href = item.u;
  read.target = "_blank";
  read.rel = "noopener noreferrer";
  read.textContent = "Read " + item.t;
  var brand = document.createElement("a");
  brand.href = "/";
  brand.target = "_blank";
  brand.rel = "noopener noreferrer";
  brand.className = "brand";
  brand.textContent = "The Book and Me";
  links.appendChild(read);
  links.appendChild(document.createTextNode(" · "));
  links.appendChild(brand);
  root.appendChild(links);
})();
""".replace("START_DATE", START)

SNIPPET = (
    '<iframe src="https://thebookandme.com/embed/"\n'
    '        title="Today\'s reading from The Book and Me"\n'
    '        width="100%" height="280"\n'
    '        style="border:0;max-width:28rem;background:transparent"\n'
    '        loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>\n'
)


def widget_html(first):
    title = escape(first["t"])
    excerpt = escape(first.get("e") or "")
    url = escape(first["u"])
    return """<!DOCTYPE html>
<html lang="en">
<head>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4554950234745543" crossorigin="anonymous"></script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Today's reading — The Book and Me</title>
<meta name="robots" content="noindex">
<meta name="description" content="A daily chapter from The Book and Me, in the order the story happened.">
<link rel="canonical" href="%s/embed/">
<style>
%s
</style>
</head>
<body>
<main id="reading">
<noscript>
<p class="kicker">Today's reading</p>
<h1>%s</h1>
<div class="excerpt"><p>%s</p></div>
<p class="links"><a href="%s">Read %s</a> · <a class="brand" href="/">The Book and Me</a></p>
<p>Turn on JavaScript to see the chapter for today.</p>
</noscript>
</main>
<script src="readings.js"></script>
<script src="embed.js"></script>
</body>
</html>
""" % (BASE, WIDGET_CSS, title, excerpt, url, title)


def snippet_html():
    return """<!DOCTYPE html>
<html lang="en">
<head>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4554950234745543" crossorigin="anonymous"></script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Embed today's reading — The Book and Me</title>
<meta name="description" content="Add a daily chapter from The Book and Me to another site with one iframe.">
<link rel="canonical" href="%s/embed/snippet">
<style>
body { margin: 1.5rem auto; max-width: 42rem; font: 18px/1.5 Georgia, serif; color: #12201a; padding: 0 1rem; }
h1 { font-size: 1.6rem; }
pre { background: #f6f1e4; padding: 1rem; overflow: auto; font: 13px/1.4 ui-monospace, monospace; border-radius: 8px; }
iframe { display: block; margin: 1rem 0; }
a { color: #12295f; }
</style>
</head>
<body>
<h1>Embed today's reading</h1>
<p>Paste this onto any page. The box shows one chapter a day, in the order the story happened, and links back here to read it. It does not use cookies and it does not need an account.</p>
<pre>%s</pre>
<p>A preview:</p>
<iframe src="./" title="Today's reading from The Book and Me" width="100%%" height="280" style="border:0;max-width:28rem;background:transparent" loading="lazy"></iframe>
<p><a href="/">The Book and Me</a></p>
</body>
</html>
""" % (BASE, escape(SNIPPET))


def write(out_dir):
    data_dir = os.path.join(out_dir, "data")
    items = readings(data_dir)
    if not items:
        raise SystemExit("build_embed: no chapters to put in the daily reading")
    dest = os.path.join(out_dir, "embed")
    os.makedirs(dest, exist_ok=True)
    # readings.js is data, not an API. A trailing semicolon keeps it a
    # valid script even if a concatenator is aimed at it later.
    js_data = "window.TBM_READINGS = %s;\n" % json.dumps(
        items, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(dest, "readings.js"), "w", encoding="utf-8") as fh:
        fh.write(js_data)
    with open(os.path.join(dest, "embed.js"), "w", encoding="utf-8") as fh:
        fh.write(WIDGET_JS if WIDGET_JS.endswith("\n") else WIDGET_JS + "\n")
    with open(os.path.join(dest, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(widget_html(items[0]))
    with open(os.path.join(dest, "snippet.html"), "w", encoding="utf-8") as fh:
        fh.write(snippet_html())
    return dest, len(items)


def main(argv):
    out_dir = argv[1] if len(argv) > 1 else os.path.join(ROOT, "docs")
    dest, n = write(out_dir)
    print("  %s  %d daily readings" % (os.path.relpath(dest, ROOT), n))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

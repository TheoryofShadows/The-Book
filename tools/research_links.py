#!/usr/bin/env python3
"""Connect the finished static library to its existing research pages.

Runs after both page builders, because /discover/ is generated last. Only
inserts navigation; existing scripture, notes, canonicals and structured data
are left untouched. Marked insertions make repeated builds idempotent.
"""
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

BASE = "https://thebookandme.com"
ENOCH = [
    ("/enoch/", "Enoch research"),
    ("/enoch/quoted-in-the-bible/", "Where 1 Enoch is quoted in the Bible"),
    ("/enoch/and-genesis-6/", "Genesis 6 and the Watchers"),
    ("/enoch-faq/", "Book of Enoch FAQ"),
    ("/enoch-reading-plan/", "Enoch reading plan"),
]
COMPARISONS = [
    ("/enoch/quoted-in-the-bible/", "See how this chapter compares with the Bible"),
    ("/enoch/and-genesis-6/", "Compare this chapter with Genesis 6 and the Watchers"),
]
START = "<!-- research-links:start -->"
END = "<!-- research-links:end -->"
BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.main_links = []
        self.navigation = []
        self.main = 0
        self.header = 0
        self.footer = 0
        self.ignored = 0
        self.in_h1 = False
        self.h1 = []
        self.refresh = False

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag in ("script", "style", "template", "noscript"):
            self.ignored += 1
        if tag == "main":
            self.main += 1
        elif tag == "header":
            self.header += 1
        elif tag == "footer":
            self.footer += 1
        elif tag == "h1":
            self.in_h1 = True
        elif tag == "meta" and (d.get("http-equiv") or "").lower() == "refresh":
            self.refresh = True
        elif tag == "a" and d.get("href") and not self.ignored:
            h = d["href"].strip()
            if h and not h.startswith("#"):
                self.links.append(h)
                if self.main:
                    self.main_links.append(h)
                if self.header or self.footer:
                    self.navigation.append(h)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template", "noscript"):
            self.ignored = max(0, self.ignored - 1)
        elif tag == "main":
            self.main = max(0, self.main - 1)
        elif tag == "header":
            self.header = max(0, self.header - 1)
        elif tag == "footer":
            self.footer = max(0, self.footer - 1)
        elif tag == "h1":
            self.in_h1 = False

    def handle_data(self, data):
        if self.in_h1:
            self.h1.append(data)


def internal(base, href):
    if not href or href.strip().startswith("#"):
        return None
    u = urlsplit(urljoin(BASE + base, href.strip()))
    if u.scheme not in ("http", "https") or u.netloc != "thebookandme.com":
        return None
    return u.path or "/"


def resolve(base, hrefs):
    return {p for h in hrefs if (p := internal(base, h))}


def page_url(root, file):
    rel = file.relative_to(root).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[:-len("index.html")]
    return "/" + rel


def page_file(root, url):
    return Path(root) / url.lstrip("/") / "index.html" if url.endswith("/") else Path(root) / url.lstrip("/")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def e(s):
    return html.escape(str(s), quote=True)


def anchor(url, label):
    return '<a href="%s">%s</a>' % (e(url), e(label))


def joined(items):
    return " · ".join(anchor(u, label) for u, label in items)


def inventory(docs):
    import build_pages as bp
    docs = Path(docs)
    data = docs / "data"
    manifest = load(data / "manifest.json")
    works = {w["id"]: w for sec in manifest["sections"] for w in sec["works"]}
    bp.load_context(str(data))
    notes = bp.place_notes()
    places = bp.CONTEXT["places"]
    guide, _ = bp.guide_place_keys(places)
    selected = bp.select_places(places, extra=guide,
                                include=[k for k in notes if k in places])
    noted = {}
    for key in notes:
        if key in selected:
            noted[key] = ("/places/%s/" % selected[key], bp.place_label(key)[0])
    threads = load(data / "threads.json")

    def chapter(wid, idx):
        slugs = (works.get(wid) or {}).get("slugs") or []
        if isinstance(idx, int) and 0 <= idx < len(slugs):
            return "/read/%s/%s/" % (wid, slugs[idx])
        return None

    chapter_places = defaultdict(list)
    for ch, keys in bp.CONTEXT["mentions"].items():
        wid, _, idx = ch.rpartition("/")
        if not idx.isdigit():
            continue
        u = chapter(wid, int(idx))
        if u:
            for key in keys:
                if key in noted and noted[key] not in chapter_places[u]:
                    chapter_places[u].append(noted[key])

    thread_chapters = {}
    for t in threads:
        refs = []
        for stop in t.get("stops") or []:
            u = chapter(stop.get("work"), stop.get("chapter"))
            if u:
                label = "%s — %s" % (bp.title_case(stop.get("workTitle") or stop["work"]),
                                     stop.get("label") or "")
                if (u, label) not in refs:
                    refs.append((u, label))
        thread_chapters["/threads/%s/" % t["id"]] = refs

    enoch_chapters = {}
    section_by_name = {}
    for f in sorted((docs / "enoch").glob("*/index.html")):
        p = Links()
        p.feed(f.read_text(encoding="utf-8"))
        section_by_name["".join(p.h1).strip()] = page_url(docs, f)
    for entry in load(data / "weekly.json")["chapters"]:
        enoch_chapters[entry["url"]] = {
            "title": entry["title"],
            "part": entry["part"],
            "section": section_by_name.get(entry["part"]),
        }

    research = list(thread_chapters)
    research += [u for u, _ in noted.values()]
    research += [
        "/enoch/quoted-in-the-bible/", "/enoch/and-genesis-6/",
        "/enoch-faq/", "/discover/", "/journeys/paul/", "/timeline/",
    ]
    hubs = ["/enoch/", "/enoch-reading-plan/", "/threads/", "/places/"]
    return {
        "research": list(dict.fromkeys(research)),
        "hubs": hubs,
        "threads": [("/threads/%s/" % t["id"], t["title"]) for t in threads],
        "noted": noted,
        "chapter_places": chapter_places,
        "thread_chapters": thread_chapters,
        "enoch_chapters": enoch_chapters,
    }


def insert_main(text, block):
    end = text.rfind("</main>")
    if end < 0:
        raise SystemExit("research links: page has no main element")
    before = text[:end]
    stripped = before.rstrip()
    if stripped.endswith("</div>"):
        end = len(stripped) - len("</div>")
    return text[:end] + START + block + "\n" + END + text[end:]


def ensure_sitemaps(docs, inv, updated):
    for name in ("sitemap.xml", "sitemap-priority.xml"):
        path = docs / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        root = ET.fromstring(text)
        existing = {n.text for n in root.iter() if n.tag.split("}")[-1] == "loc"}
        added = []
        for u in inv["research"] + inv["hubs"]:
            loc = BASE + u
            if loc not in existing:
                if not page_file(docs, u).is_file():
                    raise SystemExit("research sitemap: missing page " + u)
                added.append("  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n"
                             % (e(loc), e(updated)))
                existing.add(loc)
        if added:
            if "</urlset>" not in text:
                raise SystemExit("research sitemap: unexpected format in " + name)
            text = text.replace("</urlset>", "".join(added) + "</urlset>", 1)
            path.write_text(text, encoding="utf-8")


def apply(docs, updated):
    docs = Path(docs)
    # The research builder also supports isolated builds in temporary folders.
    if not all((docs / p).is_file() for p in (
            "data/manifest.json", "data/weekly.json", "data/threads.json",
            "enoch/index.html", "discover/index.html")):
        return

    inv = inventory(docs)
    files = {}
    for f in sorted(docs.rglob("*.html")):
        rel = f.relative_to(docs).as_posix()
        if rel == "the-book.html" or rel.startswith("data/"):
            continue
        files[page_url(docs, f)] = f

    cited = defaultdict(list)
    for essay, label in COMPARISONS:
        p = Links()
        p.feed(BLOCK.sub("", files[essay].read_text(encoding="utf-8")))
        for u in sorted(resolve(essay, p.main_links)):
            if u in inv["enoch_chapters"]:
                cited[u].append((essay, label))

    enoch_pages = set(u for u in files if u.startswith("/enoch/"))
    enoch_pages.update(("/enoch-faq/", "/enoch-reading-plan/"))
    hub_pages = {"/enoch/", "/threads/", "/places/", "/timeline/"}
    noted = sorted(set(inv["noted"].values()), key=lambda x: x[1].lower())

    for u, f in files.items():
        if u == "/":
            continue  # The committed homepage carries its own static navigation.
        original = f.read_text(encoding="utf-8")
        text = BLOCK.sub("", original)
        p = Links()
        p.feed(text)
        main = resolve(u, p.main_links)

        if u == "/discover/":
            def listing(items):
                return "<ul>" + "".join("<li>%s</li>" % anchor(a, b) for a, b in items) + "</ul>"
            block = (
                '<section class="discover-section" id="research-library">\n'
                "<h2>The Book and Me — Research Library</h2>\n"
                "<p>Explore the comparisons, questions and places studied alongside the texts.</p>\n"
                "<h3>Enoch research</h3>" + listing(ENOCH) +
                "<h3>Research essays</h3><p>" + anchor("/threads/", "All research essays") + "</p>"
                + listing(inv["threads"]) +
                "<h3>Biblical places</h3><p>" + anchor("/places/", "All biblical places") + "</p>"
                + listing([(a, "What %s was and why it matters" % b) for a, b in noted]) +
                "<h3>Chronology and journeys</h3>" +
                listing([("/timeline/", "Chronological timeline"),
                         ("/journeys/paul/", "Paul’s journeys in Acts")]) +
                "\n</section>\n"
            )
            marker = '<section class="discover-section" id="research-register">'
            if marker not in text:
                raise SystemExit("research links: Discover insertion point missing")
            text = text.replace(marker, START + block + END + marker, 1)

        elif u in enoch_pages or u in hub_pages:
            parts = []
            if u in enoch_pages:
                missing = [(a, b) for a, b in ENOCH if a != u and a not in main]
                if missing:
                    parts.append("<p><strong>Enoch research:</strong> " + joined(missing) + "</p>")
            if u in hub_pages and "/discover/" not in main:
                parts.append("<p>" + anchor("/discover/", "Explore the Research Library") +
                             " for manuscripts, essays and studies of biblical places.</p>")
            if u == "/places/":
                missing = [(a, b) for a, b in noted if a not in main]
                if missing:
                    parts.append("<p><strong>Place studies:</strong> " + joined(missing) + "</p>")
            if parts:
                text = insert_main(text, '<nav class="research-links" aria-label="Related research">' +
                                   "".join(parts) + "</nav>")

        parts = []
        if u in inv["enoch_chapters"]:
            info = inv["enoch_chapters"][u]
            items = list(cited.get(u, []))
            if info["section"]:
                items.append((info["section"], info["part"]))
            items += [("/enoch/", "Enoch research"), ("/enoch-faq/", "Book of Enoch FAQ")]
            parts.append("<p><strong>Explore %s:</strong> %s</p>" %
                         (e(info["title"]), joined(items)))
        if u in inv["chapter_places"]:
            missing = [(a, b) for a, b in inv["chapter_places"][u] if a not in main]
            if missing:
                parts.append("<p><strong>Studies of places named in this chapter:</strong> " +
                             joined(missing) + "</p>")
        if u in inv["thread_chapters"]:
            missing = [(a, b) for a, b in inv["thread_chapters"][u] if a not in main]
            if missing:
                parts.append("<p><strong>Primary texts discussed here:</strong> " +
                             joined(missing) + "</p>")
        if parts:
            block = '<nav class="research-links" aria-label="Related research">' + "".join(parts) + "</nav>"
            # Put chapter connections directly after the existing chapter notes.
            context = re.search(r'<section class="note-block chapter-context"[^>]*>.*?</section>', text, re.S)
            if context:
                pos = context.end()
                text = text[:pos] + START + block + END + text[pos:]
            else:
                text = insert_main(text, block)

        p = Links()
        p.feed(text)
        if u != "/discover/" and "/discover/" not in resolve(u, p.navigation):
            link = anchor("/discover/", "Research Library")
            footer = re.search(r'<footer\b[^>]*>.*?</footer>', text, re.S)
            addition = START + '<p class="muted foot-links">' + link + "</p>" + END
            if footer:
                pos = footer.end() - len("</footer>")
                text = text[:pos] + addition + text[pos:]
            else:
                addition = START + '<footer class="foot"><p class="muted foot-links">' + link + "</p></footer>" + END
                pos = text.rfind("</body>")
                if pos < 0:
                    pos = len(text)
                text = text[:pos] + addition + text[pos:]

        if text != original:
            f.write_text(text, encoding="utf-8")

    ensure_sitemaps(docs, inv, updated)



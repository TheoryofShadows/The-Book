#!/usr/bin/env python3
"""Check research discoverability in the fully generated static site."""
import argparse
import fnmatch
import json
import sys
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import research_links as rl


def sitemap(docs, name):
    return [n.text.strip() for n in ET.parse(docs / name).iter()
            if n.tag.split("}")[-1] == "loc" and n.text]


def audit(docs):
    docs = Path(docs)
    problems = []
    inv = rl.inventory(docs)
    pages = {}
    for f in sorted(docs.rglob("*.html")):
        rel = f.relative_to(docs).as_posix()
        if rel == "the-book.html" or rel.startswith("data/"):
            continue
        p = rl.Links()
        p.feed(f.read_text(encoding="utf-8"))
        pages[rl.page_url(docs, f)] = p

    graph = {u: rl.resolve(u, p.links) for u, p in pages.items()}
    inbound = defaultdict(set)
    for u, targets in graph.items():
        for target in targets:
            if target != u:
                inbound[target].add(u)

    depth = {"/": 0}
    queue = deque(["/"])
    while queue:
        u = queue.popleft()
        for target in graph.get(u, ()):
            if target in pages and target not in depth:
                depth[target] = depth[u] + 1
                queue.append(target)

    research = inv["research"]
    flagship = list(dict.fromkeys(research + inv["hubs"]))
    if len(research) < 62:
        problems.append("expected at least 62 original research pages, found %d" % len(research))
    maps = {name: sitemap(docs, name) for name in ("sitemap.xml", "sitemap-priority.xml")}
    sets = {name: set(urls) for name, urls in maps.items()}
    for u in flagship:
        if u not in pages:
            problems.append("%s: page missing" % u)
        if u not in depth or depth[u] > 3:
            problems.append("%s: not reachable within 3 HTML links (depth %s)" % (u, depth.get(u)))
        if len(inbound[u]) < 2:
            problems.append("%s: only %d inbound internal links" % (u, len(inbound[u])))
        for name in maps:
            if rl.BASE + u not in sets[name]:
                problems.append("%s: missing from %s" % (u, name))

    home = graph.get("/", set())
    for u in ("/threads/", "/timeline/", "/contents/", "/discover/", "/enoch/", "/places/"):
        if u not in home:
            problems.append("homepage: missing crawlable link to " + u)

    def main(u):
        return rl.resolve(u, pages[u].main_links) if u in pages else set()

    discover = main("/discover/")
    for u in flagship:
        if u != "/discover/" and u not in discover:
            problems.append("/discover/: missing research link to " + u)

    cluster = [u for u, _ in rl.ENOCH]
    for u in cluster:
        for target in cluster:
            if target != u and target not in main(u):
                problems.append("%s: missing Enoch research link to %s" % (u, target))
    for u in pages:
        if u.startswith("/enoch/") and "/enoch-faq/" not in main(u):
            problems.append(u + ": missing link to /enoch-faq/")
    for u in ("/enoch/", "/threads/", "/places/", "/timeline/"):
        if "/discover/" not in main(u):
            problems.append(u + ": missing contextual link to /discover/")
    for u, p in pages.items():
        if u != "/discover/" and "/discover/" not in rl.resolve(u, p.navigation):
            problems.append(u + ": header/footer missing link to /discover/")

    cited = defaultdict(set)
    for essay, _ in rl.COMPARISONS:
        for u in main(essay):
            if u in inv["enoch_chapters"]:
                cited[u].add(essay)
    for u in inv["enoch_chapters"]:
        expected = {"/enoch/", "/enoch-faq/"} | cited[u]
        for target in sorted(expected - main(u)):
            problems.append("%s: missing Enoch chapter link to %s" % (u, target))
    for u, places in inv["chapter_places"].items():
        for target, _ in places:
            if target not in main(u):
                problems.append("%s: missing noted place link to %s" % (u, target))
    for u, chapters in inv["thread_chapters"].items():
        for target, _ in chapters:
            if target not in main(u):
                problems.append("%s: missing primary chapter link to %s" % (u, target))

    redirects = []
    redirect_file = docs / "_redirects"
    if redirect_file.is_file():
        for line in redirect_file.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and not parts[0].startswith("#"):
                status = parts[2].rstrip("!") if len(parts) >= 3 else "302"
                if status.startswith("3"):
                    redirects.append(parts[0])

    for name, urls in maps.items():
        if len(urls) != len(set(urls)):
            problems.append(name + ": duplicate URLs")
        for url in urls:
            parsed = urlsplit(url)
            path = unquote(parsed.path)
            problem = None
            if (parsed.scheme != "https" or parsed.netloc != "thebookandme.com"
                    or parsed.query or parsed.fragment):
                problem = "not a canonical site URL"
            elif any(fnmatch.fnmatchcase(path, pattern) for pattern in redirects):
                problem = "redirected by _redirects"
            elif path.endswith("/index.html") or path.endswith(".html"):
                problem = "redirecting HTML alias"
            elif path.endswith("/"):
                f = docs / path.lstrip("/") / "index.html"
                if not f.is_file():
                    problem = "missing built page"
                else:
                    p = pages.get(path)
                    if p is None:
                        p = rl.Links()
                        p.feed(f.read_text(encoding="utf-8"))
                    if p.refresh:
                        problem = "page redirects with meta refresh"
            else:
                f = docs / path.lstrip("/")
                if not f.is_file():
                    problem = "missing built file or redirecting directory path"
            if problem:
                problems.append("%s: %s: %s" % (name, url, problem))

    summary = {
        "pages": len(pages),
        "research": len(research),
        "flagship": len(flagship),
        "max_depth": max((depth.get(u, 999) for u in flagship), default=0),
        "min_inbound": min((len(inbound[u]) for u in flagship), default=0),
        "sitemap": len(maps["sitemap.xml"]),
        "priority": len(maps["sitemap-priority.xml"]),
        "enoch_chapters": len(inv["enoch_chapters"]),
    }
    return summary, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docs", nargs="?", default="docs")
    args = parser.parse_args()
    summary, problems = audit(args.docs)
    print(json.dumps(summary, sort_keys=True))
    for problem in problems:
        print(problem)
    print("Research discoverability: %d problem(s)." % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Audit sitemap-listed static HTML for basic crawl/indexability consistency.

Run after generating the site:
    python3 tools/build_pages.py docs
    python3 tools/audit_indexability.py docs

This is a local build check, not a substitute for live HTTP or Search Console
URL Inspection. It intentionally tests the bytes generated for crawlers.
"""
import argparse
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


class HeadAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = []
        self.in_title = False
        self.description = ""
        self.canonical = ""
        self.robots = []
        self._meta = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "meta":
            name = (attrs.get("name") or "").strip().lower()
            if name == "description":
                self.description = attrs.get("content", "").strip()
            elif name in ("robots", "googlebot"):
                self.robots.append(attrs.get("content", ""))
        elif tag == "link":
            rel = set((attrs.get("rel") or "").lower().split())
            if "canonical" in rel:
                self.canonical = attrs.get("href", "").strip()

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)

    @property
    def title_text(self):
        return " ".join("".join(self.title).split())


def sitemap_locations(sitemap_path):
    root = ET.parse(sitemap_path).getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    return [node.text.strip() for node in root.findall(".//sm:loc", ns)
            if node.text and node.text.strip()]


def html_path_for_url(site_root, url):
    path = urlsplit(url).path
    if not path or path == "/":
        return site_root / "index.html"
    rel = path.lstrip("/")
    if path.endswith("/"):
        return site_root / rel / "index.html"
    candidate = site_root / rel
    if candidate.is_file():
        return candidate
    return candidate / "index.html"


def audit(site_root, sitemap_path=None):
    site_root = Path(site_root)
    sitemap_path = Path(sitemap_path or site_root / "sitemap.xml")
    urls = sitemap_locations(sitemap_path)
    problems = []
    seen_urls = set()
    title_to_urls = defaultdict(list)
    desc_to_urls = defaultdict(list)

    for url in urls:
        if url in seen_urls:
            problems.append(("duplicate-sitemap-url", url, "URL occurs more than once"))
            continue
        seen_urls.add(url)
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            problems.append(("invalid-sitemap-url", url, "URL must be absolute HTTP(S)"))
            continue
        path = html_path_for_url(site_root, url)
        if not path.is_file():
            problems.append(("missing-html", url, str(path)))
            continue
        # XML feeds are valid sitemap URLs but are not HTML documents.
        if path.suffix.lower() in (".xml", ".json", ".txt"):
            continue
        head = HeadAudit()
        try:
            head.feed(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            problems.append(("unreadable-html", url, str(exc)))
            continue
        if not head.title_text:
            problems.append(("missing-title", url, str(path)))
        else:
            title_to_urls[head.title_text].append(url)
        if not head.description:
            problems.append(("missing-description", url, str(path)))
        else:
            desc_to_urls[head.description].append(url)
        if not head.canonical:
            problems.append(("missing-canonical", url, str(path)))
        elif head.canonical != url:
            problems.append(("canonical-mismatch", url, "canonical=" + head.canonical))
        directives = ",".join(head.robots).lower().replace(" ", "")
        if "noindex" in directives:
            problems.append(("noindex-in-sitemap", url, directives))

    for title, members in title_to_urls.items():
        if len(members) > 1:
            problems.append(("duplicate-title", members[0],
                            "%d URLs share title %r: %s" % (len(members), title, ", ".join(members))))
    for desc, members in desc_to_urls.items():
        if len(members) > 1:
            problems.append(("duplicate-description", members[0],
                            "%d URLs share description %r: %s" % (len(members), desc, ", ".join(members))))

    return len(urls), problems


# SEO hold until 2026-12-19: these two book pages already share one description
# on main. Making them distinct means changing their meta descriptions, which
# waits until the search measurement ends. Report the pair, but do not fail on
# it. Any other duplicate description still fails. Remove after the switch to
# named_work_description() ships.
HELD_DUPLICATE_DESCRIPTIONS = {
    frozenset({
        "https://thebookandme.com/read/similitude-1/",
        "https://thebookandme.com/read/similitude-10/",
    }),
}


def split_held(problems):
    held, failing = [], []
    for problem in problems:
        kind, _url, detail = problem
        if kind == "duplicate-description" and ": " in detail:
            members = frozenset(detail.split(": ", 1)[1].split(", "))
            if members in HELD_DUPLICATE_DESCRIPTIONS:
                held.append(problem)
                continue
        failing.append(problem)
    return held, failing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", nargs="?", default="docs",
                        help="generated site directory (default: docs)")
    parser.add_argument("--sitemap", help="alternate sitemap path")
    args = parser.parse_args()
    count, problems = audit(args.site, args.sitemap)
    print("Audited %d sitemap URLs; %d issue(s)." % (count, len(problems)))
    held, failing = split_held(problems)
    for kind, url, detail in held:
        print("held-until-2026-12-19\t%s\t%s\t%s" % (kind, url, detail))
    for kind, url, detail in failing:
        print("%s\t%s\t%s" % (kind, url, detail))
    return 1 if failing else 0


if __name__ == "__main__":
    raise SystemExit(main())

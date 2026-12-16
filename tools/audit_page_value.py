#!/usr/bin/env python3
"""Measure the actual HTML value signals on generated reader pages.

This is a diagnostic, not an indexing rule. It separates the source text's
word count from the original chapter introductions/context and crawl links so
we can identify which templates/pages need human editorial work. It never
adds noindex or removes a URL from the sitemap.
"""
import argparse
import json
import os
import re
import statistics
from collections import Counter
from html.parser import HTMLParser


WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr"}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.main_depth = 0
        self.intro_depth = 0
        self.context_depth = 0
        self.frame_depth = 0
        self.note_depth = 0
        self.hidden_depth = 0
        self.title_depth = 0
        self.main_words = 0
        self.intro_words = 0
        self.context_words = 0
        self.frame_words = 0
        self.note_words = 0
        self.h1 = 0
        self.h2 = 0
        self.internal_links = 0
        self.external_links = 0
        self.title = ""
        self.description = ""
        self.canonical = ""
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        flags = {
            "main": tag == "main",
            "intro": "chapter-intro" in classes,
            "context": "chapter-context" in classes,
            "frame": "library-frame" in classes,
            "note": "note-block" in classes,
            "hidden": tag in ("script", "style", "svg", "noscript"),
            "title": tag == "title",
        }
        if flags["main"]: self.main_depth += 1
        if flags["intro"]: self.intro_depth += 1
        if flags["context"]: self.context_depth += 1
        if flags["frame"]: self.frame_depth += 1
        if flags["note"]: self.note_depth += 1
        if flags["hidden"]: self.hidden_depth += 1
        if flags["title"]: self.title_depth += 1
        if self.main_depth and not self.hidden_depth:
            if tag == "h1": self.h1 += 1
            if tag == "h2": self.h2 += 1
            if tag == "a":
                href = a.get("href", "")
                if href.startswith("/") or href.startswith("https://thebookandme.com/") or href.startswith("#"):
                    self.internal_links += 1
                elif href.startswith("http://") or href.startswith("https://"):
                    self.external_links += 1
        if tag == "meta":
            name = (a.get("name") or "").lower()
            if name == "description": self.description = a.get("content", "")
            if name == "robots" and "noindex" in (a.get("content") or "").lower():
                self.noindex = True
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonical = a.get("href", "")
        if tag not in VOID:
            self.stack.append((tag, flags))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID: self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            found, flags = self.stack[i]
            del self.stack[i:]
            if flags["main"]: self.main_depth -= 1
            if flags["intro"]: self.intro_depth -= 1
            if flags["context"]: self.context_depth -= 1
            if flags["frame"]: self.frame_depth -= 1
            if flags["note"]: self.note_depth -= 1
            if flags["hidden"]: self.hidden_depth -= 1
            if flags["title"]: self.title_depth -= 1
            if found == tag: break

    def handle_data(self, data):
        if self.title_depth: self.title += data
        if not self.main_depth or self.hidden_depth: return
        n = len(WORD.findall(data))
        self.main_words += n
        if self.intro_depth: self.intro_words += n
        if self.context_depth: self.context_words += n
        if self.frame_depth: self.frame_words += n
        if self.note_depth: self.note_words += n


def inspect(path, root):
    parser = PageParser()
    with open(path, encoding="utf-8", errors="replace") as fh:
        parser.feed(fh.read())
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    parts = rel.split("/")
    kind = "chapter" if len(parts) >= 4 and parts[0] == "read" else (
        "work" if len(parts) >= 3 and parts[0] == "read" else "other")
    return {
        "path": "/" + rel.rsplit("/", 1)[0] + "/",
        "kind": kind,
        "title": " ".join(parser.title.split()),
        "description_words": len(WORD.findall(parser.description)),
        "canonical": parser.canonical,
        "noindex": parser.noindex,
        "h1": parser.h1,
        "h2": parser.h2,
        "main_words": parser.main_words,
        "chapter_intro_words": parser.intro_words,
        "chapter_context_words": parser.context_words,
        "library_frame_words": parser.frame_words,
        "note_block_words": parser.note_words,
        "internal_links": parser.internal_links,
        "external_links": parser.external_links,
    }


def audit(site_dir):
    rows = []
    for root, dirs, files in os.walk(site_dir):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        if "index.html" in files:
            row = inspect(os.path.join(root, "index.html"), site_dir)
            if row["kind"] in ("chapter", "work"): rows.append(row)
    if not rows:
        raise SystemExit("page-value audit: no generated /read/ index.html pages found")
    chapters = [r for r in rows if r["kind"] == "chapter"]
    works = [r for r in rows if r["kind"] == "work"]
    descriptions = Counter(r["title"] for r in rows if r["title"])
    result = {
        "reader_pages": len(rows),
        "work_pages": len(works),
        "chapter_pages": len(chapters),
        "chapter_pages_with_authored_intro": sum(r["chapter_intro_words"] > 0 for r in chapters),
        "chapter_pages_without_authored_intro": sum(r["chapter_intro_words"] == 0 for r in chapters),
        "chapter_pages_with_context": sum(r["chapter_context_words"] > 0 for r in chapters),
        "chapter_pages_without_context": sum(r["chapter_context_words"] == 0 for r in chapters),
        "chapter_pages_with_library_frame": sum(r["library_frame_words"] > 0 for r in chapters),
        "library_frame_word_median": statistics.median([r["library_frame_words"] for r in chapters]) if chapters else 0,
        "chapter_intro_word_median": statistics.median([r["chapter_intro_words"] for r in chapters]) if chapters else 0,
        "chapter_context_word_median": statistics.median([r["chapter_context_words"] for r in chapters]) if chapters else 0,
        "pages_without_h1": sum(r["h1"] == 0 for r in rows),
        "pages_without_canonical": sum(not r["canonical"] for r in rows),
        "pages_with_noindex": sum(r["noindex"] for r in rows),
        "duplicate_titles": {k: v for k, v in descriptions.items() if v > 1},
        "lowest_context_chapters": sorted(chapters, key=lambda r: (
            r["chapter_intro_words"] + r["chapter_context_words"], r["main_words"]))[:30],
    }
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site_dir", help="generated site directory, e.g. docs")
    ap.add_argument("--output", help="optional JSON report path")
    args = ap.parse_args()
    result = audit(os.path.abspath(args.site_dir))
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh: fh.write(rendered + "\n")
    print("Reader page-value audit")
    for key in ("reader_pages", "work_pages", "chapter_pages",
                "chapter_pages_with_authored_intro", "chapter_pages_without_authored_intro",
                "chapter_pages_with_context", "chapter_pages_without_context",
                "chapter_pages_with_library_frame", "library_frame_word_median",
                "chapter_intro_word_median", "chapter_context_word_median",
                "pages_without_h1", "pages_without_canonical", "pages_with_noindex"):
        print("  %s: %s" % (key, result[key]))
    print("  lowest-context sample: " + ", ".join(
        r["path"] for r in result["lowest_context_chapters"][:10]))
    if args.output: print("  report: " + args.output)


if __name__ == "__main__":
    main()

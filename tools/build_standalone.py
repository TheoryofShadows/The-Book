#!/usr/bin/env python3
"""Emit the whole library as one self-contained HTML file.

Every data file is inlined under window.__BOOK__, keyed by the same path the
served site fetches, so docs/assets/app.js runs unchanged in both. The result
opens from a file:// URL or any host with no network access at all.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from urllib.parse import quote

DOCS = sys.argv[1] if len(sys.argv) > 1 else "docs"
OUT = sys.argv[2] if len(sys.argv) > 2 else "dist/the-book.html"

DATA = os.path.join(DOCS, "data")


def collect() -> dict:
    """Every JSON file under docs/data, keyed by the path the site fetches.

    Naming the files individually meant that anything added later -- threads,
    the lexicon, the places, the manuscripts -- was left out, and the page
    lost those features with nothing but a failed fetch in the console to say
    so. Walking the tree keeps the offline copy honest by construction.
    """
    bundle = {}
    # The interactive reader now gets notes and introductions from the
    # current work's shard. Keep the full source catalogues on disk for audits
    # and static page generation, but do not inline them as duplicate data.
    has_work_shards = os.path.isdir(os.path.join(DATA, "chapter-intros"))
    for folder, _dirs, files in os.walk(DATA):
        for fn in sorted(files):
            if not fn.endswith(".json"):
                continue
            full = os.path.join(folder, fn)
            key = os.path.relpath(full, DATA).replace(os.sep, "/")
            if has_work_shards and key in ("chapter_notes.json", "chapter_intros.json"):
                continue
            with open(full, encoding="utf-8") as fh:
                bundle[key] = json.load(fh)
    return bundle


def online_only_works(bundle: dict) -> set:
    manifest = bundle.get("manifest.json") or {}
    return {
        w["id"]
        for section in manifest.get("sections", [])
        for w in section.get("works", [])
        if w.get("onlineOnly")
    }


def drop_online_only(bundle: dict) -> list:
    """Leave the works marked onlineOnly out of the offline copy.

    Very large secondary works (Josephus, Eusebius, and later Philo) would
    push the single file past its ceiling. They stay on the site -- reader
    pages, contents and sitemap -- and only this download leaves them out.
    Everything in the copy that points at a chapter by its position in
    chapters.json, which is how the search index addresses chapters, is
    renumbered so search still lands on the right chapter.
    """
    drop = online_only_works(bundle)
    if not drop:
        return []
    for wid in drop:
        bundle.pop("works/" + wid + ".json", None)
        bundle.pop("chapter-intros/" + wid + ".json", None)

    manifest = bundle["manifest.json"]
    totals = {"works": 0, "chapters": 0, "verses": 0, "words": 0}
    for section in manifest["sections"]:
        section["works"] = [w for w in section["works"] if w["id"] not in drop]
        for w in section["works"]:
            totals["works"] += 1
            for k in ("chapters", "verses", "words"):
                totals[k] += w.get(k, 0)
    totals["sections"] = len(manifest["sections"])
    if "totals" in manifest:
        manifest["totals"] = totals

    table = bundle.get("chapters.json")
    if table:
        remap = {}
        kept = []
        for old, row in enumerate(table["chapters"]):
            if row[0] in drop:
                continue
            remap[old] = len(kept)
            kept.append(row)
        table["chapters"] = kept
        for key, shard in bundle.items():
            if not (key.startswith("index/") and key.endswith(".json")):
                continue
            for token, ids in list(shard.items()):
                if not isinstance(ids, list):
                    continue  # 0 marks a token too common to narrow by
                moved = [remap[i] for i in ids if i in remap]
                if moved:
                    shard[token] = moved
                else:
                    del shard[token]

    order = bundle.get("story-order.json")
    if order and order.get("runs"):
        runs = []
        at = 0
        for run in order["runs"]:
            if run["work"] in drop:
                continue
            run = dict(run)
            run["at"] = at
            at += run["to"] - run["from"] + 1
            runs.append(run)
        order["runs"] = runs
        order["count"] = at
        order.pop("byWork", None)
    return sorted(drop)


ONLINE_ONLY = ("<!-- online-only:start -->", "<!-- online-only:end -->")


def strip_online_only(body: str) -> str:
    """Drop anything the served site has that this copy cannot honour.

    The one case so far is the link offering this file. In the served page it
    is a download; inlined here it would be a link from the offline copy to
    the offline copy, resolving against a file:// path that does not exist --
    a dead link in the one build whose whole claim is that nothing it needs
    is elsewhere. Marking the region in index.html rather than matching on
    the link keeps the rule general, and keeps the decision beside the thing
    being decided about.
    """
    start, end = ONLINE_ONLY
    while start in body:
        head, rest = body.split(start, 1)
        if end not in rest:
            raise SystemExit(f"unclosed {start} in docs/index.html")
        body = head + rest.split(end, 1)[1]
    if end in body:
        raise SystemExit(f"{end} with no {start} in docs/index.html")
    return body


def minify_asset(source: str, loader: str) -> str:
    """Use the same pinned esbuild minifier as the deploy, without editing source files."""
    executable = shutil.which("esbuild")
    command = [executable] if executable else (
        ["npx", "--yes", "esbuild@0.25.0"] if shutil.which("npx") else None
    )
    if not command:
        return source
    try:
        result = subprocess.run(
            command + ["--minify", "--legal-comments=none", "--loader=" + loader],
            input=source.encode("utf-8"), capture_output=True, timeout=120
        )
    except (OSError, subprocess.SubprocessError):
        return source
    if result.returncode != 0 or not result.stdout.strip():
        return source
    try:
        smaller = result.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return source
    return smaller if len(result.stdout) < len(source.encode("utf-8")) else source


def main() -> int:
    css = open(os.path.join(DOCS, "assets", "app.css"), encoding="utf-8").read()
    js = open(os.path.join(DOCS, "assets", "app.js"), encoding="utf-8").read()
    guard = open(os.path.join(DOCS, "assets", "startup-guard.js"),
                 encoding="utf-8").read()
    css = minify_asset(css, "css")
    js = minify_asset(js, "js")
    guard = minify_asset(guard, "js")
    html = open(os.path.join(DOCS, "index.html"), encoding="utf-8").read()
    icon = open(os.path.join(DOCS, "assets", "favicon.svg"),
                encoding="utf-8").read()

    bundle = collect()
    left_out = drop_online_only(bundle)
    # </script> inside the payload would close the tag early.
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")

    body = html.split("<body>", 1)[1].split("</body>", 1)[0]
    body = body.replace('<script src="assets/app.js"></script>', "")
    # The startup guard is a separate file online; offline there is nothing
    # to fetch it from, so it is inlined ahead of the reader instead.
    body = body.replace('<script src="assets/startup-guard.js"></script>',
                        "<script>\n" + guard + "\n</script>")
    body = strip_online_only(body)
    # The downloaded reader has no separate static pages beside it.
    for route in ("timeline", "threads", "contents"):
        body = body.replace(
            f'<a href="/{route}/" data-route="{route}" data-reader-route="{route}">',
            f'<a href="#/{route}" data-route="{route}">')

    # Only the body survives the split above, so the tab icon has to be put
    # back by hand or the offline copy is the one place the mark is missing.
    # There is nowhere to fetch it from at file://, so it is inlined.
    href = "data:image/svg+xml," + quote(icon, safe="")

    page = (
        "<title>The Book in Order</title>\n"
        '<meta name="robots" content="noindex">\n'
        f'<link rel="icon" href="{href}" type="image/svg+xml">\n'
        f"<style>\n{css}\n</style>\n"
        f"{body}\n"
        f'<script id="book-data">window.__BOOK__={payload};</script>\n'
        f"<script>\n{js}\n</script>\n"
    )

    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)

    mb = os.path.getsize(OUT) / 1024 / 1024
    print(f"{OUT}  {mb:.2f} MB  ({len(bundle)} data files inlined)")
    if left_out:
        print("online-only, left out of this copy: " + ", ".join(left_out))
    if mb > 15:
        print("WARNING: over 15 MB, close to the artifact ceiling")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

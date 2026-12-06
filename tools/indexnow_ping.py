#!/usr/bin/env python3
"""Tell IndexNow about every URL in the sitemap.

Run this only after a deploy, once the new pages (and the key file) are
actually being served at https://thebookandme.com/. IndexNow will then
forward the list to Bing, Yandex, Seznam, Naver and anyone else that
listens. It is not a Google API; Google is still reached through Search
Console.

    python3 tools/indexnow_ping.py --dry-run
    python3 tools/indexnow_ping.py

The key itself lives at docs/<key>.txt and is public by design: search
engines fetch it to prove the request came from this site. There is no
secret in this script.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
SITEMAP = os.path.join(DOCS, "sitemap.xml")
ENDPOINT = "https://api.indexnow.org/indexnow"
BATCH = 10000
HOST = "thebookandme.com"
KEY_RE = re.compile(r"^[a-zA-Z0-9-]{8,128}$")


def find_key(docs=DOCS):
    """The key file at the site root, whose contents match its name."""
    found = []
    try:
        names = os.listdir(docs)
    except OSError as e:
        raise SystemExit("indexnow: cannot read %s: %s" % (docs, e))
    for name in names:
        if not name.endswith(".txt"):
            continue
        stem = name[:-4]
        if not KEY_RE.match(stem):
            continue
        path = os.path.join(docs, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                body = fh.read().strip()
        except OSError:
            continue
        if body == stem:
            found.append((stem, path))
    if not found:
        raise SystemExit("indexnow: no key file in %s (a <key>.txt whose "
                         "contents are the key)" % docs)
    if len(found) > 1:
        raise SystemExit("indexnow: %d key files in %s; keep one"
                         % (len(found), docs))
    return found[0]


def sitemap_urls(path=SITEMAP, since=None):
    if not os.path.isfile(path):
        raise SystemExit("indexnow: no sitemap at %s — build the site first "
                         "(python3 tools/build_pages.py docs)" % path)
    tree = ET.parse(path)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    entries = tree.findall(".//{*}url")
    locs = []
    for ent in entries:
        loc = ent.find("{*}loc")
        if loc is None or not loc.text:
            continue
        if since:
            lm = ent.find("{*}lastmod")
            # ISO dates compare as strings. An entry with no lastmod is kept.
            if lm is not None and lm.text and lm.text.strip()[:10] < since:
                continue
        locs.append(loc.text.strip())
    if not locs and not since:
        locs = [el.text.strip() for el in tree.findall(".//{*}loc") if el.text]
    if not locs and since:
        return []
    if not locs:
        raise SystemExit("indexnow: %s has no <loc> entries" % path)
    # Keep only this host, in the order the sitemap already chose.
    urls, seen = [], set()
    for url in locs:
        if "://%s/" % HOST not in url and not url.rstrip("/") == "https://%s" % HOST:
            continue
        if url not in seen:
            urls.append(url)
            seen.add(url)
    if not urls:
        raise SystemExit("indexnow: sitemap listed no https://%s/ URLs" % HOST)
    return urls


def batches(urls, size=BATCH):
    for i in range(0, len(urls), size):
        yield urls[i:i + size]


def payload(key, urls):
    return {
        "host": HOST,
        "key": key,
        "keyLocation": "https://%s/%s.txt" % (HOST, key),
        "urlList": urls,
    }


def post(body, timeout=60):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=data, method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "TheBookAndMe/1.0 (indexnow)",
        })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()[:500]
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"")[:500]


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true",
                    help="print what would be sent, and do not POST")
    ap.add_argument("--sitemap", default=SITEMAP,
                    help="path to sitemap.xml (default: docs/sitemap.xml)")
    ap.add_argument("--docs", default=DOCS,
                    help="site root that holds the key file")
    ap.add_argument("--since", metavar="YYYY-MM-DD",
                    help="only URLs whose sitemap lastmod is on or after this date")
    args = ap.parse_args(argv)
    key, key_path = find_key(args.docs)
    urls = sitemap_urls(args.sitemap, args.since)
    if not urls:
        print("indexnow: nothing changed since %s; nothing sent" % args.since)
        return 0
    groups = list(batches(urls))
    print("key: %s" % os.path.relpath(key_path, ROOT))
    print("urls: %d in %d batch(es)" % (len(urls), len(groups)))
    if args.dry_run:
        print("dry-run: first %s" % urls[0])
        print("dry-run: last %s" % urls[-1])
        print("dry-run: not sent")
        return 0
    failures = 0
    for i, group in enumerate(groups, 1):
        status, raw = post(payload(key, group))
        # 200 and 202 are both success; 204 means IndexNow accepted a
        # previously-seen list. Anything else is a real failure.
        ok = status in (200, 202, 204)
        print("batch %d/%d: %d URL(s) -> HTTP %s%s" % (
            i, len(groups), len(group), status, "" if ok else " (failed)"))
        if not ok:
            failures += 1
            text = raw.decode("utf-8", "replace").strip()
            if text:
                print(text[:300], file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

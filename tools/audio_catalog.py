#!/usr/bin/env python3
"""The chapter recordings that are actually on the Internet Archive item.

The reader asks for https://archive.org/download/the-book-read-aloud/<work>/<index>.m4a
(and the same path with .opus). This module is the offline list of which of
those files exist, so the chapter pages and the podcast feed only advertise
audio that is really there. Tests and CI stay offline and read the committed
snapshot at tools/audio-published.json.

Refresh the snapshot (needs the network, not a deploy step):

    python3 tools/audio_catalog.py --fetch
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "audio-published.json")
ITEM = "the-book-read-aloud"
AUDIO_BASE = "https://archive.org/download/%s/" % ITEM
FILES_URL = "https://archive.org/metadata/%s/files" % ITEM

_CACHE = None


def m4a_url(work, index):
    return "%s%s/%s.m4a" % (AUDIO_BASE, work, index)


def key(work, index):
    return "%s/%s" % (work, index)


def load(path=None):
    """The committed snapshot. Cached after the first read."""
    global _CACHE
    path = path or SNAPSHOT
    if _CACHE is not None and path == SNAPSHOT:
        return _CACHE
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    chapters = data.get("chapters") or {}
    if not isinstance(chapters, dict):
        raise ValueError("audio catalog: chapters must be an object")
    if path == SNAPSHOT:
        _CACHE = data
    return data


def size(work, index, catalog=None):
    """Byte size of the .m4a, or None if that chapter is not on the item."""
    catalog = catalog if catalog is not None else load()
    value = (catalog.get("chapters") or {}).get(key(work, index))
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def has(work, index, catalog=None):
    return size(work, index, catalog) is not None


def fetch(url=FILES_URL, timeout=60):
    """Download the item's file list and return a new snapshot dict."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "TheBookAndMe/1.0 (podcast catalog)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    files = payload.get("result") or payload.get("files") or payload
    if not isinstance(files, list):
        raise SystemExit("audio catalog: unexpected metadata shape from %s" % url)
    chapters = {}
    opus = set()
    for entry in files:
        name = (entry or {}).get("name") or ""
        if "/" not in name:
            continue
        if name.endswith(".m4a"):
            k = name[:-4]
            try:
                chapters[k] = int(entry.get("size") or 0)
            except (TypeError, ValueError):
                chapters[k] = 0
        elif name.endswith(".opus"):
            opus.add(name[:-5])
    # Only advertise a chapter when both encodings the reader offers are there.
    missing = [k for k in chapters if k not in opus]
    for k in missing:
        chapters.pop(k, None)
    ordered = {k: chapters[k] for k in sorted(
        chapters, key=lambda s: (s.split("/")[0], int(s.split("/")[1])))}
    return {
        "item": ITEM,
        "base": AUDIO_BASE,
        "fetched": date.today().isoformat(),
        "chapters": ordered,
    }


def write(data, path=None):
    path = path or SNAPSHOT
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    global _CACHE
    if path == SNAPSHOT:
        _CACHE = data
    return path


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true",
                    help="refresh tools/audio-published.json from archive.org")
    args = ap.parse_args(argv)
    if args.fetch:
        data = fetch()
        write(data)
        print("wrote %s (%d chapters)" % (os.path.relpath(SNAPSHOT, ROOT),
                                          len(data["chapters"])))
        return 0
    data = load()
    print("%d published chapters (fetched %s)" % (
        len(data.get("chapters") or {}), data.get("fetched") or "?"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

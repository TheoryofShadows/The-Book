#!/usr/bin/env python3
"""Publish authored introductions for the interactive reader.

The crawlable page builder reads tools/chapter_intros.json directly. The
hash-routed reader fetches one small per-work shard, not the entire editorial
catalogue, so a chapter only downloads introductions relevant to that work.
"""
import json
import os
import re
import shutil
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "tools", "chapter_intros.json")


def build(out_dir):
    with open(SOURCE, encoding="utf-8") as fh:
        payload = json.load(fh)
    if (not isinstance(payload, dict) or
            not isinstance(payload.get("works"), dict) or
            not isinstance(payload.get("chapters"), dict)):
        raise SystemExit("chapter introductions must contain works and chapters objects")

    os.makedirs(out_dir, exist_ok=True)
    # Keep the full, byte-identical copy for audits and source comparisons.
    target = os.path.join(out_dir, "chapter_intros.json")
    shutil.copyfile(SOURCE, target)

    shard_dir = os.path.join(out_dir, "chapter-intros")
    os.makedirs(shard_dir, exist_ok=True)
    for name in os.listdir(shard_dir):
        if name.endswith(".json"):
            os.remove(os.path.join(shard_dir, name))

    chapters_by_work = {}
    for key, entry in payload["chapters"].items():
        if not isinstance(key, str) or "/" not in key:
            raise SystemExit("invalid chapter introduction key: %r" % (key,))
        wid, slug = key.split("/", 1)
        if not wid or not slug:
            raise SystemExit("invalid chapter introduction key: %r" % (key,))
        chapters_by_work.setdefault(wid, {})[slug] = entry

    work_ids = set(payload["works"]) | set(chapters_by_work)
    for wid in sorted(work_ids):
        if not re.fullmatch(r"[a-z0-9-]+", wid):
            raise SystemExit("unsafe work id in chapter introductions: %r" % wid)
        shard = {
            "works": ({wid: payload["works"][wid]} if wid in payload["works"] else {}),
            "chapters": chapters_by_work.get(wid, {}),
        }
        path = os.path.join(shard_dir, wid + ".json")
        with open(path, "w", encoding="utf-8", newline="\\n") as fh:
            json.dump(shard, fh, ensure_ascii=False, separators=(",", ":"))
            fh.write("\\n")
    return target


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "data"))
